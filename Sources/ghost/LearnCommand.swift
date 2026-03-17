import Foundation
import GhostOS

struct LearnCommand {
    static func run(args: ArraySlice<String>) -> Int32 {
        let parsed = parseArgs(args)
        if parsed.showHelp {
            printUsage()
            return 0
        }

        if parsed.delaySeconds > 0 {
            print("Learning will start in \(parsed.delaySeconds)s. Switch to the target app now.")
            Thread.sleep(forTimeInterval: TimeInterval(parsed.delaySeconds))
        }

        if let error = LearningRecorder.shared.start(taskDescription: parsed.taskDescription) {
            fputs("Failed to start learning: \(error.localizedDescription)\n", stderr)
            fputs("\(error.suggestion)\n", stderr)
            return 1
        }

        let task = parsed.taskDescription ?? "未命名任务"
        print("Learning started for: \(task)")
        print("Perform the task now in the UI. Recording will auto-stop after 5 seconds of mouse inactivity.")

        while true {
            let status = LearningRecorder.shared.status()
            if !status.isRecording { break }
            Thread.sleep(forTimeInterval: 0.5)
        }

        switch LearningRecorder.shared.stop() {
        case .failure(let error):
            fputs("Learning finished but no usable actions were captured: \(error.localizedDescription)\n", stderr)
            return 2
        case .success(let (session, actions, autoStopped)):
            let payload = serialize(session: session, actions: actions, autoStopped: autoStopped)
            do {
                let data = try JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys])
                let outputPath = parsed.outputPath ?? defaultOutputPath(for: session, actions: actions)
                if let outputPath {
                    let outputURL = URL(fileURLWithPath: outputPath)
                    let outputDir = outputURL.deletingLastPathComponent()
                    try FileManager.default.createDirectory(at: outputDir, withIntermediateDirectories: true)
                    try data.write(to: outputURL)
                    let appsSummary = session.apps.sorted().joined(separator: ", ")
                    print("Learning result saved: \(outputPath)")
                    print("Summary: actions=\(actions.count), apps=\(appsSummary), auto_stopped=\(autoStopped)")
                } else if let text = String(data: data, encoding: .utf8) {
                    print(text)
                }
                return 0
            } catch {
                fputs("Failed to serialize learning result: \(error.localizedDescription)\n", stderr)
                return 1
            }
        }
    }

    private static func parseArgs(_ args: ArraySlice<String>) -> (taskDescription: String?, showHelp: Bool, delaySeconds: Int, outputPath: String?) {
        var taskParts: [String] = []
        var delaySeconds = 3
        var outputPath: String?
        var iterator = args.makeIterator()
        while let arg = iterator.next() {
            switch arg {
            case "--help", "-h":
                return (nil, true, delaySeconds, outputPath)
            case "--task":
                if let value = iterator.next() {
                    taskParts.append(value)
                }
            case "--delay":
                if let value = iterator.next(), let parsed = Int(value), parsed >= 0 {
                    delaySeconds = parsed
                }
            case "--output":
                if let value = iterator.next(), !value.isEmpty {
                    outputPath = value
                }
            default:
                taskParts.append(arg)
            }
        }

        let task = taskParts.joined(separator: " ").trimmingCharacters(in: .whitespacesAndNewlines)
        return (task.isEmpty ? nil : task, false, delaySeconds, outputPath)
    }

    private static func serialize(session: LearningSession, actions: [ObservedAction], autoStopped: Bool) -> [String: Any] {
        let primaryApp = normalizedAppName(from: session, actions: actions)
        return [
            "app": primaryApp,
            "task_description": session.taskDescription ?? "",
            "created_at": isoTimestamp(for: session.startTime),
            "duration_seconds": Int(Date().timeIntervalSince(session.startTime)),
            "action_count": actions.count,
            "auto_stopped": autoStopped,
            "source": "terminal-learn",
            "status": "raw",
            "apps": Array(session.apps).sorted(),
            "urls": session.urls,
            "actions": actions.map(serializeAction),
        ]
    }

    private static func defaultOutputPath(for session: LearningSession, actions: [ObservedAction]) -> String? {
        let cwd = FileManager.default.currentDirectoryPath
        let app = normalizedAppName(from: session, actions: actions)
        let task = slugifyTask(session.taskDescription)
        let timestamp = fileTimestamp(for: session.startTime)
        return "\(cwd)/.tmp/learn/\(app)/\(task)/\(timestamp).json"
    }

    private static func normalizedAppName(from session: LearningSession, actions: [ObservedAction]) -> String {
        let appCandidates = Array(session.apps).sorted()
        if appCandidates.count == 1, let app = appCandidates.first {
            return slugifyApp(app)
        }
        if let actionApp = actions.first(where: { !$0.appName.isEmpty })?.appName {
            return slugifyApp(actionApp)
        }
        return "unknown"
    }

    private static func slugifyTask(_ task: String?) -> String {
        guard let task, !task.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            return "unnamed-task"
        }
        let mapped = task.lowercased().map { char -> Character in
            if char.isASCII, (char.isLetter || char.isNumber) { return char }
            return "-"
        }
        let collapsed = String(mapped)
            .replacingOccurrences(of: "-+", with: "-", options: .regularExpression)
            .trimmingCharacters(in: CharacterSet(charactersIn: "-"))
        return collapsed.isEmpty ? "unnamed-task" : collapsed
    }

    private static func slugifyApp(_ app: String) -> String {
        let lower = app.lowercased()
        switch lower {
        case "codex":
            return "codex"
        case "google chrome":
            return "chrome"
        case "finder":
            return "finder"
        case "terminal", "终端":
            return "terminal"
        default:
            return slugifyTask(app)
        }
    }

    private static func isoTimestamp(for date: Date) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        return formatter.string(from: date)
    }

    private static func fileTimestamp(for date: Date) -> String {
        let formatter = DateFormatter()
        formatter.calendar = Calendar(identifier: .iso8601)
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = TimeZone.current
        formatter.dateFormat = "yyyy-MM-dd'T'HH-mm-ss"
        return formatter.string(from: date)
    }

    private static func serializeAction(_ action: ObservedAction) -> [String: Any] {
        var dict: [String: Any] = [
            "timestamp": action.timestamp,
            "app": action.appName,
            "bundle_id": action.appBundleId,
        ]
        dict["window"] = action.windowTitle ?? NSNull()
        dict["url"] = action.url ?? NSNull()
        dict["element"] = action.elementContext.map(serializeElement) ?? NSNull()

        switch action.action {
        case .click(let x, let y, let button, let count):
            dict["action_type"] = "click"
            dict["x"] = x
            dict["y"] = y
            dict["button"] = button
            dict["count"] = count
        case .typeText(let text):
            dict["action_type"] = "typeText"
            dict["text"] = text
        case .keyPress(let keyCode, let keyName, let modifiers):
            dict["action_type"] = "keyPress"
            dict["key_code"] = keyCode
            dict["key_name"] = keyName
            dict["modifiers"] = modifiers
        case .hotkey(let modifiers, let keyName):
            dict["action_type"] = "hotkey"
            dict["modifiers"] = modifiers
            dict["key_name"] = keyName
        case .appSwitch(let toApp, let toBundleId):
            dict["action_type"] = "appSwitch"
            dict["to_app"] = toApp
            dict["to_bundle_id"] = toBundleId
        case .scroll(let dx, let dy, let x, let y):
            dict["action_type"] = "scroll"
            dict["delta_x"] = dx
            dict["delta_y"] = dy
            dict["x"] = x
            dict["y"] = y
        case .secureField:
            dict["action_type"] = "secureField"
        }

        return dict
    }

    private static func serializeElement(_ element: ElementContext) -> [String: Any] {
        var dict: [String: Any] = [:]
        if let value = element.role { dict["role"] = value }
        if let value = element.title { dict["title"] = value }
        if let value = element.identifier { dict["identifier"] = value }
        if let value = element.domId { dict["dom_id"] = value }
        if let value = element.domClasses { dict["dom_classes"] = value }
        if let value = element.computedName { dict["computed_name"] = value }
        if let value = element.parentRole { dict["parent_role"] = value }
        return dict
    }

    private static func printUsage() {
        print("""
        Usage: ghost learn [--task <description>] [--delay <seconds>] [--output <path>]

        Examples:
          ghost learn --task 切换线程
          ghost learn --task 切换线程 --delay 5
          ghost learn --task 切换线程 --output /tmp/learn.json
          ghost learn 切换线程
        """)
    }
}
