import AVFoundation
import CryptoKit
import SwiftUI

struct VoiceProgress: Decodable {
  let step: Int
  let message: String
}

// Capture only the chosen device. Changing inputs starts a fresh verifier and discards any draft.
final class VoiceCapture: NSObject, AVCaptureAudioDataOutputSampleBufferDelegate {
  let capture = AVCaptureSession()
  let worker = Process()
  let input = Pipe()
  let output = Pipe()
  let queue = DispatchQueue(label: "dev.edmundmiller.rex-voice.capture")
  let delivery = DispatchQueue(label: "dev.edmundmiller.rex-voice.delivery")
  var front = false

  func start(device: AVCaptureDevice, mode: String, profile: URL, reference: String) throws {
    let mic = try AVCaptureDeviceInput(device: device)
    let audio = AVCaptureAudioDataOutput()
    audio.audioSettings = [
      AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: 16000,
      AVNumberOfChannelsKey: 1, AVLinearPCMBitDepthKey: 32, AVLinearPCMIsFloatKey: true,
      AVLinearPCMIsBigEndianKey: false, AVLinearPCMIsNonInterleaved: false,
    ]
    audio.setSampleBufferDelegate(self, queue: queue)
    guard capture.canAddInput(mic) else { throw CocoaError(.fileReadUnknown) }
    capture.addInput(mic)
    guard capture.canAddOutput(audio) else { throw CocoaError(.fileReadUnknown) }
    capture.addOutput(audio)
    let runtime = CommandLine.arguments[2]
    worker.executableURL = URL(fileURLWithPath: CommandLine.arguments[1])
    worker.arguments = [runtime + "/listener.mjs", runtime, mode, profile.path, reference]
    worker.standardInput = input
    worker.standardOutput = output
    try worker.run()
    queue.async { self.capture.startRunning() }
  }

  func focus(_ active: Bool) {
    delivery.async {
      if self.front && !active {
        try? self.input.fileHandleForWriting.write(contentsOf: Data("cancel\n".utf8))
      }
      self.front = active
    }
  }

  func stop() {
    if worker.isRunning { worker.terminate() }
    queue.async {
      self.capture.stopRunning()
      self.delivery.async { try? self.input.fileHandleForWriting.close() }
    }
  }

  func captureOutput(
    _ output: AVCaptureOutput, didOutput sampleBuffer: CMSampleBuffer,
    from connection: AVCaptureConnection
  ) {
    guard let audio = sampleBuffer.dataBuffer, audio.dataLength > 0 else { return }
    var bytes = Data(count: audio.dataLength)
    let status = bytes.withUnsafeMutableBytes { dst in
      CMBlockBufferCopyDataBytes(
        audio, atOffset: 0, dataLength: audio.dataLength, destination: dst.baseAddress!)
    }
    guard status == noErr else { return }
    // Hex can spend a second decoding while the next phrase arrives.
    let recorded = ContinuousClock.now
    delivery.async { [bytes] in
      let stale = recorded.duration(to: .now) > .seconds(4)
      let line = stale ? "cancel\n" : (self.front ? "1" : "0") + bytes.base64EncodedString() + "\n"
      try? self.input.fileHandleForWriting.write(contentsOf: Data(line.utf8))
    }
  }
}

@MainActor final class RexVoice: NSObject, NSApplicationDelegate, NSWindowDelegate, ObservableObject
{
  @Published var devices: [AVCaptureDevice] = []
  @Published var selected = ""
  @Published var step = -1
  @Published var message = ""
  @Published var listening = false
  private var current: VoiceCapture?
  private var window: NSWindow?
  private var item: NSStatusItem?
  private let directory = URL.applicationSupportDirectory.appending(path: "Rex Voice/Profiles")
  private let defaults = UserDefaults.standard
  var device: AVCaptureDevice? { devices.first { $0.uniqueID == selected } }
  var profile: URL {
    let id = SHA256.hash(data: Data(selected.utf8)).map { String(format: "%02x", $0) }.joined()
    return directory.appending(path: id + ".json")
  }
  var enrolled: Bool { FileManager.default.fileExists(atPath: profile.path) }

  func applicationDidFinishLaunching(_ notification: Notification) {
    signal(SIGPIPE, SIG_IGN)
    item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    item?.button?.image = NSImage(
      systemSymbolName: "waveform.circle", accessibilityDescription: "Rex Voice")
    item?.button?.target = self
    item?.button?.action = #selector(showSetup)
    NSWorkspace.shared.notificationCenter.addObserver(
      self, selector: #selector(updateFocus), name: NSWorkspace.didActivateApplicationNotification,
      object: nil)
    for name in [
      AVCaptureDevice.wasConnectedNotification, AVCaptureDevice.wasDisconnectedNotification,
    ] {
      NotificationCenter.default.addObserver(
        self, selector: #selector(refresh), name: name, object: nil)
    }
    selected = defaults.string(forKey: "microphone") ?? ""
    refresh()
    if enrolled && !defaults.bool(forKey: "paused") { begin(enroll: false) } else { showSetup() }
  }

  @objc func refresh() {
    devices =
      AVCaptureDevice.DiscoverySession(
        deviceTypes: [.microphone], mediaType: .audio, position: .unspecified
      ).devices
    if device == nil {
      stop()
      selected = AVCaptureDevice.default(for: .audio)?.uniqueID ?? devices.first?.uniqueID ?? ""
      if window != nil || !selected.isEmpty && defaults.string(forKey: "microphone") != nil {
        message = "Microphone changed. Choose an input to continue."
        showSetup()
      }
    }
  }

  @objc func updateFocus() {
    current?.focus(
      NSWorkspace.shared.frontmostApplication?.bundleIdentifier == "com.superlogical.rex")
  }

  @objc func showSetup() {
    if window == nil {
      let panel = NSWindow(
        contentRect: .zero, styleMask: [.titled, .closable, .fullSizeContentView],
        backing: .buffered, defer: false)
      panel.isReleasedWhenClosed = false
      panel.titlebarAppearsTransparent = true
      panel.titleVisibility = .hidden
      panel.title = "Rex Voice"
      panel.delegate = self
      panel.contentView = NSHostingView(rootView: EnrollmentView(voice: self))
      panel.setContentSize(NSSize(width: 520, height: 520))
      panel.center()
      window = panel
    }
    window?.makeKeyAndOrderFront(nil)
    NSApp.activate(ignoringOtherApps: true)
  }

  func windowWillClose(_ notification: Notification) {
    if step >= 0 && step < 16 { stop() }
    if step == 16 { step = -1 }
  }

  func stop() {
    current?.stop()
    current = nil
    listening = false
    step = -1
    message = ""
    defaults.set(true, forKey: "paused")
  }

  func begin(enroll: Bool) {
    guard let device else { return }
    stop()
    let run = VoiceCapture()
    current = run
    message = "Starting microphone…"
    if enroll { step = 0 }
    Task {
      let granted = await AVCaptureDevice.requestAccess(for: .audio)
      guard current === run else { return }
      guard granted else {
        stop()
        message = "Allow Rex Voice in System Settings → Privacy & Security → Microphone."
        showSetup()
        return
      }
      do {
        try FileManager.default.createDirectory(
          at: directory, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        let reference = try FileManager.default.contentsOfDirectory(
          at: directory, includingPropertiesForKeys: nil
        ).first { $0.pathExtension == "json" }
        updateFocus()
        try run.start(
          device: device, mode: enroll ? "enroll" : "listen", profile: profile,
          reference: reference?.path ?? "")
        for try await line in run.output.fileHandleForReading.bytes.lines {
          guard current === run else { return }
          let state = try JSONDecoder().decode(VoiceProgress.self, from: Data(line.utf8))
          message = state.message
          if enroll {
            step = state.step
            if step == 16 {
              begin(enroll: false)
              step = 16
              return
            }
          } else {
            listening = true
            defaults.set(selected, forKey: "microphone")
            defaults.set(false, forKey: "paused")
          }
        }
      } catch { /* A failed capture and an early worker exit both require a fresh session. */  }
      guard current === run else { return }
      stop()
      message = "Couldn’t start Rex Voice. Check the microphone and try again."
      showSetup()
    }
  }
}

@main enum VoiceApp {
  @MainActor static func main() {
    let app = NSApplication.shared
    let delegate = RexVoice()
    app.delegate = delegate
    app.setActivationPolicy(.accessory)
    withExtendedLifetime(delegate) { app.run() }
  }
}
