//! Saved correction preferences. Native editing still enforces its hard safety ceiling.
use rune::{El, col, el, row, text};
use rune_kit::{Button, ButtonVariant, Kit};
use serde::{Deserialize, Serialize};

use crate::ui::Ui;

#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq, Serialize)]
#[serde(default)]
pub struct Settings {
    pub pause_ms: u64,
    pub word_limit: usize,
    pub fixes_per_pause: usize,
    pub edit_units: usize,
    pub passive_hints: bool,
}

impl Default for Settings {
    fn default() -> Self {
        Self { pause_ms: 500, word_limit: 4, fixes_per_pause: 1, edit_units: 20, passive_hints: false }
    }
}

impl Settings {
    pub fn bounded(self) -> Self {
        Self {
            pause_ms: self.pause_ms.clamp(250, 2000),
            word_limit: self.word_limit.clamp(1, 12),
            fixes_per_pause: self.fixes_per_pause.clamp(1, 3),
            edit_units: self.edit_units.clamp(1, 20),
            passive_hints: self.passive_hints,
        }
    }
}

pub fn load() -> Settings {
    #[cfg(target_os = "macos")]
    {
        use objc2_foundation::{NSString, NSUserDefaults};
        return NSUserDefaults::standardUserDefaults()
            .stringForKey(&NSString::from_str("TinyTypeCorrectionSettings"))
            .and_then(|value| serde_json::from_str::<Settings>(&value.to_string()).ok())
            .unwrap_or_default().bounded();
    }
    #[cfg(not(target_os = "macos"))]
    Settings::default()
}

pub fn save(settings: Settings) {
    #[cfg(target_os = "macos")]
    {
        use objc2_foundation::{NSString, NSUserDefaults};
        let value = serde_json::to_string(&settings.bounded()).expect("typing settings serialize");
        // SAFETY: The value is an NSString, a supported preferences property-list type.
        unsafe { NSUserDefaults::standardUserDefaults().setObject_forKey(
            Some(&NSString::from_str(&value)), &NSString::from_str("TinyTypeCorrectionSettings")); }
    }
    #[cfg(not(target_os = "macos"))]
    let _ = settings;
}

pub fn view(s: &Ui, k: &Kit) -> El {
    let current = s.settings;
    let options = |key: &str, title: &str, choices: &[(&str, Settings)]| {
        col().gap(8.0).w_full()
            .child(text(title).font(k.ty.ui).color(k.c.text_base))
            .child(row().gap(8.0).children(choices.iter().enumerate().map(|(i, &(label, choice))| {
                Button::new(label)
                    .variant(if current == choice { ButtonVariant::Contrast } else { ButtonVariant::Neutral })
                    .on_press(move |s: &mut Ui| s.configure(choice))
                    .build(k).key(format!("{key}-{i}"))
                    .label(format!("{title}: {label}{}", if current == choice { ", selected" } else { "" }))
            })))
    };
    col().gap(14.0).w_full()
        .child(row().w_full().center_y()
            .child(text("Live typing settings").font(k.ty.ui).color(k.c.text_base))
            .child(el().grow(1.0))
            .child(Button::new(if s.settings_open { "Back" } else { "Adjust" })
                .variant(ButtonVariant::Ghost)
                .on_press_tx(|s: &mut Ui, tx| { tx.instant(); s.settings_open = !s.settings_open; })
                .build(k).key("typing-settings")
                .label(if s.settings_open { "Back to TinyType" } else { "Adjust live typing settings" })))
        .child(text(format!("{} ms pause · Last {} words · {} fix{} per pause",
            current.pause_ms, current.word_limit, current.fixes_per_pause,
            if current.fixes_per_pause == 1 { "" } else { "es" }))
            .font(k.ty.small).color(k.c.text_muted).wrap().w_full())
        .children(s.settings_open.then(|| col().gap(18.0).w_full()
            .child(options("pause", "Typing pause", &[
                ("250 ms", Settings { pause_ms: 250, ..current }),
                ("500 ms", Settings { pause_ms: 500, ..current }),
                ("900 ms", Settings { pause_ms: 900, ..current }),
            ]))
            .child(options("words", "Completed words to check", &[
                ("2 words", Settings { word_limit: 2, ..current }),
                ("4 words", Settings { word_limit: 4, ..current }),
                ("8 words", Settings { word_limit: 8, ..current }),
            ]))
            .child(options("fixes", "Corrections per pause", &[
                ("1 fix", Settings { fixes_per_pause: 1, ..current }),
                ("2 fixes", Settings { fixes_per_pause: 2, ..current }),
                ("3 fixes", Settings { fixes_per_pause: 3, ..current }),
            ]))
            .child(options("units", "Maximum edit span, including the tail to the caret", &[
                ("10 units", Settings { edit_units: 10, ..current }),
                ("15 units", Settings { edit_units: 15, ..current }),
                ("20 units", Settings { edit_units: 20, ..current }),
            ]))
            .child(options("passive", "Underline passive voice", &[
                ("Off", Settings { passive_hints: false, ..current }),
                ("On", Settings { passive_hints: true, ..current }),
            ]))
            .child(text("UTF-16 units. The 20-unit native ceiling cannot be raised. Multiple fixes are checked separately; Undo restores only the last one. Changing settings pauses correction and clears its undo.")
                .font(k.ty.small).color(k.c.text_muted).wrap().w_full())
            .child(Button::new("Restore defaults").variant(ButtonVariant::Ghost)
                .on_press(|s: &mut Ui| s.configure(Settings::default()))
                .build(k).key("typing-defaults"))))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn saved_settings_round_trip_and_stay_bounded() {
        let custom = Settings { pause_ms: 900, word_limit: 8, fixes_per_pause: 3, edit_units: 15, passive_hints: true };
        let saved = serde_json::to_string(&custom).unwrap();
        assert_eq!(serde_json::from_str::<Settings>(&saved).unwrap().bounded(), custom);
        assert_eq!(serde_json::from_str::<Settings>("{}").unwrap(), Settings::default());
        let low: Settings = serde_json::from_str(r#"{"pause_ms":0,"word_limit":0,"fixes_per_pause":0,"edit_units":0}"#).unwrap();
        assert_eq!(low.bounded(), Settings { pause_ms: 250, word_limit: 1, fixes_per_pause: 1, edit_units: 1, passive_hints: false });
        let high: Settings = serde_json::from_str(r#"{"pause_ms":9999,"word_limit":99,"fixes_per_pause":99,"edit_units":99}"#).unwrap();
        assert_eq!(high.bounded(), Settings { pause_ms: 2000, word_limit: 12, fixes_per_pause: 3, edit_units: 20, passive_hints: false });
    }
}
