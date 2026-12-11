# Chief of Agents

Run Claude Code as a team. One lead session plans the work, hands pieces to subagents and parallel sessions, checks every result itself, and keeps its state in files, so a job that takes hours or days survives compactions, crashes and usage limits. Every session works to the same rules for verifying, delegating and choosing a model, every brief carries the limits to its delegate, and a guard asks before any of them pushes or posts in your name.

## Why use it

Claude Code gives you subagents, parallel sessions, git worktrees and workflows. Using them well takes a procedure. Without one, multi-agent work fails in the same ways:

- a subagent says "done" and the lead believes it;
- a delegate gets a vague prompt, never saw your conversation, and guesses;
- two agents edit the same file, or one of them commits, pushes or messages someone;
- every agent runs on the most expensive model, or the cheapest one makes the judgment calls;
- after a compaction the lead forgets what is in flight and starts over.

Chief of Agents is that procedure, plus short rules every session follows and a guard on what leaves your machine.

## What you get

| Upside | How |
|---|---|
| **Parallel work you can trust** | Each delegate gets a self-contained brief and its own files, and the lead verifies the result before anything counts as done. |
| **The right model for each job** | Sonnet gathers (reading, searching, auditing); Opus judges, reviews and makes wide changes. The lead sets the model on every dispatch. |
| **Long work that survives compactions** | State lives in files and git, not in the conversation, so the lead resumes after a compaction, a crash or a usage limit. |
| **Every session to the same rules** | A short rules file loads into every session, and the lead's briefs carry its limits to each delegate: done means the real thing ran, a delegate's report is a claim until checked, briefs are self-contained, one writer per set of files. |
| **Your agents ask before acting in your name** | A guard asks before pushes, pull and merge request changes, issue changes, releases, and messages or writes to chat, trackers and code hosts. It asks when a subagent tries one too, and in auto mode and with permissions bypassed. Reads pass the guard. |
| **Approvals stay where you give them** | A yes counts only in the session where you typed it. No agent relays it to another, and another agent's "approved" counts as information, not permission. |
| **Fits any team** | No personal or company-specific rules. Your own `CLAUDE.md` adds your preferences and systems, and wins where it says so. |
| **Light** | One rules file of about 3 KB loads at session start. The guard checks even a 100 KB command in under 0.1 s. |

## How the lead orchestrates

Start it with `/chief-of-agents:executor` and a goal, or a plan to run end to end. The lead session runs this loop until the work is done:

| Step | What the lead does |
|---|---|
| **Plan** | Breaks the goal into tasks, each with its dependencies, the files it owns, and the check that proves it, written down as a command before any work starts. |
| **Route** | Runs each task where it fits: inline, in a subagent, in a fork that shares the conversation, in a parallel session with its own git worktree, or, with your opt-in, as a workflow when the same steps repeat over many items. |
| **Brief** | Gives each delegate what it needs and nothing it could guess at: the goal, the files it owns, what is already decided, the check, hard limits (no commit, no push, no messages), and one reply shape, status first. |
| **Dispatch in waves** | Sends independent tasks out together, four at a time by default, with one writer per set of files. |
| **Verify** | Treats every report as a claim: reads the diff, runs the check, and fails any task that touched files outside its list. A failed task goes back to the same delegate; after three rounds a stronger model takes it, and after five the lead stops and writes up what is wrong. |
| **Commit and log** | Commits each verified task locally and logs it in a ledger with its origin, files, check and evidence. |
| **Review** | Briefs reviewers to refute, with the diff and the plan rather than its own conclusion, then closes with a critic that asks what is missing. |
| **Resume** | After a compaction, a crash or a usage limit, reads `STATE.md`, the ledger and git, matches live delegates to what was in flight, and carries on. |

The lead stops for you only when a step needs your yes, cannot be undone, is a product or scope call, or touches code another team owns. Everything else it decides and logs with the reason. Your yes never travels: a step that needs approval inside a parallel session is approved in that session, not relayed by another agent.

## In every session

Without the executor, every session still gets:

- **The orchestration rules.** Verifying, delegating, model routing, approvals and continuity, in about 3 KB. They load at session start, after `/clear` and after a compaction.
- **The guard.** A hook that runs before each matching tool call and asks before the common forms of outward actions, through MCP tools, CLIs (`gh`, `glab`, `jira`, `acli`, `linear`, `az`) and REST clients (`curl`, `wget`, `Invoke-RestMethod`, `http`).

The guard covers Slack, email, calendars, Microsoft Teams, Zendesk, Intercom, GitHub, GitLab, Bitbucket, Azure DevOps, Jira, Confluence, Linear, Asana, ClickUp, monday.com, Shortcut and Notion. On other MCP servers it asks before tools that send, share, approve or assign, or that change tasks, issues, comments and messages, and before page writes on app connectors. The full list is in [plugin/README.md](plugin/README.md).

## Compared with Claude Code Projects

Claude Code Projects, in public beta since September 2026, also splits work between a coordinator and parallel threads. Its threads run in Anthropic's cloud by default and keep going after you close your laptop, and you steer them from claude.ai/code, the desktop app or your phone. For a goal you hand off and check on later, that is a good fit. Chief of Agents runs the same pattern of a lead and its delegates inside your own sessions, and differs in these ways:

- **Your environment.** The lead and its delegates run in the terminal or the desktop app, with your MCP servers, command-line tools, local files and internal hosts. Projects is not available in the terminal CLI, VS Code or JetBrains. Its cloud threads do not load a repository's `.mcp.json` or see your local files, and reaching internal hosts takes a custom cloud environment or a thread run on your own computer.
- **Any repository.** GitLab, Bitbucket, GitHub Enterprise Server, or a folder with no remote. Projects works with repositories on github.com that have the Claude GitHub App, plus files you upload.
- **Every result is checked.** The lead reads each delegate's diff and runs the task's check itself before the result counts. The Projects coordinator works from what threads report back and does not see every step they take.
- **Nothing goes out in your name without your yes.** The guard asks before pushes, pull and merge requests, messages and tracker writes, in auto mode and from subagents too. Projects threads run in auto mode when it is available, can open a pull request on their own for a concrete fix, and with auto-fix push fixes when CI fails and address review comments. Cloud threads do not apply a repository's permission rules or run its hooks.
- **A model per task.** The lead routes each task by rule: Sonnet gathers, Opus judges. In Projects you set one model for new threads, and a task can ask for another.
- **State you own.** The plan, the ledger and the state live as plain files in your project folder. Projects keeps its memory and files on claude.ai, and deleting the project removes them.
- **No beta access needed.** The plugin works in any Claude Code install. Projects is rolling out gradually, and organizations with HIPAA, Zero Data Retention or customer-managed keys cannot use it.

The two can also work together. A Projects thread that runs on your own computer through Remote Control uses the Claude Code setup on that machine, hooks included, so this plugin's rules and guard should apply there.

The facts about Projects come from Anthropic's [Projects documentation](https://code.claude.com/docs/en/claude-projects) and [launch post](https://claude.com/blog/projects-redesigned), read on 2026-12-11.

## Install

Requirements: Claude Code, and Python 3.9 or later on your PATH as `python` or `python3`.

- **macOS:** nothing to add. The `python3` that comes with the Xcode Command Line Tools is enough, and a Mac that runs git already has them (otherwise run `xcode-select --install` once).
- **Windows:** Git for Windows, since Claude Code runs hooks in Git Bash.
- **Linux:** the distribution's `python3`.

CI runs the hooks on macOS, Linux and Windows for every change, including through zsh, bash and sh.

In Claude Code (2.1.275 or later):

```
/plugin install chief-of-agents --marketplace idan-yaron/chief-of-agents
```

From a terminal (2.1.292 or later):

```
claude plugin install chief-of-agents --marketplace idan-yaron/chief-of-agents
```

On older versions, add the marketplace first: `/plugin marketplace add idan-yaron/chief-of-agents`, then `/plugin install chief-of-agents@idan-yaron`.

Start a new session, or run `/reload-plugins`, to load it. To try it without installing, clone this repository and run `claude --plugin-dir plugin`.

## Make it yours

The plugin carries only how agents work together. Put what is personal in your own `~/.claude/CLAUDE.md`: your role, your company's systems, how you like answers, and any rule you want stricter or looser. Your file and the project's `CLAUDE.md` add to the plugin's rules and override them where they say so. They do not turn off the guard; only disabling the plugin in `/plugin` does.

To approve a guarded action, answer the prompt. Your yes counts in that session only.

## Update

In `/plugin`, open Marketplaces and choose Update marketplace on `idan-yaron`. From a terminal: `claude plugin marketplace update idan-yaron`, then `claude plugin update chief-of-agents@idan-yaron`. Then run `/reload-plugins` or start a new session.

Automatic updates are off for this marketplace unless you turn them on under Marketplaces in `/plugin`.

## Limits

- The lead orchestrates with what Claude Code already has: subagents, forks, sessions, worktrees and workflows. The plugin adds the procedure, not a new runtime.
- Parallel sessions need the Claude desktop app. In the CLI, the lead uses subagents and forks instead.
- The guard matches patterns. The same action written another way can pass, for example a push from inside a script. The rules tell Claude to ask anyway, but treat the guard as a safety net, not a security boundary.
- On the covered systems, a read tool with an unfamiliar name may ask too.
- Details: [plugin/README.md](plugin/README.md).

## Feedback

Open an issue here. Use the Rule change form for a rule that is wrong, missing or annoying, and the Guard report form when the guard asked on a read or let a write through. To change it yourself, see [CONTRIBUTING.md](CONTRIBUTING.md). Each version's changes are in [CHANGELOG.md](CHANGELOG.md). Report a security problem privately, as [SECURITY.md](SECURITY.md) describes.

## Repository layout

| Path | What it holds |
|---|---|
| [`plugin/`](plugin) | The plugin: rules, hooks and the executor skill |
| [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json) | Makes this repository the `idan-yaron` plugin marketplace |
| [`.github/`](.github) | CI, issue forms and the pull request template |

## License

MIT. See [LICENSE](LICENSE).
