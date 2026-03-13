import Testing
@testable import GhostOS

@Suite("LinkedIn Comment Composer")
struct LinkedInCommentComposerTests {

    @Test("Generates candidate comments within bounds")
    func generatesCandidates() throws {
        let result = LinkedInCommentComposer.generate(
            postText: """
            Natural gas plants are playing a larger balancing role as grids add more renewables, but operators still need to cut emissions, improve ramp rates, and protect affordability during winter peaks.
            """
        )

        #expect(result.success)
        let candidates = try #require(result.data?["candidates"] as? [String])
        #expect(candidates.count == 3)

        for candidate in candidates {
            let words = candidate.split(whereSeparator: \.isWhitespace).count
            #expect(words >= 20)
            #expect(words <= 100)
            #expect(candidate.hasPrefix("🔥 ") || candidate.hasPrefix("⚡ ") || candidate.hasPrefix("🌍 ") ||
                candidate.hasPrefix("✅ ") || candidate.hasPrefix("💡 ") || candidate.hasPrefix("🇨🇦 ") ||
                candidate.hasPrefix("👏 ") || candidate.hasPrefix("🚀 ") || candidate.hasPrefix("🌱 ") ||
                candidate.hasPrefix("🔋 ") || candidate.hasPrefix("🛠️ "))
        }
    }

    @Test("Rejects very short post text")
    func rejectsShortInput() {
        let result = LinkedInCommentComposer.generate(postText: "Too short")
        #expect(!result.success)
    }

    @Test("Honors candidate count and persona overrides")
    func honorsOverrides() throws {
        let result = LinkedInCommentComposer.generate(
            postText: """
            Dispatchable generation remains important for reliability, reserve margin, and industrial load growth as markets work through the practical realities of the energy transition.
            """,
            persona: "an Alberta-based gas generation engineer",
            candidateCount: 2
        )

        #expect(result.success)
        let persona = try #require(result.data?["persona"] as? String)
        let candidates = try #require(result.data?["candidates"] as? [String])
        #expect(persona == "an Alberta-based gas generation engineer")
        #expect(candidates.count == 2)
        #expect(candidates.allSatisfy { $0.contains("Alberta-based gas generation engineer") })
    }
}
