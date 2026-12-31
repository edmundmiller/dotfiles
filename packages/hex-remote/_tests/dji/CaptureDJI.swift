// macOS only. Run separately, after quitting Hex Remote. stdout is a replay script.
import Foundation
import IOBluetooth
import IOKit.hid

func prompt(_ message: String) {
  FileHandle.standardError.write(Data((message + "\n").utf8))
}

func fail(_ message: String) -> Never {
  prompt(message)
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
  for action in ["link", "switch O", "switch L", "switch H", "power", "link"] {
    prompt("Now: \(action) once. Wait for the next prompt.")
    print("# cue: \(action)")
    RunLoop.main.run(until: Date().addingTimeInterval(4))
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
  let devices = (IOBluetoothDevice.pairedDevices() as? [IOBluetoothDevice] ?? []).filter {
    $0.isConnected() && $0.name?.hasPrefix("DJI Mic Mini") == true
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
  RunLoop.main.run(until: Date().addingTimeInterval(3))
  guard sink.controls.count >= 44 else {
    fail("No DJI status stream. Check Bluetooth audio is idle.")
  }
  prompt("Now: tap link once, then wait five seconds.")
  RunLoop.main.run(until: Date().addingTimeInterval(5))
  event("controls " + sink.controls.map(String.init).joined(separator: " "))
}

switch CommandLine.arguments.dropFirst().first {
case "usb": captureUSB()
case "bluetooth": captureBluetooth()
default: fail("Usage: swift CaptureDJI.swift usb|bluetooth > sample.scenario")
}
