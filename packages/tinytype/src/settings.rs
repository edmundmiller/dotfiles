//! Saved correction preferences. Native editing still enforces its hard safety ceiling.
use serde::{Deserialize, Serialize};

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
        Self {
            pause_ms: 500,
            word_limit: 4,
            fixes_per_pause: 1,
            edit_units: 20,
            passive_hints: false,
        }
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
            .unwrap_or_default()
            .bounded();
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
        unsafe {
            NSUserDefaults::standardUserDefaults().setObject_forKey(
                Some(&NSString::from_str(&value)),
                &NSString::from_str("TinyTypeCorrectionSettings"),
            );
        }
    }
    #[cfg(not(target_os = "macos"))]
    let _ = settings;
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn saved_settings_round_trip_and_stay_bounded() {
        let custom = Settings {
            pause_ms: 900,
            word_limit: 8,
            fixes_per_pause: 3,
            edit_units: 15,
            passive_hints: true,
        };
        let saved = serde_json::to_string(&custom).unwrap();
        assert_eq!(
            serde_json::from_str::<Settings>(&saved).unwrap().bounded(),
            custom
        );
        assert_eq!(
            serde_json::from_str::<Settings>("{}").unwrap(),
            Settings::default()
        );
        let low: Settings = serde_json::from_str(
            r#"{"pause_ms":0,"word_limit":0,"fixes_per_pause":0,"edit_units":0}"#,
        )
        .unwrap();
        assert_eq!(
            low.bounded(),
            Settings {
                pause_ms: 250,
                word_limit: 1,
                fixes_per_pause: 1,
                edit_units: 1,
                passive_hints: false
            }
        );
        let high: Settings = serde_json::from_str(
            r#"{"pause_ms":9999,"word_limit":99,"fixes_per_pause":99,"edit_units":99}"#,
        )
        .unwrap();
        assert_eq!(
            high.bounded(),
            Settings {
                pause_ms: 2000,
                word_limit: 12,
                fixes_per_pause: 3,
                edit_units: 20,
                passive_hints: false
            }
        );
    }
}
