"""SessionStart hook: adds one rules file from ../rules to the session's context.

One file per hook entry, because Claude Code caps each hook's context at 10,000 characters.
Usage: context.py <file name>
"""
import json
import os
import sys

RULES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules")
LIMIT = 10_000


def context(name: str) -> str:
    with open(os.path.join(RULES, name), encoding="utf-8") as f:
        return f.read()


def main() -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                             "additionalContext": context(sys.argv[1])}}))


def self_test() -> None:
    names = sorted(n for n in os.listdir(RULES) if n.endswith(".md"))
    assert names, "no rules files"
    for n in names:
        size = len(context(n))
        assert size < LIMIT, f"{n} is {size} characters, over the {LIMIT} hook cap"
        print(f"{n}: {size} characters")
    print("context self-test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    else:
        main()
