"""PreToolUse guard: asks before actions that leave the machine in the user's name.

Returns "ask" for pushes, PR, MR, issue and release changes, CI and repository settings, tracker and chat
writes through CLIs, REST clients and MCP tools, and messages sent through AppleScript. Prints nothing
otherwise, so the normal permission flow decides. It matches patterns, so the same action written another
way can pass. An error inside this script asks; a missing Python or a timeout lets the call through.
"""
import json
import re
import sys

WORD = r"(?:[^\s\"']|\"[^\"]*\"|'[^']*')+"
GIT = (r"\bgit(?:\.exe)?[\"']?(?:\s+(?:-[cC]\s+" + WORD + r"|--(?:git-dir|work-tree|namespace|config-env)\s+" + WORD
       + r"|--[\w-]+(?:=" + WORD + r")?))*\s+")
METHOD = r"(?i:POST|PUT|PATCH|DELETE)"

SHELL_ASK = [
    (re.compile(GIT + r"(?:(?:subtree|lfs)\s+)?push\b"), "git push changes a remote"),
    (re.compile(r"\bgh(?:\.exe)?\s+(?:(?:pr|issue)\s+(?:create|new|comment|review|merge|close|reopen|edit|ready|revert|update-branch"
                r"|delete|transfer|lock|unlock|pin|unpin)|release\s+(?:create|delete|edit|upload)"
                r"|repo\s+(?:create|delete|archive|unarchive|edit|rename|fork)|gist\s+(?:create|new|edit|delete)"
                r"|project\s+(?:close|copy|create|delete|edit|field-create|field-delete|item-add|item-archive|item-create"
                r"|item-delete|item-edit|link|mark-template|unlink))\b"),
     "a PR, issue, comment, release, project or repository change under your name"),
    (re.compile(r"\bglab(?:\.exe)?\s+(?:(?:mr|issue)\s+(?:create|new|for|note(?!\s+list\b)|approve|revoke|merge|rebase|close|reopen"
                r"|update|delete)|release\s+(?:create|delete|update|upload)"
                r"|repo\s+(?:create|delete|transfer|update|mirror|publish|fork)|snippet\s+(?:create|new))\b"),
     "an MR, issue, note, release or repository change under your name"),
    (re.compile(r"\bgh(?:\.exe)?\s+(?:(?:secret|variable)\s+(?:set|delete)|label\s+(?:create|edit|delete|clone)"
                r"|workflow\s+(?:run|enable|disable)|run\s+(?:rerun|cancel|delete)|repo\s+sync)\b"
                r"|\bglab(?:\.exe)?\s+(?:ci\s+(?:run|run-trig|trigger|retry|cancel|delete)|variable\s+(?:set|update|delete)"
                r"|label\s+(?:create|edit|delete)|schedule\s+(?:run|create|update|delete))\b"),
     "a CI run, a secret or a repository setting"),
]
HEREDOC = re.compile(r"<<-?\s*([\"']?)([\w.-]*[A-Za-z_][\w.-]*)\1")
# A heredoc body is commands only when a shell or ssh reads it (bash <<EOF, cat <<EOF | sh, ssh host <<EOF).
SHELL = re.compile(r"(?:^|[\s|;&(])(?:\S*[/\\])?(?:bash|sh|zsh|dash|ksh|pwsh|powershell|ssh|source|eval)(?:\.exe)?(?=\s|$)",
                   re.IGNORECASE)
HERESTRING = re.compile(r"@([\"'])[ \t]*\r?\n")
# PowerShell that runs text as code: its here-strings are commands, not data.
EVALUATE = re.compile(r"\b(?:Invoke-Expression|iex)\b", re.IGNORECASE)
CLI_WHY = "a ticket, work item, PR or pipeline change under your name"
REST_WHY = "a write to a tracker, chat or code-host API"


def skip_to(cmd: str, i: int, end_line) -> int:
    """Index of the line break that ends the first line after i for which end_line(line) is true, or len(cmd)."""
    j, n = i, len(cmd)
    while j < n:
        k = cmd.find("\n", j)
        k = n if k < 0 else k
        if end_line(cmd[j:k]):
            return k
        j = k + 1
    return n


def commands(cmd: str, powershell: bool = False) -> list:
    """Split a command line into shell commands, in one pass so long input stays linear. Quotes, comments, line
    continuations, heredocs and PowerShell here-strings are honored; a query string's & (a=1&b=2) does not split."""
    esc = "`" if powershell else "\\"
    evaluated = powershell and EVALUATE.search(cmd)
    out, cur, quote, i, n, heredoc = [], [], "", 0, len(cmd), None
    while i < n:
        c = cmd[i]
        if quote:
            # Escapes: backslash (bash) or backtick (PowerShell) in double quotes, backslash in bash $'...'.
            if (quote == '"' and c == esc or quote == "$'" and c == "\\") and i + 1 < n:
                cur.append(c)
                i += 1
                c = cmd[i]
            elif c == quote[-1]:
                quote = ""
            cur.append(c)
        elif c in "\r\n":
            out.append("".join(cur))
            cur = []
            if heredoc:
                term, shell = heredoc
                heredoc = None
                if not shell:
                    i = skip_to(cmd, i + 1, lambda line: line.strip() == term)
        elif c == "#" and (not cur or cur[-1] in " \t"):
            k = cmd.find("\n", i)
            i = (n if k < 0 else k) - 1
        elif powershell and not evaluated and c == "@" and HERESTRING.match(cmd, i):
            # A PowerShell here-string is one argument: keep a placeholder, skip its text up to the closing '@ or "@.
            close = cmd[i + 1] + "@"
            cur.append(" here-string ")
            j = cmd.find("\n", i) + 1
            while 0 < j < n and not cmd.startswith(close, j):
                j = cmd.find("\n", j) + 1
            i = n if j <= 0 or j >= n else j + 1
        elif c == "<" and not heredoc and cmd.startswith("<<", i) and not cmd.startswith("<<<", i):
            m = HEREDOC.match(cmd, i)
            if m:
                eol = cmd.find("\n", m.end())
                line = "".join(cur) + cmd[m.end():n if eol < 0 else eol]
                heredoc = (m.group(2), bool(SHELL.search(line)))
                cur.append(m.group(0))
                i = m.end() - 1
            else:
                cur.append(c)
        elif c == esc and i + 1 < n and cmd[i + 1] in "\r\n":
            cur.append(" ")
            i += 2 if cmd[i + 1] == "\r" and i + 2 < n and cmd[i + 2] == "\n" else 1
        elif c == esc and i + 1 < n:
            # An escaped character outside quotes (\" in bash, `" in PowerShell) is a literal, not a quote or separator.
            cur.append(c + cmd[i + 1])
            i += 1
        elif c in "\"'":
            quote = "$'" if c == "'" and not powershell and cur and cur[-1] == "$" else c
            cur.append(c)
        elif c in ";|" or (c == "&" and not (cur and (cur[-1].isalnum() or cur[-1] in "_=") and i + 1 < n
                                              and (cmd[i + 1].isalnum() or cmd[i + 1] == "_"))):
            out.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    out.append("".join(cur))
    return out


# CLIs found anywhere in a command (loops, xargs, bash -c, ssh), case-sensitive as typed, so prose such as
# "the Linear API" in a commit message does not ask. Repeats are bounded so each match attempt stays short.
OPTS = r"(?:\s+--?\w[\w-]*(?:[=\s](?!-)(?!(?:{})(?![\w-]))\S+)?){{0,8}}"
CLI_ASK = re.compile(
    r"(?<![\w.-])(?:jira(?:\.exe)?[\"']?" + OPTS.format(r"issues?|epics?|sprints?")
    + r"\s+(?:issues?" + OPTS.format(r"create|edit|update|modify|assign|asg|move|mv|transition|link|unlink|clone|delete"
                                       r"|remove|rm|del|watch|comments?|worklog|list|view")
    + r"\s+(?:create|edit|update|modify|assign|asg|move|mv|transition|link|unlink|clone|delete|remove|rm|del"
    r"|watch|comments?\s+add|worklog\s+add)|epics?\s+(?:create|add|remove|rm|unassign)|sprints?\s+(?:add|close))"
    r"|acli(?:\.exe)?[\"']?" + OPTS.format(r"jira|admin")
    + r"\s+(?:jira" + OPTS.format(r"workitem|project|field|filter") + r"\s+(?:workitem\s+(?!(?:view|search|list)(?![\w-])|(?:comment|attachment|watcher)[\s-]+list(?![\w-]))"
    r"[a-z][\w-]*"
    r"|project\s+(?:archive|create|delete|restore|update)|field\s+(?:cancel-delete|create|delete)"
    r"|filter\s+(?:add-favourite|change-owner))|admin\s+user\s+(?:activate|cancel-delete|deactivate|delete))"
    r"|linear(?:\.exe)?[\"']?" + OPTS.format(r"issue|project|initiative|document|docs|team|milestone|m|api")
    + r"\s+(?:issue\s+(?:start|complete|cancel|create|update|archive|unarchive|delete|attach|(?:git|jj)\s+start|gh\s+pr"
    r"|comment\s+(?:add|update))|(?:project|initiative|document|docs)\s+comment\s+add|project\s+(?:create|update)"
    r"|team\s+(?:create|autolinks)|(?:milestone|m)\s+(?:create|update|delete)|(?:document|docs)\s+(?:create|update|delete)"
    r"|api)"
    r"|az(?:\.cmd|\.exe)?[\"']?" + OPTS.format(r"repos|boards|pipelines|devops|artifacts")
    + r"\s+(?:repos|boards|pipelines|devops|artifacts)(?:\s+[a-z][\w-]*){0,4}?\s+(?:create|update|delete|remove|add|set-vote"
    r"|run|queue|cancel|upload|publish|lock|unlock|install|uninstall|enable|disable|abandon|pause|resume|approve|retry"
    r"|submit|convert|reset|reset-all|set|set-backlog-iteration|set-default-iteration|now))(?![\w-])")
# Commands that only search or print text: a CLI named in their arguments is text, unless something in them runs:
# $( ) other than $(cat <<EOF, a bash backtick, a PowerShell parenthesis, or a line break outside that heredoc form.
TEXT_CMD = re.compile(r"^\s*(?:grep|egrep|fgrep|rg|ag|ack|findstr|select-string|sls|echo|printf|write-output|write-host|sed|awk"
                      r"|git(?:\s+-[Cc]\s+\S+|\s+--?[\w-]+(?:=\S+)?){0,6}\s+(?:commit|log|grep|tag|show))(?:\.exe)?\s",
                      re.IGNORECASE)
RUNS_BASH = re.compile(r"\$\((?!\s*cat\s+<<)|`")
CAT_HEREDOC = re.compile(r"\$\(\s*cat\s+<<")
# A command word, then conditions on the rest of the same shell command, each matched once from the first command word
# so long input stays linear: (start, [(condition, wanted)], reason).
CMD_ASK = [
    (re.compile(r"\b(?:gh|glab)(?:\.exe)?\s+api\b", re.IGNORECASE),
     [(re.compile(r"[\s\S]*?(?:\s-X\s*[\"']?" + METHOD + r"|\s--method[\s=]+[\"']?" + METHOD + r"|\s-[fF]\s"
                  r"|\s--(?:raw-)?field[\s=]|\s--(?:input|form)[\s=])", re.IGNORECASE), True)],
     "a write through the gh or glab API"),
    (re.compile(r"\bgh(?:\.exe)?\s+(?:pr|issue)\s+develop\b"), [(re.compile(r"[\s\S]*?\s(?:--list|-l)\b"), False)],
     "a PR, issue, comment, release, project or repository change under your name"),
    (re.compile(r"(?<![\w.-])az(?:\.cmd|\.exe)?\s+devops\s+invoke(?![\w-])"),
     [(re.compile(r"[^\n]*?--http-method[\s=]+[\"']?" + METHOD), True)], CLI_WHY),
]

# REST calls: the client, the systems' API addresses, and the request method each client implies.
CLIENT = re.compile(r"(?:^|[\s(/\\`'\"])(curl|wget|invoke-restmethod|invoke-webrequest|irm|iwr|https?|xh|az(?:\.cmd|\.exe)?"
                    r"\s+rest)(?:\.exe)?(?=[\s'\"`])", re.IGNORECASE)
# Matched once per token: scanning the whole text would backtrack on a long run of word characters.
TOKEN = re.compile(r"[^\s'\"`()=,;<>]+")
URL = re.compile(r"(?:https?://)?((?:[\w-]+\.)+[\w-]+|localhost|\[[0-9a-fA-F:.]+\])(?::\d+)?(/\S*)?", re.IGNORECASE)
LOCAL = re.compile(r"^(?:localhost|127(?:\.\d+){3}|0\.0\.0\.0|\[::1\]|[\w.-]+\.localhost)$")
LOCAL_PREFIX = re.compile(r"(?:https?://)?(?:localhost|127(?:\.\d+){3}|0\.0\.0\.0|\[::1\]|[\w.-]+\.localhost)(?:[:/]|$)",
                          re.IGNORECASE)
API_PATH = re.compile(r"/rest/(?:api|agile|servicedeskapi)/|/api/v[34](?:/|$)|/api/graphql(?:/|$|\?)|/_apis/")
# An address kept in a variable whose name says what it is ("$SLACK_WEBHOOK_URL", "${JIRA_URL}").
VAR_TARGET = re.compile(r"\$\{?\w*(?:SLACK|JIRA|ATLASSIAN|CONFLUENCE|GITHUB|GITLAB|LINEAR|NOTION|ASANA|CLICKUP|MONDAY|TEAMS"
                        r"|WEBHOOK|ZENDESK|INTERCOM|BITBUCKET|SHORTCUT|AZURE|ADO|CI_API_V4)", re.IGNORECASE)
API_TARGET = re.compile(
    r"^(?:[\w-]+\.)*(?:atlassian\.(?:net|com)|(?:api|uploads)\.github\.com|api\.linear\.app|dev\.azure\.com|visualstudio\.com"
    r"|api\.clickup\.com|api\.monday\.com|api\.notion\.com|hooks\.slack\.com|graph\.microsoft\.com|webhook\.office\.com"
    r"|powerplatform\.com|logic\.azure\.com|api\.bitbucket\.org|api\.app\.shortcut\.com|api\.(?:eu\.|au\.)?intercom\.io)(?:/|$)"
    r"|^(?:app\.asana\.com|(?:[\w-]+\.)?slack\.com|[\w-]+\.zendesk\.com)/api/"
    r"|^(?:gmail|www)\.googleapis\.com/(?:upload/)?(?:gmail|calendar)/")
# Flags stay case-sensitive: curl -f, -x and -D are reads; -F, -X and -d are not. A method kept in a variable ($m) is
# unknown and counts as a write.
CURL_METHOD = re.compile(r"\s(?:-[a-zA-Z]{0,6}X\s*|--request[\s=]+)[\"']?(\$?\{?[A-Za-z]+)")
CURL_DATA = re.compile(r"\s-[a-zA-Z]{0,6}[dFT]|\s--(?:data(?:-raw|-binary|-urlencode|-ascii)?|json|form(?:-string)?"
                       r"|upload-file)(?![\w-])")
CURL_GET = re.compile(r"\s-[a-zA-Z]{0,6}G(?![\w-])|\s--get(?![\w-])")
WGET_METHOD = re.compile(r"\s--method[\s=]+[\"']?(\$?\{?[A-Za-z]+)")
WGET_DATA = re.compile(r"\s--(?:post-data|post-file|body-data|body-file)(?![\w-])")
PS_METHOD = re.compile(r"\s-Me(?:t(?:h(?:o(?:d)?)?)?)?[\s:]+[\"']?(\$?\{?[A-Za-z]+)", re.IGNORECASE)
AZ_METHOD = re.compile(r"\s(?:--method|-m)[\s=]+[\"']?(\$?\{?[A-Za-z]+)")
# httpie and xh take the method as the word right before the address.
HTTPIE_METHOD = re.compile(r"\s[\"']?(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)[\"']?\s+[\"']?(?:https?://|:|\$|[\w-]+\.[\w-])",
                           re.IGNORECASE)
HTTPIE_DATA = re.compile(r"\s(?:-f|--form|--raw)(?![\w-])|\s(?!-)[^\s=:'\"]+(?::=@?|=@?)(?!=)")
PS_SPLAT = re.compile(r"\bMethod\s*=\s*[\"']?(?:Post|Put|Patch|Delete)\b", re.IGNORECASE)
PS_CLIENT = re.compile(r"\b(?:Invoke-RestMethod|Invoke-WebRequest|irm|iwr)\b", re.IGNORECASE)
# POSTs that only read: Slack Web API read methods, GraphQL queries written inline, search and query endpoints.
SLACK_API = re.compile(r"^(?:[\w-]+\.)?slack\.com/api/([\w.]*)")
SLACK_READ = re.compile(r"^(?:search\.[\w.]+|auth\.test|[\w.]+\.(?:list|info|history|replies|members|get\w*|lookup\w*"
                        r"|count\w*))$")
GRAPHQL = re.compile(r"/graphql|^api\.(?:linear\.app|monday\.com)")
# A request body as written: a GraphQL POST is a read only when every body is a literal with no file (@), variable ($)
# or command substitution in it.
BODY_ARG = re.compile(r"(?:\s-[a-z]{0,6}d|\s--data[\w-]*|\s--json|\s(?i:-Body)|\s--body)[\s=:]*"
                      r"(\"(?:[^\"\\]|\\.)*\"|'[^']*'|\S+)")
FILE_INPUT = re.compile(r"-InFile|\s--input\s", re.IGNORECASE)
# A known API host inside a token whose host is a variable (https://${SITE}.atlassian.net/...).
HOST_HINT = re.compile(r"atlassian\.(?:net|com)|api\.github\.com|api\.linear\.app|dev\.azure\.com|api\.clickup\.com"
                       r"|api\.monday\.com|api\.notion\.com|slack\.com/api|hooks\.slack\.com|graph\.microsoft\.com"
                       r"|api\.bitbucket\.org|api\.app\.shortcut\.com|zendesk\.com/api|intercom\.io", re.IGNORECASE)
SEARCH_PATH = re.compile(r"/(?:search|query|_search)(?:/jql|/approximate-count)?/?(?:\?|$)|/wiql/?(?:\?|$)"
                         r"|/(?:databases|data_sources)/[^/]+/query/?(?:\?|$)")


def covered(host: str, path: str) -> bool:
    host = host.lower()
    return not LOCAL.match(host) and bool(API_PATH.search(path) or API_TARGET.match(host + path))


def api_targets(text: str) -> list:
    out = []
    for token in TOKEN.findall(text):
        token = re.sub(r"^-\w+:", "", token)  # PowerShell -Uri:https://...
        m = URL.match(token)
        if m and covered(m.group(1), m.group(2) or ""):
            out.append((m.group(1).lower(), m.group(2) or ""))
        elif "$" in token and (API_PATH.search(token) or HOST_HINT.search(token)) and not LOCAL_PREFIX.match(token):
            # The host is a variable ("$BASE/rest/api/3/issue"): judge by the rest of the address.
            h = HOST_HINT.search(token)
            out.append(((h.group(0) if h else "").lower(), token[token.find("/", token.find("$")):]))
    return out


def request_method(client: str, rest: str) -> str:
    if client == "curl":
        pattern, data = CURL_METHOD, CURL_DATA.search(rest) and not CURL_GET.search(rest)
    elif client == "wget":
        pattern, data = WGET_METHOD, WGET_DATA.search(rest)
    elif client in ("invoke-restmethod", "invoke-webrequest", "irm", "iwr"):
        pattern, data = PS_METHOD, None
    elif client.startswith("az"):
        pattern, data = AZ_METHOD, None
    else:
        pattern, data = HTTPIE_METHOD, HTTPIE_DATA.search(rest)
    found = pattern.findall(rest)
    if found:
        return "POST" if found[-1].startswith("$") else found[-1].upper()
    return "POST" if data else "GET"


def literal_query(rest: str, cmd_lower: str) -> bool:
    """True when every request body is written out in full and nothing in the command mentions a mutation."""
    if "mutation" in cmd_lower or FILE_INPUT.search(rest):
        return False
    bodies = BODY_ARG.findall(rest)
    return bool(bodies) and not any(b.lstrip("\"'").startswith("@") or "$" in b or "`" in b for b in bodies)


def post_read(host: str, path: str, query_read: bool) -> bool:
    slack = SLACK_API.match(host + path)
    if slack:
        return bool(SLACK_READ.match(slack.group(1)))
    if GRAPHQL.search(host + path):
        return query_read
    return bool(SEARCH_PATH.search(path))


def rest_write(part: str, cmd: str, cache: dict) -> bool:
    m = CLIENT.search(part)
    if not m:
        return False
    client, rest = " ".join(m.group(1).lower().split()), part[m.end():]
    targets = api_targets(rest)
    method = request_method(client, rest)
    if not targets:
        # The address may sit in a variable set earlier in the same command line.
        if "$" not in rest or method not in ("POST", "PUT", "PATCH", "DELETE"):
            return False
        if VAR_TARGET.search(rest):
            return True
        if "cmd" not in cache:
            cache["cmd"] = api_targets(cmd)
        targets = cache["cmd"]
        if not targets:
            return False
    if method in ("PUT", "PATCH", "DELETE"):
        return True
    if method != "POST":
        return False
    if "lower" not in cache:
        cache["lower"] = cmd.lower()
    query_read = literal_query(rest, cache["lower"])
    return not all(post_read(h, p, query_read) for h, p in targets)


def text_only(part: str, powershell: bool) -> bool:
    if not TEXT_CMD.match(part):
        return False
    if powershell:
        return "(" not in part and "\n" not in part
    return not RUNS_BASH.search(part) and ("\n" not in part or bool(CAT_HEREDOC.search(part)))


OSASCRIPT = re.compile(r"\bosascript\b")
APPLE_MAIL_APP = re.compile(r"(?:\bapplication\s+|\bApplication\(\s*)[\"'](?:Mail|Messages|Microsoft Outlook|Outlook)[\"']",
                            re.IGNORECASE)
APPLE_SEND = re.compile(r"\b(?:send|reply|forward)\b", re.IGNORECASE)


def command_reason(cmd: str, powershell: bool = False) -> str:
    cache: dict = {}
    for part in commands(cmd, powershell):
        if CLI_ASK.search(part) and not text_only(part, powershell):
            return CLI_WHY
        for start, conditions, why in CMD_ASK:
            m = start.search(part)
            if m and all(bool(c.match(part, m.end())) == wanted for c, wanted in conditions):
                return why
        if rest_write(part, cmd, cache):
            return REST_WHY
    # PowerShell splatting puts the method and the address in statements before the call.
    if PS_CLIENT.search(cmd) and PS_SPLAT.search(cmd) and api_targets(cmd):
        return REST_WHY
    # macOS AppleScript that sends mail or a message; checked on the whole command, as the script often sits in a heredoc.
    if OSASCRIPT.search(cmd) and APPLE_MAIL_APP.search(cmd) and APPLE_SEND.search(cmd):
        return "a message under your name through Mail, Messages or Outlook"
    return ""


# Servers or tools of these systems: every tool that is not a read asks.
MCP_SYSTEM = re.compile(r"slack|gmail|(?<![a-z])mail|outlook|calendar|zendesk|github|gitlab|atlassian|jira|confluence"
                        r"|linear|intercom", re.IGNORECASE)
# The same for these, matched as whole words of the server or tool name (not "shortcuts", not "bloomberg").
SYSTEM_WORDS = {"teams", "msteams", "asana", "clickup", "monday", "notion", "bitbucket", "ado", "azuredevops", "loom", "jsm",
                "talent", "teamwork"}
# Server name only: Shortcut's tools carry no system word (stories-create), and run_shortcut is Apple Shortcuts.
SERVER_WORDS = {"shortcut"}
SYSTEM_PAIRS = ({"azure", "devops"}, {"focus", "area"})
MCP_READ = re.compile(
    r"^(?:(?:google[_-])?(?:slack|gmail|mail|outlook|calendar|zendesk|github|gitlab|jira|confluence|linear|intercom"
    r"|teams|asana|clickup|monday|shortcut|notion|bitbucket)[_-])?"
    r"(?:get|list|search|read|fetch|find|count|export|preview|download|lookup|check|batch_get|bulk_get|view|describe"
    r"|suggest|discover|compare|query|my|filter|retrieve|typeahead|browse|show)(?=[_-]|[A-Z]|$)"
    r"|^(?:mr|issue)_discussions$"
    r"|^drafts?(?:[_-](?![\w-]*(?:send|publish|share|submit|pull|merge))[\w-]*)?$"
    r"|^(?![\w-]*(?:publish|send[_-]?draft|share|submit|pull|merge))[\w-]*[_-]drafts?(?:[_-](?:messages?|emails?|mail|reply))?$"
    r"|^(?:atlassianUserInfo|executeRead)$")
# Word-level rules for names that put the verb later (notion-ai-search, stories-get-by-id, listChatMessages).
READ_VERBS = {"get", "list", "search", "read", "fetch", "find", "count", "export", "preview", "download", "lookup", "check",
              "view", "describe", "discover", "compare", "query", "filter", "retrieve", "typeahead", "browse", "show", "diff",
              "scan", "extract", "wait", "ask", "whoami", "suggest"}
# A name with no verb at all and one of these words is a read (workspace_info, board_insights, auth_status).
READ_NOUNS = {"info", "schema", "insights", "catalog", "status", "summary", "metadata"}
# These verbs reach other people whatever they act on.
OUTWARD = {"send", "reply", "forward", "share", "unshare", "invite", "approve", "unapprove", "decline", "decide",
           "merge", "assign", "unassign", "reassign", "transition", "react", "mention", "notify", "submit", "vote", "revoke",
           "grant"}
# Housekeeping in the owner's own mailbox (label_message, trash_thread): not asked for on its own.
PERSONAL = {"label", "labels", "unlabel", "trash", "untrash", "spam", "star", "unstar", "draft", "drafts"}
MAILBOX = {"message", "thread", "mail", "email"}
WRITE_VERBS = {"create", "update", "upsert", "delete", "remove", "add", "send", "post", "reply", "forward", "set", "unset",
               "change", "move", "merge", "close", "reopen", "assign", "unassign", "reassign", "transition", "archive",
               "unarchive", "restore", "upload", "share", "invite", "publish", "schedule", "edit", "patch", "put", "write",
               "save", "start", "stop", "complete", "apply", "submit", "approve", "unapprove", "decline", "reject", "react",
               "pin", "unpin", "link", "unlink", "convert", "duplicate", "copy", "clone", "fork", "spawn", "execute", "run",
               "trigger", "manage", "finalize", "mark", "label", "unlabel", "trash", "untrash", "respond", "attach", "import",
               "enable", "disable", "rename", "push", "commit", "lock", "unlock", "resolve", "unresolve", "accept", "dismiss",
               "cancel", "retry", "rerun", "deploy", "vote", "grant", "revoke", "join", "leave", "subscribe", "unsubscribe",
               "follow", "unfollow", "notify", "do", "insert", "replace", "modify", "append", "abort", "transfer", "sync",
               "toggle", "reset", "mention", "kick", "mute", "unmute", "promote", "hide", "unhide", "prioritize",
               "reprioritize", "star", "unstar", "unshare", "decide", "prepare", "recover", "retire", "comment", "open"}
STRONG_WRITE = {"create", "update", "upsert", "delete", "remove", "replace", "add", "send", "post", "write", "merge", "edit",
                "set", "move", "save", "insert", "modify", "publish"}
# Things others see or share: a write verb with one of these asks on any server. Not branch, table or entity: local git,
# database and memory servers use them for the owner's own data.
SHARED = {"task", "subtask", "item", "issue", "story", "epic", "project", "board", "column", "group", "comment", "reply",
          "message", "chat", "channel", "thread", "reaction", "ticket", "work", "pull", "pr", "mr", "merge", "review",
          "reviewer", "milestone", "cycle", "sprint", "goal", "record", "member", "form", "notification", "conversation",
          "assignee", "dependency", "iteration", "objective", "initiative", "repository", "repo", "gist", "pipeline",
          "workflow", "automation", "alert", "document", "attachment", "customer", "release", "status", "dashboard", "widget",
          "workspace", "view", "team", "wiki", "follower", "allocation", "ask", "action", "event"}
# On a server named by an id (a desktop-app connector to a hosted service) these count as shared too.
CONNECTOR_SHARED = {"branch", "page", "table", "entity", "relation", "artifact", "block"}
ID_SERVER = re.compile(r"^(?=[^-]*\d)[a-z]?[0-9a-f]{6,}(?:-[0-9a-f]{4,})*$", re.IGNORECASE)
# Azure DevOps names are domain then noun; only the write twins carry a verb (wit_work_item_write).
ADO_DOMAIN = re.compile(r"^(?:core|wit|work|repo|pipelines|build|release|wiki|testplan|search|advsec)(?:_|$)")
WORD_PART = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")


def parts(tool: str) -> list:
    return [w.lower() for w in WORD_PART.findall(tool)]


def name_words(name: str) -> set:
    # Camel case and separators both: getBitbucketRepo, claude_ai_ClickUp, Azure_DevOps.
    return set(parts(name)) | set(re.split(r"[^a-z0-9]+", name.lower()))


def nouns(raw: list) -> set:
    return {w[:-3] + "y" if w.endswith("ies") else w[:-1] if w.endswith("s") and not w.endswith(("ss", "us")) else w
            for w in raw}


def verbs(raw: list) -> list:
    # "request" is a verb only first (request_copilot_review); later it is a noun (pull_request).
    return [w for i, w in enumerate(raw) if w in READ_VERBS or w in WRITE_VERBS or (i == 0 and w == "request")]


def is_read(tool: str) -> bool:
    raw = parts(tool)
    # A write right after "or" or "and" makes the whole tool a write (find_or_create_issue, search_and_replace), but not a
    # noun that is also a verb (get_pr_and_comment_threads).
    if any(w in ("or", "and") and i + 1 < len(raw) and raw[i + 1] in STRONG_WRITE for i, w in enumerate(raw)):
        return False
    if MCP_READ.search(tool):
        return True
    found = verbs(raw)
    if found:
        # POST then search or query is a search sent by POST (API-post-search, post-database-query).
        return found[0] in READ_VERBS or (found[0] == "post" and bool({"search", "query"} & set(found[1:])))
    return bool(ADO_DOMAIN.match(tool) or READ_NOUNS & set(raw))


def is_system(server: str, tool: str) -> bool:
    w = name_words(server) | name_words(tool)
    return bool(MCP_SYSTEM.search(f"{server} {tool}") or w & SYSTEM_WORDS or any(p <= w for p in SYSTEM_PAIRS)
                or name_words(server) & SERVER_WORDS)


def shared_write(server: str, tool: str) -> bool:
    raw = parts(tool)
    found = set(verbs(raw))
    if not found or (PERSONAL & set(raw) and nouns(raw) & MAILBOX):
        return False
    if ID_SERVER.match(server) and (nouns(raw) & CONNECTOR_SHARED or tool.endswith("_write")):
        return True
    return bool(found & OUTWARD or nouns(raw) & SHARED)


# Unprefixed names, as on servers whose name is an id.
MCP_POST = re.compile(
    r"^(?:send|reply|forward)(?=_|[A-Z]|$)|_comment$|_merge_request_note$"
    r"|^(?:create|update)_ticket$|^(?:bulk_update|merge)_tickets$|^apply_macro$|^set_macros_active$"
    r"|^(?:create|update)_(?:article|article_translation|macro|organization|help_center_\w+)$"
    r"|^(?:add_user_to_organization|update_user|save_qa_scorecard\w*|update_mcp_settings|submit_mcp_feedback|share_file)$"
    r"|^(?:create|merge|update)_(?:pull|merge)_request$|^(?:push_files|create_or_update_file|create_issue|update_issue)$"
    r"|^(?:create_update|executeWrite|executeDestructive)$")


def mcp_reason(tool_name: str) -> str:
    server, _, tool = tool_name[len("mcp__"):].rpartition("__")
    # The Claude app's own local servers (session tools, scheduled tasks) change nothing others see.
    if not server or server.startswith("ccd_") or server == "scheduled-tasks" or is_read(tool):
        return ""
    if is_system(server, tool):
        return f"a write to chat, mail, a calendar, a tracker, a wiki or a code host ({tool})"
    if MCP_POST.search(tool) or shared_write(server, tool):
        return f"a message, post or change others see ({tool})"
    return ""


def decide(data: dict) -> tuple:
    name = str(data.get("tool_name") or "")
    inp = data.get("tool_input") or {}
    if name in ("Bash", "PowerShell"):
        cmd = str(inp.get("command") or "")
        for pattern, why in SHELL_ASK:
            if pattern.search(cmd):
                return "ask", f"{why}: needs your yes"
        why = command_reason(cmd, name == "PowerShell")
        if why:
            return "ask", f"{why}: needs your yes"
    elif name.startswith("mcp__"):
        why = mcp_reason(name)
        if why:
            return "ask", f"{why}: needs your yes"
    return "", ""


def main() -> None:
    try:
        decision, reason = decide(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))
    except Exception as e:
        decision, reason = "ask", f"guard error ({type(e).__name__}), asking instead"
    if decision:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                                 "permissionDecisionReason": f"chief-of-agents: {reason}"}}))


BS = chr(92)
CASES = [
    ("Bash", {"command": "git push"}, "ask"),
    ("Bash", {"command": "git push origin main --tags"}, "ask"),
    ("Bash", {"command": "git -C \"C:/a b/repo\" push -f"}, "ask"),
    ("Bash", {"command": "cd repo && git push origin --delete old"}, "ask"),
    ("Bash", {"command": "git -c http.sslVerify=false push"}, "ask"),
    ("Bash", {"command": "git -c core.sshCommand=\"ssh -i key\" push"}, "ask"),
    ("PowerShell", {"command": "git push; git status"}, "ask"),
    ("PowerShell", {"command": "git.exe push origin main"}, "ask"),
    ("PowerShell", {"command": f"& \"C:{BS}Program Files{BS}Git{BS}cmd{BS}git.exe\" push"}, "ask"),
    ("Bash", {"command": "git subtree push --prefix dist origin gh-pages"}, "ask"),
    ("Bash", {"command": "git lfs push origin main"}, "ask"),
    ("Bash", {"command": "git commit -m x\ngit push"}, "ask"),
    ("Bash", {"command": "gh pr create --fill"}, "ask"),
    ("Bash", {"command": "gh pr new --fill"}, "ask"),
    ("Bash", {"command": "gh pr comment 12 --body \"looks good\""}, "ask"),
    ("Bash", {"command": "gh pr review 12 --approve"}, "ask"),
    ("Bash", {"command": "gh issue create -t bug -b body"}, "ask"),
    ("Bash", {"command": "gh issue comment 5 -b \"done\""}, "ask"),
    ("Bash", {"command": "gh release create v1"}, "ask"),
    ("Bash", {"command": "gh repo delete a/b --yes"}, "ask"),
    ("Bash", {"command": "glab mr merge 12"}, "ask"),
    ("Bash", {"command": "glab mr note 12 -m \"looks good\""}, "ask"),
    ("Bash", {"command": "glab mr approve 12"}, "ask"),
    ("Bash", {"command": "glab issue create -t bug -d body"}, "ask"),
    ("Bash", {"command": "glab api --hostname gitlab.example.com projects/1/merge_requests/2/notes -X POST -f body=hi"}, "ask"),
    ("Bash", {"command": "glab api projects/1/merge_requests/2/notes --method=POST --raw-field body=x"}, "ask"),
    ("Bash", {"command": "gh api repos/a/b/issues/1/comments -f body=x"}, "ask"),
    ("Bash", {"command": "gh api repos/a/b/issues/1/comments --input body.json"}, "ask"),
    ("mcp__0f1e2d3c-4b5a__slack_send_message", {}, "ask"),
    ("mcp__plugin_design_slack__slack_schedule_message", {}, "ask"),
    ("mcp__0f1e2d3c-4b5a__slack_add_list_comment", {}, "ask"),
    ("mcp__0f1e2d3c-4b5a__slack_complete_file_upload", {}, "ask"),
    ("mcp__slack__slack_post_message", {}, "ask"),
    ("mcp__1a2b3c4d-5e6f__send_message", {}, "ask"),
    ("mcp__1a2b3c4d-5e6f__send_draft", {}, "ask"),
    ("mcp__1a2b3c4d-5e6f__reply", {}, "ask"),
    ("mcp__google_workspace__send_gmail_message", {}, "ask"),
    ("mcp__2b3c4d5e-6f70__create_event", {}, "ask"),
    ("mcp__gcal__google_calendar_create_event", {}, "ask"),
    ("mcp__3c4d5e6f-7081__update_ticket", {}, "ask"),
    ("mcp__3c4d5e6f-7081__update_user", {}, "ask"),
    ("mcp__3c4d5e6f-7081__create_help_center_section", {}, "ask"),
    ("mcp__4d5e6f70-8192__share_file", {}, "ask"),
    ("mcp__github__create_pull_request", {}, "ask"),
    ("mcp__github__push_files", {}, "ask"),
    ("mcp__gitlab__create_merge_request_note", {}, "ask"),
    ("mcp__mcp-atlassian__jira_add_comment", {}, "ask"),
    ("mcp__mcp-atlassian__jira_transition_issue", {}, "ask"),
    ("mcp__mcp-atlassian__confluence_update_page", {}, "ask"),
    ("mcp__plugin_design_atlassian__createJiraIssue", {}, "ask"),
    ("mcp__plugin_design_atlassian__addCommentToJiraIssue", {}, "ask"),
    ("mcp__work__createJiraIssue", {}, "ask"),
    ("Bash", {"command": "git --work-tree x push"}, "ask"),
    ("Bash", {"command": "gh workflow run deploy.yml"}, "ask"),
    ("Bash", {"command": "gh secret set TOKEN < t.txt"}, "ask"),
    ("Bash", {"command": "glab ci run"}, "ask"),
    ("Bash", {"command": "glab variable set KEY v"}, "ask"),
    ("mcp__slack__slack_publish_draft", {}, "ask"),
    ("Bash", {"command": "git status && git log --oneline -5"}, ""),
    ("Bash", {"command": "git commit -m \"fix the push button\""}, ""),
    ("Bash", {"command": "git commit -F msg.txt"}, ""),
    ("Bash", {"command": "gh pr view 12 && glab mr list"}, ""),
    ("Bash", {"command": "gh issue list && glab issue view 4"}, ""),
    ("Bash", {"command": "gh release list && glab release view v1"}, ""),
    ("Bash", {"command": "glab api --hostname gitlab.example.com projects/1/merge_requests"}, ""),
    ("Bash", {"command": "grep -n push src/app.js"}, ""),
    ("TodoWrite", {"todos": []}, ""),
    ("mcp__0f1e2d3c-4b5a__slack_send_message_draft", {}, ""),
    ("mcp__0f1e2d3c-4b5a__slack_read_channel", {}, ""),
    ("mcp__0f1e2d3c-4b5a__slack_get_file_upload_url", {}, ""),
    ("mcp__1a2b3c4d-5e6f__create_draft", {}, ""),
    ("mcp__1a2b3c4d-5e6f__get_message", {}, ""),
    ("mcp__2b3c4d5e-6f70__suggest_time", {}, ""),
    ("mcp__3c4d5e6f-7081__search_tickets", {}, ""),
    ("mcp__mcp-atlassian__jira_get_issue", {}, ""),
    ("mcp__mcp-atlassian__jira_search", {}, ""),
    ("mcp__mcp-atlassian__jira_batch_get_changelogs", {}, ""),
    ("mcp__mcp-atlassian__confluence_search_user", {}, ""),
    ("mcp__plugin_design_atlassian__getJiraIssue", {}, ""),
    ("mcp__plugin_design_atlassian__searchJiraIssuesUsingJql", {}, ""),
    ("mcp__plugin_design_atlassian__atlassianUserInfo", {}, ""),
    ("mcp__ccd_session_mgmt__send_message", {}, ""),
    ("mcp__gitlab__get_merge_request", {}, ""),
    ("mcp__gitlab__mr_discussions", {}, ""),
    ("mcp__gitlab__my_issues", {}, ""),
    ("mcp__gitlab__discover_tools", {}, ""),
    ("mcp__crm__get_email_thread", {}, ""),
    ("mcp__claude-artifacts__publish_version", {}, ""),
    ("Bash", {"command": "glab mr note list 12 && gh issue develop --list 12"}, ""),
    ("Bash", {"command": "gh run list && gh workflow list && glab ci status && glab variable list"}, ""),
    ("mcp__google_workspace__draft_gmail_message", {}, ""),
    ("mcp__gcal__google_calendar_list_events", {}, ""),
    ("mcp__claude_ai_Zendesk__bulk_get_ticket_conversations", {}, ""),
    ("mcp__hubspot__hubspot-list-email-campaigns", {}, ""),
    ("Bash", {"command": "gh project item-add 1 --owner me --url https://github.com/a/b/issues/1"}, "ask"),
    ("Bash", {"command": "gh project create --owner me --title x"}, "ask"),
    ("Bash", {"command": "jira issue create -tBug -s\"x\" --no-input"}, "ask"),
    ("Bash", {"command": "jira issue move ISSUE-1 \"In Progress\""}, "ask"),
    ("Bash", {"command": "jira issue comment add ISSUE-1 \"done\""}, "ask"),
    ("Bash", {"command": "acli jira workitem create --summary \"x\" --project \"T\" --type \"Task\""}, "ask"),
    ("Bash", {"command": "acli jira workitem transition --key T-1 --status Done"}, "ask"),
    ("Bash", {"command": "linear issue create --title x"}, "ask"),
    ("Bash", {"command": "linear issue comment add ABC-1 -b x"}, "ask"),
    ("Bash", {"command": "az repos pr create --title x --source-branch f"}, "ask"),
    ("Bash", {"command": "az repos pr set-vote --id 5 --vote approve"}, "ask"),
    ("Bash", {"command": "az boards work-item create --title x --type Bug"}, "ask"),
    ("Bash", {"command": "az pipelines run --name build"}, "ask"),
    ("Bash", {"command": "az devops invoke --area wit --resource workitems --http-method PATCH --in-file p.json"}, "ask"),
    ("Bash", {"command": "curl -X POST https://x.atlassian.net/rest/api/3/issue -H \"Content-Type: application/json\" -d '{}'"}, "ask"),
    ("Bash", {"command": "curl -sX POST --data @body.json \"https://api.linear.app/graphql\""}, "ask"),
    ("Bash", {"command": "curl -d 'text=hi' https://hooks.slack.com/services/T/B/X"}, "ask"),
    ("Bash", {"command": "curl --json '{\"text\":\"hi\"}' https://hooks.slack.com/services/T/B/X"}, "ask"),
    ("Bash", {"command": "curl -X DELETE \"https://gitlab.example.com/api/v4/projects/1/issues/2?a=1&b=2\""}, "ask"),
    ("Bash", {"command": "curl \"https://gitlab.example.com/api/v4/projects/1/notes?a=1&b=2\" -d body=x"}, "ask"),
    ("Bash", {"command": "curl -F file=@a.png https://slack.com/api/files.upload"}, "ask"),
    ("Bash", {"command": "wget --post-data='x' https://api.clickup.com/api/v2/list/1/task"}, "ask"),
    ("Bash", {"command": "http POST https://api.app.shortcut.com/api/v3/stories name=x"}, "ask"),
    ("PowerShell", {"command": "Invoke-RestMethod -Uri \"https://dev.azure.com/o/p/_apis/wit/workitems/`$Bug?api-version=7.1\""
                                " -Method Post -Body $b"}, "ask"),
    ("PowerShell", {"command": "irm -Method PATCH https://api.notion.com/v1/pages/abc -Body $b"}, "ask"),
    ("mcp__asana__create_tasks", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__create_tasks", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__add_comment", {}, "ask"),
    ("mcp__monday__create_item", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__change_item_column_values", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__create_update", {}, "ask"),
    ("mcp__notion__notion-create-pages", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__notion-update-page", {}, "ask"),
    ("mcp__clickup__clickup_send_chat_message", {}, "ask"),
    ("mcp__teams-mcp__update_chat_message", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__mcp_graph_teams_postChannelMessage", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__set_chat_message_reaction", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__do_action", {}, "ask"),
    ("mcp__shortcut__stories-create", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__stories-create-comment", {}, "ask"),
    ("mcp__ado__wit_work_item_write", {}, "ask"),
    ("mcp__ado__repo_create_branch", {}, "ask"),
    ("mcp__ado__pipelines_run", {}, "ask"),
    ("mcp__bitbucket__create_pull_request", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__save_issue", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__issue_write", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__executeWrite", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__createJsmRequest", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__update_pull_request_draft_state", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__share_document", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__create_issue_label", {}, "ask"),
    ("Bash", {"command": "gh project list --owner me && gh project view 1 && gh project item-list 1"}, ""),
    ("Bash", {"command": "jira issue list && jira issue view ISSUE-1"}, ""),
    ("Bash", {"command": "acli jira workitem view T-1 && acli jira workitem search --jql x"}, ""),
    ("Bash", {"command": "linear issue view ABC-1 && linear issue mine"}, ""),
    ("Bash", {"command": "az repos pr list && az boards work-item show --id 1"}, ""),
    ("Bash", {"command": "az devops invoke --area wit --resource workitems --route-parameters id=1"}, ""),
    ("Bash", {"command": "curl -fsSL https://api.github.com/repos/a/b"}, ""),
    ("Bash", {"command": "curl -sD - https://x.atlassian.net/rest/api/3/myself"}, ""),
    ("Bash", {"command": "curl -x proxy:8080 https://api.notion.com/v1/users"}, ""),
    ("Bash", {"command": "curl -X GET https://api.clickup.com/api/v2/team"}, ""),
    ("Bash", {"command": "curl -X POST https://example.com/api -d x"}, ""),
    ("Bash", {"command": "curl https://api.github.com/a && echo -d done"}, ""),
    ("Bash", {"command": "echo \"linear algebra api\""}, ""),
    ("mcp__asana__get_tasks", {}, ""),
    ("mcp__9f8e7d6c-5b4a__search_tasks", {}, ""),
    ("mcp__monday__get_board_items_page", {}, ""),
    ("mcp__monday__workspace_info", {}, ""),
    ("mcp__notion__notion-fetch", {}, ""),
    ("mcp__notion__notion-ai-search", {}, ""),
    ("mcp__clickup__clickup_filter_tasks", {}, ""),
    ("mcp__teams__mcp_graph_chat_listChatMessages", {}, ""),
    ("mcp__shortcut__stories-get-by-id", {}, ""),
    ("mcp__shortcut__labels-list", {}, ""),
    ("mcp__ado__wit_work_item", {}, ""),
    ("mcp__ado__repo_pull_request", {}, ""),
    ("mcp__ado__pipelines_build_log", {}, ""),
    ("mcp__bitbucket__listBitbucketRepoPullRequests", {}, ""),
    ("mcp__atlassian__executeRead", {}, ""),
    ("mcp__linear__extract_images", {}, ""),
    ("mcp__1a2b3c4d-5e6f__label_message", {}, ""),
    ("mcp__1a2b3c4d-5e6f__trash_thread", {}, ""),
    ("mcp__1a2b3c4d-5e6f__update_message_labels", {}, ""),
    ("mcp__3c4d5e6f-7081__post-contact-search-contacts", {}, ""),
    ("Bash", {"command": "curl https://api.github.com/repos/a/b/issues \\\n  -d '{\"title\":\"x\"}'"}, "ask"),
    ("Bash", {"command": "curl -X POST -H 'Authorization: Bearer t' \\\n  -d 'channel=C1' \\\n  https://slack.com/api/chat.postMessage"},
     "ask"),
    ("Bash", {"command": "curl -X POST -d '{\n  \"parent\": 1\n}' https://api.notion.com/v1/pages"}, "ask"),
    ("Bash", {"command": "curl -d 'text=a; b' https://hooks.slack.com/services/T/B/X"}, "ask"),
    ("Bash", {"command": "gh api repos/a/b/issues/1/comments \\\n  -f body=x"}, "ask"),
    ("PowerShell", {"command": "Invoke-RestMethod -Method Post `\n  -Uri https://api.notion.com/v1/pages -Body $b"}, "ask"),
    ("PowerShell", {"command": "$p = @{Uri='https://api.notion.com/v1/pages'; Method='Post'; Body=$b}; Invoke-RestMethod @p"},
     "ask"),
    ("PowerShell", {"command": "irm https://api.notion.com/v1/pages -Method:Post -Body $b"}, "ask"),
    ("Bash", {"command": "acli jira workitem comment create --key KEY-1 --body \"x\""}, "ask"),
    ("Bash", {"command": "acli jira workitem comment --key \"KEY-1\" --body \"This is a comment\""}, "ask"),
    ("Bash", {"command": "acli jira workitem watcher remove --key TEST-1 --user 5b10"}, "ask"),
    ("Bash", {"command": "jira issue mv ISSUE-1 Done"}, "ask"),
    ("Bash", {"command": "jira issue rm ISSUE-1"}, "ask"),
    ("Bash", {"command": "jira -p PROJ issue create -tBug -s x --no-input"}, "ask"),
    ("PowerShell", {"command": "jira.exe issue asg ISSUE-1 me"}, "ask"),
    ("Bash", {"command": "jira issue comments add ISSUE-1 \"done\""}, "ask"),
    ("Bash", {"command": "jira epic unassign ISSUE-1"}, "ask"),
    ("Bash", {"command": "http https://hooks.slack.com/services/T/B/X text=hi"}, "ask"),
    ("Bash", {"command": "curl -X \"DELETE\" https://api.github.com/repos/a/b/issues/1"}, "ask"),
    ("Bash", {"command": "curl --form-string 'text=hi' https://slack.com/api/chat.postMessage"}, "ask"),
    ("Bash", {"command": "curl -dtext=hi https://hooks.slack.com/services/T/B/X"}, "ask"),
    ("Bash", {"command": "/usr/bin/curl -X POST https://api.linear.app/graphql -d @q.json"}, "ask"),
    ("Bash", {"command": "az rest --method post --url https://graph.microsoft.com/v1.0/me/sendMail --body @m.json"}, "ask"),
    ("Bash", {"command": "curl -X POST https://www.googleapis.com/gmail/v1/users/me/messages/send -d @m.json"}, "ask"),
    ("mcp__9f8e7d6c-5b4a__drafts_send", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__send-draft", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__find_or_create_issue", {}, "ask"),
    ("mcp__linear__search_and_replace", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__create_pr", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__create_mr", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__createEvent", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__insert_event", {}, "ask"),
    ("PowerShell", {"command": "Invoke-RestMethod -Uri https://api.github.com/repos/a/b -Method Get"}, ""),
    ("Bash", {"command": "curl -X POST https://slack.com/api/conversations.history -d channel=C1"}, ""),
    ("Bash", {"command": "curl -X POST https://api.notion.com/v1/search -d '{\"query\":\"x\"}'"}, ""),
    ("Bash", {"command": "curl -X POST https://x.atlassian.net/rest/api/3/search/jql -d '{\"jql\":\"project = A\"}'"}, ""),
    ("Bash", {"command": "curl -G --data-urlencode 'query=type:ticket' https://x.zendesk.com/api/v2/search.json"}, ""),
    ("Bash", {"command": "curl -X POST http://localhost:3000/api/graphql -d '{\"query\":\"{a}\"}'"}, ""),
    ("Bash", {"command": "curl -X POST https://api.github.com/graphql -d '{\"query\":\"query { viewer { login } }\"}'"}, ""),
    ("Bash", {"command": "git commit -m \"Use the Linear API for issue create\""}, ""),
    ("Bash", {"command": "wget -T 30 -qO- https://api.github.com/repos/a/b"}, ""),
    ("Bash", {"command": "http --auth-type=bearer https://api.github.com/repos/a/b"}, ""),
    ("mcp__scheduled-tasks__create_scheduled_task", {}, ""),
    ("mcp__claude-artifacts__pin_artifact", {}, ""),
    ("mcp__claude-artifacts__db_write", {}, ""),
    ("mcp__claude-artifacts__reply_comment", {}, "ask"),
    ("mcp__memory__create_entities", {}, ""),
    ("mcp__memory__create_relations", {}, ""),
    ("mcp__postgres__create_table", {}, ""),
    ("mcp__git__git_create_branch", {}, ""),
    ("mcp__XcodeBuildMCP__build_run_sim", {}, ""),
    ("mcp__shortcuts__run_shortcut", {}, ""),
    ("mcp__bloomberg__update_watchlist", {}, ""),
    ("mcp__1a2b3c4d-5e6f__agents_get_merge_proposal", {}, ""),
    ("mcp__github__convert_pull_request_to_draft", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__comment_on_issue", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__open_pull_request", {}, "ask"),
    ("Bash", {"command": "jira issue -p PROJ create -s x"}, "ask"),
    ("Bash", {"command": "acli jira --debug workitem create --summary x"}, "ask"),
    ("Bash", {"command": "az artifacts universal publish --feed f --name n --version 1.0.0 --path ."}, "ask"),
    ("PowerShell", {"command": "gh.exe project item-add 1 --owner me --url u"}, "ask"),
    ("PowerShell", {"command": "Invoke-RestMethod -Uri https://api.notion.com/v1/pages -Me Post -Body $b"}, "ask"),
    ("Bash", {"command": "URL=https://api.github.com/repos/a/b/issues; curl -X POST \"$URL\" -d @i.json"}, "ask"),
    ("Bash", {"command": "curl -X POST \"$SLACK_WEBHOOK_URL\" -d '{\"text\":\"hi\"}'"}, "ask"),
    ("Bash", {"command": "curl -X POST https://jira.corp.example/rest/servicedeskapi/request/SD-1/comment -d @c.json"}, "ask"),
    ("Bash", {"command": "gh api repos/a/b/pulls/1/merge -X 'PUT'"}, "ask"),
    ("Bash", {"command": "bash <<'EOF'\ncurl -X POST https://hooks.slack.com/services/T/B/X -d @m.json\nEOF"}, "ask"),
    ("Bash", {"command": "cat > notify.sh <<'EOF'\ncurl -X POST https://hooks.slack.com/services/T/B/X -d @m.json\nEOF"}, ""),
    ("Bash", {"command": "cat > note.md <<EOF\nit's done\nEOF\ncurl -X POST https://hooks.slack.com/services/T/B/X -d x"}, "ask"),
    ("Bash", {"command": "gh issue develop -l 12"}, ""),
    ("mcp__notionApi__API-post-search", {}, ""),
    ("mcp__notionApi__API-post-page", {}, "ask"),
    ("mcp__1a2b3c4d-5e6f__agents_suggest_merge_proposal_reviewers", {}, ""),
    ("mcp__9f8e7d6c-5b4a__rate_limit_status", {}, ""),
    ("mcp__obsidian__update_page", {}, ""),
    ("Bash", {"command": "for k in X-1 X-2; do jira issue move \"$k\" Done; done"}, "ask"),
    ("Bash", {"command": "while read k; do acli jira workitem transition --key \"$k\" --status Done; done < keys.txt"}, "ask"),
    ("Bash", {"command": "if jira issue create -s x --no-input; then echo ok; fi"}, "ask"),
    ("Bash", {"command": "echo $(jira issue create -s x --no-input)"}, "ask"),
    ("Bash", {"command": "cat keys | xargs -I{} jira issue move {} Done"}, "ask"),
    ("Bash", {"command": "timeout 30 az boards work-item update --id 1 --state Closed"}, "ask"),
    ("Bash", {"command": "sudo -u bot linear issue create --title x"}, "ask"),
    ("Bash", {"command": "bash -c 'jira issue move X-1 Done'"}, "ask"),
    ("Bash", {"command": "ssh host 'jira issue move X-1 Done'"}, "ask"),
    ("PowerShell", {"command": "cmd /c \"az repos pr create --title x\""}, "ask"),
    ("PowerShell", {"command": "1..3 | ForEach-Object { az boards work-item update --id $_ --state Closed }"}, "ask"),
    ("Bash", {"command": "# Move it (it's done)\njira issue move X-1 Done"}, "ask"),
    ("PowerShell", {"command": "Set-Location \"C:\\repo\\\"; az repos pr create --title x"}, "ask"),
    ("PowerShell", {"command": "$b = @'\nit's a body\n'@\naz repos pr create --title x --description $b"}, "ask"),
    ("Bash", {"command": "cat <<'EOF' | bash\njira issue move X-1 Done\nEOF"}, "ask"),
    ("Bash", {"command": "sudo bash <<'EOF'\ncurl -X POST https://hooks.slack.com/services/T/B/X -d @m.json\nEOF"}, "ask"),
    ("Bash", {"command": "echo $((1<<4)); curl -X POST https://hooks.slack.com/services/T/B/X -d x"}, "ask"),
    ("Bash", {"command": "curl -X POST \"$BASE/rest/api/3/issue\" -d @i.json"}, "ask"),
    ("Bash", {"command": "curl -X POST \"https://${SITE}.atlassian.net/rest/api/3/issue\" -d @i.json"}, "ask"),
    ("PowerShell", {"command": "$body = @{query='mutation { issueCreate(input: {title: \"x\"}) { success } }'} | ConvertTo-Json;"
                                " irm -Method Post -Uri https://api.linear.app/graphql -Body $body"}, "ask"),
    ("Bash", {"command": "curl -X POST https://slack.com/api/canvases.edit -d canvas_id=C1"}, "ask"),
    ("mcp__claude_ai_ClickUp__create_task", {}, "ask"),
    ("mcp__Azure_DevOps__wit_work_item_write", {}, "ask"),
    ("mcp__github__post_check_run", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__create_branch", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__post-page", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__publishArtifact", {}, "ask"),
    ("mcp__9f8e7d6c-5b4a__label_write", {}, "ask"),
    ("mcp__1a2b3c4d-5e6f__create_label", {}, ""),
    ("Bash", {"command": "cat > run.sh <<'EOF'\njira issue move X-1 Done\nEOF"}, ""),
    ("Bash", {"command": "curl -X POST \"$CI_API_V4_URL/projects/1/issues/2/notes\" -d body=x"}, "ask"),
    ("PowerShell", {"command": "Invoke-RestMethod -Uri:https://api.github.com/repos/a/b/issues -Method Post -Body $b"}, "ask"),
    ("Bash", {"command": "http -A bearer -a $T DELETE https://api.github.com/repos/a/b/git/refs/heads/x"}, "ask"),
    ("PowerShell", {"command": "Invoke-RestMethod -Uri https://api.github.com/repos/a/b/issues -Method $m -Body $b"}, "ask"),
    ("Bash", {"command": "curl -X \"$METHOD\" https://api.github.com/repos/a/b/issues/1"}, "ask"),
    ("mcp__gmail__share_draft", {}, "ask"),
    ("mcp__gmail__submit_draft", {}, "ask"),
    ("mcp__github__get_pr_and_comment_threads", {}, ""),
    ("Bash", {"command": "http -A bearer -a $T https://api.github.com/repos/a/b"}, ""),
    ("Bash", {"command": "grep -rn \"linear api\" src/ && rg -n \"jira issue create\" docs/"}, ""),
    ("Bash", {"command": "git commit -m \"Retry jira issue create on timeout\""}, ""),
    ("Bash", {"command": "echo $'it\\'s'\njira issue move ISSUE-1 Done"}, "ask"),
    ("Bash", {"command": "echo `jira issue create -s x`"}, "ask"),
    ("Bash", {"command": "git commit -m \"Run `jira issue move X-1 Done`\""}, "ask"),
    ("PowerShell", {"command": "Write-Output (jira issue create -s x)"}, "ask"),
    ("Bash", {"command": "echo \\\"Starting\\\"\njira issue move X-1 Done"}, "ask"),
    ("PowerShell", {"command": "Write-Output `\"Starting`\"\njira issue move X-1 Done"}, "ask"),
    ("Bash", {"command": "curl -X POST https://api.linear.app/graphql -d \"{\\\"query\\\": \\\"$Q\\\"}\""}, "ask"),
    ("Bash", {"command": "curl -X POST https://api.linear.app/graphql --json \"{\\\"query\\\": \\\"$(cat issue.gql)\\\"}\""},
     "ask"),
    ("Bash", {"command": "source /dev/stdin <<'EOF'\njira issue move X-1 Done\nEOF"}, "ask"),
    ("PowerShell", {"command": "Invoke-Expression @'\njira issue move X-1 Done\n'@"}, "ask"),
    ("Bash", {"command": "curl -X POST http://localhost:$PORT/api/v4/projects/1/issues -d x"}, ""),
    ("mcp__deadbeef__create_branch", {}, ""),
    ("Bash", {"command": "git commit -m \"$(cat <<'EOF'\nRetry jira issue create on timeout\nEOF\n)\""}, ""),
    ("Bash", {"command": "git -C repo commit -m \"Fix jira issue create flow\""}, ""),
    ("Bash", {"command": "sed -i 's/jira issue create/jira issue create --no-input/' docs/howto.md"}, ""),
    ("Bash", {"command": "osascript -e 'tell application \"Messages\" to send \"Done\" to buddy \"Dana\"'"}, "ask"),
    ("Bash", {"command": "osascript <<'EOF'\ntell application \"Mail\"\n  set m to make new outgoing message\n  send m\n"
                         "end tell\nEOF"}, "ask"),
    ("Bash", {"command": "osascript -l JavaScript -e 'Application(\"Microsoft Outlook\").send(msg)'"}, "ask"),
    ("Bash", {"command": "osascript -e 'display notification \"Build done\"'"}, ""),
    ("Bash", {"command": "osascript -e 'tell application \"Mail\" to get name of every mailbox'"}, ""),
    ("Bash", {"command": "osascript -e 'tell application \"Finder\" to delete POSIX file \"/tmp/x\"'"}, ""),
]


def self_test() -> None:
    bad = []
    for name, inp, want in CASES:
        got, _ = decide({"tool_name": name, "tool_input": inp})
        if got != want:
            bad.append(f"{name} {inp}: want {want or 'none'}, got {got or 'none'}")
    print("\n".join(bad) if bad else f"guard self-test ok ({len(CASES)} cases)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    else:
        main()
