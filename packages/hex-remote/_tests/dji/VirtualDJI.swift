import Foundation
import RemoteCore

// All I/O in the replay target is local to one scenario process.
enum ReplayClock {
  static var now = 0
  static var timers: [(deadline: Int, wake: CheckedContinuation<Void, Never>)] = []

  static func sleep(for duration: Duration) async throws {
    let (seconds, fraction) = duration.components
    let deadline = now + Int(seconds * 1000 + fraction / 1_000_000_000_000_000)
    await withCheckedContinuation { timers.append((deadline, $0)) }
  }

  static func advance(to time: Int) async {
    // Drain the main queue after each wake, including any newly scheduled Hex command.
    repeat {
      await withCheckedContinuation { continuation in
        DispatchQueue.main.async { continuation.resume() }
      }
      guard let next = timers.map(\.deadline).min(), next <= time else { break }
      now = next
      let due = timers.filter { $0.deadline == next }
      timers.removeAll { $0.deadline == next }
      for timer in due { timer.wake.resume() }
    } while true
    now = time
  }
}

func uptimeMS() -> Int { ReplayClock.now }

struct Logger {
  let subsystem, category: String
  func notice(_ text: String) { print("\(uptimeMS()) \(category) \(text)") }
}

struct UserDefaults {
  static let standard = Self()
  func bool(forKey key: String) -> Bool { key == "controlHex" }
  func set(_ value: Bool, forKey key: String) {}
}

enum Cue { case listening, stopped, canStop, sendReady, returned, expired, unavailable }
actor CuePlayer { func replace(with cue: Cue?) {} }

struct InsertionTarget {
  let previousID: Int64
  static func latest() -> (id: Int64, words: Int)? { (0, 0) }
  var stillFocused: Bool { false }
  var inserted: Bool { false }
  func sendReturn() -> Bool { fatalError("Unexpected Return") }
}

final class HexControl {
  var mode = "hidden"
  func state() async -> HexState? {
    HexState(mode: mode, secure_input: false, pause_state: "running")
  }
  func request(_ command: String) async -> String? {
    print("\(uptimeMS()) Hex \(command)")
    switch (mode, command) {
    case ("hidden", "start"):
      mode = "listening"
      return "ok starting\n"
    case ("listening", "stop"):
      mode = "hidden"
      return "ok stopping\n"
    case ("listening", "cancel"):
      mode = "hidden"
      return "ok cancelling\n"
    default: return nil
    }
  }
}

let kAudioDeviceTransportTypeUSB = "coreaudio_device_type_usb"
struct Input {
  let label, transport: String
  var name: String { get throws { label } }
  var transportType: String { get throws { transport } }
}
final class AudioHardwareSystem {
  static let shared = AudioHardwareSystem()
  var selected: Input?
  var defaultInputDevice: Input? { get throws { selected } }
}

final class USB {
  enum State { case off, waiting, needsAccess, busy, live }
  static weak var current: USB?
  static var attached: Bool { current?.state == .live }
  var state = State.waiting
  var changed: () -> Void = {}
  var edge: (Bool, Int) -> Void = { _, _ in }
  var shutter = Shutter()
  init() { Self.current = self }
  func refresh(attached: Bool) {}

  func connect(_ present: Bool) {
    state = present ? .live : .waiting
    shutter = Shutter()
    changed()
  }

  func receive(_ bytes: [UInt8]) {
    guard state == .live, bytes.count == 3, bytes[0] == 6 else { return }
    // Apply makes before breaks: two consumer usages represent one shutter.
    for pressed in [true, false] {
      for bit in 0...1 where (bytes[1] & (1 << bit) != 0) == pressed {
        if let down = shutter.edge(page: 12, usage: UInt32(233 + bit), pressed: pressed) {
          edge(down, uptimeMS())
        }
      }
    }
  }
}

struct ReceiverSnapshot: Decodable {
  struct Audio: Decodable { let _name, coreaudio_device_transport: String }
  let audio: Audio
  let hid: [String: String]
}

@main struct VirtualDJI {
  static func main() async {
    do { try await run() } catch {
      FileHandle.standardError.write(Data("DJI replay failed: \(error)\n".utf8))
      exit(1)
    }
  }

  static func run() async throws {
    let args = CommandLine.arguments
    let remote = HexRemote()
    let snapshot = try JSONDecoder().decode(
      ReceiverSnapshot.self, from: Data(contentsOf: URL(fileURLWithPath: args[1])))
    guard snapshot.hid["VendorID"] == String(Shutter.vendor),
      snapshot.hid["ProductID"] == String(Shutter.product),
      snapshot.hid["ReportDescriptor"]?.hasPrefix("050c0901a10185061500250109e909ea") == true,
      let usb = USB.current
    else { throw ScenarioError.invalid("Unsupported HID collection") }
    let audio = AudioHardwareSystem.shared
    let input = Input(
      label: snapshot.audio._name, transport: snapshot.audio.coreaudio_device_transport)
    let script = try String(contentsOfFile: args[2], encoding: .utf8)
    var bluetooth = false
    for line in script.split(separator: "\n") where !line.hasPrefix("#") {
      let fields = line.split(separator: " ").map(String.init)
      let invalid = ScenarioError.invalid(String(line))
      guard fields.count >= 2, let time = Int(fields[0]), time >= uptimeMS() else { throw invalid }
      await ReplayClock.advance(to: time)
      var event = fields.dropFirst().joined(separator: " ")
      func bytes() throws -> [UInt8] {
        guard fields.count >= 3 else { throw invalid }
        return try fields.dropFirst(2).map {
          guard let byte = UInt8($0) else { throw invalid }
          return byte
        }
      }
      switch event {
      case "plug":
        usb.connect(true)
        audio.selected = input
      case "unplug":
        usb.connect(false)
        if audio.selected?.transport == kAudioDeviceTransportTypeUSB { audio.selected = nil }
      case "input none": audio.selected = nil
      case "input usb" where USB.attached: audio.selected = input
      case "input bluetooth" where bluetooth:
        audio.selected = Input(label: "DJI Mic Mini", transport: "Bluetooth")
      case "tx bluetooth": bluetooth = true
      case "tx receiver":
        bluetooth = false
        if audio.selected?.transport == "Bluetooth" { audio.selected = nil }
      case "cancel on": remote.spacedCancel = true
      case "cancel off": remote.spacedCancel = false
      // These physical controls have no verified consumer report. Never synthesize a tap.
      case "switch O", "switch L", "switch H", "power", "check": break
      case "link" where !bluetooth && !USB.attached: break
      case "link" where !bluetooth && USB.attached:
        usb.receive([6, 1, 0])
        await ReplayClock.advance(to: time + 3)
        usb.receive([6, 0, 0])
      case _ where bluetooth && (event == "link" || fields[1] == "spp" || fields[1] == "controls"):
        // Direct Bluetooth is SPP, not a USB volume event. Split mid-frame like RFCOMM.
        let data: Data
        if fields[1] == "controls" {
          data = try packets(bytes())
          event = "controls"
        } else {
          guard event == "link" || fields.count == 3 else { throw invalid }
          let levels = event == "link" ? "0100000" : fields[2]
          guard levels.allSatisfy({ $0 == "0" || $0 == "1" }) else { throw invalid }
          data = packets(levels.flatMap { report($0 == "1") })
        }
        var radio = Radio()
        var clicks = RadioClicks()
        var frames = 0
        for chunk in [data.prefix(73), data.dropFirst(73)] {
          radio.ingest(chunk, audio: { _, _ in frames += 1 }) { signal in
            if let action = clicks.consume(signal) { print("SPP \(action)") }
          }
        }
        print(
          "SPP reports=\(radio.validReports) frames=\(frames) interruptions=\(radio.interruptions)")
      case _ where fields[1] == "hid": try usb.receive(bytes())
      default: throw invalid
      }
      await ReplayClock.advance(to: uptimeMS())
      print(
        "\(uptimeMS()) \(event) | \(remote.receiver) | \(audio.selected?.label ?? "none") | taps=\(remote.pulse) \(remote.message)"
      )
    }
  }

  enum ScenarioError: Error { case invalid(String) }
}
