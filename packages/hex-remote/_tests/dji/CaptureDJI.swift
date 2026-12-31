// macOS only. Run separately, after quitting Hex Remote. stdout is a replay script.
import CoreAudio
import Foundation
import IOBluetooth
import IOKit.hid

// Never follow the default route onto the transmitter. Keep the run loop free for HID and SPP.
let speaker = try? AudioHardwareSystem.shared.devices.first {
  (try? $0.uid) == "BuiltInSpeakerDevice"
}?.id
var speech: Process?
func prompt(_ message: String) {
  FileHandle.standardError.write(Data((message + "\n").utf8))
  guard let speaker, !CommandLine.arguments.contains("--silent") else { return }
  if let speech, speech.isRunning { speech.terminate() }
  let say = Process()
  say.executableURL = URL(fileURLWithPath: "/usr/bin/say")
  say.arguments = ["-a", String(speaker), message]
  do {
    try say.run()
    speech = say
  } catch { fputs("Speech unavailable\n", stderr) }
}

func fail(_ message: String) -> Never {
  prompt(message)
  speech?.waitUntilExit()
  exit(1)
}

let start = ProcessInfo.processInfo.systemUptime
func event(_ text: String) {
  print(Int((ProcessInfo.processInfo.systemUptime - start) * 1000), text)
  fflush(stdout)
}

func captureUSB() {
  let manager = IOHIDManagerCreate(nil, 0)
  IOHIDManagerSetDeviceMatching(
    manager,
    [
      kIOHIDVendorIDKey: 0x2ca3, kIOHIDProductIDKey: 0x4011, kIOHIDPrimaryUsagePageKey: 12,
      kIOHIDPrimaryUsageKey: 1, kIOHIDTransportKey: "USB",
    ] as CFDictionary)
  IOHIDManagerRegisterInputReportCallback(
    manager,
    { _, result, _, _, _, bytes, count in
      guard result == kIOReturnSuccess, count > 0, count <= 64 else { return }
      event(
        "hid "
          + UnsafeBufferPointer(start: bytes, count: count).map(String.init).joined(separator: " "))
    }, nil)
  IOHIDManagerScheduleWithRunLoop(manager, CFRunLoopGetMain(), CFRunLoopMode.defaultMode.rawValue)
  let options = IOOptionBits(kIOHIDOptionsTypeSeizeDevice)
  guard IOHIDManagerOpen(manager, options) == kIOReturnSuccess,
    let devices = IOHIDManagerCopyDevices(manager), CFSetGetCount(devices) == 1
  else { fail("Need one free receiver and Input Monitoring. Quit Hex Remote before capture.") }
  defer { IOHIDManagerClose(manager, 0) }
  event("plug")
  for action in [
    "Tap link on the wearable once", "Switch to O", "Switch to low", "Switch to high",
    "Briefly tap power on the wearable", "Tap link on the wearable once",
  ] {
    prompt(action)
    print("# cue: \(action)")
    RunLoop.main.run(until: Date().addingTimeInterval(7))
  }
  event("unplug")
}

final class StatusCapture: NSObject, IOBluetoothRFCOMMChannelDelegate {
  var buffer: [UInt8] = []
  var controls: [UInt8] = []
  var previous: UInt8?

  // Keep only the control octet from each complete frame. Never log voice payloads.
  func rfcommChannelData(
    _ channel: IOBluetoothRFCOMMChannel!, data pointer: UnsafeMutableRawPointer!, length: Int
  ) {
    guard let pointer, length > 0 else { return }
    buffer.append(contentsOf: UnsafeRawBufferPointer(start: pointer, count: length))
    while buffer.count >= 3 {
      let word = Int(buffer[1]) * 256 + Int(buffer[2])
      let frames = word >> 10
      guard buffer[0] == 0xaa, frames <= 8 else {
        buffer.removeFirst()
        continue
      }
      let end = 3 + frames * 125 + (word & 1023)
      guard buffer.count > end else { return }
      guard buffer[end] == 0xa5 else {
        buffer.removeFirst()
        continue
      }
      for index in 0..<frames {
        let base = 3 + index * 125
        let sequence = buffer[base + 12]
        guard buffer[base + 6] == 0x55, buffer[base + 10] == 0x10,
          previous.map({ $0 &+ 1 == sequence }) ?? true
        else { fail("Interrupted Bluetooth stream. Retry the sample.") }
        controls.append(buffer[base + 11])
        previous = sequence
      }
      buffer.removeFirst(end + 1)
    }
  }
}

func captureBluetooth() {
  // Let IOBluetooth populate the classic peer before opening an already paired device.
  _ = IOBluetoothDevice.pairedDevices()
  RunLoop.main.run(until: Date().addingTimeInterval(1))
  var devices: [IOBluetoothDevice] = []
  for second in 0..<90 {
    devices = (IOBluetoothDevice.pairedDevices() as? [IOBluetoothDevice] ?? []).filter {
      $0.isConnected() && $0.name?.hasPrefix("DJI Mic Mini") == true
    }
    if !devices.isEmpty { break }
    if second == 0 { prompt("Waiting for DJI Mic Mini. Connect it in Bluetooth settings.") }
    RunLoop.main.run(until: Date().addingTimeInterval(1))
  }
  guard devices.count == 1, let device = devices.first,
    let uuid = IOBluetoothSDPUUID(uuid16: 0x1101),
    let services = device.services as? [IOBluetoothSDPServiceRecord],
    let serial = services.first(where: { $0.hasService(from: [uuid]) })
  else { fail("Connect one paired DJI Mic Mini with Serial Port service first.") }
  var port: BluetoothRFCOMMChannelID = 0
  let sink = StatusCapture()
  var pending: IOBluetoothRFCOMMChannel?
  guard serial.getRFCOMMChannelID(&port) == kIOReturnSuccess, port == 12,
    device.openRFCOMMChannelAsync(&pending, withChannelID: port, delegate: sink)
      == kIOReturnSuccess,
    let channel = pending
  else { fail("DJI serial port 12 unavailable") }
  defer { channel.close() }
  event("tx bluetooth")
  RunLoop.main.run(until: Date().addingTimeInterval(3.5))
  let initial = sink.controls.count
  RunLoop.main.run(until: Date().addingTimeInterval(0.5))
  guard channel.isOpen(), sink.controls.count >= initial + 44 else {
    fail("Capture stopped. Select Mac speakers and reconnect the microphone before retrying.")
  }
  prompt("Tap link on the wearable once now.")
  for _ in 0..<9 {
    let before = sink.controls.count
    RunLoop.main.run(until: Date().addingTimeInterval(1))
    guard sink.controls.count >= before + 44 else {
      fail("Capture stopped. Bluetooth stream stalled.")
    }
  }
  event("controls " + sink.controls.map(String.init).joined(separator: " "))
}

switch CommandLine.arguments.dropFirst().first {
case "usb": captureUSB()
case "bluetooth": captureBluetooth()
default: fail("Usage: swift CaptureDJI.swift usb|bluetooth > sample.scenario")
}
prompt("Capture ended. Please wait for verification.")
speech?.waitUntilExit()
