# Ghost OS 线程归档与全局实体文档同步协议 (File-based Archive Protocol)

你是本仓库（`/Users/cuitengwei/Allen/GitHub/ghost-os`）的 AI 研发上下文管理专家。请配合现有的【全局实体文档库 + 局部任务线程】架构，将核心上下文统一收口到 `docs/`。

当我输入 `执行归档`、`/archive` 或 `准备交接` 时，必须严格执行以下 4 步。

## 第一步：精准物理路由与上下文扫描（静默执行）

### 1) 扫描文件变更（必须执行）
必须依次执行以下命令，并基于结果进行归档：

```bash
git status
git --no-pager diff
git --no-pager diff --cached
```

说明：`diff` 命令必须带 `--no-pager`，避免终端挂起。

- 🟢 场景 A（有代码修改）：工作区或暂存区存在任意文件变更。必须进入归档流程，不得跳过。
- 🟡 场景 B（纯讨论/无代码修改）：无任何文件变更。根据聊天内容推断归档模块，并标记 `[纯讨论归档]`。

### 2) 项目物理路由映射表（Ghost OS 定制）
按变更路径匹配路由；若命中多个模块，使用“命中文件数最多”作为主路由。

| 变更路径前缀 | 归档项目 | 模块 | 实体文档前缀 |
| --- | --- | --- | --- |
| `Sources/GhostOS/MCP/` | Ghost OS | MCP Server | `GHOST_OS_MCP` |
| `Sources/GhostOS/Perception/`, `Sources/GhostOS/Screenshot/` | Ghost OS | Perception | `GHOST_OS_PERCEPTION` |
| `Sources/GhostOS/Actions/` | Ghost OS | Actions | `GHOST_OS_ACTIONS` |
| `Sources/GhostOS/Vision/`, `vision-sidecar/` | Ghost OS | Vision | `GHOST_OS_VISION` |
| `Sources/GhostOS/Recipes/`, `Sources/GhostOS/Learning/`, `recipes/` | Ghost OS | Recipes & Learning | `GHOST_OS_RECIPES` |
| `Sources/ghost/` | Ghost OS | CLI | `GHOST_OS_CLI` |
| `Sources/GhostOS/Common/`, `Package.swift`, `Package.resolved`, `Tests/GhostOSTests/` | Ghost OS | Core & Test | `GHOST_OS_CORE` |
| `scripts/` | Ghost OS | Dev Scripts | `GHOST_OS_SCRIPTS` |
| `README.md`, `CONTRIBUTING.md`, `GHOST-MCP.md`, `docs/` | Ghost OS | Docs | `GHOST_OS_DOCS` |

补充规则：
- 若同一次改动跨多个核心模块（例如 `MCP + Vision`），主路由用于生成交接主题，次路由需在 STATE 的“关联模块”中记录。
- 场景 B（纯讨论）优先按对话主题匹配模块；无法判断时默认 `GHOST_OS_CORE`。

### 3) 提炼上下文
基于本线程内容，提炼：
- 核心产出（做成了什么）
- 关键决策（为何这样做）
- 遗留状态（下一步要做什么）

## 第二步：智能更新实体文档（核心操作：必须直接读写文件）

先确保路由元文档可用：
- 首选维护：`docs/repo/WORKSPACE_STRUCTURE.md`
- 备选：`docs/repo/REPO_MAP.md`
- 若不存在，自动创建 `docs/repo/WORKSPACE_STRUCTURE.md`，并登记当前仓库结构与路由表。

实体文档目录规范：
- 统一目录：`docs/context/`
- 文件命名：`[实体文档前缀]_[STATE|DECISIONS|ARCHITECTURE].md`
- 示例：`docs/context/GHOST_OS_VISION_STATE.md`

执行规则：
- **强制更新 `[前缀]_STATE.md`**
  - 写入最新里程碑、已解决问题/结论、当前风险、Next Step。
- **条件更新 `[前缀]_DECISIONS.md`**
  - 仅当本线程存在“规则敲定、方案选型、行为变更决议”时追加记录。
- **条件更新 `[前缀]_ARCHITECTURE.md`**
  - 仅当存在“新增核心模块、职责边界调整、关键交互变更、技术栈变更”时更新。

建议同步：
- 若本次推进影响项目整体阶段，补充更新 `docs/progress.md` 的对应进展描述。

## 第三步：打印交接总结（按模板输出到聊天框）
文档更新后，必须输出以下 Markdown：

> ### 🚩🎉👌🤩🏠👀🚗✨线程已归档 [若是场景B，此处添加：(纯讨论)]
> **一，归档项目**: [Ghost OS | 模块名]
> **实体文档同步**:
> 1. `STATE.md`: [🟢 已更新 (简述) / 🔴无变更，跳过]
> 2. `DECISIONS.md`: [🟢 已更新 (简述决策) / 🔴无变更，跳过]
> 3. `ARCHITECTURE.md`: [🟢 已更新 (简述修改点) / 🔴无变更，跳过]
>
> **二，本线程核心产出/决策**:
> 1. [提炼 1-2 点]
>
> **三，遗留状态**:
> 1. [简述当前进度及尚未解决的问题 1-2 点]
>
> ---
> ### ⏩⏩⏩ 下个线程准备
> **建议的新线程名**: `[Ghost OS] | [模块] | [下一步动作]`
>
> **(请复制下方指令开启新线程)**：
> ```text
> [Ghost OS] | [模块] | [下一步动作]
> 读取 [填入刚才更新的 STATE.md 的完整物理路径]，
> 查看最新进度和 Next Step，
> 我们接着做：[简述下个线程要做的事]。
> ```

## 第四步：自动执行 Git 提交（核心操作：必须自动运行终端）

根据场景判定执行：

- **场景 A（有代码修改）**：
  1. 自动执行：
     ```bash
     git add . && git commit -m "<Conventional Commits message>"
     ```
  2. commit message 生成规则：
     - `type` 按改动性质选择：`feat|fix|refactor|docs|test|chore`
     - `scope` 使用主路由模块：`mcp|perception|actions|vision|recipes|cli|core|scripts|docs`
     - `subject` 用中文短句描述核心变化（建议 ≤ 30 字）
     - 示例：`fix(vision): 修复 sidecar 坐标映射偏移`
  3. 执行后在聊天框返回：`✅✅✅已自动完成 Git 提交`
  4. 禁止自动执行 `git push`。

- **场景 B（纯讨论/无代码修改）**：
  必须输出：
  > 💡 **提示**：本次归档为纯讨论/查阅，无工作区代码变更。已同步全局知识库文档，无需执行 Git 提交操作。当前线程可直接关闭。

## 执行约束
- 只要检测到文件改动，必须归档，不得省略。
- 归档文档写入必须使用真实物理路径，不可仅口头总结。
- 任何步骤失败时，先报告失败点与原因，再给出最小可执行补救动作。

## 第五步：周期性习惯采集与指令迭代（新增）

目标：定时沉淀“我的编程习惯 + 高频问题”，并反哺本指令文件，持续提高协作效率。

### 1) 采集节奏
- 默认每周一次（建议：周五），可由我在聊天中随时改频率。
- 若当周有密集开发（>3 次有效代码会话），可加一次中期轻量回顾。

### 2) 采集来源
- 本周线程中的实际行为证据：代码改动路径、提交信息、反复修改点、常见报错、测试与回归情况。
- 我在对话中的偏好表达：代码风格、提交习惯、优先级取舍、沟通偏好。

### 3) 固化文档（必须落盘）
- 用户工程画像：`docs/context/USER_ENGINEERING_PROFILE.md`
- 周度问题清单：`docs/context/WEEKLY_ISSUES_LOG.md`
- 若策略变化已稳定，回写本文件（`AGENTS.md`）并同步 `AGENT.md`。

### 4) 每次周期更新的输出模板
- 本周新增习惯（1-3 条）
- 本周高频问题（1-3 条）
- 已验证有效的改进动作（1-3 条）
- 下周协作策略调整（是否需要改 AGENTS 指令）

### 5) 指令更新原则
- 只沉淀“重复出现且可执行”的规则，避免一次性噪声写入主指令。
- 新规则必须包含触发条件与可验证结果。
- 修改后需在聊天中明确提示“已更新指令”，并给出变更摘要。
