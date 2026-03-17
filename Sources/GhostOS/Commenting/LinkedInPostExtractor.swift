import Foundation

/// Heuristics for turning raw LinkedIn page text into the visible post body.
public enum LinkedInPostExtractor {
    private static let excludedLineFragments = [
        "linkedin", "home", "network", "jobs", "messaging", "notifications",
        "comment", "like", "repost", "send", "follow", "promoted", "advertisement",
        "try premium", "see all", "show more comments", "write a comment",
        "add a comment", "post your answer", "terms", "privacy", "cookie", "search"
    ]

    public static func extract(from rawContent: String) -> String {
        let lines = rawContent
            .components(separatedBy: .newlines)
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }

        guard !lines.isEmpty else { return "" }

        let filtered = lines.filter { line in
            let lower = line.lowercased()
            if lower.count < 18 { return false }
            if excludedLineFragments.contains(where: lower.contains) { return false }
            return true
        }

        guard !filtered.isEmpty else { return "" }

        let grouped = groupParagraphs(filtered)
        let ranked = grouped.sorted { score($0) > score($1) }
        return ranked.first ?? ""
    }

    private static func groupParagraphs(_ lines: [String]) -> [String] {
        var groups: [String] = []
        var current: [String] = []

        for line in lines {
            if shouldStartNewGroup(line, previous: current.last) {
                if !current.isEmpty {
                    groups.append(current.joined(separator: " "))
                    current.removeAll()
                }
            }
            current.append(line)
        }

        if !current.isEmpty {
            groups.append(current.joined(separator: " "))
        }

        return groups.map {
            $0.replacingOccurrences(of: "\\s+", with: " ", options: .regularExpression)
                .trimmingCharacters(in: .whitespacesAndNewlines)
        }
        .filter { $0.count >= 80 }
    }

    private static func shouldStartNewGroup(_ line: String, previous: String?) -> Bool {
        guard let previous else { return false }
        let lower = line.lowercased()
        if lower.hasPrefix("•") || lower.hasPrefix("-") { return true }
        if line.hasPrefix("#") { return true }
        if previous.hasSuffix(":") { return false }
        let previousWords = previous.split(whereSeparator: \.isWhitespace).count
        let lineWords = line.split(whereSeparator: \.isWhitespace).count
        return previousWords < 5 || lineWords > 45
    }

    private static func score(_ text: String) -> Int {
        let lower = text.lowercased()
        var value = text.count

        let signalTerms = [
            "power", "energy", "gas", "generation", "grid", "plant", "emissions",
            "reliability", "capacity", "dispatch", "market", "infrastructure"
        ]
        for term in signalTerms where lower.contains(term) {
            value += 25
        }

        let penaltyTerms = ["comment", "reply", "follower", "connection", "premium", "message"]
        for term in penaltyTerms where lower.contains(term) {
            value -= 40
        }

        return value
    }
}
