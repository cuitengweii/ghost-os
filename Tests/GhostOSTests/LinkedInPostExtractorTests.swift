import Testing
@testable import GhostOS

@Suite("LinkedIn Post Extractor")
struct LinkedInPostExtractorTests {

    @Test("Extracts the main post body from noisy LinkedIn text")
    func extractsPostBody() {
        let raw = """
        Home
        My Network
        LinkedIn
        Allen Cui
        2h
        As North American grids add more renewables, flexible gas generation still has a serious role to play in reliability, reserve margin, and winter peak performance. The real opportunity is pairing lower-emissions operations with better dispatch discipline so affordability and system resilience improve together.
        Like
        Comment
        Repost
        Send
        """

        let extracted = LinkedInPostExtractor.extract(from: raw)
        #expect(extracted.contains("flexible gas generation"))
        #expect(extracted.contains("system resilience"))
    }

    @Test("Prepare workflow can use explicit post text")
    func prepareWorkflowWithExplicitText() throws {
        let result = LinkedInCommentWorkflow.prepare(
            postText: "Reliable gas generation remains important for reserve margin, grid flexibility, and lower-emissions balancing as renewable penetration rises across Canada.",
            appName: nil,
            persona: nil,
            minWords: 50,
            maxWords: 100,
            candidateCount: 2
        )

        #expect(result.success)
        let candidates = try #require(result.data?["candidates"] as? [String])
        let postText = try #require(result.data?["post_text"] as? String)
        #expect(candidates.count == 2)
        #expect(postText.contains("reserve margin"))
    }

    @Test("Rejects empty reviewed comment draft")
    func rejectsEmptyReviewedComment() {
        let result = LinkedInCommentWorkflow.fillReviewedComment(commentText: "   ")
        #expect(!result.success)
    }

    @Test("Extractor ignores obvious LinkedIn chrome noise")
    func extractorIgnoresChromeNoise() {
        let raw = """
        首页
        消息
        通知
        One of the biggest obstacles to the energy transition in Latin America is not technology.
        It is technological fragmentation.
        Companies are designing integrated energy ecosystems.
        关于
        隐私政策和条款
        """

        let extracted = LinkedInPostExtractor.extract(from: raw)
        #expect(extracted.contains("technological fragmentation"))
        #expect(!extracted.contains("隐私政策"))
    }
}
