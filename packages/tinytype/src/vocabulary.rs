use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

/// Only explicitly approved words go on disk. Undo never calls this store.
pub fn path() -> Result<PathBuf, String> {
    let home = std::env::var_os("HOME").ok_or("TinyType cannot locate your home folder")?;
    Ok(PathBuf::from(home).join("Library/Application Support/TinyType/protected-words.json"))
}

pub fn normalize(words: Vec<String>) -> Result<Vec<String>, String> {
    if words.len() > 1000 {
        return Err("Keep up to 1,000 protected words.".into());
    }
    let mut result = Vec::new();
    for word in words {
        let word = word.trim();
        // TinyFix 0.1.1 tokenizes ASCII letters and straight apostrophes only.
        // Reject phrases and punctuation rather than promise partial protection.
        if word.is_empty()
            || word.len() > 64
            || !word.bytes().any(|c| c.is_ascii_alphabetic())
            || !word.bytes().all(|c| c.is_ascii_alphabetic() || c == b'\'')
        {
            return Err("Enter one English word, up to 64 letters or straight apostrophes.".into());
        }
        if !result
            .iter()
            .any(|saved: &String| saved.eq_ignore_ascii_case(word))
        {
            result.push(word.to_owned());
        }
    }
    result.sort_by_key(|word| word.to_ascii_lowercase());
    Ok(result)
}

pub fn load(path: &Path) -> Result<Vec<String>, String> {
    let bytes = match fs::read(path) {
        Ok(bytes) => bytes,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(Vec::new()),
        Err(_) => {
            return Err(
                "TinyType could not read your protected words. No words were overwritten.".into(),
            );
        }
    };
    let words = serde_json::from_slice(&bytes)
        .map_err(|_| "TinyType could not read your protected words. No words were overwritten.")?;
    normalize(words)
}

pub fn save(path: &Path, words: Vec<String>) -> Result<Vec<String>, String> {
    let words = normalize(words)?;
    let write = || -> std::io::Result<()> {
        let parent = path.parent().expect("word list has a parent directory");
        let mut directory = fs::DirBuilder::new();
        directory.recursive(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::DirBuilderExt;
            directory.mode(0o700);
        }
        directory.create(parent)?;
        let pending = path.with_extension("json.pending");
        let mut options = OpenOptions::new();
        options.write(true).create_new(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            options.mode(0o600);
        }
        // A previous interrupted save leaves the approved file intact.
        match fs::remove_file(&pending) {
            Ok(()) => (),
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => (),
            Err(error) => return Err(error),
        }
        let mut file = options.open(&pending)?;
        file.write_all(&serde_json::to_vec(&words)?)?;
        file.sync_all()?;
        fs::rename(pending, path)
    };
    write().map_err(|_| "TinyType could not save your protected words. The list is unchanged.")?;
    Ok(words)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn explicit_words_survive_reload_removal_and_clear() {
        let root = std::env::temp_dir().join(format!("tinytype-words-{}", std::process::id()));
        let path = root.join("TinyType/protected-words.json");
        assert_eq!(load(&path).unwrap(), Vec::<String>::new());
        save(
            &path,
            vec![
                "Zotero".into(),
                " form ".into(),
                "FORM".into(),
                "can't".into(),
            ],
        )
        .unwrap();
        assert_eq!(load(&path).unwrap(), vec!["can't", "form", "Zotero"]);
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            assert_eq!(
                fs::metadata(&path).unwrap().permissions().mode() & 0o777,
                0o600
            );
            assert_eq!(
                fs::metadata(path.parent().unwrap())
                    .unwrap()
                    .permissions()
                    .mode()
                    & 0o777,
                0o700
            );
        }
        assert!(save(&path, vec!["two words".into()]).is_err());
        assert_eq!(load(&path).unwrap(), vec!["can't", "form", "Zotero"]);
        save(&path, vec!["Zotero".into()]).unwrap();
        assert_eq!(load(&path).unwrap(), vec!["Zotero"]);
        save(&path, vec![]).unwrap();
        assert!(load(&path).unwrap().is_empty());
        fs::write(&path, "broken JSON").unwrap();
        assert!(load(&path).is_err());
        assert_eq!(fs::read_to_string(&path).unwrap(), "broken JSON");
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn only_whole_engine_tokens_are_accepted() {
        for word in ["", "'", "two words", "foo-bar", "élan", "word1", "can’t"] {
            assert!(normalize(vec![word.into()]).is_err(), "{word}");
        }
        assert!(normalize(vec!["x".repeat(65)]).is_err());
        assert!(normalize(vec!["word".into(); 1001]).is_err());
    }
}
