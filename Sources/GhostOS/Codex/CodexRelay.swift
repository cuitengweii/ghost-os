import AXorcist
import AppKit
import Foundation

public enum CodexRelay {

    public struct Config {
        public let appName: String
        public let prompt: String
        public let threadTitle: String?
        public let sendMode: SendMode
        public let timeout: TimeInterval
        public let pollInterval: TimeInterval
        public let settleDelay: TimeInterval

        public init(
            appName: String = "Codex",
            prompt: String,
            threadTitle: String? = nil,
            sendMode: SendMode = .returnKey,
            timeout: TimeInterval = 180,
            pollInterval: TimeInterval = 1.0,
            settleDelay: TimeInterval = 3.0
        ) {
            self.appName = appName
            self.prompt = prompt
            self.threadTitle = threadTitle
            self.sendMode = sendMode
            self.timeout = timeout
            self.pollInterval = pollInterval
            self.settleDelay = settleDelay
        }
    }

    public enum SendMode: String {
        case returnKey = "return"
        case commandReturn = "cmd-return"

        var keys: [String] {
            switch self {
            case .returnKey:
                ["return"]
            case .commandReturn:
                ["cmd", "return"]
            }
        }
    }

    public static func relay(config: Config) -> ToolResult {
        if let threadTitle = config.threadTitle, !threadTitle.isEmpty {
            let threadResult = focusThreadWithRetry(appName: config.appName, threadTitle: threadTitle)
            guard threadResult.success else {
                return threadResult
            }
        }

        let baselineResult = Perception.readContent(appName: config.appName, query: nil, depth: 40)
        let baseline = readContentString(from: baselineResult) ?? ""

        guard focusComposer(appName: config.appName) else {
            return ToolResult(
                success: false,
                error: "Could not focus the Codex composer",
                suggestion: "Open the target Codex thread and place the cursor in the message input, then retry."
            )
        }

        let typeResult = Actions.typeText(
            text: config.prompt,
            into: nil,
            domId: nil,
            appName: config.appName,
            clear: true
        )
        guard typeResult.success else {
            return ToolResult(
                success: false,
                error: typeResult.error ?? "Failed to type into Codex",
                suggestion: typeResult.suggestion
            )
        }

        let sendResult = Actions.hotkey(keys: config.sendMode.keys, appName: config.appName)
        guard sendResult.success else {
            return ToolResult(
                success: false,
                error: sendResult.error ?? "Failed to send the Codex message",
                suggestion: "Try TELEGRAM_CODEX_UI_SEND_MODE=cmd-return if Return inserts a newline in your Codex app."
            )
        }

        let deadline = Date().addingTimeInterval(config.timeout)
        var lastVisibleContent = baseline
        var lastChangeAt = Date()

        while Date() < deadline {
            Thread.sleep(forTimeInterval: config.pollInterval)

            let readResult = Perception.readContent(appName: config.appName, query: nil, depth: 40)
            guard let content = readContentString(from: readResult) else {
                continue
            }

            if content != lastVisibleContent {
                lastVisibleContent = content
                lastChangeAt = Date()
            }

            if let reply = extractHeuristicReply(from: content, baseline: baseline, sentPrompt: config.prompt),
               Date().timeIntervalSince(lastChangeAt) >= config.settleDelay
            {
                return ToolResult(
                    success: true,
                    data: [
                        "reply": reply,
                        "send_mode": config.sendMode.rawValue,
                    ]
                )
            }
        }

        if let partialReply = extractHeuristicReply(
            from: lastVisibleContent,
            baseline: baseline,
            sentPrompt: config.prompt
        ) {
            return ToolResult(
                success: true,
                data: [
                    "reply": partialReply,
                    "send_mode": config.sendMode.rawValue,
                    "note": "Reply extracted after timeout fallback.",
                ]
            )
        }

        let suffix = diffSuffix(after: baseline, current: lastVisibleContent)
        return ToolResult(
            success: false,
            data: suffix.isEmpty ? nil : ["visible_suffix": suffix],
            error: "Timed out waiting for a Codex reply",
            suggestion: "Keep the target Codex thread in the foreground and ensure the app is allowed to finish generating."
        )
    }

    private static func focusComposer(appName: String) -> Bool {
        let focusResult = FocusManager.focus(appName: appName)
        guard focusResult.success else {
            return false
        }
        Thread.sleep(forTimeInterval: 0.3)

        guard let app = NSWorkspace.shared.runningApplications.first(where: {
            $0.localizedName?.localizedCaseInsensitiveContains(appName) == true
        }), let appElement = Element.application(for: app.processIdentifier)
        else {
            return false
        }

        var options = ElementSearchOptions()
        options.maxDepth = 40
        let searchRoot = appElement.focusedWindow() ?? appElement
        let textAreas = searchRoot.searchElements(byRole: "AXTextArea", options: options)
        let target = textAreas
            .filter { $0.frame() != nil }
            .sorted { lhs, rhs in
                guard let lFrame = lhs.frame(), let rFrame = rhs.frame() else { return false }
                if lFrame.minY == rFrame.minY {
                    return lFrame.width > rFrame.width
                }
                return lFrame.minY < rFrame.minY
            }
            .first ?? textAreas.first

        guard let target else {
            return false
        }

        if target.isActionable() {
            do {
                try target.click()
            } catch {
                _ = target.setValue(true, forAttribute: "AXFocused")
            }
        } else {
            _ = target.setValue(true, forAttribute: "AXFocused")
        }

        Thread.sleep(forTimeInterval: 0.2)
        return true
    }

    private static func focusThread(appName: String, threadTitle: String) -> ToolResult {
        let focusResult = FocusManager.focus(appName: appName)
        guard focusResult.success else {
            return ToolResult(
                success: false,
                error: "Could not focus Codex before switching threads"
            )
        }
        Thread.sleep(forTimeInterval: 0.3)

        guard let app = NSWorkspace.shared.runningApplications.first(where: {
            $0.localizedName?.localizedCaseInsensitiveContains(appName) == true
        }), let appElement = Element.application(for: app.processIdentifier)
        else {
            return ToolResult(success: false, error: "Application '\(appName)' not found")
        }

        let searchRoot = appElement.focusedWindow() ?? appElement
        var options = ElementSearchOptions()
        options.maxDepth = 60
        options.caseInsensitive = true

        let matches = searchRoot.searchElements(matching: threadTitle, options: options)
            .filter { $0.frame() != nil }
            .sorted { lhs, rhs in
                guard let lFrame = lhs.frame(), let rFrame = rhs.frame() else { return false }
                if lFrame.minX == rFrame.minX {
                    return lFrame.minY < rFrame.minY
                }
                return lFrame.minX < rFrame.minX
            }

        guard let target = matches.first(where: { element in
            guard let frame = element.frame() else { return false }
            return frame.minX < 260
        }) ?? matches.first
        else {
            return ToolResult(
                success: false,
                error: "Telegram target thread '\(threadTitle)' not found",
                suggestion: "Create the dedicated thread first or update TELEGRAM_CODEX_UI_THREAD_TITLE."
            )
        }

        do {
            try target.click()
        } catch {
            _ = target.setValue(true, forAttribute: "AXFocused")
            do {
                try target.click()
            } catch {
                return ToolResult(
                    success: false,
                    error: "Failed to switch to thread '\(threadTitle)': \(error)"
                )
            }
        }

        Thread.sleep(forTimeInterval: 0.4)
        return ToolResult(success: true, data: ["thread_title": threadTitle])
    }

    private static func focusThreadWithRetry(appName: String, threadTitle: String) -> ToolResult {
        var lastResult = ToolResult(success: false, error: "Unknown thread focus failure")
        for attempt in 1...3 {
            let result = focusThread(appName: appName, threadTitle: threadTitle)
            if result.success {
                return result
            }
            lastResult = result
            if attempt < 3 {
                Thread.sleep(forTimeInterval: 0.5)
            }
        }
        return lastResult
    }

    private static func readContentString(from result: ToolResult) -> String? {
        guard result.success else {
            return nil
        }
        return result.data?["content"] as? String
    }

    static func extractHeuristicReply(from content: String, baseline: String, sentPrompt: String) -> String? {
        let baselineLines = normalizedLines(from: baseline)
        let currentLines = normalizedLines(from: content)
        guard !currentLines.isEmpty else {
            return nil
        }

        let promptSequence = normalizedLines(from: sentPrompt)
        let promptLines = Set(promptSequence)
        var baselineCounts: [String: Int] = [:]
        for line in baselineLines {
            baselineCounts[line, default: 0] += 1
        }

        let candidateLines: [String]
        if let anchorIndex = lastPromptAnchor(in: currentLines, promptSequence: promptSequence) {
            candidateLines = Array(currentLines.suffix(from: anchorIndex + promptSequence.count))
        } else {
            candidateLines = currentLines
        }

        var newLines: [String] = []
        for line in candidateLines {
            let remaining = baselineCounts[line, default: 0]
            if remaining > 0 {
                baselineCounts[line] = remaining - 1
                continue
            }
            if promptLines.contains(line) {
                continue
            }
            newLines.append(line)
        }

        let reply = compactReplyLines(newLines)
        guard isLikelyFinalReply(reply) else {
            return nil
        }
        return reply
    }

    private static func lastPromptAnchor(in currentLines: [String], promptSequence: [String]) -> Int? {
        guard !promptSequence.isEmpty, currentLines.count >= promptSequence.count else {
            return nil
        }

        var lastMatch: Int?
        let limit = currentLines.count - promptSequence.count
        if limit < 0 {
            return nil
        }

        for start in 0...limit {
            let window = Array(currentLines[start..<(start + promptSequence.count)])
            if window == promptSequence {
                lastMatch = start
            }
        }

        return lastMatch
    }

    private static func normalizedLines(from text: String) -> [String] {
        text
            .split(separator: "\n")
            .map { String($0).trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { line in
                !line.isEmpty &&
                !line.hasPrefix("[button]") &&
                line != "+" &&
                line != "-" &&
                !line.hasPrefix("已处理") &&
                !line.hasPrefix("要求后续变更") &&
                !line.contains("正在思考") &&
                !line.contains("正在运行") &&
                !line.hasPrefix("Telegram bot connected:") &&
                !line.hasPrefix("Reply mode:") &&
                !line.hasPrefix("Proxy env:") &&
                !line.contains("Reconnecting...")
            }
    }

    private static func compactReplyLines(_ lines: [String]) -> String {
        guard !lines.isEmpty else {
            return ""
        }

        var merged: [String] = []
        for line in lines {
            if let last = merged.last, shouldMerge(previous: last, current: line) {
                merged[merged.count - 1] = last + line
            } else {
                merged.append(line)
            }
        }

        return merged.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private static func shouldMerge(previous: String, current: String) -> Bool {
        if previous.count <= 12 || current.count <= 12 {
            return true
        }

        let prevLast = previous.unicodeScalars.last
        let currFirst = current.unicodeScalars.first

        let punctuation = CharacterSet(charactersIn: "。！？；：，、,.!?;:")
        if let prevLast, punctuation.contains(prevLast) {
            return false
        }
        if let currFirst, punctuation.contains(currFirst) {
            return true
        }
        return false
    }

    private static func isLikelyFinalReply(_ reply: String) -> Bool {
        let trimmed = reply.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            return false
        }

        let compact = trimmed.replacingOccurrences(of: "\n", with: "")
        if compact.contains("正在思考") || compact.contains("正在运行") {
            return false
        }

        if compact == "Codex" || compact == "终端" || compact == "设置" {
            return false
        }

        if looksTruncated(trimmed) {
            return false
        }

        let hasCodeFence = trimmed.contains("```")
        let hasSentencePunctuation = compact.contains { scalar in
            "。！？；：.!?;:`".contains(scalar)
        }
        let hasEnoughText = compact.count >= 8

        return hasCodeFence || hasSentencePunctuation || hasEnoughText
    }

    private static func looksTruncated(_ reply: String) -> Bool {
        guard let lastLine = reply
            .split(separator: "\n", omittingEmptySubsequences: true)
            .last
            .map({ String($0).trimmingCharacters(in: .whitespacesAndNewlines) }),
            !lastLine.isEmpty
        else {
            return false
        }

        if lastLine.hasSuffix("pr") || lastLine.hasSuffix("pri") || lastLine.hasSuffix("prin") {
            return true
        }

        if lastLine.hasSuffix("=") || lastLine.hasSuffix("(") || lastLine.hasSuffix("[") || lastLine.hasSuffix("{") {
            return true
        }

        let codey = lastLine.contains("=") || lastLine.contains("(") || lastLine.contains("[") || lastLine.contains("{")
        if codey, let tail = lastLine.split(whereSeparator: { !$0.isLetter }).last, tail.count <= 4 {
            return true
        }

        let opens = lastLine.filter { $0 == "(" }.count
        let closes = lastLine.filter { $0 == ")" }.count
        if opens > closes {
            return true
        }

        return false
    }

    static func diffSuffix(after baseline: String, current: String) -> String {
        guard !baseline.isEmpty, current.hasPrefix(baseline) else {
            return current
        }
        return String(current.dropFirst(baseline.count)).trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
