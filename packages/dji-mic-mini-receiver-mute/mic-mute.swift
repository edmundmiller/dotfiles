import CoreAudio
import Darwin
import Foundation

// Built together with receiver-mute.swift (-D MIC_MUTE) so both commands share
// the verified write, readback, lock, and sound behavior.

enum DefaultInputMuteError: LocalizedError {
    case noDefaultInput
    case muteNotSettable

    var errorDescription: String? {
        switch self {
        case .noDefaultInput:
            "No default input device"
        case .muteNotSettable:
            "Default input device has no settable input mute"
        }
    }
}

struct DefaultInputAudio: ReceiverAudio {
    private let core = CoreAudioReceiver()

    func receiver() throws -> ReceiverDeviceID {
        var address = AudioObjectPropertyAddress(
            mSelector: kAudioHardwarePropertyDefaultInputDevice,
            mScope: kAudioObjectPropertyScopeGlobal,
            mElement: kAudioObjectPropertyElementMain
        )
        var device = AudioDeviceID(kAudioObjectUnknown)
        var size = UInt32(MemoryLayout<AudioDeviceID>.size)
        guard AudioObjectGetPropertyData(
            AudioObjectID(kAudioObjectSystemObject),
            &address,
            0,
            nil,
            &size,
            &device
        ) == noErr, device != kAudioObjectUnknown else {
            throw DefaultInputMuteError.noDefaultInput
        }

        // shortcut: devices without a hardware input mute are refused rather than
        // faked with input volume 0; add a volume fallback if a real device needs it.
        var mute = AudioObjectPropertyAddress(
            mSelector: kAudioDevicePropertyMute,
            mScope: kAudioObjectPropertyScopeInput,
            mElement: kAudioObjectPropertyElementMain
        )
        var settable: DarwinBoolean = false
        guard
            AudioObjectHasProperty(device, &mute),
            AudioObjectIsPropertySettable(device, &mute, &settable) == noErr,
            settable.boolValue
        else {
            throw DefaultInputMuteError.muteNotSettable
        }
        return device
    }

    func readMute(_ device: ReceiverDeviceID) throws -> Bool {
        try core.readMute(device)
    }

    func writeMute(_ muted: Bool, to device: ReceiverDeviceID) throws {
        try core.writeMute(muted, to: device)
    }

    func readMuteUntil(
        _ expected: Bool,
        device: ReceiverDeviceID,
        timeoutMilliseconds: Int
    ) throws -> Bool {
        try core.readMuteUntil(expected, device: device, timeoutMilliseconds: timeoutMilliseconds)
    }
}

let micMuteTarget = MuteTarget(
    name: "mic-mute",
    scope: "Controls the current default input device, whichever microphone that is.",
    label: { _ in "default-input" }
)

#if !DJI_RECEIVER_MUTE_FIXTURE
@main
struct MicMuteMain {
    static func main() {
        let exitCode = runReceiverMuteCLI(
            arguments: CommandLine.arguments,
            audio: DefaultInputAudio(),
            feedback: AfplayMuteFeedback(),
            lock: AdvisoryReceiverMuteLock(),
            stdout: { print($0) },
            stderr: { fputs("\($0)\n", Darwin.stderr) },
            target: micMuteTarget
        )
        exit(Int32(exitCode))
    }
}
#endif
