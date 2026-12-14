use serde_json::{Value, json};
use std::{
    cell::{Cell, RefCell},
    sync::mpsc,
    time::Duration,
};

pub(crate) mod settings {
    include!(concat!(env!("OUT_DIR"), "/settings.rs"));
}

pub(crate) mod onboarding {
    #[derive(Clone, Copy, PartialEq, Eq)]
    pub enum Step {
        Practice,
        Access,
    }

    #[cfg(target_os = "macos")]
    pub fn record_completion() {}
}

pub(crate) mod ui {
    #[derive(Default)]
    pub struct Draft {
        pub text: String,
    }
    impl Draft {
        pub fn replace_text(&mut self, s: &str) {
            self.text = s.into()
        }
    }
    #[derive(Default)]
    pub struct Ui {
        pub onboarding: Option<super::onboarding::Step>,
        pub enabled: bool,
        pub busy: bool,
        pub ready: bool,
        pub saving_words: bool,
        pub trusted: bool,
        pub apple_autocorrect: Option<bool>,
        pub protected_words: Vec<String>,
        pub corrections: usize,
        pub status: String,
        pub word_status: String,
        pub draft: Draft,
        pub word_draft: Draft,
        pub result: Option<(String, usize)>,
    }
}
mod rune {
    pub struct Tx;
    impl Tx {
        pub fn animated(&mut self) {}
    }
    pub struct AppHandle<T>(pub std::cell::RefCell<T>);
    impl<T> AppHandle<T> {
        pub fn update(&self, f: impl FnOnce(&mut T, &mut Tx)) {
            f(&mut self.0.borrow_mut(), &mut Tx)
        }
    }
}
// Cargo can run several scripts in parallel. Each host sees only its own ticks.
thread_local! {
    static NOW: Cell<Duration> = const { Cell::new(Duration::ZERO) };
}
struct Instant(Duration);
impl Instant {
    fn now() -> Self {
        Self(NOW.get())
    }
    fn elapsed(&self) -> Duration {
        NOW.get() - self.0
    }
}
enum Input<T> {
    Request(T),
    Tick(host::Snapshot),
}
struct Receiver<T> {
    script: RefCell<std::vec::IntoIter<Input<T>>>,
    snapshot: RefCell<Value>,
    edits: RefCell<Vec<Value>>,
}
impl<T> Receiver<T> {
    fn request(&self, r: Value) -> Result<Value, String> {
        Ok(match r["op"].as_str().unwrap() {
            "status" => json!({"trusted":true}),
            "snapshot" => json!({"snapshot": *self.snapshot.borrow()}),
            "replace" => {
                self.edits.borrow_mut().push(r);
                json!({"applied":false})
            }
            "clear" => json!({}),
            _ => unreachable!(),
        })
    }
    fn recv_timeout(&self, interval: Duration) -> Result<T, mpsc::RecvTimeoutError> {
        match self.script.borrow_mut().next() {
            Some(Input::Request(request)) => Ok(request),
            Some(Input::Tick(field)) => {
                self.snapshot.replace(json!(field));
                NOW.set(NOW.get() + interval);
                Err(mpsc::RecvTimeoutError::Timeout)
            }
            None => Err(mpsc::RecvTimeoutError::Disconnected),
        }
    }
}
#[allow(dead_code)]
mod host {
    use super::{Instant, rune, ui};
    type Receiver<'a, T> = &'a super::Receiver<T>;

    pub(super) fn drive(script: Vec<super::Input<Request>>) -> Result<Vec<Value>, String> {
        let handle = rune::AppHandle(std::cell::RefCell::new(ui::Ui::default()));
        let requests = super::Receiver {
            script: script.into_iter().into(),
            snapshot: Default::default(),
            edits: Default::default(),
        };
        work(&requests, Arc::new(AtomicU64::new(1)), &handle, Settings::default())?;
        Ok(requests.edits.into_inner())
    }

    include!(concat!(env!("OUT_DIR"), "/host.rs"));
}

pub fn preview(text: String) -> Result<Vec<Value>, String> {
    host::drive(vec![Input::Request(host::Request::Check(text))])
}

pub fn live(steps: &[(&str, usize)]) -> Vec<Value> {
    let mut field = host::Snapshot {
        token: 1,
        pid: 42,
        bundle: "editor".into(),
        text: String::new(),
        caret: 0,
    };
    let mut script = vec![Input::Tick(field.clone())];
    for &(text, ticks) in steps {
        field.text.push_str(text);
        field.caret = field.text.encode_utf16().count();
        script.extend((0..ticks).map(|_| Input::Tick(field.clone())));
    }
    host::drive(script).expect("live host stopped")
}
