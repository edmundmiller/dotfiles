use std::sync::{
    Arc,
    atomic::{AtomicU64, Ordering},
    mpsc::{self, SyncSender},
};

use effect_rune::{EffectView, Registry, Status};
use effect_rune_js::{EffectRuntime, HostFunctions, Options, Script, StreamSink};
use rune::{AppHandle, AppSpec, Cx, El, Tx};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::time::Duration;

use crate::host::Request;
use crate::settings::Settings;

const EXAMPLE: &str = "I got a letter form the bank.";

#[derive(Deserialize)]
#[serde(tag = "_tag")]
enum Action {
    Setup { open: bool },
    Configure { settings: Settings },
    Enable { on: bool },
    Permission,
    KeyboardSettings,
    Check { text: String },
    Copy { text: String },
    Protect { word: String },
    Remove { word: String },
    Clear,
}

/// Only window state crosses into QuickJS. Focused text stays on the worker.
#[derive(Serialize)]
pub struct Ui {
    pub setup: bool,
    pub settings: Settings,
    #[serde(skip)]
    pub commands: Option<SyncSender<Request>>,
    #[serde(skip)]
    pub enabled_gate: Option<Arc<AtomicU64>>,
    pub enabled: bool,
    pub trusted: bool,
    pub apple_autocorrect: Option<bool>,
    pub ready: bool,
    pub busy: bool,
    pub status: String,
    pub checked: String,
    pub result: Option<(String, usize)>,
    pub corrections: usize,
    pub protected_words: Vec<String>,
    pub saving_words: bool,
    pub word_status: String,
    #[serde(skip)]
    fx: EffectView<Ui>,
    #[serde(skip)]
    js: Option<EffectRuntime>,
    #[serde(skip)]
    updates: Option<mpsc::Sender<Option<Value>>>,
    #[serde(skip)]
    last: std::cell::RefCell<Value>,
}

impl Ui {
    pub fn configure(&mut self, settings: Settings) {
        let settings = settings.bounded();
        if settings == self.settings {
            return;
        }
        // Invalidate inference immediately, before the host can process this request.
        self.enabled = false;
        if let Some(gate) = &self.enabled_gate {
            let _ = gate.try_update(Ordering::SeqCst, Ordering::SeqCst, |current| {
                Some((current / 2 + 1) * 2)
            });
        }
        if self
            .commands
            .as_ref()
            .is_some_and(|tx| tx.try_send(Request::Settings(settings)).is_err())
        {
            self.status = "Settings were not saved. Autocorrect is paused. Try again.".into();
            return;
        }
        self.settings = settings;
        self.status = "Settings updated. Autocorrect is paused.".into();
    }
    pub fn new() -> Self {
        Self {
            setup: true,
            settings: Settings::default(),
            commands: None,
            enabled_gate: None,
            enabled: false,
            trusted: false,
            apple_autocorrect: None,
            ready: false,
            busy: false,
            status: "Loading the bundled TinyFix model...".into(),
            checked: String::new(),
            result: None,
            corrections: 0,
            protected_words: Vec::new(),
            saving_words: false,
            word_status: String::new(),
            fx: EffectView::new(Registry::kit(), |s: &mut Ui| &mut s.fx)
                .with_theme(|dark| rune_theme_opencode::kit(dark).clone()),
            js: None,
            updates: None,
            last: Default::default(),
        }
    }

    fn script(&self, scene: Option<&str>) -> Script {
        let data = json!({"host": self, "scene": scene, "example": EXAMPLE, "defaults": Settings::default()});
        Script::bytes(
            "initial.js",
            format!("globalThis.tinytype = {data};").into_bytes(),
        )
        .then(Script::bytes(
            "ui.js",
            include_bytes!("../ui/dist/ui.js").as_slice(),
        ))
    }

    pub fn start(&mut self, handle: AppHandle<Self>) {
        let actions = handle.clone();
        let updates = handle.clone();
        let options = Self::options(
            move |action| actions.update(move |s, tx| s.dispatch(action, tx)),
            move |tx| {
                updates.update(move |s, _| {
                    s.last = Default::default();
                    s.updates = Some(tx);
                })
            },
        );
        self.js = Some(EffectRuntime::spawn_with_options(
            self.script(None),
            options,
            handle,
            |s| &mut s.fx,
        ));
    }

    fn options(
        dispatch: impl Fn(Action) + Send + Sync + 'static,
        subscribe: impl Fn(mpsc::Sender<Option<Value>>) + Send + Sync + 'static,
    ) -> Options {
        let host = HostFunctions::new()
            .add_blocking("dispatch", move |action: Action| {
                dispatch(action);
                Ok::<_, String>(())
            })
            .add_stream_blocking("updates", move |(): (), sink: StreamSink<Value>| {
                let (tx, rx) = mpsc::channel();
                subscribe(tx.clone());
                sink.on_close(move || {
                    let _ = tx.send(None);
                });
                while let Ok(Some(value)) = rx.recv() {
                    if sink.send_blocking(value).is_err() {
                        break;
                    }
                }
                Ok::<_, String>(())
            });
        Options {
            host,
            ..Default::default()
        }
    }

    pub fn shutdown(&mut self) {
        self.updates = None;
        if let Some(js) = self.js.take() {
            js.shutdown();
        }
    }

    fn dispatch(&mut self, action: Action, tx: &mut Tx) {
        if let Action::Setup { open } = action {
            if self.enabled {
                self.toggle_enabled();
            }
            self.setup = open;
            if !open {
                self.send(Request::FinishSetup);
            }
            return;
        }
        if !self.ready {
            return;
        }
        match action {
            Action::Configure { settings } => self.configure(settings),
            Action::Enable { on } if on != self.enabled => self.toggle_enabled(),
            Action::Permission => self.send(Request::Permission),
            Action::KeyboardSettings => self.send(Request::KeyboardSettings),
            Action::Check { text }
                if !self.busy
                    && !self.saving_words
                    && !text.is_empty()
                    && text.encode_utf16().count() <= 16384 =>
            {
                self.busy = true;
                self.result = None;
                self.send(Request::Check(text));
            }
            Action::Copy { text } => tx.copy(text),
            Action::Protect { word } => {
                if self
                    .protected_words
                    .iter()
                    .any(|saved| saved.eq_ignore_ascii_case(&word))
                {
                    self.word_status =
                        "That word is already protected, including other letter cases.".into();
                    return;
                }
                let mut words = self.protected_words.clone();
                words.push(word);
                self.save_protected_words(words);
            }
            Action::Remove { word } => self.save_protected_words(
                self.protected_words
                    .iter()
                    .filter(|w| **w != word)
                    .cloned()
                    .collect(),
            ),
            Action::Clear => self.save_protected_words(vec![]),
            _ => {}
        }
    }

    pub fn send(&mut self, request: Request) {
        let changes_enabled = matches!(request, Request::Enabled(_));
        let changes_words = matches!(request, Request::ProtectedWords(_));
        if self
            .commands
            .as_ref()
            .is_some_and(|tx| tx.try_send(request).is_err())
        {
            if changes_enabled {
                self.enabled = false;
                if let Some(gate) = &self.enabled_gate {
                    gate.fetch_and(!1, Ordering::SeqCst);
                }
            }
            if changes_words {
                self.saving_words = false;
                self.word_status = "TinyType is busy. Your protected words are unchanged.".into();
            }
            self.busy = false;
            self.status = "TinyType is busy. Try again in a moment.".into();
        }
    }

    pub fn toggle_enabled(&mut self) {
        if !self.ready || self.saving_words || (!self.enabled && (!self.trusted || self.setup)) {
            return;
        }
        self.enabled = !self.enabled;
        if let Some(gate) = &self.enabled_gate {
            let current = gate.load(Ordering::SeqCst);
            let generation = (current / 2 + 1) * 2 + u64::from(self.enabled);
            gate.store(generation, Ordering::SeqCst);
            self.send(Request::Enabled(generation));
        }
    }

    pub fn save_protected_words(&mut self, words: Vec<String>) {
        if !self.ready || self.saving_words {
            return;
        }
        let words = match crate::vocabulary::normalize(words) {
            Ok(words) => words,
            Err(error) => {
                self.word_status = error;
                return;
            }
        };
        self.enabled = false;
        if let Some(gate) = &self.enabled_gate {
            let current = gate.load(Ordering::SeqCst);
            gate.store((current / 2 + 1) * 2, Ordering::SeqCst);
        }
        self.result = None;
        self.saving_words = true;
        self.word_status = "Saving protected words...".into();
        self.status = "Autocorrect paused while updating protected words.".into();
        self.send(Request::ProtectedWords(words));
    }
}

fn view(s: &Ui, cx: &mut Cx<Ui>) -> El {
    // Rune also redraws after each Effect commit. Only publish changed host state.
    if let Some(tx) = &s.updates {
        let value = json!(s);
        let mut last = s.last.borrow_mut();
        if *last != value {
            *last = value.clone();
            let _ = tx.send(Some(value));
        }
    }
    s.fx.view(cx)
}

// Headless snapshots have no event loop. Apply the first commit synchronously,
// without installing any host functions, shortcuts or native services.
fn scene(s: &mut Ui, name: &str) {
    s.setup = name.starts_with("setup-") || name.starts_with("practice") || name == "loading";
    s.ready = !matches!(name, "loading" | "error" | "setup-error");
    if s.ready {
        s.apple_autocorrect = Some(matches!(name, "apple-autocorrect-on" | "setup-access"));
        s.status = "Model ready. Autocorrect is paused.".into();
    }
    match name {
        "protected-words" | "protected-words-clear" => {
            s.protected_words = vec!["form".into(), "TinyFix".into(), "Zotero".into()]
        }
        "protected-words-error" => {
            s.word_status =
                "Enter one English word, up to 64 letters or straight apostrophes.".into()
        }
        "apple-autocorrect-on" | "setup-allowed" | "setup-ready" => s.trusted = true,
        "corrected" | "practice-result" => {
            s.checked = EXAMPLE.into();
            s.result = Some(("I got a letter from the bank.".into(), 1));
        }
        "enabled" => {
            s.enabled = true;
            s.trusted = true;
            s.status = "Watching new typing in accessible text fields across apps.".into();
        }
        "error" | "setup-error" => {
            s.status = "TinyType model could not load. Quit and rebuild the app.".into()
        }
        _ => {}
    }
    let (tx, rx) = mpsc::channel();
    let js = EffectRuntime::start(s.script(Some(name)), Options::default(), move |msg| {
        let _ = tx.send(msg);
    });
    let mut frame = Ui::new().fx;
    while matches!(frame.status(), Status::Waiting) {
        frame.receive(
            rx.recv_timeout(Duration::from_secs(10))
                .expect("Effect UI initial commit"),
            &mut Tx::default(),
        );
    }
    js.shutdown();
    assert_eq!(frame.status(), &Status::Running);
    s.fx = frame;
}

pub fn app_spec() -> AppSpec<Ui> {
    AppSpec {
        fonts: rune_theme_opencode::FONTS,
        families: rune_theme_opencode::FAMILIES,
        min_size: Some((650.0, 700.0)),
        scenes: &[
            ("typing-settings", |s| scene(s, "typing-settings")),
            ("practice", |s| scene(s, "practice")),
            ("practice-result", |s| scene(s, "practice-result")),
            ("setup-access", |s| scene(s, "setup-access")),
            ("setup-allowed", |s| scene(s, "setup-allowed")),
            ("setup-ready", |s| scene(s, "setup-ready")),
            ("setup-error", |s| scene(s, "setup-error")),
            ("protected-words-empty", |s| {
                scene(s, "protected-words-empty")
            }),
            ("protected-words", |s| scene(s, "protected-words")),
            ("protected-words-clear", |s| {
                scene(s, "protected-words-clear")
            }),
            ("protected-words-error", |s| {
                scene(s, "protected-words-error")
            }),
            ("paused", |s| scene(s, "paused")),
            ("apple-autocorrect-on", |s| scene(s, "apple-autocorrect-on")),
            ("corrected", |s| scene(s, "corrected")),
            ("enabled", |s| scene(s, "enabled")),
            ("error", |s| scene(s, "error")),
        ],
        ..AppSpec::new(
            "TinyType",
            (700.0, 760.0),
            || {
                let mut s = Ui::new();
                scene(&mut s, "loading");
                s
            },
            view,
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use effect_rune_js::testing::Harness;

    fn window(setup: bool) -> (Harness<Ui>, mpsc::Receiver<Action>, mpsc::Receiver<Request>) {
        let mut state = Ui::new();
        state.setup = setup;
        let (commands, requests) = mpsc::sync_channel(8);
        state.commands = Some(commands);
        let (actions, rx) = mpsc::channel();
        let (subscribe, subscription) = mpsc::channel();
        let options = Ui::options(
            move |a| actions.send(a).unwrap(),
            move |tx| subscribe.send(tx).unwrap(),
        );
        let mut h = Harness::start_with(
            state.script(None),
            options,
            state,
            view,
            |s| &mut s.fx,
            (650.0, 700.0),
        );
        let tx = subscription.recv_timeout(Duration::from_secs(5)).unwrap();
        h.rt.update(move |s, _| {
            s.updates = Some(tx);
            s.ready = true;
            s.status = "Ready".into();
        });
        h.until("worker ready", |h| {
            h.element("check").is_some_and(|button| button.focusable)
        });
        (h, rx, requests)
    }

    fn click(h: &mut Harness<Ui>, rx: &mpsc::Receiver<Action>, key: &str) {
        h.press(key);
        h.until(key, |h| {
            let Ok(action) = rx.try_recv() else {
                return false;
            };
            h.rt.update(move |s, tx| s.dispatch(action, tx));
            true
        });
    }

    #[test]
    fn setup_checks_examples_and_waits_for_permission_without_enabling() {
        for reduced in [false, true] {
            let (mut h, rx, requests) = window(true);
            h.rt.set_system_reduced_motion(reduced);
            for (key, input, output, count) in [
                (
                    "example-spelling",
                    "I did not recieve it.",
                    "I did not receive it.",
                    1,
                ),
                (
                    "example-context",
                    EXAMPLE,
                    "I got a letter from the bank.",
                    1,
                ),
                (
                    "example-correct",
                    "Please fill out the form.",
                    "Please fill out the form.",
                    0,
                ),
            ] {
                h.rt.frame(1.0);
                click(&mut h, &rx, key);
                assert!(matches!(requests.try_recv(), Ok(Request::Check(text)) if text == input));
                h.until("checking", |h| h.has_text("Checking..."));
                assert!(h.rt.find("continue").is_none());
                h.rt.update(move |s, _| {
                    s.busy = false;
                    s.checked = input.into();
                    s.result = Some((output.into(), count));
                });
                h.until("result", |h| h.rt.find("continue").is_some());
            }
            h.rt.frame(1.0);
            h.press("continue");
            h.until("access", |h| h.has_text("Allow Accessibility"));
            assert!(h.rt.find("continue").is_none());
            h.rt.update(|s, _| {
                s.trusted = true;
                s.toggle_enabled();
            });
            h.until("allowed", |h| h.has_text("Continue"));
            h.rt.frame(1.0);
            h.press("continue");
            h.until("ready", |h| h.has_text("Open TinyType"));
            h.rt.frame(1.0);
            click(&mut h, &rx, "finish");
            assert!(matches!(requests.try_recv(), Ok(Request::FinishSetup)));
            assert!(!h.rt.state.enabled);
            h.until("playground", |h| h.has_text("Run setup again"));
            click(&mut h, &rx, "setup-again");
            h.until("restart", |h| h.has_text("Skip example"));
            h.rt.frame(1.0);
            h.press("skip");
            h.until("skip", |h| h.has_text("Use playground only"));
            h.rt.frame(1.0);
            click(&mut h, &rx, "playground-only");
            assert!(matches!(requests.try_recv(), Ok(Request::FinishSetup)));
            assert!(requests.try_recv().is_err());
        }
    }

    #[test]
    fn live_preferences_pause_and_invalidate_pending_edits() {
        let (mut h, rx, requests) = window(false);
        let gate = Arc::new(AtomicU64::new(7));
        h.rt.state.enabled_gate = Some(gate.clone());
        h.rt.state.enabled = true;
        h.press("typing-settings");
        h.until("preferences", |h| h.has_text("Underline passive voice"));
        click(&mut h, &rx, "passive");
        assert!(matches!(requests.try_recv(), Ok(Request::Settings(s)) if s.passive_hints));
        assert_eq!(gate.load(Ordering::SeqCst), 8);
        assert!(!h.rt.state.enabled);
        h.until("passive hints on", |h| {
            h.rt.accessibility_tree().nodes.iter().any(|(_, node)| {
                node.label() == Some("Underline passive voice") && node.toggled() == Some(true.into())
            })
        });
        click(&mut h, &rx, "pause-2");
        assert!(
            matches!(requests.try_recv(), Ok(Request::Settings(s)) if s.pause_ms==900 && s.passive_hints)
        );
        h.until("longer pause", |h| {
            h.element("pause-2").and_then(|e| e.label).as_deref() == Some("Typing pause: 900 ms, selected")
        });
        click(&mut h, &rx, "typing-defaults");
        assert!(
            matches!(requests.try_recv(), Ok(Request::Settings(s)) if s == Settings::default())
        );
    }

    #[test]
    fn checking_and_setup_keep_autocorrect_paused() {
        let (mut h, rx, requests) = window(false);
        click(&mut h, &rx, "check");
        assert!(matches!(requests.try_recv(), Ok(Request::Check(text)) if text == EXAMPLE));
        h.until("checking", |h| h.has_text("Checking..."));
        h.press("draft");
        h.type_text("!");
        h.rt.update(|s, _| {
            s.checked = EXAMPLE.into();
            s.result = Some(("stale".into(), 1));
            s.busy = false;
        });
        h.until("check completed", |h| h.has_text("Check sentence"));
        assert!(!h.shows("stale"));
        click(&mut h, &rx, "permission");
        assert!(matches!(requests.try_recv(), Ok(Request::Permission)));
        click(&mut h, &rx, "keyboard-settings");
        assert!(matches!(requests.try_recv(), Ok(Request::KeyboardSettings)));
        assert!(!h.rt.state.enabled);
    }

    #[test]
    fn protected_words_require_explicit_changes() {
        let (mut h, rx, requests) = window(false);
        h.press("protected-words");
        h.until("empty list", |h| h.has_text("No protected words yet"));
        h.press("protected-word-input");
        h.type_text(" FoRm ");
        h.until("typed word", |h| {
            h.shows("FoRm")
                && h.element("protect-word").is_some_and(|button| button.focusable)
        });
        click(&mut h, &rx, "protect-word");
        assert!(
            matches!(requests.try_recv(), Ok(Request::ProtectedWords(words)) if words == ["FoRm"])
        );
        h.rt.update(|s, _| {
            s.saving_words = false;
            s.protected_words = vec!["form".into(), "Zotero".into()];
        });
        h.until("saved", |h| h.has_text("Zotero"));
        h.press("protected-word-input");
        h.type_text("FORM");
        h.until("duplicate", |h| {
            h.shows("FORM")
                && h.element("protect-word").is_some_and(|button| button.focusable)
        });
        click(&mut h, &rx, "protect-word");
        h.until("validation", |h| h.shows("already protected"));
        assert!(requests.try_recv().is_err());
        click(&mut h, &rx, "remove-word-0");
        assert!(
            matches!(requests.try_recv(), Ok(Request::ProtectedWords(words)) if words == ["Zotero"])
        );
        h.rt.update(|s, _| {
            s.saving_words = false;
            s.protected_words.remove(0);
        });
        h.until("removed", |h| !h.has_text("form") && h.has_text("Zotero"));
        h.press("clear-words");
        h.until("confirmation", |h| h.has_text("Cancel"));
        h.press("cancel-clear-words");
        h.until("cancelled", |h| h.has_text("Clear saved list..."));
        assert!(rx.try_recv().is_err());
        h.press("clear-words");
        h.until("confirmation", |h| h.has_text("Cancel"));
        click(&mut h, &rx, "confirm-clear-words");
        assert!(
            matches!(requests.try_recv(), Ok(Request::ProtectedWords(words)) if words.is_empty())
        );
        assert!(!h.rt.state.enabled);
    }

    #[test]
    fn pause_invalidates_inflight_work_even_after_resuming() {
        let mut state = Ui::new();
        state.setup = false;
        let (tx, rx) = std::sync::mpsc::sync_channel(3);
        let gate = Arc::new(AtomicU64::new(0));
        state.commands = Some(tx);
        state.enabled_gate = Some(gate.clone());
        state.ready = true;
        state.toggle_enabled();
        assert!(rx.try_recv().is_err()); // Permission is required even for shortcuts.
        state.trusted = true;
        state.toggle_enabled();
        let first = gate.load(Ordering::SeqCst);
        assert_eq!(first % 2, 1);
        state.toggle_enabled();
        assert_eq!(gate.load(Ordering::SeqCst) % 2, 0);
        state.toggle_enabled();
        assert_ne!(gate.load(Ordering::SeqCst), first);
        assert!(state.enabled);
        // A full request queue must fail closed, not leave an unacknowledged enable.
        state.toggle_enabled();
        assert!(!state.enabled);
        assert_eq!(gate.load(Ordering::SeqCst) % 2, 0);
        state.toggle_enabled();
        assert!(!state.enabled);
        assert_eq!(gate.load(Ordering::SeqCst) % 2, 0);
    }

    #[test]
    fn protected_word_changes_pause_immediately_and_fail_closed_when_busy() {
        let mut state = Ui::new();
        let (tx, rx) = std::sync::mpsc::sync_channel(1);
        let gate = Arc::new(AtomicU64::new(7));
        state.commands = Some(tx);
        state.enabled_gate = Some(gate.clone());
        state.ready = true;
        state.trusted = true;
        state.enabled = true;
        state.protected_words = vec!["Zotero".into()];
        state.save_protected_words(vec!["FoRm".into()]);
        assert!(!state.enabled);
        assert_eq!(gate.load(Ordering::SeqCst), 8);
        assert!(state.saving_words);
        state.toggle_enabled();
        assert!(!state.enabled); // No resume before the worker acknowledges the update.
        assert!(matches!(rx.try_recv(), Ok(Request::ProtectedWords(words)) if words == ["FoRm"]));
        // Queue failure must not pretend the list was saved or leave a pending UI.
        state.saving_words = false;
        state.send(Request::Check(EXAMPLE.into()));
        state.save_protected_words(vec![]);
        assert!(!state.saving_words);
        assert!(!state.enabled);
        assert_eq!(state.protected_words, ["Zotero"]);
        assert_eq!(gate.load(Ordering::SeqCst) % 2, 0);
    }
}
