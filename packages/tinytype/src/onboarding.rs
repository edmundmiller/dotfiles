//! A real, permission-free trial before opting into correction in other apps.
use rune::{
    Align, Beat, Cx, El, Sequence, Spring, SpringPair, TextStyle, Transition, Tx, col, el,
    icon, row, text,
};
use rune_kit::{Button, ButtonVariant, TextArea, glyphs};

use crate::{host::Request, ui::Ui};

pub const EXAMPLES: &[(&str, &str, &str)] = &[
    ("spelling", "Spelling", "I did not recieve it."),
    ("context", "Context", "I got a letter form the bank."),
    ("correct", "Already correct", "Please fill out the form."),
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Step {
    Practice,
    Access,
    Ready,
}

/// Only this Boolean is saved. Drafts, results and permission state are not.
#[cfg(target_os = "macos")]
pub fn completed() -> bool {
    use objc2_foundation::{NSString, NSUserDefaults};
    NSUserDefaults::standardUserDefaults()
        .boolForKey(&NSString::from_str("TinyTypeOnboardingCompleted"))
}

#[cfg(target_os = "macos")]
pub fn record_completion() {
    use objc2_foundation::{NSString, NSUserDefaults};
    NSUserDefaults::standardUserDefaults()
        .setBool_forKey(true, &NSString::from_str("TinyTypeOnboardingCompleted"));
}

fn finish(s: &mut Ui, tx: &mut Tx) {
    tx.instant();
    // Leaving setup is never consent to start reading another app.
    if s.enabled {
        s.toggle_enabled();
    }
    s.onboarding = None;
    s.send(Request::FinishSetup);
}

fn arrival() -> Transition {
    // Remove outgoing content immediately so its text cannot overlap the next page.
    Transition::asymmetric(
        Transition::offset(0.0, 8.0).combined(Transition::opacity()),
        Transition::none(),
    )
    .springs(SpringPair::new(Spring::new(0.34, 0.0), Spring::NONE))
}

pub fn view(s: &Ui, cx: &mut Cx<Ui>, step: Step) -> El {
    const CONFIRM: &[Beat] = &[
        Beat::new(0.0).opacity(0.0).scale(0.85),
        Beat::new(0.28).scale(1.04),
        Beat::new(0.44),
    ];
    let k = rune_theme_opencode::kit(cx.system_dark());
    let caption = TextStyle::new(12.0, 450.0).lh(18.0);
    let body = TextStyle::new(15.0, 410.0).lh(22.0);
    let heading = |title: &str, lead: &str| {
        col().gap(8.0).items_center().transition(arrival())
            .child(text(title).role("heading").level(1)
                .font(TextStyle::new(26.0, if k.dark { 550.0 } else { 600.0 }).lh(32.0))
                .color(k.c.text_base))
            .child(text(lead).font(body).color(k.c.text_muted)
                .align(Align::Center).wrap().w(468.0))
    };
    let card = |content: El| {
        content.w_full().px(20.0).py(20.0).radius(k.radius.lg)
            .fill(k.c.bg_base).border(1.0, k.c.border_base)
            .transition(arrival()).enter_delay(0.05)
    };
    let primary = |label: &str, next: Step| {
        Button::new(label).variant(ButtonVariant::Contrast)
            .on_press_tx(move |s: &mut Ui, tx| {
                tx.animated();
                s.onboarding = Some(next);
            })
            .build(k).key("continue").default_button()
            .transition(arrival()).enter_delay(0.1)
    };
    let page = match step {
        Step::Practice => col().gap(20.0).items_center()
            .child(heading("Fix typos. Keep your words.",
                "Correct English spelling and wrong-word mix-ups. Try it here first."))
            .child(card(col().gap(12.0)
                .child(text("Choose an example to check it").font(caption).color(k.c.text_muted))
                .child(row().gap(8.0).children(EXAMPLES.iter().map(|&(key, label, example)| {
                    let selected = s.draft.text == example;
                    Button::new(label)
                        .variant(if selected { ButtonVariant::Neutral } else { ButtonVariant::Ghost })
                        .disabled(!s.ready || s.busy)
                        .on_press(move |s: &mut Ui| {
                            s.draft.replace_text(example);
                            s.result = None;
                            s.check_draft();
                        })
                        .build(k).key(format!("example-{key}"))
                        .label(format!("Check {label} example{}", if selected { ", selected" } else { "" }))
                })))
                .child(TextArea::new(&s.draft).label("Sentence to check").width(None)
                    .rows(3).spellcheck(false)
                    .on_edit(|s: &mut Ui| &mut s.draft)
                    .on_change(|s: &mut Ui, _| s.result = None)
                    .build(k).key("draft").w_full())
                .child(row().w_full().center_y().gap(12.0)
                    .child(text("Or edit the sentence and check it.").font(caption)
                        .color(k.c.text_muted).wrap().grow(1.0).min_w(0.0))
                    .child(Button::new(if s.busy { "Checking..." } else if s.result.is_some() { "Check again" } else { "Check sentence" })
                        .variant(if s.result.is_some() { ButtonVariant::Ghost } else { ButtonVariant::Contrast })
                        .disabled(!s.can_check()).on_press(|s: &mut Ui| s.check_draft())
                        .build(k).key("check")))
                .children(s.result.as_ref().map(|(output, count)| {
                    col().key("checked-result").transition(arrival()).gap(10.0)
                        .child(el().h(1.0).w_full().fill(k.c.border_base))
                        .child(text(match count {
                            0 => "No changes suggested".into(),
                            1 => "1 suggested correction".into(),
                            n => format!("{n} suggested corrections"),
                        }).font(caption).color(k.c.text_muted))
                        .child(col().key("result-scroll").w_full().max_h(110.0)
                            .scroll(rune::ScrollSpec { stick_bottom: false })
                            .child(text(output).key("result").font(body).color(k.c.text_base)
                                .wrap().w_full().selectable(true)))
                }))))
            .children(s.result.as_ref().map(|_| primary("Set up across apps", Step::Access).enter_delay(0.18)))
            .child(text("Only this sentence is checked. No permissions needed.")
                .font(caption).color(k.c.text_muted)),
        Step::Access => col().gap(20.0).items_center()
            .child(heading("Use TinyType in other apps",
                "Allow Accessibility to correct new typing in supported Mac inputs. Autocorrect stays off until you turn it on."))
            .child(card(col().gap(14.0)
                .child(row().gap(8.0).center_y()
                    .children(s.trusted.then(|| icon(&glyphs::CHECK, 18.0)
                        .key("access-confirmed").color(k.c.success.icon).transition(arrival())))
                    .child(text(if s.trusted { "Accessibility allowed" } else { "Allow Accessibility" })
                        .key("access-label").font(TextStyle::new(14.0, 600.0)).color(k.c.text_base)))
                .child(text("When enabled, TinyType reads the focused text field as context and can replace words. Secure and unsupported fields are skipped.")
                    .font(caption).color(k.c.text_muted).wrap().w_full())
                .children((!s.trusted).then(|| text("Open settings, drag the TinyType tile into the list, and switch it on. Then return here.")
                    .font(body).color(k.c.text_base).wrap().w_full()))
                .child(Button::new(if s.trusted { "Review access" } else { "Open Accessibility settings" })
                    .variant(if s.trusted { ButtonVariant::Ghost } else { ButtonVariant::Contrast })
                    .disabled(!s.ready)
                    .on_press(|s: &mut Ui| s.send(Request::Permission))
                    .build(k).key("permission"))))
            .child(col().gap(8.0).w_full()
                .child(text(match s.apple_autocorrect {
                    Some(true) => "macOS autocorrect is on. Turn off Correct spelling automatically in Keyboard > Text Input > Edit to avoid conflicting corrections.",
                    Some(false) => "macOS autocorrect is off. Individual apps can override this setting.",
                    None => "Check macOS autocorrect to avoid two engines changing the same text.",
                }).font(caption).color(k.c.text_muted).wrap().w_full())
                .child(Button::new("Keyboard settings").variant(ButtonVariant::Ghost).disabled(!s.ready)
                    .on_press(|s: &mut Ui| s.send(Request::KeyboardSettings))
                    .build(k).key("keyboard-settings")))
            .children(s.trusted.then(|| primary("Continue", Step::Ready).disabled(!s.ready)))
            .child(Button::new("Use playground only").variant(ButtonVariant::Ghost)
                .on_press_tx(finish).build(k).key("playground-only")),
        Step::Ready => col().gap(24.0).items_center()
            .child(icon(&glyphs::CHECK, 32.0).key("ready-confirmed")
                .color(if s.ready && s.trusted { k.c.success.icon } else { k.c.text_muted })
                .sequence(Sequence::new(CONFIRM)))
            .child(heading(
                if s.ready && s.trusted { "You're set. TinyType is paused." } else { "Live correction isn't ready yet" },
                if s.ready && s.trusted {
                    "Turn on Autocorrect while typing in TinyType when you're ready. Every launch starts paused."
                } else {
                    "You can still use the playground. Return to setup to check Accessibility and the model."
                }))
            .child(card(col().gap(18.0)
                .child(text("⌥⌘.   Pause or resume").font(body).color(k.c.text_base))
                .child(text("⌥⌘Z   Undo the last correction").font(body).color(k.c.text_base))
                .child(text("Undo works only in the same field before further typing. The undone word is ignored until you quit.")
                    .font(caption).color(k.c.text_muted).wrap().w_full())
                .child(text("Closing the window keeps TinyType in the menu bar.")
                    .font(caption).color(k.c.text_muted).wrap().w_full())))
            .child(Button::new("Open TinyType").variant(ButtonVariant::Contrast)
                .on_press_tx(finish).build(k).key("finish").default_button()),
    };
    col().key("onboarding").w_full().h_full().fill(k.c.bg_deep).px(28.0).py(20.0)
        .child(row().w_full().h(32.0).center_y()
            .children((step != Step::Practice).then(|| Button::new("Back").variant(ButtonVariant::Ghost)
                .on_press_tx(move |s: &mut Ui, tx| {
                    tx.animated();
                    s.onboarding = Some(match step {
                        Step::Practice | Step::Access => Step::Practice,
                        Step::Ready => Step::Access,
                    });
                }).build(k).key("back")))
            .child(text("TinyType").font(caption).color(k.c.text_muted))
            .child(el().grow(1.0))
            .child(text(match step {
                Step::Practice => "1 of 3  ·  Try it",
                Step::Access => "2 of 3  ·  Set up",
                Step::Ready => "3 of 3  ·  Ready",
            }).font(caption).color(k.c.text_muted))
            .children((step == Step::Practice).then(|| Button::new("Skip example").variant(ButtonVariant::Ghost)
                .on_press_tx(|s: &mut Ui, tx| { tx.animated(); s.onboarding = Some(Step::Access); })
                .build(k).key("skip"))))
        .child(col().grow(1.0).min_h(0.0).w_full().center()
            .child(page.w(468.0).key(format!("page-{step:?}")).transition(Transition::none())))
        .child(col().w_full().gap(6.0).items_center()
            .child(text(&s.status).key("status").font(caption).color(k.c.text_muted)
                .align(Align::Center).wrap().w_full())
            .child(row().gap(6.0).center_y()
                .child(icon(&glyphs::LOCK, 12.0).color(k.c.text_muted))
                .child(text("Sentences stay on this Mac. No account needed.")
                    .font(caption).color(k.c.text_muted))))
}
