## What and why

## Checks

- [ ] `python plugin/hooks/guard.py --self-test` and `python plugin/hooks/context.py --self-test` pass
- [ ] `claude plugin validate .` passes
- [ ] Tried in a real session with `claude --plugin-dir plugin`
- [ ] Anything under `plugin/` changed: `version` bumped in `plugin/.claude-plugin/plugin.json`, with a `CHANGELOG.md` entry
