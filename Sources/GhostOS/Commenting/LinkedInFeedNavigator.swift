import Foundation

/// LinkedIn feed-specific heuristics for staying inside the main feed column.
public enum LinkedInFeedNavigator {
    private static let commentButtonClass = "comment-button flex-wrap"
    private static let commentNameHints = ["评论", "comment"]
    private static let likeNameHints = ["赞", "like"]

    public static func ensureFeedPage(appName: String) -> ToolResult {
        let context = Perception.getContext(appName: appName)
        guard context.success else { return context }

        let url = (context.data?["url"] as? String) ?? (context.context?.url ?? "")
        let lowerURL = url.lowercased()

        if lowerURL.contains("/messaging/") {
            return ToolResult(
                success: false,
                error: "LinkedIn messaging is open instead of a feed post",
                suggestion: "Return to linkedin.com/feed or a LinkedIn post page before commenting."
            )
        }

        let isLinkedIn = lowerURL.contains("linkedin.com")
        let isFeedLike = lowerURL.contains("/feed/") || lowerURL.contains("/posts/") || lowerURL.contains("/feed/update/")
        guard isLinkedIn && isFeedLike else {
            return ToolResult(
                success: false,
                error: "Current page is not a LinkedIn feed or post page",
                suggestion: "Open the target LinkedIn post and keep its body visible."
            )
        }

        return ToolResult(success: true, data: ["url": url])
    }

    public static func openVisibleCommentComposer(appName: String) -> ToolResult {
        let pageCheck = ensureFeedPage(appName: appName)
        guard pageCheck.success else { return pageCheck }

        if focusCommentEditor(appName: appName).success {
            return ToolResult(success: true, data: ["status": "composer_already_focused"])
        }

        let found = Perception.findElements(
            query: nil,
            role: "AXButton",
            domId: nil,
            domClass: commentButtonClass,
            identifier: nil,
            appName: appName,
            depth: 60
        )
        guard found.success,
              let elements = found.data?["elements"] as? [[String: Any]]
        else {
            return ToolResult(
                success: false,
                error: found.error ?? "Failed to search for LinkedIn comment buttons",
                suggestion: found.suggestion
            )
        }

        guard let target = selectPrimaryCommentButton(from: elements) else {
            return ToolResult(
                success: false,
                error: "No visible LinkedIn comment button found in the feed center column",
                suggestion: "Scroll the target post into view so its action bar is visible, then retry."
            )
        }

        let clickResult = Actions.click(
            query: nil,
            role: nil,
            domId: nil,
            domClass: nil,
            identifier: nil,
            appName: appName,
            x: target.centerX,
            y: target.centerY,
            button: nil,
            count: nil
        )
        guard clickResult.success else { return clickResult }

        Thread.sleep(forTimeInterval: 0.35)
        let postClickCheck = ensureFeedPage(appName: appName)
        if !postClickCheck.success {
            attemptRecoverFromMessaging(appName: appName)
            return ToolResult(
                success: false,
                error: "Comment click navigated away from the LinkedIn feed",
                suggestion: "The clicked target was ambiguous. Return to the post and retry once the action bar is clearly visible."
            )
        }

        let focusResult = focusCommentEditor(appName: appName)
        if focusResult.success {
            return ToolResult(success: true, data: [
                "status": "composer_focused_after_click",
                "x": target.centerX,
                "y": target.centerY,
            ])
        }

        return ToolResult(
            success: false,
            error: "Comment button was clicked but no comment editor became focused",
            suggestion: "Keep the target post centered and ensure the comment box is not collapsed, then retry."
        )
    }

    public static func likeVisiblePost(appName: String) -> ToolResult {
        let pageCheck = ensureFeedPage(appName: appName)
        guard pageCheck.success else { return pageCheck }

        let found = findLikeButtons(appName: appName)
        guard found.success,
              let elements = found.data?["elements"] as? [[String: Any]]
        else {
            return ToolResult(
                success: false,
                error: found.error ?? "Failed to search for LinkedIn like buttons",
                suggestion: found.suggestion
            )
        }

        let selection = selectPrimaryLikeButton(from: elements)
        if selection.alreadyLiked {
            return ToolResult(
                success: true,
                data: [
                    "status": "visible_post_already_liked",
                ]
            )
        }

        guard let target = selection.element else {
            return ToolResult(
                success: false,
                error: "No visible LinkedIn like button found in the feed center column",
                suggestion: "Scroll the target post so its action bar is visible, then retry."
            )
        }

        let clickResult = Actions.click(
            query: nil,
            role: nil,
            domId: nil,
            domClass: nil,
            identifier: nil,
            appName: appName,
            x: target.centerX,
            y: target.centerY,
            button: nil,
            count: nil
        )
        guard clickResult.success else { return clickResult }

        Thread.sleep(forTimeInterval: 0.35)
        let postClickCheck = ensureFeedPage(appName: appName)
        guard postClickCheck.success else {
            return ToolResult(
                success: false,
                error: "Like click navigated away from the LinkedIn feed",
                suggestion: "Return to the target post, keep the action bar visible, and retry."
            )
        }

        return ToolResult(success: true, data: [
            "status": "liked_visible_post",
            "x": target.centerX,
            "y": target.centerY,
        ])
    }

    public static func focusCommentEditor(appName: String) -> ToolResult {
        let context = Perception.getContext(appName: appName)
        if let focused = context.data?["focused_element"] as? [String: Any],
           (focused["role"] as? String) == "AXTextArea"
        {
            return ToolResult(success: true, data: ["status": "composer_already_focused"])
        }

        let area = Perception.findElements(
            query: nil,
            role: "AXTextArea",
            domId: nil,
            domClass: nil,
            identifier: nil,
            appName: appName,
            depth: 60
        )

        if let elements = area.data?["elements"] as? [[String: Any]],
           let target = elements.compactMap(VisibleElement.init(dict:))
            .filter({ $0.width >= 120 && $0.y >= 180 && $0.y <= 860 })
            .sorted(by: { $0.y < $1.y })
            .first
        {
            return Actions.click(
                query: nil,
                role: nil,
                domId: nil,
                domClass: nil,
                identifier: nil,
                appName: appName,
                x: target.x,
                y: target.y,
                button: nil,
                count: nil
            )
        }

        return ToolResult(success: false, error: "No visible LinkedIn comment editor found")
    }

    private static func selectPrimaryCommentButton(from elements: [[String: Any]]) -> VisibleElement? {
        let candidates = elements.compactMap(VisibleElement.init(dict:))
            .filter {
                $0.actionable &&
                $0.width >= 60 &&
                $0.x >= 140 && $0.x <= 700 &&
                $0.y >= 180 && $0.y <= 820 &&
                $0.matchesCommentHint
            }

        guard !candidates.isEmpty else { return nil }

        return candidates.sorted {
            if abs($0.y - $1.y) > 16 { return $0.y < $1.y }
            return $0.x < $1.x
        }.first
    }

    private static func findLikeButtons(appName: String) -> ToolResult {
        var combined: [[String: Any]] = []
        let searches: [(query: String?, domClass: String?)] = [
            ("赞", nil),
            ("Like", nil),
            (nil, "react-button__trigger"),
        ]
        let roles = ["AXButton", "AXCheckBox"]

        for role in roles {
            for search in searches {
                let result = Perception.findElements(
                    query: search.query,
                    role: role,
                    domId: nil,
                    domClass: search.domClass,
                    identifier: nil,
                    appName: appName,
                    depth: 60
                )

                guard result.success else { continue }
                guard let elements = result.data?["elements"] as? [[String: Any]], !elements.isEmpty else { continue }
                combined.append(contentsOf: elements)
            }
        }

        if combined.isEmpty {
            return ToolResult(success: false, error: "Failed to find any candidate LinkedIn like buttons")
        }

        return ToolResult(success: true, data: [
            "elements": combined,
            "count": combined.count,
        ])
    }

    private static func selectPrimaryLikeButton(from elements: [[String: Any]]) -> LikeButtonSelection {
        let candidates = elements.compactMap(VisibleElement.init(dict:))
            .filter {
                $0.actionable &&
                $0.width >= 60 &&
                $0.x >= 90 && $0.x <= 520 &&
                $0.y >= 180 && $0.y <= 820 &&
                $0.matchesLikeHint
            }

        guard !candidates.isEmpty else {
            return LikeButtonSelection(element: nil, alreadyLiked: false)
        }

        let sorted = candidates.sorted {
            if abs($0.y - $1.y) > 16 { return $0.y < $1.y }
            return $0.x < $1.x
        }

        if let target = sorted.first(where: { !$0.looksAlreadyLiked }) {
            return LikeButtonSelection(element: target, alreadyLiked: false)
        }

        return LikeButtonSelection(element: nil, alreadyLiked: sorted.contains(where: \.looksAlreadyLiked))
    }

    private static func attemptRecoverFromMessaging(appName: String) {
        _ = Actions.hotkey(keys: ["cmd", "["], appName: appName)
        Thread.sleep(forTimeInterval: 0.35)
    }
}

private struct VisibleElement {
    private static let commentNameHints = ["评论", "comment"]
    private static let likeNameHints = ["赞", "like"]
    private static let likedStateHints = ["已赞", "取消赞", "unlike", "remove your like", "reacted", "selected"]

    let x: Double
    let y: Double
    let width: Double
    let height: Double
    let actionable: Bool
    let name: String
    let domId: String
    let selected: Bool?

    init?(dict: [String: Any]) {
        guard let position = dict["position"] as? [String: Any],
              let x = position["x"] as? Int,
              let y = position["y"] as? Int
        else {
            return nil
        }

        let size = dict["size"] as? [String: Any]
        self.x = Double(x)
        self.y = Double(y)
        self.width = Double((size?["width"] as? Int) ?? 0)
        self.height = Double((size?["height"] as? Int) ?? 0)
        self.actionable = (dict["actionable"] as? Bool) ?? false
        self.name = ((dict["name"] as? String) ?? "").lowercased()
        self.domId = ((dict["dom_id"] as? String) ?? "").lowercased()
        self.selected = dict["selected"] as? Bool
    }

    var centerX: Double { x + max(width / 2, 1) }
    var centerY: Double { y + max(height / 2, 1) }

    var matchesCommentHint: Bool {
        Self.commentNameHints.contains(where: { hint in
            name.contains(hint) || domId.contains("social-action-bar-comment")
        })
    }

    var matchesLikeHint: Bool {
        Self.likeNameHints.contains(where: { hint in
            name.contains(hint) ||
            domId.contains("social-action-bar-like") ||
            domId.contains("react-button")
        })
    }

    var looksAlreadyLiked: Bool {
        if selected == true { return true }
        return Self.likedStateHints.contains(where: { hint in
            name.contains(hint) || domId.contains(hint)
        })
    }
}

private struct LikeButtonSelection {
    let element: VisibleElement?
    let alreadyLiked: Bool
}
