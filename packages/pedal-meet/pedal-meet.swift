import AppKit
import CoreGraphics
import Foundation

// F13 (the foot pedal) owner on macOS. In a Google Meet call in Chrome or Helium, each
// press toggles Meet's own mute with Command-D. Otherwise pressing starts Hex
// dictation and releasing stops it, as Hex's own F13 hold binding did.

let f13: Int64 = 105
let dKey: CGKeyCode = 2
let browserIDs = ["com.google.Chrome", "net.imput.helium"]
let hexPath = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "/run/current-system/sw/bin/hex"

// Meeting rooms only, not the landing page: meet.google.com/abc-defg-hij.
func isMeetCall(_ url: String) -> Bool {
    url.range(of: #"^https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}([/?#].*)?$"#, options: .regularExpression) != nil
}

func log(_ message: String) {
    FileHandle.standardError.write(Data("\(Date()) pedal-meet: \(message)\n".utf8))
}

@discardableResult
func appleScript(_ source: String) -> NSAppleEventDescriptor? {
    var error: NSDictionary?
    let result = NSAppleScript(source: source)?.executeAndReturnError(&error)
    if let error {
        log("AppleScript failed: \(error)")
        return nil
    }
    return result
}

/// The browser, window id and tab index of the first Meet call. Window indexes
/// shift as windows (such as Meet's picture-in-picture) come and go; ids don't.
func findMeetTab() -> (browser: String, window: Int, tab: Int)? {
    for browser in browserIDs {
        guard NSRunningApplication.runningApplications(withBundleIdentifier: browser).first != nil,
              let result = appleScript("tell application id \"\(browser)\" to get {id of windows, URL of tabs of windows}"),
              let ids = result.atIndex(1), let windows = result.atIndex(2)
        else { continue }
        for w in 0..<windows.numberOfItems {
            guard let tabs = windows.atIndex(w + 1), let id = ids.atIndex(w + 1)?.int32Value else { continue }
            for t in 0..<tabs.numberOfItems where isMeetCall(tabs.atIndex(t + 1)?.stringValue ?? "") {
                return (browser, Int(id), t + 1)
            }
        }
    }
    return nil
}

func postCommandD() {
    let source = CGEventSource(stateID: .hidSystemState)
    for down in [true, false] {
        let event = CGEvent(keyboardEventSource: source, virtualKey: dKey, keyDown: down)
        event?.flags = .maskCommand
        event?.post(tap: .cghidEventTap)
    }
}

func isBrowserApplication(_ applicationID: String, browser: String) -> Bool {
    applicationID == browser || (browser == "com.google.Chrome" && applicationID.hasPrefix("com.google.Chrome.app."))
}

func waitFrontmost(_ bundleID: String, timeout: TimeInterval = 1) -> Bool {
    let deadline = Date().addingTimeInterval(timeout)
    while Date() < deadline {
        if let frontmost = NSWorkspace.shared.frontmostApplication?.bundleIdentifier,
           isBrowserApplication(frontmost, browser: bundleID) { return true }
        RunLoop.current.run(until: Date().addingTimeInterval(0.02))
    }
    return false
}

/// Focus the Meet tab, send Command-D, then put the previous tab and app back.
func toggleMeetMute(browser: String, window: Int, tab: Int) {
    let previousApp = NSWorkspace.shared.frontmostApplication
    guard let previousTab = appleScript("""
        tell application id "\(browser)"
            set meetWindow to window id \(window)
            set previousTab to active tab index of meetWindow
            set active tab index of meetWindow to \(tab)
            set index of meetWindow to 1
            activate
            return previousTab
        end tell
        """)?.int32Value else { return log("Could not select the Meet tab; not sending Command-D") }
    // Chrome's installed Meet app has its own bundle id but shares Chrome's windows.
    // Never send Command-D to another browser or app: it bookmarks or duplicates.
    guard waitFrontmost(browser) else { return log("\(browser) did not come forward; not sending Command-D") }
    RunLoop.current.run(until: Date().addingTimeInterval(0.08))
    postCommandD()
    RunLoop.current.run(until: Date().addingTimeInterval(0.08))
    if previousTab != Int32(tab) {
        appleScript("tell application id \"\(browser)\" to set active tab index of window id \(window) to \(previousTab)")
    }
    if let previousApp, previousApp.bundleIdentifier != browser { previousApp.activate() }
    log("toggled Meet mute")
}

func hex(_ action: String) {
    let process = Process()
    process.executableURL = URL(fileURLWithPath: hexPath)
    process.arguments = ["dictation", action]
    do { try process.run() } catch { log("hex dictation \(action) failed: \(error)") }
}

var dictating = false

func pedalDown() {
    if let meet = findMeetTab() {
        toggleMeetMute(browser: meet.browser, window: meet.window, tab: meet.tab)
    } else {
        hex("start")
        dictating = true
    }
}

func pedalUp() {
    guard dictating else { return }
    dictating = false
    hex("stop")
}

@main
enum PedalMeet {
    static var tap: CFMachPort?

    static func main() {
        if CommandLine.arguments.contains("--self-test") { return selfTest() }
        // Listening needs Input Monitoring; posting Command-D needs Accessibility.
        if !CGPreflightListenEventAccess() { _ = CGRequestListenEventAccess() }
        let axOptions = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary
        if !AXIsProcessTrustedWithOptions(axOptions) { log("Accessibility not granted yet; Meet toggles will fail") }

        let mask = (1 << CGEventType.keyDown.rawValue) | (1 << CGEventType.keyUp.rawValue)
        guard let tap = CGEvent.tapCreate(
            tap: .cgSessionEventTap, place: .headInsertEventTap, options: .listenOnly,
            eventsOfInterest: CGEventMask(mask),
            callback: { _, type, event, _ in
                if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
                    if let tap = PedalMeet.tap { CGEvent.tapEnable(tap: tap, enable: true) }
                    log("event tap re-enabled after \(type.rawValue)")
                } else if event.getIntegerValueField(.keyboardEventKeycode) == f13,
                          event.getIntegerValueField(.keyboardEventAutorepeat) == 0 {
                    // Work leaves the tap callback so the tap never times out.
                    DispatchQueue.main.async { type == .keyDown ? pedalDown() : pedalUp() }
                }
                return Unmanaged.passUnretained(event)
            },
            userInfo: nil
        ) else {
            log("cannot create the F13 event tap: grant Input Monitoring to this binary, then restart the agent")
            exit(1)
        }
        PedalMeet.tap = tap
        CFRunLoopAddSource(CFRunLoopGetMain(), CFMachPortCreateRunLoopSource(nil, tap, 0), .commonModes)
        CGEvent.tapEnable(tap: tap, enable: true)
        log("listening for F13; hex at \(hexPath)")
        CFRunLoopRun()
    }

    static func selfTest() {
        let cases: [(String, Bool)] = [
            ("https://meet.google.com/abc-defg-hij", true),
            ("https://meet.google.com/abc-defg-hij?authuser=1", true),
            ("https://meet.google.com/", false),
            ("https://meet.google.com/landing", false),
            ("https://meet.google.com.evil.example/abc-defg-hij", false),
            ("https://example.com/?u=https://meet.google.com/abc-defg-hij", false),
        ]
        for (url, expected) in cases where isMeetCall(url) != expected {
            print("FAIL \(url): expected \(expected)"); exit(1)
        }
        let applications: [(String, String, Bool)] = [
            ("com.google.Chrome", "com.google.Chrome", true),
            ("com.google.Chrome.app.kjgfgldnnfoeklkmfkjfagphfepbbdan", "com.google.Chrome", true),
            ("net.imput.helium", "net.imput.helium", true),
            ("net.imput.helium", "com.google.Chrome", false),
            ("com.google.Chrome", "net.imput.helium", false),
            ("com.google.Chrome.app.kjgfgldnnfoeklkmfkjfagphfepbbdan", "net.imput.helium", false),
            ("com.google.ChromeOther", "com.google.Chrome", false),
        ]
        for (application, browser, expected) in applications where isBrowserApplication(application, browser: browser) != expected {
            print("FAIL \(application) as \(browser): expected \(expected)"); exit(1)
        }
        print("ok")
    }
}
