import AVFAudio
import CoreAudio
import OSLog
import RemoteCore
import SwiftUI

typealias ViewState<Value> = SwiftUI.State<Value>

nonisolated enum Cue: String, Sendable {
  case listening, stopped, canStop, sendReady, returned, expired, unavailable

  // Mono PCM, 24 kHz. Fade both ends of each chirp to avoid clicks.
  var sound: Data {
    let (from, to, ms): (Double, Double, Int) =
      switch self {
      case .listening: (480, 810, 90)
      case .stopped: (810, 480, 90)
      case .canStop: (660, 660, 45)
      case .sendReady: (990, 990, 55)
      case .returned: (760, 760, 55)
      case .expired: (340, 250, 110)
      case .unavailable: (520, 140, 180)
      }
    let frames = ms * 24
    let count = self == .sendReady ? frames * 2 + 24 * 50 : frames
    var data = Data("RIFF".utf8)
    func append<T: FixedWidthInteger>(_ value: T) {
      withUnsafeBytes(of: value.littleEndian) { data.append(contentsOf: $0) }
    }
    append(UInt32(36 + count * 2))
    data.append(contentsOf: "WAVEfmt ".utf8)
    append(UInt32(16))
    append(UInt16(1))  // PCM
    append(UInt16(1))  // channels
    append(UInt32(24000))
    append(UInt32(48000))
    append(UInt16(2))
    append(UInt16(16))
    data.append(contentsOf: "data".utf8)
    append(UInt32(count * 2))
    for i in 0..<count {
      let n = i % (frames + 24 * 50)
      let phase = Double(n) / Double(frames)
      let frequency = from + (to - from) * phase / 2
      let envelope = n < frames ? sin(.pi * phase) : 0
      append(Int16(32767 * envelope * sin(2 * .pi * frequency * Double(n) / 24000)))
    }
    return data
  }
}

// Audio setup can block on the device. Keep it off the HID run loop.
private actor CuePlayer {
  private var player: AVAudioPlayer?

  func replace(with cue: Cue?) {
    guard !Task.isCancelled else { return }
    player?.stop()
    player = nil
    guard let cue else { return }
    do {
      guard let device = try AudioHardwareSystem.shared.defaultOutputDevice else { return }
      let uid = try device.uid
      let identity = try "\(device.manufacturer) \(device.name) \(uid)".lowercased()
      guard !identity.contains("dji"), !identity.contains("wireless mic rx") else { return }
      let sound = try AVAudioPlayer(data: cue.sound)
      sound.currentDevice = uid
      sound.volume = cue == .expired ? 0.07 : 0.12
      guard sound.prepareToPlay(), sound.currentDevice == uid, !Task.isCancelled else { return }
      player = sound
      if !sound.play() { Logger().error("Could not play \(cue.rawValue, privacy: .public)") }
    } catch { Logger().error("Audio feedback unavailable: \(error)") }
  }
}

@Observable final class HexRemote {
  private let player = CuePlayer()
  @ObservationIgnored private var playback: Task<Void, Never>?
  private var hexSoundsOff = false
  private let usb = USB()
  private let hex = HexControl()
  private var target: InsertionTarget?
  private var working = false
  private var down: Int?
  private var started: Int?
  private var sendUntil: Int?
  private let log = Logger(subsystem: "dev.edmundmiller.hex-remote", category: "Gesture")
  private var session = 0
  var receiver = "Checking receiver…"
  var needsAccess = false
  var message = "Ready"
  var pulse = 0
  var gap: Int?
  var practicing = false
  var spacedCancel = UserDefaults.standard.bool(forKey: "spacedCancel") {
    didSet { UserDefaults.standard.set(spacedCancel, forKey: "spacedCancel") }
  }
  var allowSend = UserDefaults.standard.bool(forKey: "allowSend") {
    didSet { UserDefaults.standard.set(allowSend, forKey: "allowSend") }
  }
  var audibleFeedback = UserDefaults.standard.bool(forKey: "audibleFeedback") {
    didSet {
      UserDefaults.standard.set(audibleFeedback, forKey: "audibleFeedback")
      if !audibleFeedback { play(nil) }
    }
  }
  var recording: Bool { started != nil }
  var armed: Bool { sendUntil != nil }
  var busy: Bool { working || recording || armed }
  var active = UserDefaults.standard.bool(forKey: "controlHex") {
    didSet { UserDefaults.standard.set(active, forKey: "controlHex") }
  }

  init() {
    usb.changed = { [weak self] in self?.receiverChanged() }
    usb.edge = { [weak self] pressed, time in
      guard let self else { return }
      if pressed {
        self.down = time
        return
      }
      defer { self.down = nil }
      guard let down = self.down, (0..<700).contains(time - down), abs(uptimeMS() - time) < 200
      else { return }
      self.press(at: down)
    }
    Task { [weak self] in
      while let self {
        self.usb.refresh(attached: USB.attached)
        self.receiverChanged()
        try? await Task.sleep(for: .seconds(2))
      }
    }
  }

  private func receiverChanged() {
    needsAccess = usb.state == .needsAccess
    switch usb.state {
    case .off, .waiting: receiver = "Connect one DJI USB receiver"
    case .needsAccess: receiver = "Allow Input Monitoring for Hex Remote"
    case .busy: receiver = "Receiver busy · Quit other mic remotes"
    case .live: receiver = "Wireless Mic Rx · USB"
    }
    if usb.state != .live && !practicing {
      down = nil
      if armed { reset("Send expired", cue: .expired) }
      if recording && !working { cancelRecording() }
    }
  }

  private func play(_ cue: Cue?) {
    if cue != nil && !audibleFeedback { return }
    playback?.cancel()
    playback = Task { [player] in await player.replace(with: cue) }
  }

  private func reset(_ text: String, cue: Cue? = nil) {
    session += 1
    started = nil
    sendUntil = nil
    target = nil
    down = nil
    working = false
    message = text
    if let cue { play(cue) }
  }

  func practice(_ enabled: Bool) {
    guard practicing || !busy else { return }
    play(nil)
    practicing = enabled
    gap = nil
    pulse = 0
    reset(enabled ? "Press the mic to start" : "Ready")
  }

  func cancelRecording() {
    guard recording, !working else { return }
    if practicing {
      reset("Cancelled", cue: .expired)
      return
    }
    working = true
    Task {
      guard await hex.state()?.mode == "listening" else {
        reset("Recording ended", cue: .unavailable)
        return
      }
      let reply = await hex.request("cancel")
      let confirmed = reply == "ok cancelling\n"
      log.notice("Hex accepted cancel: \(confirmed)")
      reset(
        confirmed ? "Cancelled" : "Check Hex · Cancel not confirmed",
        cue: confirmed ? (hexSoundsOff ? .expired : nil) : .unavailable)
    }
  }

  func press(at time: Int) {
    pulse += 1
    guard !working else { return }
    if let end = sendUntil, time >= end { reset("Ready", cue: .expired) }
    guard practicing || (active && usb.state == .live) else { return }
    working = true
    let token = session
    Task {
      guard token == session else { return }
      defer { if token == session { working = false } }
      let mode: String
      if practicing {
        mode = recording ? "listening" : "hidden"
      } else {
        guard let state = await hex.state() else {
          guard token == session else { return }
          message = "Open Hex"
          play(.unavailable)
          return
        }
        guard token == session, active, usb.state == .live, uptimeMS() - time < 900 else { return }
        guard state.available else {
          if recording {
            working = false
            cancelRecording()
          } else {
            reset("Hex paused or secure input active", cue: .unavailable)
          }
          return
        }
        mode = state.mode
      }
      let elapsed = started.map { time - $0 }
      let action = MicAction.press(
        mode: mode, sinceStart: elapsed,
        spacedCancel: spacedCancel, sendRemaining: sendUntil.map { $0 - uptimeMS() })
      if let elapsed {
        gap = elapsed
        if !practicing {
          log.notice(
            "Second press: \(elapsed) ms, action: \(String(describing: action), privacy: .public)")
        }
      }
      switch action {
      case .ignore:
        if recording && mode != "listening" {
          reset("Recording ended", cue: .unavailable)
        } else if !recording {
          reset("Hex is busy", cue: .unavailable)
        }
      case .start:
        if !practicing {
          guard let device = try? AudioHardwareSystem.shared.defaultInputDevice,
            (try? device.name) == "Wireless Mic Rx",
            (try? device.transportType) == kAudioDeviceTransportTypeUSB
          else {
            message = "Select Wireless Mic Rx in Sound → Input"
            play(.unavailable)
            return
          }
          guard await hex.request("start") == "ok starting\n" else {
            message = "Check Hex · Start not confirmed"
            play(.unavailable)
            return
          }
        }
        gap = nil
        started = time
        message = "Recording"
        hexSoundsOff = false
        if practicing { play(.listening) } else { monitorRecording(token) }
        if spacedCancel {
          Task {
            let remaining = time + MicAction.cancelWindowMS.upperBound + 1 - uptimeMS()
            try? await Task.sleep(for: .milliseconds(max(0, remaining)))
            guard token == session, started == time, !working, down == nil, spacedCancel else {
              return
            }
            if !practicing {
              guard let state = await hex.state(), state.available, state.mode == "listening",
                token == session, started == time, !working, down == nil, usb.state == .live
              else { return }
            }
            play(.canStop)
          }
        }
      case .cancel:
        working = false
        cancelRecording()
      case .stop:
        let previousID = practicing ? nil : InsertionTarget.latest()?.id
        if !practicing {
          target = allowSend ? previousID.flatMap { InsertionTarget(previousID: $0) } : nil
          guard await hex.request("stop") == "ok stopping\n" else {
            reset("Check Hex · Stop not confirmed", cue: .unavailable)
            return
          }
        }
        started = nil
        message = "Transcribing…"
        if practicing || hexSoundsOff { play(.stopped) }
        if practicing {
          try? await Task.sleep(for: .milliseconds(700))
        } else {
          let deadline = uptimeMS() + 12000
          while true {
            try? await Task.sleep(for: .milliseconds(150))
            guard uptimeMS() < deadline else {
              reset("Insertion unconfirmed · Send off", cue: .unavailable)
              return
            }
            guard token == session, let state = await hex.state(), state.available,
              state.mode != "error"
            else {
              reset("Send unavailable", cue: .unavailable)
              return
            }
            if target?.stillFocused == false { target = nil }
            guard state.mode == "hidden" else { continue }
            // Hex saves nonempty dictation before hiding. Missing history isn't proof of silence.
            guard let previousID, let latest = InsertionTarget.latest(), latest.id >= previousID
            else {
              reset("History unavailable · Send off", cue: .unavailable)
              return
            }
            if latest.id == previousID || latest.words == 0 {
              log.notice("No new words in Hex history · Send off")
              reset("No transcript · Ready", cue: .expired)
              return
            }
            if target == nil || target?.inserted == true { break }
          }
        }
        guard token == session else { return }
        guard practicing || (allowSend && usb.state == .live && target?.inserted == true) else {
          reset(
            allowSend ? "Insertion unconfirmed · Send off" : "Ready",
            cue: allowSend ? .unavailable : nil)
          return
        }
        sendUntil = uptimeMS() + 3000
        message = "Press to send"
        if !practicing { play(.sendReady) }
        Task {
          while session == token, let end = sendUntil {
            if uptimeMS() >= end || target?.stillFocused == false {
              reset("Ready", cue: .expired)
              return
            }
            try? await Task.sleep(for: .milliseconds(100))
          }
        }
      case .send:
        if practicing {
          reset("Send simulated", cue: .returned)
        } else {
          let sent = allowSend && target?.sendReturn() == true
          reset(sent ? "Return pressed" : "Send cancelled", cue: sent ? .returned : .unavailable)
        }
      }
    }
  }

  private func monitorRecording(_ token: Int) {
    // A slow feedback probe must not queue a stop behind it or delay the watchdog.
    if audibleFeedback {
      Task {
        // Only plain state includes the live preset. Defer to Hex on unknown presets.
        guard let reply = await HexControl().request("state"), token == session, recording,
          !working, usb.state == .live
        else { return }
        let fields = reply.split(whereSeparator: \.isWhitespace)
        hexSoundsOff = fields.contains("sfx=off")
        if hexSoundsOff && fields.contains("mode=listening") && fields.contains("secure=false")
          && fields.contains("pause=running")
        {
          play(.listening)
        }
      }
    }
    Task {
      while token == session && recording {
        try? await Task.sleep(for: .seconds(1))
        guard token == session, recording, !working else { continue }
        let state = await hex.state()
        guard token == session, recording, !working else { continue }
        guard state?.mode == "listening" else {
          reset("Check Hex · Recording ended or unavailable", cue: .unavailable)
          return
        }
        if state?.available != true {
          cancelRecording()
          return
        }
      }
    }
  }

  var timingStart: Int? { sendUntil.map { $0 - 3000 } ?? started }
}
