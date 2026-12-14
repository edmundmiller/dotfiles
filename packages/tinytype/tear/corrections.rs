#[path = "../src/engine.rs"]
mod engine;
mod probe;
#[allow(dead_code)]
#[path = "../src/vocabulary.rs"]
mod vocabulary;

#[cfg(target_os = "macos")]
use probe::onboarding;
use probe::{live, settings, ui};
use tear_pbt::{r#gen as gens, property};

#[tear_pbt::test]
fn preview() {
    property(gens::constant_from([1, 100, 2400]), |_, n| {
        probe::preview("teh ".repeat(n)).expect("valid-preview-keeps-host-ready");
    })
    .example(1)
    .example(2400)
    .runs(3)
    .check();
}

#[tear_pbt::test]
fn resume() {
    let before = gens::vec(gens::constant_from([("in ", 5), ("", 1)]), 0..=2);
    property(before, |_, mut steps| {
        steps.push(("teh ", 6));
        let edits = live(&steps);
        assert!(
            edits.iter().any(|e| e["original"] == "teh"),
            "catch-next-typo: {edits:?}"
        );
    })
    .example(vec![])
    .example(vec![("in ", 5)])
    .runs(7)
    .check();
}

#[tear_pbt::test]
fn opener() {
    property(gens::constant_from(["“", "(", "I "]), |_, prefix| {
        let edits = live(&[(prefix, 1), ("teh ", 5)]);
        assert!(
            edits.iter().any(|e| e["original"] == "teh"),
            "first-complete-word: {edits:?}"
        );
    })
    .example("I ")
    .example("“")
    .runs(3)
    .check();
}

#[tear_pbt::test]
fn window() {
    let suffix = gens::constant_from(["a b c d ", "a, b, c, d ", "a,b,c,d ", "I am (a) cat "]);
    property(suffix, |_, text| {
        let edits = live(&[("teh ", 1), (text, 5)]);
        assert!(
            !edits.iter().any(|e| e["original"] == "teh"),
            "last-four-only: {edits:?}"
        );
    })
    .example("a b c d ")
    .example("a,b,c,d ")
    .runs(4)
    .check();
}
