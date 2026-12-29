import AppKit
import CoreAudio
import SQLite3

nonisolated func uptimeMS() -> Int { Int(ProcessInfo.processInfo.systemUptime * 1000) }

nonisolated struct HexState: Decodable {
  let mode: String
  let secure_input: Bool
  let pause_state: String
  var available: Bool { !secure_input && pause_state == "running" }
}

// Keep socket waits off the HID run loop. Never retry a command on an ambiguous response.
actor HexControl {
  func request(_ command: String) -> String? {
    let client = Process()
    let input = Pipe()
    let output = Pipe()
    client.executableURL = URL(filePath: "/usr/bin/nc")
    client.arguments = ["-U", "-w", "1", NSHomeDirectory() + "/.blood-hex/ctl.sock"]
    client.standardInput = input
    client.standardOutput = output
    client.standardError = FileHandle.nullDevice
    do {
      try input.fileHandleForWriting.write(contentsOf: Data((command + "\n").utf8))
      try input.fileHandleForWriting.close()
      try client.run()
      let data = try output.fileHandleForReading.readToEnd()
      client.waitUntilExit()
      guard client.terminationStatus == 0, let data else { return nil }
      return String(decoding: data, as: UTF8.self)
    } catch { return nil }
  }

  func state() -> HexState? {
    guard let reply = request("state --json") else { return nil }
    return try? JSONDecoder().decode(HexState.self, from: Data(reply.utf8))
  }
}

nonisolated enum MicAction: Equatable {
  case start, stop, cancel, send, ignore
  static let cancelWindowMS = 500...3500

  static func press(mode: String, sinceStart: Int?, spacedCancel: Bool, sendRemaining: Int?) -> Self
  {
    if let sendRemaining { return mode == "hidden" && sendRemaining > 0 ? .send : .ignore }
    if let sinceStart {
      guard mode == "listening", sinceStart >= cancelWindowMS.lowerBound else { return .ignore }
      return spacedCancel && cancelWindowMS.contains(sinceStart) ? .cancel : .stop
    }
    return mode == "hidden" ? .start : .ignore
  }
}

// Capture only for opt-in Return. Never copy the field or transcript to a log or clipboard.
struct InsertionTarget {
  let pid: pid_t
  let bundle: String
  let field: AXUIElement
  let original: String
  let selection: NSRange
  let previousID: Int64

  private static func attribute(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success else {
      return nil
    }
    return value
  }

  private static func focusedField(_ pid: pid_t) -> AXUIElement? {
    guard let field = attribute(AXUIElementCreateApplication(pid), kAXFocusedUIElementAttribute),
      CFGetTypeID(field) == AXUIElementGetTypeID()
    else { return nil }
    return (field as! AXUIElement)
  }

  static func latest(after id: Int64 = .max) -> (
    id: Int64, bundle: String, text: String, words: Int
  )? {
    var db: OpaquePointer?
    var query: OpaquePointer?
    defer {
      sqlite3_finalize(query)
      sqlite3_close(db)
    }
    let sql =
      "SELECT id, app_bundle, CASE WHEN id > ? THEN final_text ELSE '' END, word_count FROM transcripts ORDER BY id DESC LIMIT 1"
    guard
      sqlite3_open_v2(
        NSHomeDirectory() + "/.blood-hex/history.sqlite", &db, SQLITE_OPEN_READONLY, nil)
        == SQLITE_OK,
      sqlite3_prepare_v2(db, sql, -1, &query, nil) == SQLITE_OK,
      sqlite3_bind_int64(query, 1, id) == SQLITE_OK
    else { return nil }
    switch sqlite3_step(query) {
    case SQLITE_DONE: return (0, "", "", 0)
    case SQLITE_ROW:
      guard let app = sqlite3_column_text(query, 1), let text = sqlite3_column_text(query, 2) else {
        return nil
      }
      return (
        sqlite3_column_int64(query, 0), String(cString: app), String(cString: text),
        Int(sqlite3_column_int64(query, 3))
      )
    default: return nil
    }
  }

  init?(previousID: Int64) {
    guard AXIsProcessTrusted(), let app = NSWorkspace.shared.frontmostApplication,
      let bundle = app.bundleIdentifier, let field = Self.focusedField(app.processIdentifier),
      let role = Self.attribute(field, kAXRoleAttribute) as? String,
      [kAXTextFieldRole, kAXTextAreaRole].contains(role),
      Self.attribute(field, kAXSubroleAttribute) as? String != kAXSecureTextFieldSubrole,
      let original = Self.attribute(field, kAXValueAttribute) as? String,
      let range = Self.attribute(field, kAXSelectedTextRangeAttribute),
      CFGetTypeID(range) == AXValueGetTypeID()
    else { return nil }
    var selected = CFRange()
    guard AXValueGetValue(range as! AXValue, .cfRange, &selected) else { return nil }
    self.pid = app.processIdentifier
    self.bundle = bundle
    self.field = field
    self.original = original
    self.selection = NSRange(location: selected.location, length: selected.length)
    self.previousID = previousID
  }

  nonisolated static func matches(
    before: String, selection: NSRange, after: String, transcript: String
  ) -> Bool {
    guard before != after, !transcript.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
      let range = Range(selection, in: before)
    else { return false }
    return before.replacingCharacters(in: range, with: transcript) == after
  }

  var stillFocused: Bool {
    NSWorkspace.shared.frontmostApplication?.processIdentifier == pid
      && Self.focusedField(pid) == field
  }

  var inserted: Bool {
    guard stillFocused, let row = Self.latest(after: previousID), row.id > previousID,
      row.words > 0, row.bundle == bundle,
      let value = Self.attribute(field, kAXValueAttribute) as? String
    else { return false }
    return Self.matches(before: original, selection: selection, after: value, transcript: row.text)
  }

  func sendReturn() -> Bool {
    guard AXIsProcessTrusted(), CGPreflightPostEventAccess(), inserted,
      let down = CGEvent(keyboardEventSource: nil, virtualKey: 36, keyDown: true),
      let up = CGEvent(keyboardEventSource: nil, virtualKey: 36, keyDown: false)
    else { return false }
    down.flags = []
    up.flags = []
    down.postToPid(pid)
    up.postToPid(pid)
    return true
  }
}
