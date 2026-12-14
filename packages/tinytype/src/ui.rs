use std::sync::{
    Arc,
    atomic::{AtomicU64, Ordering},
    mpsc::SyncSender,
};

use rune::{AppSpec, Cx, El, TextEdit, TextStyle, col, el, row, text};
use rune_kit::{Button, ButtonVariant, Switch, TextArea};

use crate::{
    host::Request,
    onboarding::{self, Step},
    settings::{self, Settings},
};

const EXAMPLE: &str = "I got a letter form the bank.";

/// Rune owns window state; native text and inference live on the host thread.
pub struct Ui {
    pub onboarding: Option<Step>,
    pub settings: Settings,
    pub settings_open: bool,
    pub commands: Option<SyncSender<Request>>,
    pub enabled_gate: Option<Arc<AtomicU64>>,
    pub enabled: bool,
    pub trusted: bool,
    pub apple_autocorrect: Option<bool>,
    pub ready: bool,
    pub busy: bool,
    pub status: String,
    pub draft: TextEdit,
    pub result: Option<(String, usize)>,
    pub corrections: usize,
    pub protected_words: Vec<String>,
    pub saving_words: bool,
    pub word_status: String,
    pub show_protected_words: bool,
    pub word_draft: TextEdit,
    pub confirm_clear_words: bool,
}

impl Ui {
    pub fn new() -> Self {
        Self {
            onboarding: Some(Step::Practice),
            settings: Settings::default(),
            settings_open: false,
            commands: None,
            enabled_gate: None,
            enabled: false,
            trusted: false,
            apple_autocorrect: None,
            ready: false,
            busy: false,
            status: "Loading the bundled TinyFix model...".into(),
            draft: TextEdit::new(EXAMPLE),
            result: None,
            corrections: 0,
            protected_words: Vec::new(),
            saving_words: false,
            word_status: String::new(),
            show_protected_words: false,
            word_draft: TextEdit::new(""),
            confirm_clear_words: false,
        }
    }

    pub fn reset_example(&mut self) {
        self.draft.replace_text(EXAMPLE);
        self.result = None;
    }

    pub fn can_check(&self) -> bool {
        self.ready
            && !self.busy
            && !self.draft.text.is_empty()
            && self.draft.text.encode_utf16().count() <= 16384
    }

    pub fn check_draft(&mut self) {
        if self.can_check() {
            self.busy = true;
            self.send(Request::Check(self.draft.text.clone()));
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

    pub fn configure(&mut self, settings: Settings) {
        let settings = settings.bounded();
        if settings == self.settings { return; }
        // Invalidate inference immediately, before the host can process this request.
        self.enabled = false;
        if let Some(gate) = &self.enabled_gate {
            let _ = gate.try_update(Ordering::SeqCst, Ordering::SeqCst,
                |current| Some((current / 2 + 1) * 2));
        }
        if self.commands.as_ref().is_some_and(|tx| tx.try_send(Request::Settings(settings)).is_err()) {
            self.status = "Settings were not saved. Autocorrect is paused. Try again.".into();
            return;
        }
        self.settings = settings;
        self.status = "Settings updated. Autocorrect is paused.".into();
    }

    pub fn toggle_enabled(&mut self) {
        if !self.ready || self.saving_words || (!self.enabled && !self.trusted) {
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
        self.confirm_clear_words = false;
        self.saving_words = true;
        self.word_status = "Saving protected words...".into();
        self.status = "Autocorrect paused while updating protected words.".into();
        self.send(Request::ProtectedWords(words));
    }
}

fn view(s: &Ui, cx: &mut Cx<Ui>) -> El {
    if s.show_protected_words {
        return crate::protected_words::view(s, cx);
    }
    if let Some(step) = s.onboarding {
        return onboarding::view(s, cx, step);
    }
    let k = rune_theme_opencode::kit(cx.system_dark());
    if s.settings_open {
        return col().key("typing-preferences-page").w_full().h_full()
            .scroll(rune::ScrollSpec { stick_bottom: false })
            .fill(k.c.bg_base).px(32.0).py(28.0).gap(20.0)
            .child(settings::view(s, k))
            .child(text(&s.status).key("status").font(k.ty.small)
                .color(k.c.text_muted).wrap().w_full());
    }
    let t = rune::tok::theme(cx.system_dark());
    let caption = TextStyle::new(12.0, 450.0).lh(18.0);
    let section = TextStyle::new(13.0, 600.0).lh(20.0);
    let card = |body: El| {
        body.w_full()
            .px(20.0)
            .py(18.0)
            .radius(k.radius.lg)
            .fill(k.c.layer_01)
            .border(1.0, k.c.border_base)
    };
    col()
        .key("tinytype")
        .w_full()
        .h_full()
        .scroll(rune::ScrollSpec { stick_bottom: false })
        .fill(k.c.bg_base)
        .px(32.0)
        .py(28.0)
        .gap(22.0)
        .child(
            row()
                .w_full()
                .center_y()
                .gap(12.0)
                .child(
                    col()
                        .grow(1.0)
                        .gap(4.0)
                        .child(
                            text("TinyType")
                                .font(TextStyle::new(26.0, 650.0))
                                .color(k.c.text_base),
                        )
                        .child(
                            text("A second look at the word you meant.")
                                .font(k.ty.ui)
                                .color(k.c.text_weak),
                        ),
                )
                .child(
                    Button::new("Protected words")
                        .on_press(|s: &mut Ui| s.show_protected_words = true)
                        .build(k)
                        .key("protected-words"),
                )
                .child(
                    Button::new("Run setup again")
                        .variant(ButtonVariant::Ghost)
                        .on_press_tx(|s: &mut Ui, tx| {
                            tx.animated();
                            if s.enabled { s.toggle_enabled(); }
                            s.onboarding = Some(Step::Practice);
                        })
                        .build(k)
                        .key("setup-again"),
                ),
        )
        .child(card(
            col()
                .gap(14.0)
                .child(
                    row()
                        .w_full()
                        .center_y()
                        .gap(16.0)
                        .child(
                            col()
                                .grow(1.0)
                                .gap(4.0)
                                .child(
                                    text("Autocorrect while typing")
                                        .font(section)
                                        .color(k.c.text_base),
                                )
                                .child(
                                    text("Across accessible Mac inputs. Starts paused.")
                                        .font(caption)
                                        .color(k.c.text_weak),
                                ),
                        )
                        .child(
                            Switch::new(s.enabled)
                                .label("Autocorrect while typing")
                                .hide_label()
                                .disabled(!s.ready || !s.trusted)
                                .on_toggle(|s: &mut Ui| s.toggle_enabled())
                                .build(k)
                                .key("autocorrect"),
                        ),
                )
                .child(el().w_full().h(1.0).fill(k.c.border_base))
                .child(
                    row()
                        .w_full()
                        .center_y()
                        .gap(12.0)
                        .child(
                            col()
                                .grow(1.0)
                                .gap(3.0)
                                .child(
                                    text(if s.trusted {
                                        "Accessibility allowed"
                                    } else {
                                        "Accessibility permission needed"
                                    })
                                    .font(k.ty.ui)
                                    .color(k.c.text_base),
                                )
                                .child(
                                    text(if s.trusted {
                                        "TinyType can correct text in other apps."
                                    } else {
                                        "Drag the app into System Settings with the setup guide."
                                    })
                                    .font(caption)
                                    .color(k.c.text_weak),
                                ),
                        )
                        .child(
                            Button::new(if s.trusted {
                                "Open settings"
                            } else {
                                "Set up Accessibility"
                            })
                            .disabled(!s.ready)
                            .on_press(|s: &mut Ui| s.send(Request::Permission))
                            .build(k)
                            .key("permission"),
                        ),
                ),
        ))
        .child(card(settings::view(s, k)))
        .child(card(
            row()
                .w_full()
                .center_y()
                .gap(12.0)
                .child(
                    col()
                        .grow(1.0)
                        .gap(3.0)
                        .child(
                            text(match s.apple_autocorrect {
                                Some(true) => "Warning: macOS autocorrect is on",
                                Some(false) => "macOS autocorrect is off",
                                None => "macOS autocorrect not checked",
                            })
                            .key("apple-autocorrect")
                            .font(section)
                            .color(k.c.text_base),
                        )
                        .child(
                            text(if s.apple_autocorrect == Some(true) {
                                "Two autocorrect engines can conflict.\nTurn off Correct spelling automatically."
                            } else {
                                "Apps can override the global setting.\nSpelling underlines are separate."
                            })
                            .font(caption)
                            .color(t.text_secondary),
                        ),
                )
                .child(
                    Button::new("Keyboard settings")
                        .disabled(!s.ready)
                        .on_press(|s: &mut Ui| s.send(Request::KeyboardSettings))
                        .build(k)
                        .key("keyboard-settings"),
                ),
        ))
        .child(
            col()
                .gap(10.0)
                .child(
                    row()
                        .w_full()
                        .center_y()
                        .child(
                            text("Try a sentence")
                                .font(section)
                                .color(k.c.text_base)
                                .grow(1.0),
                        )
                        .child(
                            Button::new("Reset example")
                                .on_press(|s: &mut Ui| s.reset_example())
                                .build(k)
                                .key("reset"),
                        ),
                )
                .child(
                    TextArea::new(&s.draft)
                        .label("Text to check")
                        .rows(3)
                        .spellcheck(false)
                        .on_edit(|s: &mut Ui| &mut s.draft)
                        .on_change(|s: &mut Ui, _| s.result = None)
                        .build(k)
                        .key("draft"),
                )
                .child(
                    row()
                        .w_full()
                        .center_y()
                        .gap(12.0)
                        .child(
                            Button::new(if s.busy {
                                "Checking..."
                            } else {
                                "Check sentence"
                            })
                            .variant(ButtonVariant::Contrast)
                            .disabled(!s.can_check())
                            .on_press(|s: &mut Ui| s.check_draft())
                            .build(k)
                            .key("check"),
                        )
                        .child(
                            text("English only · Careful mode")
                                .font(caption)
                                .color(k.c.text_weak),
                        ),
                ),
        )
        .child(card(
            col()
                .gap(8.0)
                .child(
                    text(match &s.result {
                        Some((_, 1)) => "1 suggested correction".into(),
                        Some((_, count)) => format!("{count} suggested corrections"),
                        None => "Corrected text".into(),
                    })
                    .font(caption)
                    .color(k.c.text_weak),
                )
                .child(
                    text(
                        s.result
                            .as_ref()
                            .map_or("Check a sentence to see what TinyFix would change.", |r| {
                                r.0.as_str()
                            }),
                    )
                    .key("result")
                    .font(TextStyle::new(16.0, 450.0).lh(25.0))
                    .color(k.c.text_base)
                    .selectable(true),
                )
                .child(
                    Button::new("Copy corrected text")
                        .disabled(s.result.is_none())
                        .on_press_tx(|s: &mut Ui, tx| {
                            if let Some((text, _)) = &s.result {
                                tx.copy(text.clone());
                            }
                        })
                        .build(k)
                        .key("copy"),
                ),
        ))
        .child(col().grow(1.0).min_h(0.0))
        .child(
            col()
                .gap(5.0)
                .child(
                    text(&s.status)
                        .key("status")
                        .font(caption)
                        .color(t.text_secondary),
                )
                .child(
                    text("⌥⌘. pause / resume     ⌥⌘Z undo in the unchanged field")
                        .font(caption)
                        .color(k.c.text_weak),
                )
                .child(
                    text("Writing is never saved or sent. Only words you protect are saved.")
                        .font(caption)
                        .color(k.c.text_weak),
                ),
        )
}

/// Fixture scenes render with no host, permissions, settings, or model processes.
pub fn app_spec() -> AppSpec<Ui> {
    AppSpec {
        fonts: rune_theme_opencode::FONTS,
        families: rune_theme_opencode::FAMILIES,
        min_size: Some((650.0, 700.0)),
        scenes: &[
            ("protected-words-empty", |s| {
                s.ready = true;
                s.show_protected_words = true;
            }),
            ("protected-words", |s| {
                s.ready = true;
                s.show_protected_words = true;
                s.protected_words = vec!["form".into(), "TinyFix".into(), "Zotero".into()];
            }),
            ("protected-words-clear", |s| {
                s.ready = true;
                s.show_protected_words = true;
                s.protected_words = vec!["form".into(), "TinyFix".into(), "Zotero".into()];
                s.confirm_clear_words = true;
            }),
            ("protected-words-error", |s| {
                s.ready = true;
                s.show_protected_words = true;
                s.word_draft.replace_text("two words");
                s.word_status =
                    "Enter one English word, up to 64 letters or straight apostrophes.".into();
            }),
            ("typing-settings", |s| {
                s.onboarding = None;
                s.settings_open = true;
                s.ready = true;
                s.status = "Model ready. Autocorrect is paused.".into();
            }),
            ("practice", |s| {
                s.onboarding = Some(Step::Practice);
                s.ready = true;
                s.status = "Model ready. Autocorrect is paused.".into();
            }),
            ("practice-result", |s| {
                s.onboarding = Some(Step::Practice);
                s.ready = true;
                s.result = Some((
                    "I got a letter from the bank.".into(),
                    1,
                ));
                s.status = "Model ready. Autocorrect is paused.".into();
            }),
            ("setup-access", |s| {
                s.onboarding = Some(Step::Access);
                s.ready = true;
                s.apple_autocorrect = Some(true);
                s.status = "Model ready. Autocorrect is paused.".into();
            }),
            ("setup-allowed", |s| {
                s.onboarding = Some(Step::Access);
                s.ready = true;
                s.trusted = true;
                s.apple_autocorrect = Some(false);
                s.status = "Accessibility allowed. Autocorrect is paused.".into();
            }),
            ("setup-ready", |s| {
                s.onboarding = Some(Step::Ready);
                s.ready = true;
                s.trusted = true;
                s.status = "Model ready. Autocorrect is paused.".into();
            }),
            ("setup-error", |s| {
                s.onboarding = Some(Step::Practice);
                s.status = "TinyType model could not load. Quit and rebuild the app.".into();
            }),
            ("paused", |s| {
                s.onboarding = None;
                s.ready = true;
                s.apple_autocorrect = Some(false);
                s.status = "Model ready. Autocorrect is paused.".into();
            }),
            ("apple-autocorrect-on", |s| {
                s.onboarding = None;
                s.ready = true;
                s.trusted = true;
                s.apple_autocorrect = Some(true);
                s.status = "Model ready. Autocorrect is paused.".into();
            }),
            ("corrected", |s| {
                s.onboarding = None;
                s.ready = true;
                s.apple_autocorrect = Some(false);
                s.result = Some((
                    "I got a letter from the bank.".into(),
                    1,
                ));
                s.status = "Model ready. Autocorrect is paused.".into();
            }),
            ("enabled", |s| {
                s.onboarding = None;
                s.ready = true;
                s.trusted = true;
                s.enabled = true;
                s.apple_autocorrect = Some(false);
                s.status = "Watching new typing in accessible text fields across apps.".into();
            }),
            ("error", |s| {
                s.onboarding = None;
                s.status = "TinyType model could not load. Quit and rebuild the app.".into();
            }),
        ],
        ..AppSpec::new("TinyType", (700.0, 760.0), Ui::new, view)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use rune::{Env, Runtime};

    #[test]
    fn changing_settings_pauses_and_invalidates_inflight_work() {
        let mut s = Ui::new();
        s.onboarding = None;
        let (tx, rx) = std::sync::mpsc::sync_channel(1);
        let gate = Arc::new(AtomicU64::new(3));
        s.commands = Some(tx);
        s.enabled_gate = Some(gate.clone());
        s.enabled = true;
        let custom = Settings { fixes_per_pause: 2, ..s.settings };
        let mut rt = Runtime::new(s, view, (650.0, 700.0), Env::new(false, 1.0));
        let click = |rt: &mut Runtime<Ui>, key: &str| {
            rt.frame(1.0);
            let (x, y) = rt.find(key).unwrap();
            assert!((0.0..700.0).contains(&y), "Settings must fit the minimum window");
            rt.pointer_down(x, y);
            rt.pointer_up(x, y);
            rt.frame(0.1);
        };
        click(&mut rt, "typing-settings");
        assert!(rt.state.settings_open);
        click(&mut rt, "fixes-1");
        assert!(!rt.state.enabled);
        assert_eq!(gate.load(Ordering::SeqCst), 4);
        assert_eq!(rt.state.settings, custom);
        assert!(matches!(rx.try_recv(), Ok(Request::Settings(saved)) if saved == custom));
        click(&mut rt, "passive-1");
        assert!(!rt.state.enabled);
        assert!(matches!(rx.try_recv(), Ok(Request::Settings(saved)) if saved == Settings { passive_hints: true, ..custom }));
        click(&mut rt, "typing-defaults"); // Fill the queue.
        click(&mut rt, "pause-2");
        assert_eq!(rt.state.settings, Settings::default());
        assert!(!rt.state.enabled);
        assert_eq!(gate.load(Ordering::SeqCst) % 2, 0);
        assert!(rt.state.status.contains("not saved"));
        click(&mut rt, "typing-settings");
        assert!(!rt.state.settings_open);
    }

    #[test]
    fn onboarding_starts_with_real_examples_and_keeps_motion_optional() {
        for reduced_motion in [false, true] {
            let mut rt = Runtime::new(Ui::new(), view, (650.0, 700.0), Env::new(false, 1.0));
            let (tx, rx) = std::sync::mpsc::sync_channel(8);
            rt.state.commands = Some(tx);
            rt.state.ready = true;
            rt.set_system_reduced_motion(reduced_motion);
            rt.frame(0.0);
            assert!(rt.find("draft").is_some(), "First launch must already be interactive");
            let click = |rt: &mut Runtime<Ui>, key: &str| {
                rt.frame(1.0);
                let (x, y) = rt.find(key).unwrap();
                assert!((0.0..650.0).contains(&x) && (0.0..700.0).contains(&y));
                rt.pointer_down(x, y);
                rt.pointer_up(x, y);
                rt.frame(0.1);
            };
            for (key, input, output, count) in [
                ("example-spelling", "I did not recieve it.", "I did not receive it.", 1),
                ("example-context", "I got a letter form the bank.", "I got a letter from the bank.", 1),
                ("example-correct", "Please fill out the form.", "Please fill out the form.", 0),
            ] {
                click(&mut rt, key);
                assert!(matches!(rx.try_recv(), Ok(Request::Check(text)) if text == input));
                assert!(rt.state.busy);
                assert!(rt.state.result.is_none());
                assert!(rt.find("continue").is_none());
                rt.update(|s, tx| {
                    tx.animated();
                    s.busy = false;
                    s.result = Some((output.into(), count));
                });
                rt.frame(1.0);
                assert!(rt.find("continue").is_some());
                assert!(rt.find("result").is_some());
            }
            click(&mut rt, "continue");
            assert_eq!(rt.state.onboarding, Some(Step::Access));
            click(&mut rt, "back");
            assert_eq!(rt.state.result.as_ref().unwrap().1, 0);
            rt.frame(2.0);
            assert!(!rt.frame(1.0)); // No perpetual decorative animation.
            assert!(!rt.state.enabled);
        }
    }

    #[test]
    fn onboarding_requires_permission_and_hands_off_paused() {
        let mut rt = Runtime::new(Ui::new(), view, (650.0, 700.0), Env::new(false, 1.0));
        let (tx, rx) = std::sync::mpsc::sync_channel(8);
        let gate = Arc::new(AtomicU64::new(0));
        rt.state.commands = Some(tx);
        rt.state.enabled_gate = Some(gate.clone());
        let click = |rt: &mut Runtime<Ui>, key: &str| {
            rt.frame(1.0);
            let (x, y) = rt.find(key).unwrap();
            rt.pointer_down(x, y);
            rt.pointer_up(x, y);
            rt.frame(0.1);
        };
        click(&mut rt, "check");
        assert!(rx.try_recv().is_err()); // Model loading must disable Check.
        rt.update(|s, _| s.ready = true);
        click(&mut rt, "check");
        assert!(matches!(rx.try_recv(), Ok(Request::Check(text)) if text == EXAMPLE));
        assert!(rt.find("continue").is_none());
        assert_eq!(gate.load(Ordering::SeqCst), 0);
        click(&mut rt, "skip");
        assert!(rt.find("continue").is_none());
        assert!(rt.find("permission").is_some()); // Skip cannot bypass permission.
        assert!(rt.find("finish").is_none());
        click(&mut rt, "permission");
        assert!(matches!(rx.try_recv(), Ok(Request::Permission)));
        click(&mut rt, "keyboard-settings");
        assert!(matches!(rx.try_recv(), Ok(Request::KeyboardSettings)));
        assert_eq!(gate.load(Ordering::SeqCst), 0);
        rt.update(|s, _| s.trusted = true); // Host permission refresh, not a UI grant.
        click(&mut rt, "continue");
        assert!(rt.find("finish").is_some());
        click(&mut rt, "back");
        assert!(rt.find("permission").is_some());
        click(&mut rt, "continue");
        click(&mut rt, "finish");
        assert!(matches!(rx.try_recv(), Ok(Request::FinishSetup)));
        assert!(rt.find("autocorrect").is_some());
        assert!(!rt.state.enabled);
        assert_eq!(gate.load(Ordering::SeqCst), 0);
        click(&mut rt, "protected-words");
        assert!(rt.find("protected-word-input").is_some());
        click(&mut rt, "words-back");
        assert!(rt.find("autocorrect").is_some());
        rt.update(|s, _| s.toggle_enabled());
        assert!(matches!(rx.try_recv(), Ok(Request::Enabled(_))));
        click(&mut rt, "setup-again");
        assert!(!rt.state.enabled);
        assert_eq!(gate.load(Ordering::SeqCst) % 2, 0);
        assert!(matches!(rx.try_recv(), Ok(Request::Enabled(_))));
    }

    #[test]
    fn playground_only_leaves_setup_without_requesting_access_or_enabling() {
        let mut rt = Runtime::new(Ui::new(), view, (650.0, 700.0), Env::new(true, 1.0));
        let (tx, rx) = std::sync::mpsc::sync_channel(8);
        rt.state.commands = Some(tx);
        rt.state.onboarding = Some(Step::Access);
        rt.state.ready = true;
        rt.frame(0.0);
        let (x, y) = rt.find("playground-only").unwrap();
        rt.pointer_down(x, y);
        rt.pointer_up(x, y);
        rt.frame(0.1);
        assert!(rt.find("check").is_some());
        assert!(matches!(rx.try_recv(), Ok(Request::FinishSetup)));
        assert!(rx.try_recv().is_err());
        assert!(!rt.state.enabled);
        assert!(!rt.state.trusted);
    }

    #[test]
    fn checking_queues_the_draft_without_enabling_autocorrect() {
        let mut rt = Runtime::new(Ui::new(), view, (700.0, 820.0), Env::new(false, 1.0));
        let (tx, rx) = std::sync::mpsc::sync_channel(8);
        rt.state.onboarding = None;
        rt.state.commands = Some(tx);
        rt.state.ready = true;
        rt.frame(0.0);
        let (x, y) = rt.find("check").unwrap();
        rt.pointer_down(x, y);
        rt.pointer_up(x, y);
        rt.frame(1.0 / 60.0);
        assert!(matches!(rx.try_recv(), Ok(Request::Check(text)) if text == EXAMPLE));
        assert!(!rt.state.enabled);
        assert!(rt.state.busy);
        let (x, y) = rt.find("permission").unwrap();
        rt.pointer_down(x, y);
        rt.pointer_up(x, y);
        rt.frame(2.0 / 60.0);
        assert!(matches!(rx.try_recv(), Ok(Request::Permission)));
        assert!(!rt.state.enabled); // Opening setup is not consent to read other apps.
        let (x, y) = rt.find("keyboard-settings").unwrap();
        rt.pointer_down(x, y);
        rt.pointer_up(x, y);
        rt.frame(3.0 / 60.0);
        assert!(matches!(rx.try_recv(), Ok(Request::KeyboardSettings)));
        assert!(!rt.state.enabled);
    }

    #[test]
    fn pause_invalidates_inflight_work_even_after_resuming() {
        let mut state = Ui::new();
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
