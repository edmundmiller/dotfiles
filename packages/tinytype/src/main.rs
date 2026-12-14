mod engine;
mod host;
mod onboarding;
mod settings;
#[cfg(target_os = "macos")]
mod status_item;
mod ui;
mod vocabulary;

use std::sync::{Arc, atomic::AtomicU64, mpsc::sync_channel};

fn main() {
    let spec = ui::app_spec();
    // Headless Rune scenes must never load a model, inspect another app, request
    // permissions, register a native shortcut, or create settings and logs.
    if rune::is_headless() {
        rune::run(spec);
        return;
    }
    // Kernel-held lock also covers direct CLI launches, not only LaunchServices.
    // Leave the empty file in place so another process cannot lock a new inode.
    let _instance = match std::fs::OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .open(std::env::temp_dir().join("dev.edmundmiller.tinytype.lock"))
    {
        Ok(file) if file.try_lock().is_ok() => file,
        _ => {
            eprintln!("TinyType is already running or cannot acquire its instance lock.");
            return;
        }
    };
    let (commands, requests) = sync_channel(8);
    let enabled = Arc::new(AtomicU64::new(0));
    let ui_commands = commands.clone();
    let ui_enabled = enabled.clone();
    let settings = settings::load();
    rune::orderly_exit();
    let app = rune::App::new(spec);
    let window = app.handle();
    let app = app
        .init(move || {
            let mut state = ui::Ui::new();
            state.settings = settings;
            #[cfg(target_os = "macos")]
            {
                state.setup = !onboarding::completed();
            }
            state.commands = Some(ui_commands);
            state.enabled_gate = Some(ui_enabled);
            state.start(window);
            state
        })
        .on_quit(|s, _| s.shutdown())
        .keep_running()
        .global_shortcut("cmd+alt+z", |s, _| s.send(host::Request::Undo))
        .global_shortcut("cmd+alt+period", |s, _| s.toggle_enabled());
    let handle = app.handle();
    #[cfg(target_os = "macos")]
    let app = {
        let menu_handle = handle.clone();
        app.on_ready(move |_| status_item::install(menu_handle.clone()))
    };
    let worker = std::thread::spawn(move || host::run(requests, enabled, handle, settings));
    app.run();
    let _ = commands.send(host::Request::Shutdown);
    let _ = worker.join();
}
