use std::path::PathBuf;
use std::process::Command;
use std::sync::{
    Arc,
    atomic::{AtomicU64, Ordering},
    mpsc::{Receiver, RecvTimeoutError},
};
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::{engine::JsonChild, settings::{self, Settings}, ui::Ui, vocabulary};

/// Only explicit UI actions cross into the native host.
pub enum Request {
    Check(String),
    Enabled(u64),
    Permission,
    KeyboardSettings,
    FinishSetup,
    Settings(Settings),
    Undo,
    ProtectedWords(Vec<String>),
    Shutdown,
}

/// Offsets are UTF-16 units, shared by JavaScript and macOS Accessibility.
#[derive(Clone, Debug, Deserialize, PartialEq, Serialize)]
pub struct Snapshot {
    pub token: u64,
    pub text: String,
    pub caret: usize,
    pub pid: i32,
    pub bundle: String,
}

fn resources() -> Result<PathBuf, String> {
    if let Some(path) = std::env::var_os("TINYTYPE_RESOURCES") {
        return Ok(path.into());
    }
    let executable = std::env::current_exe()
        .and_then(|p| p.canonicalize())
        .map_err(|_| "TinyType cannot locate its app bundle")?;
    Ok(executable
        .parent()
        .and_then(|p| p.parent())
        .ok_or("TinyType cannot locate its resources")?
        .join("Resources"))
}

fn start_engine(resources: &std::path::Path) -> Result<JsonChild, String> {
    let node = std::env::var_os("TINYTYPE_NODE")
        .map(PathBuf::from)
        .unwrap_or_else(|| resources.join("node"));
    let mut engine = JsonChild::start(
        Command::new(node)
            .arg(resources.join("engine/tinyfix-worker.mjs"))
            .arg(resources.join("models")),
    )?;
    if engine.receive()?.get("ready").and_then(Value::as_bool) != Some(true) {
        return Err("TinyType model could not load".into());
    }
    Ok(engine)
}

/// The host serializes inference and native edits away from Rune's UI thread.
pub fn run(requests: Receiver<Request>, enabled: Arc<AtomicU64>, handle: rune::AppHandle<Ui>, settings: Settings) {
    if let Err(error) = work(requests, enabled.clone(), &handle, settings) {
        enabled.fetch_and(!1, Ordering::SeqCst);
        handle.update(move |s, _| {
            s.enabled = false;
            s.busy = false;
            s.saving_words = false;
            s.ready = false;
            s.apple_autocorrect = None;
            s.status = error;
        });
    }
}

fn work(
    requests: Receiver<Request>,
    enabled: Arc<AtomicU64>,
    handle: &rune::AppHandle<Ui>,
    mut settings: Settings,
) -> Result<(), String> {
    let resources = resources()?;
    let word_path = vocabulary::path()?;
    let words = vocabulary::load(&word_path)?;
    let mut engine = start_engine(&resources)?;
    if !words.is_empty() {
        engine.request(json!({"op":"protected_words","words":words}))?;
    }
    let mut native = JsonChild::start(&mut Command::new(resources.join("focused-text")))?;
    let status = native.request(json!({"op":"status"}))?;
    let trusted = status["trusted"].as_bool().unwrap_or(false);
    let apple_autocorrect = status["apple_autocorrect"].as_bool();
    handle.update(move |s, _| {
        s.protected_words = words;
        s.ready = true;
        s.trusted = trusted;
        s.apple_autocorrect = apple_autocorrect;
        s.status = "Model ready. Autocorrect is paused.".into();
    });
    let mut previous: Option<Snapshot> = None;
    let mut pending = false;
    let mut changed = Instant::now();
    let mut permission_checked = Instant::now();
    loop {
        if permission_checked.elapsed() >= Duration::from_secs(2) {
            let status = native.request(json!({"op":"status"}))?;
            let trusted = status["trusted"].as_bool().unwrap_or(false);
            let apple_autocorrect = status["apple_autocorrect"].as_bool();
            if !trusted {
                if enabled.fetch_and(!1, Ordering::SeqCst) % 2 == 1 {
                    native.request(json!({"op":"clear"}))?;
                }
                previous = None;
                pending = false;
            }
            handle.update(move |s, tx| {
                if trusted && !s.trusted {
                    if s.onboarding == Some(crate::onboarding::Step::Access) {
                        tx.animated();
                    }
                    s.status = "Accessibility allowed. Autocorrect is paused.".into();
                }
                s.trusted = trusted;
                s.apple_autocorrect = apple_autocorrect;
                if !trusted {
                    s.enabled = false;
                }
            });
            permission_checked = Instant::now();
        }
        match requests.recv_timeout(Duration::from_millis(250)) {
            Ok(Request::Shutdown) | Err(RecvTimeoutError::Disconnected) => return Ok(()),
            Ok(Request::Settings(next)) => {
                settings = next.bounded();
                previous = None;
                pending = false;
                native.request(json!({"op":"clear"}))?;
                settings::save(settings);
            }
            Ok(Request::FinishSetup) => {
                #[cfg(target_os = "macos")]
                crate::onboarding::record_completion();
            }
            Ok(Request::Check(text)) => {
                let reply = engine.request(json!({"op":"check","text":text}))?;
                let output = reply["text"].as_str().unwrap_or(&text).to_owned();
                let count = reply["fixes"].as_array().map_or(0, Vec::len);
                handle.update(move |s, tx| {
                    s.busy = false;
                    // Editing during inference invalidates the preview, not the newer draft.
                    if s.draft.text == text {
                        if s.onboarding == Some(crate::onboarding::Step::Practice) {
                            tx.animated();
                        }
                        s.result = Some((output, count));
                    }
                });
            }
            Ok(Request::Enabled(generation)) => {
                if enabled.load(Ordering::SeqCst) != generation {
                    continue;
                }
                previous = None;
                pending = false;
                native.request(json!({"op":"clear"}))?;
                let status = native.request(json!({"op":"status"}))?;
                let trusted = status["trusted"].as_bool().unwrap_or(false);
                if !trusted {
                    let _ = enabled.compare_exchange(
                        generation,
                        generation & !1,
                        Ordering::SeqCst,
                        Ordering::SeqCst,
                    );
                }
                let on = generation % 2 == 1 && trusted;
                let gate = enabled.clone();
                handle.update(move |s, _| {
                    if gate.load(Ordering::SeqCst) != (generation & !1 | u64::from(on)) {
                        return;
                    }
                    s.enabled = on;
                    s.trusted = trusted;
                    s.status = if on {
                        "Watching new typing in accessible text fields across apps."
                    } else if !trusted {
                        "Allow Accessibility, then enable autocorrect."
                    } else {
                        "Autocorrect is paused. No text is being read."
                    }
                    .into();
                });
            }
            Ok(Request::Permission) => {
                let reply = native.request(json!({"op":"permission"}))?;
                let trusted = reply["trusted"].as_bool().unwrap_or(false);
                let list = reply["list"].as_str().unwrap_or("Accessibility").to_owned();
                handle.update(move |s, _| {
                    s.trusted = trusted;
                    s.status = format!(
                        "System Settings > Privacy & Security > {list}. Switch on TinyType."
                    );
                });
            }
            Ok(Request::KeyboardSettings) => {
                let reply = native.request(json!({"op":"keyboard_settings"}))?;
                handle.update(move |s, _| {
                    s.status = if reply["reason"].is_string() {
                        "Open System Settings > Keyboard > Text Input > Edit manually."
                    } else {
                        "Keyboard > Text Input > Edit: turn off Correct spelling automatically."
                    }
                    .into();
                });
            }
            Ok(Request::ProtectedWords(words)) => {
                // UI invalidates inference immediately. Clear native Undo too,
                // without erasing the worker's session-only ignored words.
                enabled.fetch_and(!1, Ordering::SeqCst);
                previous = None;
                pending = false;
                native.request(json!({"op":"clear"}))?;
                match vocabulary::save(&word_path, words) {
                    Ok(words) => {
                        engine.request(json!({"op":"protected_words","words":words}))?;
                        handle.update(move |s, _| {
                            s.protected_words = words;
                            s.saving_words = false;
                            s.word_draft.replace_text("");
                            s.result = None;
                            s.word_status = "Saved on this Mac. Autocorrect remains paused.".into();
                            s.status = "Protected words updated. Autocorrect is paused.".into();
                        });
                    }
                    Err(error) => handle.update(move |s, _| {
                        s.saving_words = false;
                        s.word_status = error;
                        s.status = "Protected words unchanged. Autocorrect is paused.".into();
                    }),
                }
            }
            Ok(Request::Undo) => {
                let reply = native.request(json!({"op":"undo"}))?;
                if reply["reason"]
                    .as_str()
                    .is_some_and(|reason| reason.starts_with("edit_failed"))
                {
                    return Err("TinyType paused after an incomplete undo. Check the field before reopening TinyType.".into());
                }
                if reply["applied"].as_bool() == Some(true) {
                    if let Some(word) = reply["original"].as_str() {
                        engine.request(json!({"op":"ignore","word":word}))?;
                    }
                }
                previous = None;
                pending = false;
                let applied = reply["applied"].as_bool() == Some(true);
                handle.update(move |s, _| {
                    s.status = if applied {
                        "Correction undone. That word is ignored until you quit."
                    } else {
                        "Nothing undone. Return to the unchanged field and press Option-Command-Z."
                    }
                    .into()
                });
            }
            Err(RecvTimeoutError::Timeout) => {
                let generation = enabled.load(Ordering::SeqCst);
                if generation % 2 == 0 {
                    continue;
                }
                let reply = native.request(json!({"op":"snapshot"}))?;
                let next: Option<Snapshot> = serde_json::from_value(reply["snapshot"].clone())
                    .map_err(|_| "TinyType received an invalid native snapshot")?;
                let Some(next) = next else {
                    previous = None;
                    pending = false;
                    continue;
                };
                if previous.as_ref() != Some(&next) {
                    pending = previous
                        .as_ref()
                        .is_some_and(|old| typed_at_caret(old, &next));
                    changed = Instant::now();
                    previous = Some(next);
                    continue;
                }
                if !pending || changed.elapsed() < Duration::from_millis(settings.pause_ms) {
                    continue;
                }
                pending = false;
                let mut current = next;
                let mut check_passive = settings.passive_hints;
                let mut before = current.caret;
                for index in 0..settings.fixes_per_pause {
                    if enabled.load(Ordering::SeqCst) != generation { break; }
                    let Some(mut range) = recent_finished_words(&current.text, current.caret, settings.word_limit) else { break; };
                    // Work backwards. Never revisit a word corrected in this pause.
                    range[1] = range[1].min(before);
                    if range[0] >= range[1] { break; }
                    let fixes = engine.request(json!({"op":"check","text":current.text,"range":range}))?;
                    if enabled.load(Ordering::SeqCst) != generation { break; }
                    let Some((fix, expected)) = fixes["fixes"].as_array().and_then(|fixes| {
                        fixes.iter().rev().find_map(|fix| {
                            corrected_snapshot(&current, fix, settings.edit_units).map(|after| (fix, after))
                        })
                    }) else { break; };
                    let mut request = serde_json::to_value(&current)
                        .map_err(|_| "TinyType snapshot encoding failed")?;
                    request["op"] = json!("replace");
                    for key in ["from", "to", "original", "replacement"] {
                        request[key] = fix[key].clone();
                    }
                    let result = native.request(request)?;
                    if result["reason"]
                        .as_str()
                        .is_some_and(|reason| reason.starts_with("edit_failed"))
                    {
                        return Err("TinyType paused after an incomplete native edit. Check the field before reopening TinyType.".into());
                    }
                    if result["applied"].as_bool() == Some(true) {
                        handle.update(|s, _| {
                            s.corrections += 1;
                            s.status =
                                "Corrected one word. Option-Command-Z undoes it in the same field."
                                    .into();
                        });
                    } else {
                        check_passive = false;
                        break;
                    }
                    if index + 1 == settings.fixes_per_pause { break; }
                    // A fresh native snapshot must exactly match the verified edit.
                    // New typing, focus changes or a pause stop the rest of the batch.
                    let reply = native.request(json!({"op":"snapshot"}))?;
                    let actual: Option<Snapshot> = serde_json::from_value(reply["snapshot"].clone())
                        .map_err(|_| "TinyType received an invalid native snapshot")?;
                    if actual.as_ref() != Some(&expected) {
                        check_passive = false;
                        break;
                    }
                    before = fix["from"].as_u64().unwrap() as usize;
                    current = expected;
                }
                // The helper retains the verified text and caret after the last edit.
                if check_passive && enabled.load(Ordering::SeqCst) == generation {
                    native.request(json!({"op":"passive","token":current.token}))?;
                }
                // Never treat our own edit, an undo, or an already-open document as typing.
                previous = None;
            }
        }
    }
}

fn typed_at_caret(old: &Snapshot, next: &Snapshot) -> bool {
    if old.token != next.token
        || old.pid != next.pid
        || old.bundle != next.bundle
        || next.caret <= old.caret
        || next.caret - old.caret > 32
    {
        return false;
    }
    let before: Vec<u16> = old.text.encode_utf16().collect();
    let after: Vec<u16> = next.text.encode_utf16().collect();
    old.caret <= before.len()
        && next.caret <= after.len()
        && before[..old.caret] == after[..old.caret]
        && before[old.caret..] == after[next.caret..]
}

fn corrected_snapshot(snapshot: &Snapshot, fix: &Value, limit: usize) -> Option<Snapshot> {
    let from = usize::try_from(fix["from"].as_u64()?).ok()?;
    let to = usize::try_from(fix["to"].as_u64()?).ok()?;
    let replacement: Vec<u16> = fix["replacement"].as_str()?.encode_utf16().collect();
    let mut units: Vec<u16> = snapshot.text.encode_utf16().collect();
    if from >= to || to > snapshot.caret || snapshot.caret > units.len()
        || snapshot.caret - from > limit
        || replacement.len() + snapshot.caret - to > limit {
        return None;
    }
    if String::from_utf16(units.get(from..to)?).ok()? != fix["original"].as_str()? {
        return None;
    }
    units.splice(from..to, replacement.iter().copied());
    Some(Snapshot {
        text: String::from_utf16(&units).ok()?,
        caret: snapshot.caret - (to - from) + replacement.len(),
        ..snapshot.clone()
    })
}

fn recent_finished_words(text: &str, caret: usize, word_limit: usize) -> Option<[usize; 2]> {
    // The suffix remains model context, but only completed words before the
    // caret may change. Reject offsets that split a UTF-16 surrogate pair.
    let units: Vec<u16> = text.encode_utf16().collect();
    let prefix = String::from_utf16(units.get(..caret)?).ok()?;
    let text = prefix.as_str();
    let line = text.rsplit_once('\n').map_or(text, |(_, line)| line);
    let start_byte = text.len() - line.len();
    let mut end = line.len();
    if line.ends_with(|c: char| c.is_alphabetic() || c == '\'') {
        end = line
            .char_indices()
            .rev()
            .find(|(_, c)| !c.is_alphabetic() && *c != '\'')
            .map_or(0, |(i, c)| i + c.len_utf8());
    }
    let finished = &line[..end];
    let starts: Vec<usize> = finished
        .match_indices(|c: char| c.is_whitespace())
        .map(|(i, c)| i + c.len())
        .chain(std::iter::once(0))
        .filter(|&i| finished[i..].starts_with(|c: char| c.is_alphabetic()))
        .collect();
    let mut starts = starts;
    starts.sort_unstable();
    let start = *starts.get(starts.len().saturating_sub(word_limit))?;
    Some([
        text[..start_byte + start].encode_utf16().count(),
        text[..start_byte + end].encode_utf16().count(),
    ])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_insertions_at_the_caret_are_eligible() {
        let original = Snapshot {
            token: 1,
            pid: 42,
            bundle: "com.apple.TextEdit".into(),
            text: "Hi 🦀".into(),
            caret: 5,
        };
        let mut next = original.clone();
        next.text.push(' ');
        next.caret = 6;
        assert!(typed_at_caret(&original, &next));
        next.token = 2;
        assert!(!typed_at_caret(&original, &next));
        next.token = 1;
        next.caret = 3;
        assert!(!typed_at_caret(&original, &next));
        next.caret = 6;
        next.text = "Yo 🦀 ".into();
        assert!(!typed_at_caret(&original, &next));
        assert!(!typed_at_caret(&next, &original)); // Backspace and undo never trigger a correction.

        let original = Snapshot {
            text: "Hi 🦀 later".into(),
            caret: 6,
            ..original
        };
        let mut next = Snapshot {
            text: "Hi 🦀 teh later".into(),
            caret: 10,
            ..original.clone()
        };
        assert!(typed_at_caret(&original, &next));
        next.text = "Hi 🦀 teh changed".into();
        assert!(!typed_at_caret(&original, &next)); // A rewrite elsewhere is not typing.
        next.text = format!("Hi 🦀 {}later", "x".repeat(32));
        next.caret = 38;
        assert!(typed_at_caret(&original, &next));
        next.text = format!("Hi 🦀 {}later", "x".repeat(33));
        next.caret = 39;
        assert!(!typed_at_caret(&original, &next));
    }

    #[test]
    fn ranges_exclude_incomplete_words_and_count_utf16() {
        assert_eq!(
            recent_finished_words("🦀 I got a letter form the ba", 29, 4),
            Some([9, 27])
        );
        assert_eq!(recent_finished_words("unfinished", 10, 4), None);
        assert_eq!(
            recent_finished_words("old paragraph\nI am to tired.", 28, 4),
            Some([14, 28])
        );
        assert_eq!(recent_finished_words("Hi\u{2003}there", 8, 4), Some([0, 3]));
        assert_eq!(recent_finished_words("🦀 teh later wrng ", 7, 4), Some([3, 7]));
        assert_eq!(recent_finished_words("🦀 teh later wrng ", 1, 4), None);
        assert_eq!(recent_finished_words("🦀 teh later wrng ", 99, 4), None);
        assert_eq!(recent_finished_words("🦀 I got a letter form the ba", 29, 2), Some([18, 27]));
        assert_eq!(recent_finished_words("🦀 I got a letter form the ba", 29, 8), Some([3, 27]));
    }

    #[test]
    fn configurable_edit_spans_include_the_unchanged_tail_and_both_lengths() {
        let snapshot = Snapshot {
            token: 1, pid: 42, bundle: "test".into(),
            text: "🦀 wierd tail after".into(), caret: 14,
        };
        let fix = json!({"from":3,"to":8,"original":"wierd","replacement":"weird"});
        let after = corrected_snapshot(&snapshot, &fix, 11).unwrap();
        assert_eq!(after.text, "🦀 weird tail after");
        assert_eq!(after.caret, 14);
        assert!(corrected_snapshot(&snapshot, &fix, 10).is_none());
        let expansion = json!({"from":3,"to":8,"original":"wierd","replacement":"longer"});
        assert!(corrected_snapshot(&snapshot, &expansion, 11).is_none());
        assert_eq!(corrected_snapshot(&snapshot, &expansion, 12).unwrap().caret, 15);
        let contraction = json!({"from":3,"to":8,"original":"wierd","replacement":"a"});
        assert!(corrected_snapshot(&snapshot, &contraction, 10).is_none());
    }
}
