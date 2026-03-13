import Foundation

/// Lightweight LinkedIn engagement helpers for visible feed posts.
public enum LinkedInEngagementWorkflow {
    public static func likeVisiblePost(appName: String?, scrollAmount: Int?) -> ToolResult {
        let app = appName ?? "Google Chrome"
        let pageCheck = LinkedInFeedNavigator.ensureFeedPage(appName: app)
        guard pageCheck.success else { return pageCheck }

        if let scrollAmount, scrollAmount != 0 {
            _ = Actions.scroll(direction: "down", amount: scrollAmount, appName: app, x: nil, y: nil)
        }

        let likeResult = LinkedInFeedNavigator.likeVisiblePost(appName: app)
        guard likeResult.success else { return likeResult }

        var data = likeResult.data ?? [:]
        data["source_app"] = app
        return ToolResult(success: true, data: data)
    }
}
