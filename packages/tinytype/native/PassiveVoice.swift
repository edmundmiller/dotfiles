import Foundation
import NaturalLanguage

enum PassiveVoice {
    private static let auxiliaries: Set<String> = ["am", "is", "are", "was", "were", "be", "been", "being"]
    private static let irregular: Set<String> = [
        "begun", "bought", "brought", "built", "caught", "chosen", "cut", "dealt", "done", "drawn",
        "driven", "eaten", "fed", "felt", "forbidden", "found", "given", "grown", "heard", "held",
        "kept", "laid", "led", "left", "lent", "lost", "made", "met", "paid", "put", "read", "run",
        "said", "seen", "sent", "set", "shown", "sold", "spent", "spoken", "stolen", "taken", "taught",
        "told", "understood", "won", "written",
    ]
    private static let states: Set<String> = [
        "bored", "closed", "confused", "excited", "interested", "married", "pleased", "tired", "worried",
    ]

    // Keep punctuation in the stream so a match never bridges clauses.
    static func phrase(in text: String, caret: Int) -> NSRange? {
        guard let prefix = Range(NSRange(location: 0, length: caret), in: text),
              prefix.upperBound.samePosition(in: text) != nil else { return nil }
        var end = prefix.upperBound
        while end > text.startIndex, text[text.index(before: end)].isWhitespace {
            end = text.index(before: end)
        }
        guard end > text.startIndex,
              text[end..<prefix.upperBound].contains(where: \.isNewline)
                || ".!?".contains(text[text.index(before: end)]) else { return nil }
        let tokenizer = NLTokenizer(unit: .sentence)
        tokenizer.string = text
        let sentence = tokenizer.tokenRange(at: text.index(before: end))
        guard sentence.lowerBound < end, end <= sentence.upperBound,
              text[end..<sentence.upperBound].allSatisfy(\.isWhitespace) else { return nil }
        let range = sentence.lowerBound..<end
        let sample = String(text[range])
        guard NLLanguageRecognizer.dominantLanguage(for: sample) == .english,
              NLTagger.availableTagSchemes(for: .word, language: .english).contains(.lexicalClass) else { return nil }
        let tagger = NLTagger(tagSchemes: [.lexicalClass])
        tagger.string = sample
        let whole = sample.startIndex..<sample.endIndex
        tagger.setLanguage(.english, range: whole)
        let tokens = tagger.tags(in: whole, unit: .word, scheme: .lexicalClass, options: [.omitWhitespace])
        var start: String.Index?
        var match: NSRange?
        for (i, token) in tokens.enumerated() {
            let (tag, span) = token
            let word = sample[span].lowercased()
            if auxiliaries.contains(word) {
                if start == nil { start = span.lowerBound }
                continue
            }
            guard let first = start else { continue }
            if tag == .adverb || word == "not" { continue }
            start = nil
            guard word.hasSuffix("ed") || irregular.contains(word) else { continue }
            let byAgent = i + 1 < tokens.count && sample[tokens[i + 1].1].lowercased() == "by"
            guard tag == .verb || (tag == .adjective && byAgent),
                  !states.contains(word) || byAgent else { continue }
            var result = NSRange(first..<span.upperBound, in: sample)
            result.location += NSRange(range, in: text).location
            match = result
        }
        return match
    }
}
