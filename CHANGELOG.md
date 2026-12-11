# Changelog

Versions follow `version` in `plugin/.claude-plugin/plugin.json`. Installed copies update only when it changes.

## [0.6.0] - 2026-12-11

First release in this repository.

### Added

- Orchestration rules (`rules/orchestration.md`, about 3 KB), loaded at session start and after a compaction: done means verified, delegating with self-contained briefs, model routing, approvals and continuity.
- Executor skill (`/chief-of-agents:executor`), which makes one session the lead of a long workstream: control files, a ledger, briefs, delegates sent out in waves and verified as they land, and a resume protocol that survives compactions.
- Guard, a PreToolUse hook that asks before pushes, releases, opening or merging PRs and MRs, messages under your name and tracker writes, through MCP tools, CLIs, REST clients and macOS AppleScript, including when a subagent runs them. Every check runs in linear time.
- CI on macOS, Linux and Windows that runs the self-tests and the exact hook commands through zsh, bash and sh.
