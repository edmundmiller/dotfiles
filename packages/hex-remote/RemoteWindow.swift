import SwiftUI

@main struct RemoteApp: App {
  @State private var remote = HexRemote()
  @Environment(\.openWindow) private var openWindow

  var body: some Scene {
    Window("Hex Remote", id: "remote") {
      RemoteWindow(remote: remote)
        .onDisappear { if remote.practicing { remote.practice(false) } }
    }
    .windowResizability(.contentSize)
    .windowStyle(.hiddenTitleBar)

    MenuBarExtra {
      Text(remote.receiver)
      Text(remote.practicing ? "Practice · \(remote.message)" : remote.message)
      Button("Open Hex Remote…") {
        openWindow(id: "remote")
        NSApp.activate(ignoringOtherApps: true)
      }
      if remote.recording { Button("Cancel Recording") { remote.cancelRecording() } }
      Divider()
      Button("Quit Hex Remote") { NSApp.terminate(nil) }.keyboardShortcut("q")
    } label: {
      Label(
        "Hex Remote",
        systemImage: remote.practicing
          ? "hand.tap"
          : remote.armed
            ? "return" : remote.recording ? "record.circle" : remote.active ? "mic" : "mic.slash")
    }
  }
}

struct RemoteWindow: View {
  @Bindable var remote: HexRemote
  @State private var tab = "Practice"
  @State private var trusted = AXIsProcessTrusted()

  var body: some View {
    VStack(spacing: 14) {
      Picker("Hex Remote", selection: $tab) {
        ForEach(["Device", "Actions", "Practice"], id: \.self) { Text($0) }
      }.labelsHidden().pickerStyle(.segmented).frame(width: 300)
        .disabled(!remote.practicing && remote.busy)
      switch tab {
      case "Practice": practice
      case "Actions": actions
      default: device
      }
      HStack {
        Text(remote.receiver).font(.callout).foregroundStyle(.secondary)
        Spacer()
        if remote.needsAccess {
          Button("Allow Input Monitoring…") {
            if USB.needsPrompt { USB.request() } else { openPrivacy("ListenEvent") }
          }
        } else if remote.practicing {
          Button("Done") { tab = "Device" }
        }
      }.frame(height: 32)
    }
    .padding(24).frame(width: 492, height: 490)
    .onAppear {
      if remote.busy && !remote.practicing { tab = "Device" }
      remote.practice(tab == "Practice")
    }
    .onChange(of: tab) { _, value in remote.practice(value == "Practice") }
    .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification))
    { _ in
      trusted = AXIsProcessTrusted()
    }
  }

  private func simulatePress() {
    guard remote.practicing else { return }
    remote.press(at: uptimeMS())
  }

  private var practice: some View {
    VStack(spacing: 10) {
      PracticeMic(count: remote.pulse, tap: simulatePress)
        .accessibilityElement(children: .ignore).accessibilityLabel("Simulate mic press")
        .accessibilityAddTraits(.isButton).accessibilityAction { simulatePress() }
      Text(remote.message).font(.title2.weight(.semibold))
      HStack(spacing: 10) {
        step("Start", "mic", !remote.recording && !remote.busy)
        step(
          remote.spacedCancel ? "Record" : "Stop", remote.spacedCancel ? "waveform" : "stop.fill",
          remote.recording)
        step("Send", "return", remote.armed)
      }
      timingFeedback
      Button("Reset") { remote.practice(true) }.buttonStyle(.link)
    }.frame(maxHeight: .infinity)
  }

  @ViewBuilder private var timingFeedback: some View {
    let window = MicAction.cancelWindowMS
    let suffix = remote.practicing ? " · Practice only" : ""
    if let start = remote.timingStart {
      let duration = remote.armed ? 3000 : window.upperBound
      let base = Date.now.addingTimeInterval(Double(start - uptimeMS()) / 1000)
      let frames = stride(from: 0, through: duration + 50, by: 50).map {
        base.addingTimeInterval(Double($0) / 1000)
      }
      TimelineView(.explicit(frames)) { _ in
        let elapsed = max(0, uptimeMS() - start)
        let progress = min(1, Double(elapsed) / Double(duration))
        let cancelling = remote.spacedCancel && !remote.armed && window.contains(elapsed)
        VStack(spacing: 10) {
          GeometryReader { g in
            Capsule().fill(.quaternary)
            if remote.armed {
              Capsule().fill(.tint).frame(width: g.size.width * (1 - progress))
            } else if elapsed <= duration {
              if remote.spacedCancel {
                let offset = g.size.width * Double(window.lowerBound) / Double(duration)
                Capsule().fill(.orange.opacity(0.4)).frame(width: g.size.width - offset).offset(
                  x: offset)
              }
              Capsule().fill(.tint).frame(width: 8).offset(x: (g.size.width - 8) * progress)
            }
          }.frame(height: 5)
          Group {
            if remote.armed {
              Text("\(max(0, duration - elapsed)) ms to send\(suffix)")
            } else if elapsed < window.lowerBound {
              Text("Wait before pressing again\(suffix)")
            } else if cancelling {
              Text("Press to cancel · \(duration - elapsed) ms left\(suffix)")
            } else {
              Text("Press to transcribe\(suffix)")
            }
          }.monospacedDigit().foregroundStyle(cancelling ? Color.orange : Color.secondary)
        }
      }.id(start)
    } else {
      VStack(spacing: 10) {
        Capsule().fill(.quaternary).frame(height: 5)
        Text(
          remote.gap.map { "\($0) ms apart\(suffix)" }
            ?? (remote.practicing
              ? "Practice only · No recording or shortcuts" : "Press once to record")
        )
        .monospacedDigit().foregroundStyle(.secondary)
      }
    }
  }

  private func step(_ name: String, _ symbol: String, _ selected: Bool) -> some View {
    Label(name, systemImage: symbol).fontWeight(.medium).frame(maxWidth: .infinity).padding(
      .vertical, 12
    )
    .foregroundStyle(selected ? Color.accentColor : Color.secondary)
    .background(selected ? Color.accentColor.opacity(0.09) : .clear, in: .rect(cornerRadius: 14))
    .overlay(RoundedRectangle(cornerRadius: 14).strokeBorder(selected ? Color.accentColor : .clear))
  }

  private var device: some View {
    VStack(spacing: 16) {
      Image(systemName: "waveform.circle.fill").font(.system(size: 62)).foregroundStyle(.tint)
      Text("DJI Mic Mini").font(.title.bold())
      Text(remote.message).font(.headline)
      if remote.active { timingFeedback.frame(width: 330) }
      Text(
        remote.spacedCancel
          ? "Press again at 0.5–3.5 seconds to cancel, or after 3.5 seconds to transcribe. Rapid taps can switch pairing modes."
          : "Use the green receiver link. Press again to transcribe. Rapid taps can switch pairing modes."
      )
      .multilineTextAlignment(.center).foregroundStyle(.secondary).frame(width: 330)
      Toggle("Control Hex", isOn: $remote.active).toggleStyle(.switch).disabled(remote.busy)
      if remote.recording { Button("Cancel Recording") { remote.cancelRecording() } }
    }.frame(maxHeight: .infinity)
  }

  private var actions: some View {
    Form {
      Section {
        Toggle("Audible feedback", isOn: $remote.audibleFeedback)
      } footer: {
        Text("Two quick tones mean Send is ready. Hex plays its own recording sounds when enabled.")
      }
      Section {
        Toggle("Cancel with a second press", isOn: $remote.spacedCancel)
      } footer: {
        Text(
          "Press again 0.5–3.5 seconds after starting to discard the recording. Later presses stop and transcribe."
        )
      }
      Section {
        Toggle("Press to send after insertion", isOn: $remote.allowSend)
        if remote.allowSend && !trusted {
          Button("Allow Accessibility…") {
            _ = AXIsProcessTrustedWithOptions(["AXTrustedCheckOptionPrompt": true] as CFDictionary)
            openPrivacy("Accessibility")
          }
        }
      } footer: {
        Text(
          "For 3 seconds after a verified paste, another press sends Return. It may submit a message. Verification compares the focused field with Hex history locally. Unsupported fields stay unarmed."
        )
      }
    }.formStyle(.grouped).scrollContentBackground(.hidden)
  }

  private func openPrivacy(_ pane: String) {
    if let url = URL(
      string: "x-apple.systempreferences:com.apple.preference.security?Privacy_\(pane)")
    {
      NSWorkspace.shared.open(url)
    }
  }
}
