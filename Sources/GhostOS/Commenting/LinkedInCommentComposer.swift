import Foundation

/// Generates short, reviewable LinkedIn comment drafts from post text.
public enum LinkedInCommentComposer {
    private static let defaultPersona = "a Canadian natural gas power generation specialist"
    private static let defaultMinWords = 50
    private static let defaultMaxWords = 100
    private static let defaultCandidateCount = 3

    private static let leadEmojis = ["🔥", "⚡", "🌍", "✅", "💡", "🇨🇦", "👏", "🚀"]
    private static let inlineEmojis = ["⚡", "🌿", "📈", "🔧", "👏", "💬", "✅", "🌍"]

    private static let stopWords: Set<String> = [
        "about", "after", "again", "against", "almost", "also", "among", "because", "before",
        "being", "between", "could", "every", "first", "from", "great", "have", "having",
        "into", "just", "like", "many", "more", "most", "other", "really", "should", "since",
        "such", "than", "that", "their", "there", "these", "they", "this", "those", "through",
        "under", "very", "what", "when", "where", "which", "while", "with", "would", "your",
    ]

    public static func generate(
        postText: String,
        persona: String? = nil,
        minWords: Int? = nil,
        maxWords: Int? = nil,
        candidateCount: Int? = nil
    ) -> ToolResult {
        let normalized = normalize(postText)
        guard normalized.count >= 40 else {
            return ToolResult(
                success: false,
                error: "post_text is too short to summarize into a useful comment",
                suggestion: "Pass the full visible post text, not just a title or short fragment."
            )
        }

        let resolvedMin = max(20, minWords ?? defaultMinWords)
        let resolvedMax = max(resolvedMin, maxWords ?? defaultMaxWords)
        let resolvedCount = min(max(1, candidateCount ?? defaultCandidateCount), 5)
        let resolvedPersona = normalize(persona).isEmpty ? defaultPersona : normalize(persona)

        let keywords = extractKeywords(from: normalized)
        let themes = inferThemes(from: normalized)
        let topic = topicPhrase(from: keywords)

        let candidates = (0..<resolvedCount).map {
            buildCandidate(
                postText: normalized,
                persona: resolvedPersona,
                topic: topic,
                keywords: keywords,
                themes: themes,
                minWords: resolvedMin,
                maxWords: resolvedMax,
                seed: stableSeed(for: normalized, offset: UInt64($0))
            )
        }

        return ToolResult(success: true, data: [
            "persona": resolvedPersona,
            "topic": topic,
            "keywords": keywords,
            "themes": themes,
            "candidates": candidates,
        ])
    }

    private static func buildCandidate(
        postText: String,
        persona: String,
        topic: String,
        keywords: [String],
        themes: [String],
        minWords: Int,
        maxWords: Int,
        seed: UInt64
    ) -> String {
        var rng = SeededGenerator(seed: seed)
        let leadEmoji = pick(from: leadEmojis, rng: &rng)
        let emphasisEmoji = pick(from: inlineEmojis, rng: &rng)
        let closeEmoji = pick(from: inlineEmojis, rng: &rng)
        let keywordA = keywords.first ?? "system reliability"
        let keywordB = keywords.dropFirst().first ?? "efficient dispatch"
        let themeA = themes.first ?? "reliable capacity"
        let themeB = themes.dropFirst().first ?? "practical decarbonization"
        let excerpt = quotedExcerpt(from: postText, maxWords: 10)

        let introOptions = [
            "\(leadEmoji) Strong post on \(topic), and it lands well for operators focused on dependable power delivery.",
            "\(leadEmoji) This is a timely take on \(topic), especially for teams trying to keep power systems resilient.",
            "\(leadEmoji) Valuable perspective here on \(topic), with a practical angle that matters for power markets."
        ]
        let bodyOptions = [
            "From the lens of \(persona), the real takeaway is balancing \(keywordA) with \(keywordB) while keeping the grid flexible \(emphasisEmoji)",
            "As \(persona), I read this as a reminder that \(themeA) only works when it is paired with \(themeB) and disciplined execution \(emphasisEmoji)",
            "Speaking as \(persona), I see the core message as improving \(keywordA), protecting reliability, and moving the transition forward with realistic operating discipline \(emphasisEmoji)"
        ]
        let closeOptions = [
            "That is where efficient gas generation can still add value, support renewables, and lower system stress during peaks \(closeEmoji)",
            "Posts like this show why flexible thermal assets still matter for ramping, reserve margin, and cleaner transition planning \(closeEmoji)",
            "The opportunity is to pair innovation with dispatchable capacity so reliability, affordability, and emissions goals advance together \(closeEmoji)"
        ]
        let optionalOptions = [
            "The phrasing around “\(excerpt)” captures that tradeoff clearly.",
            "It is a useful reminder that market design and plant performance have to move together.",
            "That balanced view is often what separates good strategy from good marketing.",
            "Canada can contribute a lot of practical operating experience to this conversation."
        ]

        var parts = [
            pick(from: introOptions, rng: &rng),
            pick(from: bodyOptions, rng: &rng),
            pick(from: closeOptions, rng: &rng),
        ]

        while wordCount(parts.joined(separator: " ")) < minWords {
            parts.append(pick(from: optionalOptions, rng: &rng))
        }

        while wordCount(parts.joined(separator: " ")) > maxWords, parts.count > 3 {
            parts.removeLast()
        }

        var candidate = parts.joined(separator: " ")
        if wordCount(candidate) > maxWords {
            candidate = trimToWordLimit(candidate, limit: maxWords)
        }
        if wordCount(candidate) < minWords {
            candidate += " " + optionalOptions[0]
            candidate = trimToWordLimit(candidate, limit: maxWords)
        }

        return candidate
    }

    private static func normalize(_ text: String?) -> String {
        guard let text else { return "" }
        return text
            .replacingOccurrences(of: "\\s+", with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private static func extractKeywords(from text: String) -> [String] {
        let nsRange = NSRange(text.startIndex..<text.endIndex, in: text)
        let regex = try? NSRegularExpression(pattern: "[A-Za-z][A-Za-z'-]{3,}")
        let matches = regex?.matches(in: text, range: nsRange) ?? []

        var counts: [String: Int] = [:]
        var firstSeen: [String: Int] = [:]

        for (index, match) in matches.enumerated() {
            guard let range = Range(match.range, in: text) else { continue }
            let word = text[range].lowercased()
            guard !stopWords.contains(word) else { continue }
            counts[word, default: 0] += 1
            firstSeen[word] = min(firstSeen[word] ?? index, index)
        }

        return counts.keys.sorted {
            let leftCount = counts[$0] ?? 0
            let rightCount = counts[$1] ?? 0
            if leftCount != rightCount { return leftCount > rightCount }
            return (firstSeen[$0] ?? .max) < (firstSeen[$1] ?? .max)
        }
        .prefix(5)
        .map { $0 }
    }

    private static func inferThemes(from text: String) -> [String] {
        let lower = text.lowercased()
        var themes: [String] = []

        let themeMap: [(String, [String])] = [
            ("grid reliability", ["reliab", "resilien", "stability", "reserve", "capacity", "peaker", "dispatch"]),
            ("flexible generation", ["flex", "ramp", "peak", "load", "balanc"]),
            ("lower-emissions operations", ["emission", "carbon", "co2", "decarbon", "methane", "cleaner"]),
            ("project economics", ["cost", "price", "market", "investment", "capex", "opex"]),
            ("energy infrastructure", ["pipeline", "lng", "storage", "transmission", "interconnect"])
        ]

        for (theme, needles) in themeMap where needles.contains(where: lower.contains) {
            themes.append(theme)
        }

        if themes.isEmpty {
            themes = ["reliable capacity", "practical energy transition"]
        }

        return themes
    }

    private static func topicPhrase(from keywords: [String]) -> String {
        let topicWords = keywords.prefix(3)
        if topicWords.isEmpty { return "power system strategy" }
        return topicWords.joined(separator: ", ")
    }

    private static func quotedExcerpt(from text: String, maxWords: Int) -> String {
        let words = text.split(whereSeparator: \.isWhitespace).prefix(maxWords)
        return words.joined(separator: " ")
    }

    private static func trimToWordLimit(_ text: String, limit: Int) -> String {
        text.split(whereSeparator: \.isWhitespace).prefix(limit).joined(separator: " ")
    }

    private static func wordCount(_ text: String) -> Int {
        text.split(whereSeparator: \.isWhitespace).count
    }

    private static func pick<T>(from values: [T], rng: inout SeededGenerator) -> T {
        values[Int.random(in: 0..<values.count, using: &rng)]
    }

    private static func stableSeed(for text: String, offset: UInt64) -> UInt64 {
        var hash: UInt64 = 1_469_598_103_934_665_603
        for byte in text.utf8 {
            hash ^= UInt64(byte)
            hash &*= 1_099_511_628_211
        }
        return hash &+ offset &* 97_651
    }
}

private struct SeededGenerator: RandomNumberGenerator {
    private var state: UInt64

    init(seed: UInt64) {
        state = seed == 0 ? 0x9E37_79B9_7F4A_7C15 : seed
    }

    mutating func next() -> UInt64 {
        state ^= state >> 12
        state ^= state << 25
        state ^= state >> 27
        return state &* 2_685_821_657_736_338_717
    }
}
