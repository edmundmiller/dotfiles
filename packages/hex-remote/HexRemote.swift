import CoreAudio
import OSLog
import RemoteCore
import SwiftUI

typealias ViewState<Value> = SwiftUI.State<Value>

@Observable final class HexRemote {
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
      if armed { reset("Send expired") }
      if recording && !working { cancelRecording() }
    }
  }

  private func reset(_ text: String) {
    session += 1
    started = nil
    sendUntil = nil
    target = nil
    down = nil
    working = false
    message = text
  }

  func practice(_ enabled: Bool) {
    guard practicing || !busy else { return }
    practicing = enabled
    gap = nil
    pulse = 0
    reset(enabled ? "Press the mic to start" : "Ready")
  }

  func cancelRecording() {
    guard recording, !working else { return }
    if practicing {
      reset("Cancelled")
      return
    }
    working = true
    Task {
      guard await hex.state()?.mode == "listening" else {
        reset("Recording ended")
        return
      }
      let reply = await hex.request("cancel")
      let confirmed = reply == "ok cancelling\n"
      log.notice("Hex accepted cancel: \(confirmed)")
      reset(confirmed ? "Cancelled" : "Check Hex · Cancel not confirmed")
    }
  }

  func press(at time: Int) {
    pulse += 1
    guard !working else { return }
    if let end = sendUntil, time >= end { reset("Ready") }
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
          message = "Open Hex"
          return
        }
        guard token == session, active, usb.state == .live, uptimeMS() - time < 900 else { return }
        guard state.available else {
          if recording {
            working = false
            cancelRecording()
          } else {
            reset("Hex paused or secure input active")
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
          reset("Recording ended")
        } else if !recording {
          reset("Hex is busy")
        }
      case .start:
        if !practicing {
          guard let device = try? AudioHardwareSystem.shared.defaultInputDevice,
            (try? device.name) == "Wireless Mic Rx",
            (try? device.transportType) == kAudioDeviceTransportTypeUSB
          else {
            message = "Select Wireless Mic Rx in Sound → Input"
            return
          }
          guard await hex.request("start") == "ok starting\n" else {
            message = "Check Hex · Start not confirmed"
            return
          }
        }
        gap = nil
        started = time
        message = "Recording"
        if !practicing { monitorRecording(token) }
      case .cancel:
        working = false
        cancelRecording()
      case .stop:
        let previousID = practicing ? nil : InsertionTarget.latest()?.id
        if !practicing {
          target = allowSend ? previousID.flatMap { InsertionTarget(previousID: $0) } : nil
          guard await hex.request("stop") == "ok stopping\n" else {
            reset("Check Hex · Stop not confirmed")
            return
          }
        }
        started = nil
        message = "Transcribing…"
        if practicing {
          try? await Task.sleep(for: .milliseconds(700))
        } else {
          let deadline = uptimeMS() + 12000
          while true {
            try? await Task.sleep(for: .milliseconds(150))
            guard uptimeMS() < deadline else {
              reset("Insertion unconfirmed · Send off")
              return
            }
            guard token == session, let state = await hex.state(), state.available,
              state.mode != "error"
            else {
              reset("Send unavailable")
              return
            }
            if target?.stillFocused == false { target = nil }
            guard state.mode == "hidden" else { continue }
            // Hex saves nonempty dictation before hiding. Missing history isn't proof of silence.
            guard let previousID, let latest = InsertionTarget.latest(), latest.id >= previousID
            else {
              reset("History unavailable · Send off")
              return
            }
            if latest.id == previousID || latest.words == 0 {
              log.notice("No new words in Hex history · Send off")
              reset("No transcript · Ready")
              return
            }
            if target == nil || target?.inserted == true { break }
          }
        }
        guard token == session else { return }
        guard practicing || (allowSend && usb.state == .live && target?.inserted == true) else {
          reset(allowSend ? "Insertion unconfirmed · Send off" : "Ready")
          return
        }
        sendUntil = uptimeMS() + 3000
        message = "Press to send"
        Task {
          while session == token, let end = sendUntil {
            if uptimeMS() >= end || target?.stillFocused == false {
              reset("Ready")
              return
            }
            try? await Task.sleep(for: .milliseconds(100))
          }
        }
      case .send:
        if practicing {
          reset("Send simulated")
        } else {
          reset(allowSend && target?.sendReturn() == true ? "Return pressed" : "Send cancelled")
        }
      }
    }
  }

  private func monitorRecording(_ token: Int) {
    Task {
      while token == session && recording {
        try? await Task.sleep(for: .seconds(1))
        guard token == session, recording, !working else { continue }
        let state = await hex.state()
        guard token == session, recording, !working else { continue }
        guard state?.mode == "listening" else {
          reset("Check Hex · Recording ended or unavailable")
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
