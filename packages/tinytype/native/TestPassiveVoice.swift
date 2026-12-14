import Foundation

@main
struct TestPassiveVoice {
    static func main() {
        let examples: [(String, String?)] = [
            ("😀 The paper was carefully reviewed by two editors. ", "was carefully reviewed"),
            ("We took notes. The letter was written by the editor.", "was written"),
            ("The results have not been published yet!", "been published"),
            ("The report was not approved by the committee?", "was not approved"),
            ("The final report was sent to the team\n", "was sent"),
            ("Two editors carefully reviewed the paper.", nil),
            ("The shop was closed.", nil),
            ("The team was reviewing the draft.", nil),
            ("The team has reviewed the draft.", nil),
            ("The paper was reviewed. We approved it.", nil),
            ("The paper was carefully reviewed", nil),
            ("The paper was blue and needed a cover.", nil),
            ("Le texte a été révisé par deux personnes.", nil),
            ("\n", nil),
        ]
        for (text, expected) in examples {
            let result = PassiveVoice.phrase(in: text, caret: text.utf16.count)
            let expectedRange = expected.map { (text as NSString).range(of: $0) }
            precondition(result == expectedRange, "\(text): expected \(String(describing: expectedRange)), got \(String(describing: result))")
        }
        precondition(PassiveVoice.phrase(in: "😀 The paper was reviewed.", caret: 1) == nil)
    }
}
