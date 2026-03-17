import Foundation

/// Safe, review-first LinkedIn comment drafting workflow.
public enum LinkedInCommentWorkflow {
    public static func openAndPrepare(
        appName: String?,
        scrollAmount: Int?,
        persona: String?,
        minWords: Int?,
        maxWords: Int?,
        candidateCount: Int?
    ) -> ToolResult {
        let app = appName ?? "Google Chrome"
        let pageCheck = LinkedInFeedNavigator.ensureFeedPage(appName: app)
        guard pageCheck.success else { return pageCheck }

        _ = Actions.scroll(direction: "down", amount: scrollAmount ?? 5, appName: app, x: nil, y: nil)
        let openResult = LinkedInFeedNavigator.openVisibleCommentComposer(appName: app)
        guard openResult.success else { return openResult }

        let prepared = prepare(
            postText: nil,
            appName: app,
            persona: persona,
            minWords: minWords,
            maxWords: maxWords,
            candidateCount: candidateCount
        )
        guard prepared.success else { return prepared }

        var data = prepared.data ?? [:]
        data["open_comment_result"] = openResult.data ?? [:]
        return ToolResult(success: true, data: data)
    }

    public static func prepare(
        postText: String?,
        appName: String?,
        persona: String?,
        minWords: Int?,
        maxWords: Int?,
        candidateCount: Int?
    ) -> ToolResult {
        let sourceText: String
        let app = appName ?? "Google Chrome"
        let pageCheck = LinkedInFeedNavigator.ensureFeedPage(appName: app)
        guard pageCheck.success else { return pageCheck }

        if let postText, !postText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            sourceText = postText
        } else {
            expandVisiblePostContent(in: app)
            let readResult = Perception.readContent(appName: app, query: nil, depth: 25)
            guard readResult.success,
                  let rawContent = readResult.data?["content"] as? String
            else {
                return ToolResult(
                    success: false,
                    error: readResult.error ?? "Failed to read current LinkedIn page content",
                    suggestion: readResult.suggestion
                )
            }

            let extracted = LinkedInPostExtractor.extract(from: rawContent)
            guard !extracted.isEmpty else {
                return ToolResult(
                    success: false,
                    error: "Could not extract a visible LinkedIn post from the current page text",
                    suggestion: "Open a LinkedIn feed post so its body text is visible, then retry."
                )
            }
            sourceText = extracted
        }

        let draftResult = LinkedInCommentComposer.generate(
            postText: sourceText,
            persona: persona,
            minWords: minWords,
            maxWords: maxWords,
            candidateCount: candidateCount
        )

        guard draftResult.success else { return draftResult }

        var data = draftResult.data ?? [:]
        data["post_text"] = sourceText
        data["source_app"] = app
        return ToolResult(success: true, data: data)
    }

    public static func fillReviewedComment(commentText: String) -> ToolResult {
        let trimmed = commentText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            return ToolResult(success: false, error: "comment_text must not be empty")
        }

        let editorReady = LinkedInFeedNavigator.focusCommentEditor(appName: "Google Chrome")
        guard editorReady.success else {
            return ToolResult(
                success: false,
                error: "LinkedIn comment editor is not focused",
                suggestion: "Open the target post's comment box first, then retry filling the draft."
            )
        }

        return runRecipe(
            named: "linkedin-fill-comment-draft",
            params: ["comment_text": trimmed]
        )
    }

    private static func runRecipe(named name: String, params: [String: String]) -> ToolResult {
        guard let recipe = RecipeStore.loadRecipe(named: name) else {
            return ToolResult(
                success: false,
                error: "Recipe '\(name)' not found",
                suggestion: "Ensure bundled LinkedIn recipes are installed."
            )
        }
        return RecipeEngine.run(recipe: recipe, params: params)
    }

    private static func expandVisiblePostContent(in app: String) {
        let expandQueries = [
            "See more",
            "…see more",
            "show more",
            "展开",
            "显示更多",
            "更多",
        ]

        for query in expandQueries {
            let result = Actions.click(
                query: query,
                role: nil,
                domId: nil,
                domClass: nil,
                identifier: nil,
                appName: app,
                x: nil,
                y: nil,
                button: nil,
                count: nil
            )
            if result.success {
                Thread.sleep(forTimeInterval: 0.25)
                break
            }
        }
    }
}
