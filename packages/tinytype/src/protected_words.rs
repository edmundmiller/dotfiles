use rune::{Cx, El, ScrollSpec, TextStyle, col, row, text};
use rune_kit::{Button, ButtonVariant, TextInput};

use crate::ui::Ui;

impl Ui {
    pub fn protect_word(&mut self) {
        let word = self.word_draft.text.trim().to_owned();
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
}

pub fn view(s: &Ui, cx: &mut Cx<Ui>) -> El {
    let k = rune_theme_opencode::kit(cx.system_dark());
    let secondary = rune::tok::theme(cx.system_dark()).text_secondary;
    let caption = TextStyle::new(12.0, 450.0).lh(19.0);
    let mut list = col().w_full().gap(8.0);
    if s.protected_words.is_empty() {
        list = list.child(
            col()
                .w_full()
                .py(28.0)
                .gap(8.0)
                .child(
                    text("No protected words yet")
                        .font(k.ty.ui)
                        .color(k.c.text_base),
                )
                .child(
                    text("Add names, jargon, or words you intentionally spell differently.")
                        .font(caption)
                        .color(secondary),
                ),
        );
    }
    for (index, word) in s.protected_words.iter().enumerate() {
        let remove = word.clone();
        list = list.child(
            row()
                .w_full()
                .center_y()
                .gap(12.0)
                .px(16.0)
                .py(10.0)
                .radius(k.radius.lg)
                .fill(k.c.layer_01)
                .border(1.0, k.c.border_base)
                .child(
                    text(word)
                        .font(k.ty.ui)
                        .color(k.c.text_base)
                        .grow(1.0)
                        .min_w(0.0),
                )
                .child(
                    Button::new("Remove")
                        .disabled(!s.ready || s.saving_words)
                        .on_press(move |s: &mut Ui| {
                            let words = s
                                .protected_words
                                .iter()
                                .filter(|word| **word != remove)
                                .cloned()
                                .collect();
                            s.save_protected_words(words);
                        })
                        .build(k)
                        .label(format!("Remove {word}"))
                        .key(format!("remove-word-{index}")),
                ),
        );
    }
    let mut footer = col().w_full().gap(10.0);
    if s.confirm_clear_words {
        footer = footer
            .child(
                text("Remove every saved word? Undo's temporary ignores last until quit.")
                    .font(caption)
                    .color(k.c.text_base),
            )
            .child(
                row()
                    .gap(10.0)
                    .child(
                        Button::new("Remove all saved words")
                            .disabled(!s.ready || s.saving_words)
                            .on_press(|s: &mut Ui| s.save_protected_words(vec![]))
                            .build(k)
                            .key("confirm-clear-words"),
                    )
                    .child(
                        Button::new("Cancel")
                            .on_press(|s: &mut Ui| s.confirm_clear_words = false)
                            .build(k)
                            .key("cancel-clear-words"),
                    ),
            );
    } else {
        footer = footer.child(
            Button::new("Clear saved list...")
                .disabled(!s.ready || s.saving_words || s.protected_words.is_empty())
                .on_press(|s: &mut Ui| s.confirm_clear_words = true)
                .build(k)
                .key("clear-words"),
        );
    }
    col().w_full().h_full().px(32.0).py(28.0).gap(20.0).fill(k.c.bg_base)
        .child(row().w_full().center_y().gap(16.0)
            .child(text("Protected words").font(TextStyle::new(26.0, 650.0)).color(k.c.text_base).grow(1.0))
            .child(Button::new("Back to TinyType")
                .on_press(|s: &mut Ui| { s.show_protected_words = false; s.confirm_clear_words = false; })
                .build(k).key("words-back")))
        .child(text("Never change these words, in any letter case.\nSaved only on this Mac and kept when you quit.")
            .font(k.ty.ui).color(secondary))
        .child(col().w_full().gap(10.0)
            .child(text("Never change this word").font(TextStyle::new(13.0, 600.0)).color(k.c.text_base))
            .child(row().w_full().center_y().gap(12.0)
                .child(TextInput::new(&s.word_draft).label("Word to protect").placeholder("e.g. Zotero")
                    .width(None).disabled(!s.ready || s.saving_words)
                    .on_edit(|s: &mut Ui| &mut s.word_draft)
                    .on_submit(|s: &mut Ui, _| s.protect_word())
                    .build(k).grow(1.0).min_w(0.0).key("protected-word-input"))
                .child(Button::new(if s.saving_words { "Saving..." } else { "Protect word" })
                    .variant(ButtonVariant::Contrast)
                    .disabled(!s.ready || s.saving_words || s.word_draft.text.trim().is_empty())
                    .on_press(|s: &mut Ui| s.protect_word()).build(k).key("protect-word")))
            .child(text("One English word, up to 64 letters. Straight apostrophes are allowed.")
                .font(caption).color(secondary))
            .child(text(if s.ready { &s.word_status } else { &s.status }).font(caption).color(k.c.text_base).key("word-status")))
        .child(text("Protected words are skipped in typing and sentence checks.\nProtecting an ordinary word such as form also skips useful contextual fixes.")
            .font(caption).color(secondary))
        .child(text(format!("{} of 1,000 words", s.protected_words.len())).font(caption).color(secondary))
        .child(k.scroll_bar(col().w_full().grow(1.0).min_h(0.0).scroll(ScrollSpec { stick_bottom: false }).child(list)))
        .child(footer)
        .child(text("Undo is separate. It never adds words to this saved list.").font(caption).color(secondary))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::host::Request;
    use rune::{Env, Runtime};

    #[test]
    fn explicit_controls_add_remove_and_confirm_clearing() {
        let mut rt = Runtime::new(Ui::new(), view, (650.0, 700.0), Env::new(false, 1.0));
        let (tx, rx) = std::sync::mpsc::sync_channel(8);
        rt.state.commands = Some(tx);
        rt.state.ready = true;
        let click = |rt: &mut Runtime<Ui>, key: &str| {
            rt.invalidate();
            rt.frame(0.0);
            let (x, y) = rt.find(key).unwrap();
            rt.pointer_down(x, y);
            rt.pointer_up(x, y);
            rt.frame(0.1);
        };
        rt.state.word_draft.replace_text("two words");
        click(&mut rt, "protect-word");
        assert!(rx.try_recv().is_err());
        assert!(rt.state.word_status.contains("one English word"));
        rt.state.word_draft.replace_text(" FoRm ");
        click(&mut rt, "protect-word");
        assert!(matches!(rx.try_recv(), Ok(Request::ProtectedWords(words)) if words == ["FoRm"]));
        rt.state.saving_words = false;
        rt.state.protected_words = vec!["form".into(), "Zotero".into()];
        rt.state.word_draft.replace_text("FORM");
        click(&mut rt, "protect-word");
        assert!(rx.try_recv().is_err());
        assert!(rt.state.word_status.contains("already protected"));
        click(&mut rt, "remove-word-0");
        assert!(matches!(rx.try_recv(), Ok(Request::ProtectedWords(words)) if words == ["Zotero"]));
        rt.state.saving_words = false;
        click(&mut rt, "clear-words");
        assert!(rx.try_recv().is_err()); // Opening confirmation never deletes anything.
        click(&mut rt, "cancel-clear-words");
        assert!(rx.try_recv().is_err());
        click(&mut rt, "clear-words");
        click(&mut rt, "confirm-clear-words");
        assert!(matches!(rx.try_recv(), Ok(Request::ProtectedWords(words)) if words.is_empty()));
        assert!(!rt.state.enabled);
    }
}
