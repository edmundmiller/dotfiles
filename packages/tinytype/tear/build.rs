fn main() {
    let path = "../src/host.rs";
    println!("cargo:rerun-if-changed={path}");
    // Compile the production loop without Rune or macOS. Fail on source drift
    // rather than silently running with wall time or starting the native helper.
    let mut src = std::fs::read_to_string(path).unwrap();
    for (original, replacement) in [
        ("Receiver, RecvTimeoutError", "RecvTimeoutError"),
        ("Duration, Instant", "Duration"),
        (
            "let resources = resources()?;",
            "let resources = PathBuf::from(env!(\"CARGO_MANIFEST_DIR\")).join(\"..\");",
        ),
        ("resources.join(\"node\")", "PathBuf::from(\"node\")"),
        (
            "vocabulary::path()?",
            "PathBuf::from(env!(\"OUT_DIR\")).join(\"empty-vocabulary.json\")",
        ),
        (
            "resources.join(\"models\")",
            "resources.join(\"engine/.models\")",
        ),
        (
            "let mut native = JsonChild::start(&mut Command::new(resources.join(\"focused-text\")))?;",
            "let native = requests;",
        ),
    ] {
        assert_eq!(
            src.matches(original).count(),
            1,
            "update probe for {original}"
        );
        src = src.replace(original, replacement);
    }
    std::fs::write(std::env::var("OUT_DIR").unwrap() + "/host.rs", src).unwrap();

    // Keep the real preference defaults and bounds without Rune or macOS storage.
    let settings_path = "../src/settings.rs";
    println!("cargo:rerun-if-changed={settings_path}");
    let settings = std::fs::read_to_string(settings_path).unwrap();
    let start = settings.find("#[derive(").expect("settings derives");
    let end = settings.find("pub fn load()").expect("settings storage boundary");
    std::fs::write(
        std::env::var("OUT_DIR").unwrap() + "/settings.rs",
        format!(
            "use serde::{{Deserialize, Serialize}};\n{}\npub fn save(_: Settings) {{}}\n",
            &settings[start..end]
        ),
    ).unwrap();
}
