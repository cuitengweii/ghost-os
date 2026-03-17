// main.swift - Ghost OS v2 CLI entry point
//
// Thin CLI:
//   ghost mcp       Start the MCP server (used by Claude Code)
//   ghost learn     Record a workflow directly from Terminal
//   ghost setup     Interactive setup wizard
//   ghost doctor    Diagnose issues and suggest fixes
//   ghost status    Quick health check
//   ghost version   Print version

import AppKit
import ApplicationServices
import Foundation
import GhostOS

// Force CoreGraphics server connection initialization.
// ScreenCaptureKit requires a CG connection to the window server.
_ = CGMainDisplayID()

let args = CommandLine.arguments.dropFirst()
let command = args.first ?? "help"

switch command {
case "mcp":
    let server = MCPServer()
    server.run()

<<<<<<< HEAD
case "learn":
    exit(LearnCommand.run(args: args.dropFirst()))
=======
case "codex-relay":
    runCodexRelay(Array(args.dropFirst()))
>>>>>>> recovered-ai-code

case "setup":
    let wizard = SetupWizard()
    wizard.run()

case "doctor":
    var doctor = Doctor()
    doctor.run()

case "status":
    printStatus()

case "version", "--version", "-v":
    print("Ghost OS v\(GhostOS.version)")

case "help", "--help", "-h":
    printUsage()

default:
    fputs("Unknown command: \(command)\n", stderr)
    printUsage()
    exit(1)
}

// MARK: - Status

func printStatus() {
    print("Ghost OS v\(GhostOS.version)")
    print("")

    let hasAX = AXIsProcessTrusted()
    print("Accessibility: \(hasAX ? "granted" : "NOT GRANTED")")
    if !hasAX {
        print("  Run: ghost setup")
    }

    let hasScreenRecording = ScreenCapture.hasPermission()
    print("Screen Recording: \(hasScreenRecording ? "granted" : "not granted")")

    let recipes = RecipeStore.listRecipes()
    print("Recipes: \(recipes.count) installed")

    let apps = NSWorkspace.shared.runningApplications.filter { $0.activationPolicy == .regular }
    print("Running apps: \(apps.count)")

    print("")
    print(hasAX ? "Status: Ready" : "Status: Run `ghost setup` first")
}

// MARK: - Usage

func printUsage() {
    print("""
    Ghost OS v\(GhostOS.version) - Accessibility-tree MCP server for AI agents

    Usage: ghost <command>

    Commands:
      codex-relay Experimental: relay a prompt through the frontmost Codex thread
      mcp       Start the MCP server (used by Claude Code)
      learn     Record a workflow directly from Terminal
      setup     Interactive setup wizard (first-time configuration)
      doctor    Diagnose issues and suggest fixes
      status    Quick health check
      version   Print version

    Get started:
      ghost setup     Configure permissions and MCP
      ghost doctor    Check if everything is working

    Ghost OS gives AI agents eyes and hands on macOS.
    """)
}

func runCodexRelay(_ args: [String]) {
    var promptFile: String?
    var appName = "Codex"
    var threadTitle: String?
    var timeout: TimeInterval = 180
    var pollInterval: TimeInterval = 1.0
    var settleDelay: TimeInterval = 3.0
    var sendMode = CodexRelay.SendMode.returnKey

    var index = 0
    while index < args.count {
        let arg = args[index]
        switch arg {
        case "--prompt-file":
            index += 1
            promptFile = args[safe: index]
        case "--app":
            index += 1
            if let value = args[safe: index], !value.isEmpty {
                appName = value
            }
        case "--thread-title":
            index += 1
            if let value = args[safe: index], !value.isEmpty {
                threadTitle = value
            }
        case "--timeout":
            index += 1
            if let value = args[safe: index], let parsed = Double(value) {
                timeout = parsed
            }
        case "--poll-interval":
            index += 1
            if let value = args[safe: index], let parsed = Double(value) {
                pollInterval = parsed
            }
        case "--settle-delay":
            index += 1
            if let value = args[safe: index], let parsed = Double(value) {
                settleDelay = parsed
            }
        case "--send-mode":
            index += 1
            if let value = args[safe: index], let parsed = CodexRelay.SendMode(rawValue: value) {
                sendMode = parsed
            }
        case "--help", "-h":
            printCodexRelayUsage()
            exit(0)
        default:
            fputs("Unknown codex-relay option: \(arg)\n", stderr)
            printCodexRelayUsage()
            exit(1)
        }
        index += 1
    }

    guard let promptFile else {
        fputs("Missing required option: --prompt-file <path>\n", stderr)
        printCodexRelayUsage()
        exit(1)
    }

    let prompt: String
    do {
        prompt = try String(contentsOfFile: promptFile, encoding: .utf8)
    } catch {
        fputs("Failed to read prompt file: \(error)\n", stderr)
        exit(1)
    }

    let result = CodexRelay.relay(
        config: .init(
            appName: appName,
            prompt: prompt,
            threadTitle: threadTitle,
            sendMode: sendMode,
            timeout: timeout,
            pollInterval: pollInterval,
            settleDelay: settleDelay
        )
    )

    let payload = result.toDict()
    do {
        let data = try JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys])
        if let text = String(data: data, encoding: .utf8) {
            print(text)
        }
    } catch {
        fputs("Failed to encode codex-relay result: \(error)\n", stderr)
        exit(1)
    }

    exit(result.success ? 0 : 1)
}

func printCodexRelayUsage() {
    print("""
    Usage: ghost codex-relay --prompt-file <path> [options]

    Options:
      --app <name>              App name to target (default: Codex)
      --thread-title <title>    Sidebar thread title to focus before sending
      --timeout <seconds>       Total wait timeout (default: 180)
      --poll-interval <seconds> Polling interval while waiting (default: 1.0)
      --settle-delay <seconds>  Quiet period after the reply appears (default: 3.0)
      --send-mode <mode>        return | cmd-return (default: return)
    """)
}

extension Array {
    subscript(safe index: Int) -> Element? {
        guard indices.contains(index) else { return nil }
        return self[index]
    }
}
