# Chief of Agents

Run Claude Code as a team of agents: one lead session plans, delegates, verifies every result and keeps its state in files, while every session follows the same short rules, every brief carries their limits to its delegate, and a guard asks before any of them pushes or posts in your name. For daily Claude Code users, at any company.

## What it does

| Part | What happens | When |
|---|---|---|
| Orchestration rules | `rules/orchestration.md` loads into every session as context: done means verified, how to brief and run delegates, which model for which job, approvals that never travel between sessions, and state kept in files. | At session start, after `/clear` and after a compaction |
| Executor skill | `/chief-of-agents:executor` makes the session the lead of a workstream that runs for hours or days: it plans tasks with their checks, routes each one (inline, subagent, fork, parallel session, workflow), briefs and verifies every delegate, logs results in a ledger, and resumes after a compaction or a crash. | When you start long work, or say "continue" in such a session |
| Guard | Claude Code asks you before the common forms of: `git push` (tags, branch deletes and force-pushes included); creating, commenting on, reviewing, approving or merging an MR, PR or issue, releases, project and repository changes, CI runs, secrets, variables and labels through `gh` or `glab`; ticket, work item, PR and pipeline changes through `jira`, `acli`, `linear` or `az`; `gh api` or `glab api` writes; `curl`, `wget`, `Invoke-RestMethod` or `http` writes to the APIs of the systems below; AppleScript that sends through Mail, Messages or Outlook. MCP tools that write to Slack (drafts are fine), mail, calendars, Microsoft Teams, Zendesk, Intercom, GitHub, GitLab, Bitbucket, Azure DevOps, Jira, Confluence, Linear, Asana, ClickUp, monday.com, Shortcut or Notion; on other servers, tools that send, share, approve or assign, or that change tasks, issues, comments, messages and the like, and page writes on app connectors. | Before each matching tool call, in subagents too, also in auto mode |

## Install

From the marketplace that lists it: `/plugin install chief-of-agents@<marketplace>`, or find it in `/plugin`. To try a local copy without installing it: `claude --plugin-dir <path to this folder>`.

Requirements: Python 3.9 or later on your PATH as `python` or `python3`. On macOS, the `python3` from the Xcode Command Line Tools is enough (`xcode-select --install` if git is not set up yet). On Windows, Git for Windows: without Git Bash, Claude Code runs hooks in PowerShell, where these hook commands do not parse. If Python is missing, the plugin loads neither the rules nor the guard, and Claude is told to say so in its first reply.

## Make it yours

The plugin carries only how agents work together. Put what is personal in your own `~/.claude/CLAUDE.md`: your role, your company's systems, how you like answers, and any rule you want stricter or looser. Your file and the project's `CLAUDE.md` add to the plugin's rules and override them where they say so. They do not turn off the guard; only disabling the plugin does.

To approve a guarded action, answer the prompt. Your yes counts in that session only. To turn the plugin off, disable it in `/plugin`.

## Why the rules exist

- **Done means verified.** A green unit test and a delegate's "done" are claims until the real thing ran.
- **Self-contained briefs.** A subagent never saw your conversation; whatever the brief leaves out, it guesses.
- **One writer per set of files.** Two agents editing one file produce a merge nobody reviewed.
- **Model routing.** Gathering is bounded and checkable, so a smaller model does it well; judgment fails on one missed contradiction, so it gets the larger one.
- **Approvals do not travel.** A yes typed in one session is not a yes in another, and an agent's "approved" is not yours.
- **State in files.** Whatever lives only in chat is gone after a compaction.

## Limits

- The guard matches patterns. The same action written another way can pass (a push from a script, a send through a tool it does not know). The rules tell Claude to ask anyway.
- On the MCP servers of the systems above, every tool whose name has no read verb (get, list, search, read and the like) asks, so an unfamiliar read tool may ask too. On a server named by an id, as the desktop app names connectors, a write asks only when its name says what it changes.
- A REST call asks only when its address is one of these systems' APIs and its method writes. POSTs that only read pass: Slack read methods, search and query endpoints, and GraphQL queries written inline; a GraphQL body from a file or a variable asks, since its content cannot be seen.
- Commands that only search or print text (`grep`, `echo`, `git commit -m`) do not ask for a CLI they mention, unless they run a substitution such as `$( )` or backticks.
- The rules file must stay under 10,000 characters: past that, Claude gets only a file path and the first 2,000 characters. `python hooks/context.py --self-test` checks it.
- Parallel sessions in the executor skill are a desktop app feature; in the CLI it uses subagents and forks.

## Change a rule

Found a rule that is wrong, missing or annoying? Open an issue in the repository you installed it from, with the exact line you would add or change and the case that showed it. Changes ship as a new plugin version with a note of why.
