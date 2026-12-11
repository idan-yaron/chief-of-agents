# Contributing

Issues are the feedback channel. Use the Rule change form for the rules and the skill, and the Guard report form when the guard asked on a read or let a write through.

## Change the plugin

1. Edit under `plugin/`. Keep it about how agents work together: no personal preferences, company hosts, vendors, code names, machine paths or people. Those belong in each user's own `CLAUDE.md`.
2. For a guard change, add cases to `CASES` in `plugin/hooks/guard.py`: one call that should ask and one that should pass.
3. Run the checks:

   ```
   python plugin/hooks/guard.py --self-test
   python plugin/hooks/context.py --self-test
   claude plugin validate .
   ```

4. Try it in a real session: `claude --plugin-dir plugin`.
5. Bump `version` in `plugin/.claude-plugin/plugin.json` and add a `CHANGELOG.md` entry. Installed copies update only when the version changes; CI fails a pull request that changes `plugin/` without it.
6. Open a pull request against `main`. It merges, squashed, once every CI check passes.

## Limits to keep

- The rules file loads whole through a SessionStart hook, and Claude Code caps a hook's context at 10,000 characters. The context self-test fails it over the cap.
- The guard has a 10 s hook timeout, after which the call goes through. Keep every pattern linear in the command's length: no nested repeats over the whole command, and bound any repeat that can backtrack.
