# Security

Report a security problem privately: on this repository's Security tab, choose [Report a vulnerability](https://github.com/idan-yaron/chief-of-agents/security/advisories/new). Do not open a public issue for it.

Security problems include a hook that runs code or reads files it should not, a crash or input that turns the guard off for every call, and anything in this repository that could leak data or run code when someone installs or updates the plugin.

The guard matches patterns, and the README says it is a safety net, not a security boundary. A command written so that the guard does not ask is an ordinary bug: open a Guard report issue.

Only the latest version gets fixes.
