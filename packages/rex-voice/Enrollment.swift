import AVFoundation
import SwiftUI

struct EnrollmentView: View {
  @ObservedObject var voice: RexVoice
  @Environment(\.colorScheme) private var scheme
  private let commands = [
    ("Yo Rex", "Brings Rex to the front"), ("Dictate", "Dictates in the focused Pi pane"),
    ("Send", "Ends dictation and sends it"), ("Next", "Jumps to the next agent tab"),
    ("Open Head", "Shows the current Space’s head"),
  ]
  private var step: Int { voice.step }
  private var mic: String { voice.device?.localizedName ?? "No microphone connected" }
  var body: some View {
    VStack(spacing: 17) {
      Spacer(minLength: 0)
      if step < 0 { overview } else if step < 16 { take } else { complete }
      Spacer(minLength: 0)
    }
    .font(.system(size: 16))
    .multilineTextAlignment(.center)
    .padding(.horizontal, 34).padding(.top, 18)
    .frame(width: 520, height: 520)
    .background(
      scheme == .dark
        ? Color(red: 0.098, green: 0.106, blue: 0.098)
        : Color(red: 0.973, green: 0.988, blue: 0.961))
  }

  private var overview: some View {
    Group {
      Text(voice.listening ? "Listening for “Yo Rex”" : "Set Up “Yo Rex”").font(
        .system(size: 26, weight: .bold))
      Text(
        voice.listening
          ? "Say “Yo Rex”, pause, then say a command. Say “Cancel” to discard a draft."
          : "Say each phrase twice, read a short passage, then say each phrase once more to check."
      )
      .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
      Grid(horizontalSpacing: 14, verticalSpacing: 8) {
        ForEach(commands.indices, id: \.self) { i in
          GridRow {
            Text("“\(commands[i].0)”").fontWeight(.semibold).gridColumnAlignment(.trailing)
            Text(commands[i].1).gridColumnAlignment(.leading)
          }
        }
      }.padding(.vertical, 3)
      HStack {
        Label(mic, systemImage: "mic").lineLimit(1).truncationMode(.middle)
        Menu("Change Microphone") {
          ForEach(voice.devices, id: \.uniqueID) { device in
            Button(device.localizedName) {
              if device.uniqueID != voice.selected {
                voice.stop()
                voice.selected = device.uniqueID
              }
            }
          }
          Divider()
          Button("Refresh") { voice.refresh() }
        }.fixedSize()
      }.font(.system(size: 14))
      if !voice.message.isEmpty { Text(voice.message).font(.callout).foregroundStyle(.secondary) }
      HStack {
        if voice.enrolled {
          Button("Set Up Again") { voice.begin(enroll: true) }
        }
        Button(
          voice.listening ? "Pause Listening" : voice.enrolled ? "Use Microphone" : "Start Setup"
        ) {
          if voice.listening { voice.stop() } else { voice.begin(enroll: !voice.enrolled) }
        }.buttonStyle(.borderedProminent).disabled(voice.device == nil)
      }.controlSize(.large)
      Text("Only your voice profile is saved on this Mac. No recordings are kept.")
        .font(.system(size: 12)).foregroundStyle(.secondary)
    }
  }

  private var take: some View {
    VStack(spacing: 24) {
      Label(mic, systemImage: "mic.fill").font(.callout).foregroundStyle(.secondary)
      ProgressView(value: Double(step), total: 16).frame(width: 300)
      Text(
        step == 10
          ? "Read aloud at your usual pace"
          : step > 10
            ? "Voice check · \(step - 10) of 5"
            : "Phrase \(step / 2 + 1) of 5 · Take \(step % 2 + 1) of 2"
      )
      .foregroundStyle(.secondary)
      if step == 10 {
        Text(
          "I’m checking the microphone before I start a conversation about what changed in the latest build."
        ).font(.system(size: 22, weight: .medium))
      } else {
        Text("“\(commands[step < 10 ? step / 2 : step - 11].0)”").font(
          .system(size: 36, weight: .bold))
      }
      Text(
        voice.message.isEmpty
          ? "Listening. Say it once, then wait for the next prompt." : voice.message
      )
      .foregroundStyle(.secondary).frame(height: 52)
      Button("Stop Setup") { voice.stop() }.controlSize(.large)
    }
  }

  private var complete: some View {
    Group {
      Image(systemName: "checkmark.circle.fill").font(.system(size: 44)).foregroundStyle(.green)
      Text("“Yo Rex” is ready").font(.system(size: 26, weight: .bold))
      Text(
        "All five phrases passed on \(mic). Use the waveform in the menu bar to switch microphones or pause listening."
      ).foregroundStyle(.secondary)
      HStack {
        Button("Add Another Microphone") {
          voice.step = -1
          voice.message = "Choose Change Microphone to set up another input."
        }
        Button("Done") { NSApp.keyWindow?.performClose(nil) }.buttonStyle(.borderedProminent)
      }.controlSize(.large)
    }
  }
}
