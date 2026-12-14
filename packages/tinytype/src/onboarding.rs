//! A real, permission-free trial before opting into correction in other apps.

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
