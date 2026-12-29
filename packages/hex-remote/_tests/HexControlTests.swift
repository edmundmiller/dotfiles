import Foundation

@main struct HexControlTests {
  static func main() {
    func press(_ mode: String, _ elapsed: Int? = nil, cancel: Bool = true, remaining: Int? = nil)
      -> MicAction
    {
      MicAction.press(
        mode: mode, sinceStart: elapsed, spacedCancel: cancel, sendRemaining: remaining)
    }
    precondition(press("hidden") == .start)
    precondition(press("listening") == .ignore, "Do not stop a pedal recording")
    precondition(press("listening", 499) == .ignore)
    precondition(press("listening", 500) == .cancel)
    precondition(press("listening", 800, cancel: false) == .stop)
    precondition(press("listening", 1590) == .cancel)
    precondition(press("listening", 2801) == .cancel)
    precondition(press("listening", 3500) == .cancel)
    precondition(press("listening", 3501) == .stop)
    precondition(press("processing") == .ignore)
    precondition(press("processing", remaining: 200) == .ignore)
    precondition(press("hidden", remaining: 1) == .send)
    precondition(press("hidden", remaining: 0) == .ignore)
    let range = NSRange(location: 3, length: 3)
    precondition(
      !InsertionTarget.matches(before: "🧬 old!", selection: range, after: "🧬  !", transcript: " "))
    precondition(
      InsertionTarget.matches(
        before: "🧬 old!", selection: range, after: "🧬 new!", transcript: "new"))
    precondition(
      !InsertionTarget.matches(
        before: "🧬 old!", selection: range, after: "🧬 new?", transcript: "new"))
    precondition(
      !InsertionTarget.matches(
        before: "🧬 old!", selection: range, after: "🧬 old!", transcript: "old"))
    precondition(
      !InsertionTarget.matches(before: "abc", selection: range, after: "abcnew", transcript: "new"))
  }
}
