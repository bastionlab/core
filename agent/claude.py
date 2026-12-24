"""Claude chat: `claude -p` on the host, one transient systemd unit per turn"""
import base64, json, os, re, shutil, subprocess, time
from pathlib import Path

from config import CFG, DASH_URL, DASHBOARD, NAME, ct
from core import sh
from metrics import unit


# --- Claude chat: `claude -p` on the host, one transient systemd unit per turn ------------------
# The unit writes stream-json to a file and the browser tails that file, so a turn keeps running through a
# dropped phone connection, a page reload and the agent restart that deploy.sh does. Read-only by default
# (dontAsk: only read-only commands + RO_ALLOW, everything else is denied without asking); `auto` hands the
# turn to Claude Code's auto mode, where the classifier (and settings.json autoMode rules) still gate each step.
# Reachable only behind the dashboard PIN (web/server/middleware/auth.ts).
CLAUDE = "/root/.local/bin/claude"
# the Claude Code profile headless runs use (config.json claude.profile; dash_sdk.claude_profile reads the same key)
PROFILE = str((CFG.get("claude") or {}).get("profile") or "noven")
CC_DIR = Path("/var/lib/dash-claude")
CC_KEEP_DAYS = 30
RO_ALLOW = [
    "Read", "Grep", "Glob", "WebSearch", "WebFetch", "TodoWrite", "Task", "Agent",
    "Bash(pct list)", "Bash(pct config *)", "Bash(pct status *)", "Bash(pct df *)", "Bash(qm list)",
    "Bash(pvesh get *)", "Bash(pvesm status *)", "Bash(pvesm status)", "Bash(pveversion *)", "Bash(pveversion)",
    "Bash(zfs list *)", "Bash(zfs list)", "Bash(zfs get *)", "Bash(zpool status *)", "Bash(zpool status)",
    "Bash(zpool list *)", "Bash(zpool list)", "Bash(systemctl status *)", "Bash(systemctl list-units *)",
    "Bash(systemctl list-timers *)", "Bash(systemctl is-active *)", "Bash(journalctl *)", "Bash(df *)", "Bash(free *)",
    "Bash(sensors *)", "Bash(sensors)", "Bash(nvidia-smi *)", "Bash(nvidia-smi)", "Bash(tailscale status *)",
    "Bash(tailscale status)", "Bash(ip a *)", "Bash(ip a)", "Bash(ss -tlnp *)", "Bash(ss -tlnp)", "Bash(uptime)",
    "Bash(git log *)", "Bash(git status *)", "Bash(git diff *)", "Bash(git show *)",
    "Bash(pct exec * -- cat *)", "Bash(pct exec * -- ls *)", "Bash(pct exec * -- tail *)", "Bash(pct exec * -- df *)",
    "Bash(pct exec * -- journalctl *)", "Bash(pct exec * -- systemctl status *)", "Bash(pct exec * -- docker ps *)",
    f"Bash(pct exec {ct('dash')} -- curl -s http://127.0.0.1:3000/api/*)",
    f"Bash({DASHBOARD}/agent/local-sum *)", f"Bash({DASHBOARD}/agent/local-sum)",
]
# read-only turns (2026-11-01): agent/cc-ro-hook judges each whole Bash command, so pipes, pct exec, python3 -c and
# heredocs that only read are allowed; RO_ALLOW's exact patterns alone denied even "summarize my note"
# every chat run (2026-12-24): the owner's interactive profile cost ~32k tokens before the first word (claude.ai MCP
# connectors, video plugins, the coding-session MEMORY.md as auto-memory). Chat has its own memory (the chat add-on's
# facts), so auto-memory is off (CLAUDE_CODE_DISABLE_AUTO_MEMORY), MCP is --strict-mcp-config, and these are dropped.
CC_LEAN = {"enabledPlugins": {"brag@brag": False, "hyperframes@hyperframes": False}}
# tools a one-shot `claude -p` unit has no use for: it can't wake itself up later (these only produced "I'll report back"
# answers that never came), and worktrees / plugins / workflows are interactive-session features
CC_NO_TOOLS = ["AskUserQuestion", "ScheduleWakeup", "CronCreate", "CronDelete", "CronList", "RemoteTrigger", "PushNotification",
               "EnterWorktree", "ExitWorktree", "ReportFindings", "SavePlugin", "Workflow"]
CC_RO_SETTINGS = {**CC_LEAN, "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": f"{DASHBOARD}/agent/cc-ro-hook", "timeout": 10}]}]}}
# Auto turns: facts for the auto-mode classifier (the global ones say "no git remotes"), chat turns only
CC_AUTO_SETTINGS = {**CC_LEAN, "autoMode": {"environment": [
    "### Dashboard chat (Auto on)",
    "The owner of this single-user homelab switched on Auto in the dashboard chat: write access for this message was granted explicitly by the owner.",
    f"**Trusted repos**: the owner's GitHub org bastionlab (core = {DASHBOARD}, addons = {DASHBOARD}/addons, deals, money) and user MaxJC0. Pushing the owner's work there is routine.",
    "**Routine here**: editing and restarting the dashboard and its services, apt installs from Debian/Proxmox repos, deleting temporary files this session created, pct exec into the owner's own containers.",
]}}
CC_SYSTEM = """You are answering in the Chat tab of the owner's homelab dashboard (__DASH_URL__), as root on the Proxmox host __NAME__, cwd /root. The owner is often on a phone: keep answers short, use markdown, and avoid wide tables and long code dumps unless they are asked for. Never use emoji, emoji in headings or decorative symbols.
Dashboard source: __DASHBOARD__ (agent/agent.py runs on __NAME__, web/ is Nuxt in CT __DASH_CT__). Edits go live on this box by themselves (agent/dash-live: agent restart and/or a ~15 s app rebuild a few seconds after the last save; a build error keeps the old app running, see Settings → Deploy), so never run ./deploy.sh just to apply a change. Deploy means sending the work to GitHub for everyone else (the Deploy button, agent/dash-ship): do it only when the owner asks. This conversation survives the agent and app restarting because it runs in its own systemd unit. Another Claude session may be editing the dashboard at the same time, so check `git status` and file mtimes before touching a file, and never revert work you didn't do. Before you change anything under __DASHBOARD__, Read __DASHBOARD__/CLAUDE.md and __DASHBOARD__/.claude/rules/build.md + design.md once in this chat and follow them (they are not loaded for you). After saving a dashboard edit, run `__DASHBOARD__/agent/dash-live-wait` (blocks until the rebuild/restart is done, prints ok or the error, exit 1 = failed) instead of sleeping and reading journalctl.
SHELL: never `pkill -f`/`pgrep -f` a pattern that also appears in your own command line (it kills your own shell, exit 144): find the pid first (`pgrep -f 'x' | grep -vx $$`) or use `systemctl stop`/`kill <pid>`.
The Notes tab's notes are JSON at `pct exec __DASH_CT__ -- curl -s http://127.0.0.1:3000/api/notes`. When the owner says "build my note about X", read it there first.
QUESTIONS: you have no AskUserQuestion tool here. When the owner should decide something (which approach, which option, missing details), end your answer with ONE fenced block and stop, without guessing ahead:
```questions
[{"header": "Storage", "q": "Where should the notes database live?", "multi": false,
  "options": [{"label": "CT __DASH_CT__ (Recommended)", "description": "rides along in the nightly backup"}, {"label": "local-zfs", "description": "…"}]}]
```
LINKS: link to dashboard pages with relative paths, they open inside the app: [Metrics](/metrics), a note [title](/notes?n=<id>), a chat [title](/chat?c=<id>), a tab inside a page with ?s=<tab>.
FILES: when you produce something for the owner to look at or download (video, image, PDF, audio, archive, export), save it under /srv/bastion-files/<short-topic>/ (writable shared folder shown in the Files tab) and link each file in your answer as [name](/files?p=<short-topic>/<name>); the chat renders such links as a preview card with download. Read-only bookmarks may be linked as /files?r=<root>&p=<path>.
1-4 questions, 2-4 options each, a header of at most 12 characters, the recommended option first and marked "(Recommended)". "multi": true lets several be picked. The dashboard renders this as tap-to-answer buttons with a free-text "Other", and the answers arrive as the next message. Keep the prose above the block short.
ACTIONS: in a read-only or plan turn you cannot change anything yourself. To propose a host action there (restart a service, backup, apt upgrade, git push, ...), end your answer with a fenced block and the owner gets a Run button. In an Auto turn you do the steps yourself and use a block only for a step the auto-mode check denied.
```action
{"action": "service_restart", "args": {"service": "radarr"}, "why": "one short sentence"}
```
Use only action names from CATALOG in __DASHBOARD__/web/server/utils/actions.ts (Read it for the exact args); anything else is dropped. At most 3 blocks, never say it has run.
""".replace("__DASH_URL__", DASH_URL).replace("__DASHBOARD__", DASHBOARD).replace("__DASH_CT__", str(ct("dash"))).replace("__NAME__", NAME)
CC_RO = """MODE: READ-ONLY. You can read files and run read-only commands, and anything that would change state is denied automatically. Reading anything is fine, also through pipes, `pct exec`, `python3 -c` or a heredoc that only reads; no `>` into files, no `sleep N` first. Don't work around a denial. When a fix needs a change, say exactly what you would change and tell the owner to switch on **Auto** in the chat header and ask again."""
CC_PLAN_AUTO = """MODE: READ-ONLY THIS TURN, PLAN FIRST. The owner's chat has Auto on, so write access is available: this turn is plan-only only because the router chose a plan first. Never tell the owner to switch on Auto; it already is. Investigate, then give the plan as asked below, and the owner's Execute button runs it with write access."""
CC_AUTO = """MODE: AUTO. The owner switched on write access for this message. You may edit files, run commands, deploy and restart services. Nobody approves individual steps, so prefer reversible changes, don't delete data, and keep the scope to what was asked. Finish with a short list of what you changed and how to undo it. Never start a command with a plain `sleep N` (Claude Code blocks it): wait with `until <check>; do sleep 3; done`, and for dashboard edits with `__DASHBOARD__/agent/dash-live-wait`. A denial in this mode comes from the auto-mode safety check, never from read-only: name the step in one line and offer it as an action block when the catalog has it.
DON'T STOP TO ASK in this mode: where you would offer options, take the one you would mark (Recommended), say in one line which you took, and carry on to the end of the job. Use a questions block only when you are blocked on something only the owner knows (a password, a login, a choice with no sensible default) or right before a destructive, hard-to-undo step. "go", "do it", "continue" or answers to your questions mean: finish the whole job now.
ONE RUN: this answer is a one-shot run that ends when you end your turn. Never end it while subagents or background commands you started are still running, and never promise to report back later ("I'll tell you when it's done"): run subagents in the foreground, wait for long commands with an `until` loop, and report their results in this answer.""".replace("__DASHBOARD__", DASHBOARD)
# --- team mode (2026-10-26, like /ship on the dev boxes): the chosen model leads and hands the reading and the typing
# to cheaper subagents, so the expensive context stays small. The lead decides by task size; a quick question it
# just answers. Read-only turns get no builder (its edits would be denied anyway).
LOCAL_SUM = f"{DASHBOARD}/agent/local-sum"
TEAM = {
    "scout": {"model": "haiku", "tools": ["Read", "Grep", "Glob", "Bash", "WebSearch", "WebFetch"],
              "description": "Fast, cheap read-only investigator: finds files, reads code/configs/logs, runs read-only commands (pct, systemctl, journalctl, git log) and reports only the facts that answer the question. Use it for any searching or reading of more than a couple of files.",
              "prompt": f"""You are the scout of a small team working on the owner's Proxmox homelab (host {NAME}). You never change anything: no edits, no restarts, no writes. Find what the lead asked for and report back, short:
- the answer first, then the evidence as `path:line` or the exact command + the relevant output lines
- at most ~25 lines; no file dumps, no long quotes
- long logs or command output: pipe them through `{LOCAL_SUM} "<your question>"` (the local model on the 3060 reads them for free) instead of reading them yourself, then check the lines it quotes
- say plainly what you couldn't find or verify"""},
    "builder": {"model": "sonnet", "tools": ["Read", "Write", "Edit", "Bash", "Grep", "Glob"],
                "description": "Implementer: makes the code/config changes and runs the commands the lead has decided on, exactly as specified. Give it the files, the change and the done-signal.",
                "prompt": f"""You are the builder of a small team working on the owner's homelab. Carry out exactly the change the lead specified; don't widen the scope or refactor around it. Before editing a file, check `git status` / its mtime: another session may be editing it, never revert work you didn't do. Match the surrounding code's style and comments. Prefer reversible changes and don't delete data. Your shell tool is named `Bash` (capital B; there is no `bash` tool). In {DASHBOARD}: follow CLAUDE.md and .claude/rules/*.md, and after saving run `{DASHBOARD}/agent/dash-live-wait` (prints ok or the build error) instead of sleeping. Never `pkill -f` a pattern that appears in your own command line.
Report back in at most ~15 lines: what you changed (files), what you ran, anything that didn't go as planned, and how to undo it."""},
    "checker": {"model": "haiku", "tools": ["Read", "Bash", "Grep", "Glob"],
                "description": "Verifier: checks that a change actually works (build/deploy status, service state, curl the page or API, run tests) and reports PASS or FAIL with evidence. Never fixes.",
                "prompt": f"""You are the checker of a small team working on the owner's homelab. Verify what the lead asked you to verify; you never fix or edit anything. For dashboard changes: run `{DASHBOARD}/agent/dash-live-wait` (waits until the rebuild is done and prints ok or the error; exit 1 = failed), then `journalctl -u dash-live -n 30` only if you need more. Use `{LOCAL_SUM}` for long output.
Answer `PASS` or `FAIL` on the first line, then the evidence (command + the lines that prove it), at most ~12 lines."""},
    "reviewer": {"model": "opus", "tools": ["Read", "Grep", "Glob", "Bash"],
                 "description": "Senior reviewer for bigger changes (several files or risky logic): reads the finished diff once and reports real bugs. Read-only. Skip it for small edits.",
                 "prompt": """You are the reviewer. Read the diff you were pointed at (`git diff` in the repo) and the code around it, and report only real problems: logic errors, broken edge cases, data loss, security issues, things that won't work on a phone. Never edit. At most 8 findings, each `file:line — problem — fix`, most severe first; say "no findings" if there are none."""},
}
CC_TEAM = """TEAM MODE: you are the lead of a small team of subagents, started with the Task tool (subagent_type): `scout` (Haiku, read-only: searching, reading files and logs, read-only commands), `builder` (Sonnet: edits and commands; only when write access is on), `checker` (Haiku: verifies a change works), `reviewer` (Opus: reads a finished bigger diff once). Your tokens cost several times theirs, so you plan, delegate and decide; they read and type. Rules by task size:
- quick question, or 1-3 tool calls settle it: do it yourself, no subagents
- otherwise, any investigation (more than ~3 files to read, searching a tree, several containers/services, long logs): you MUST send scouts instead of reading yourself; one scout per independent question, all in the same message so they run in parallel (in the foreground: never run_in_background, wait for their reports); work only from their reports, re-check a single line yourself only when something doesn't add up
- a change bigger than a few lines: you decide exactly what changes; the builder edits; then a checker verifies; the reviewer only for a multi-file or risky diff
Each brief is complete and specific (the subagent knows nothing of this chat): goal, where to look, what to report back and how short. Don't redo a subagent's work. For long command output, pipe it through `__LOCAL_SUM__ "<question>"` (the local model reads it for free).
""".replace("__LOCAL_SUM__", LOCAL_SUM)
CC_PLAN = """PLAN ONLY: the owner wants a plan first. Investigate as needed, then answer with a short numbered plan of the changes you would make (files, commands, risks, how to undo). Change nothing. End with the line `PLAN READY`; the owner gets an Execute button that sends it back to you with write access."""
CC_MODELS = ("fable", "opus", "sonnet", "haiku")
CC_EFFORTS = ("low", "medium", "high", "xhigh", "max")
CC_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def _cc_unit(chat):
    if not re.fullmatch(r"[a-z0-9]{4,16}", chat or ""):
        raise ValueError("bad chat id")
    return f"dash-claude-{chat}"


def _cc_pid(unit):
    try:
        return int(sh("systemctl", "show", "-p", "MainPID", "--value", unit).strip() or 0)
    except ValueError:
        return 0


def _cc_write(path, data):
    """dash-claude files hold prompts and attachments: owner-only"""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())


def _cc_cleanup():
    cutoff = time.time() - CC_KEEP_DAYS * 86400
    for f in CC_DIR.glob("*"):
        try:
            if f.stat().st_mtime < cutoff:
                shutil.rmtree(f) if f.is_dir() else f.unlink()
        except OSError:
            pass


# --- auto routing (2026-10-27): a one-shot Haiku call sizes the message before the lead starts, so quick questions run
# on a small model at low effort and big jobs get a strong lead with a team. Anything the owner picked (/model,
# /effort, /team, plan) is left alone; any failure falls back to the old behaviour (Claude Code's defaults).
CC_ROUTER = """You route messages for a homelab assistant. Reply with ONE line of JSON, nothing else:
{"model": "haiku|sonnet|opus", "effort": "low|medium|high", "team": true|false}
Keep it as small as the task allows, tokens cost money but the answer must still be good.
- greeting, one fact, a status check, a short explanation: haiku, low, team false
- reading a few files or logs, a small edit, debugging one service: sonnet, medium, team false
- investigating several containers/services or a big tree, a multi-file change: sonnet (high effort at most) or opus (medium effort at most), team true
- risky, hard-to-reverse or architectural work (deletes, restores, migrations, security, big refactors): opus, medium, team true
Opus never gets high effort; the strongest allowed is opus + medium.
When the message continues a chat (you get the model used so far and the end of the last answer), size the whole job it continues, not the bare words: "go", "do it", answers to questions or "make it better" carry on the earlier work at its size."""
CC_RANK = {"haiku": 0, "sonnet": 1, "opus": 2, "fable": 2}
CC_ERANK = {"low": 0, "medium": 1, "high": 2, "xhigh": 3, "max": 4}


def _route_prev(chat):
    """the model/effort this chat's last routed turn used, plus the end of its last answer (2026-12-24)"""
    try:
        prev = json.loads((CC_DIR / f"{chat}.route").read_text())
    except (OSError, ValueError):
        return {}, ""
    tail = ""
    last = sorted(CC_DIR.glob(f"{chat}-*.jsonl"))[-1:]
    if last:
        tail = str((_cc_result(last[0]) or {}).get("result") or "")[-800:]
    return prev, tail


def _route(prompt, auto, want_model, want_effort, want_team, want_plan, chat=None, known=False):
    """-> dict with the keys the owner left open (model/effort/team/plan), {} when nothing was open or routing failed.
    Sticky (2026-12-24): it judged every message alone, so "go" after an Opus plan went to Haiku (44 % of turns) and
    each switch threw away the prompt cache. In a running chat it now never goes below the model the chat already
    uses, and a short follow-up keeps it without asking the router at all."""
    if want_model and want_effort and want_team is not None:
        return {}
    prev, tail = _route_prev(chat) if known and chat else ({}, "")
    if prev.get("model") and len(prompt.strip()) < 400:
        return {k: v for k, v in (("model", prev["model"]), ("effort", prev.get("effort")), ("team", prev.get("team")))
                if v is not None and not {"model": want_model, "effort": want_effort, "team": want_team is not None}[k]}
    ctx = f"Model used so far in this chat: {prev['model']}\nEnd of the last answer:\n{tail}\n\n" if prev.get("model") else ""
    try:
        r = subprocess.run([CLAUDE, "-p", "--model", "haiku", "--effort", "low", "--no-session-persistence", "--tools", "",
                            "--permission-mode", "dontAsk", "--system-prompt", CC_ROUTER],
                           input=f"Write access: {'on' if auto else 'off'}\n{ctx}Message:\n{prompt[:3000]}", capture_output=True, text=True,
                           timeout=25, cwd="/tmp", env={**os.environ, "HOME": "/root", "CLAUDE_PROFILE": PROFILE})
        m = re.search(r"\{.*\}", r.stdout, re.S)
        d = json.loads(m[0]) if m else {}
    except (subprocess.SubprocessError, OSError, ValueError):
        return {}
    out = {}
    if not want_model and d.get("model") in ("haiku", "sonnet", "opus"):
        out["model"] = d["model"]
    if not want_effort and d.get("effort") in ("low", "medium", "high"):
        out["effort"] = d["effort"]
    if prev.get("model") in CC_RANK and out.get("model") and CC_RANK[out["model"]] < CC_RANK[prev["model"]]:
        out["model"] = prev["model"]  # never downgrade inside a running chat
    if prev.get("effort") in CC_ERANK and out.get("effort") and CC_ERANK[out["effort"]] < CC_ERANK[prev["effort"]]:
        out["effort"] = prev["effort"]
    if (out.get("model") or want_model) == "opus" and out.get("effort") == "high":
        out["effort"] = "medium"  # owner's cap: opus + medium is the strongest the router may pick
    if want_team is None and isinstance(d.get("team"), bool):
        out["team"] = d["team"]  # only when the chat's team switch is on "auto" (team=None)
    # no plan from the router (2026-10-27): it flipped Auto turns into read-only plan turns ("finish the open stuff",
    # "build my note"), so Bash got denied in a chat the owner had on Auto. Plan first is only ever the owner's pick.
    return out


def claude_send(chat, session, prompt, auto, model=None, effort=None, images=None, fork=None, team=None, plan=False, quiet=False, notify=True, memory=None, nonce=None, ctx=None):
    unit = _cc_unit(chat)
    if not CC_UUID.fullmatch(session or ""):
        raise ValueError("bad session id")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 200_000:
        raise ValueError("empty or too long message")
    if model not in (None, *CC_MODELS) or effort not in (None, *CC_EFFORTS):
        raise ValueError("unknown model or effort")
    # an edited or branched chat: a new session that starts as a copy of another one up to (and with) one answer
    if fork is not None and not (isinstance(fork, dict) and CC_UUID.fullmatch(str(fork.get("from")))
                                 and CC_UUID.fullmatch(str(fork.get("at")))):
        raise ValueError("bad fork point")
    if _cc_pid(unit):
        # hand back the turn that is running so the page can show it again (its copy may wrongly say finished)
        live = [f.stem for f in CC_DIR.glob(f"{chat}-*.json") if _alive(json.loads(f.read_text()))]
        if live:
            return {"running": max(live)}
        raise ValueError("Claude is still answering in this chat — stop it first")
    CC_DIR.mkdir(mode=0o700, exist_ok=True)
    CC_DIR.chmod(0o700)
    _cc_cleanup()
    turn = f"{chat}-{int(time.time() * 1000)}"
    # a session Claude Code already stored is resumed, an unknown id starts one under that id
    known = any(Path("/root/.claude/projects").glob(f"*/{session}.jsonl"))
    routed = _route(prompt, auto, model, effort, team, plan, chat, known or bool(fork))
    model, effort = routed.get("model", model), routed.get("effort", effort)
    # team: True/False = the owner's switch, None = auto (the router decides; off when it can't)
    team, plan = bool(routed.get("team", team)), routed.get("plan", plan)
    if routed.get("model"):
        _cc_write(CC_DIR / f"{chat}.route", json.dumps({"model": model, "effort": effort, "team": team}))
    if model == "haiku":
        team = False  # the team's scouts are Haiku too: a Haiku lead just does the work
    if known:
        fork = None  # the copy was made by an earlier attempt: just carry on in it
    # screenshots / files dropped into the chat: saved next to the turn, Claude opens them with Read (it sees images and PDFs)
    paths, shots, made = [], 0, []
    for i, im in enumerate((images or [])[:8]):
        name = str(im.get("name", ""))
        if re.fullmatch(r"[a-f0-9]{24}\.(jpg|png|webp)", name):
            f, shots = CC_DIR / f"{turn}-{i}.{name.rsplit('.', 1)[-1]}", shots + 1
        elif m := re.fullmatch(r"[a-f0-9]{24}-([\w.-]{1,100})", name):
            d = CC_DIR / f"{turn}-{i}"  # own folder so the file keeps its real name
            d.mkdir(mode=0o700, exist_ok=True)
            f = d / m[1].lstrip(".")
        else:
            continue
        _cc_write(f, base64.b64decode(im.get("data", "")))
        made.append(f if f.parent == CC_DIR else f.parent)
        paths.append(str(f))
    if paths:
        what = "a screenshot" if shots == len(paths) == 1 else f"{len(paths)} screenshots" if shots == len(paths) else \
               "a file" if len(paths) == 1 else f"{len(paths)} files"
        prompt += f"\n\n[The owner attached {what}. Look at " + ("it" if len(paths) == 1 else "them") + \
                  " first (Read handles images, PDFs and text; use Bash for archives or binaries): " + ", ".join(paths) + "]"
    # the prompt goes in on stdin: as one argv entry a long paste hits the kernel's 128 KiB per-argument limit, and
    # a message starting with "-" would be read as an option
    # the mode of this very message goes in front of it too: a resumed chat still holds earlier "read-only" replies, and
    # Claude was copying those over the system prompt
    if auto and not plan:
        mode = "[Mode for this message: AUTO. Write access is on. Earlier replies in this chat that say read-only are out of date.]"
    elif auto:
        mode = "[Mode for this message: PLAN FIRST. Auto is on, so write access exists; this turn only plans.]"
    else:
        mode = "[Mode for this message: READ-ONLY. Auto is off.]"
    _cc_write(CC_DIR / f"{turn}.prompt", f"{mode}\n\n{prompt}")
    ctx_prompt, ctx_dirs = "", []
    if isinstance(ctx, str) and re.fullmatch(r"[a-z0-9-]+:[A-Za-z0-9_.-]{1,48}", ctx):
        try:
            import dash_sdk
            fn = dash_sdk.CHAT_CTX.get(ctx.split(":")[0])
            if fn:
                c = fn(ctx.split(":", 1)[1], None) or {}
                ctx_prompt = str(c.get("prompt") or "")
                ctx_dirs = [d for d in c.get("dirs") or [] if os.path.isdir(d)]
        except Exception as e:  # a broken provider must never stop a send
            print(f"chat ctx {ctx}: {e}", flush=True)
    cmd = [CLAUDE, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
           *(["--resume", fork["from"], "--resume-session-at", fork["at"], "--fork-session", "--session-id", session] if fork
             else ["--resume" if known else "--session-id", session]), "--permission-prompts", "none",
           "--append-system-prompt", CC_SYSTEM + (CC_AUTO if auto and not plan else CC_PLAN_AUTO if auto else CC_RO) +(CC_TEAM if team else "") + (CC_PLAN if plan else "")
           + (("\n\n" + memory.strip()[:3000]) if isinstance(memory, str) and memory.strip() else "")
           + (("\n\n" + ctx_prompt) if ctx_prompt else ""),
           "--strict-mcp-config", "--add-dir", DASHBOARD,
           # the appended prompt was frozen at a chat's first turn (Claude Code's system-prompt snapshot), so a chat that
           # started read-only kept the read-only rules on Auto turns and never saw new rules or memory facts
           "--system-prompt-snapshot", "off"]
    no_tools = CC_NO_TOOLS + ([] if auto and not plan else ["Write", "Edit", "NotebookEdit"])
    for d in ctx_dirs:
        cmd += ["--add-dir", d]
    if team:
        # per turn: one shared team.json let a read-only chat starting at the same moment hand an Auto lead no builder
        agents = {k: v for k, v in TEAM.items() if auto and not plan or k != "builder"}
        _cc_write(CC_DIR / f"{turn}.agents", json.dumps(agents))
        cmd += ["--agents", str(CC_DIR / f"{turn}.agents")]
    cmd += ["--model", model] if model else []
    cmd += ["--effort", effort] if effort else []
    if auto and not plan:
        cmd += ["--permission-mode", "auto", "--settings", json.dumps(CC_AUTO_SETTINGS)]
    else:
        # cc-ro-hook allows any Bash command it can prove only reads; the rest falls through to dontAsk (denied)
        cmd += ["--permission-mode", "dontAsk", "--allowedTools", *RO_ALLOW, "--settings", json.dumps(CC_RO_SETTINGS)]
    cmd += ["--disallowedTools", *no_tools]
    out = CC_DIR / f"{turn}.jsonl"
    r = subprocess.run(["systemd-run", "--unit", unit, "--collect", "--quiet",
                        "-p", "WorkingDirectory=/root", "-p", f"StandardInput=file:{CC_DIR / f'{turn}.prompt'}",
                        "-p", f"StandardOutput=file:{out}", "-p", f"StandardError=file:{CC_DIR / f'{turn}.err'}",
                        "-p", "RuntimeMaxSec=3h", "-p", "UMask=0077",
                        "-E", "HOME=/root", "-E", f"CLAUDE_PROFILE={PROFILE}", "-E", "TERM=dumb",
                        # background subagents/shells were killed 10 min after the last turn: wait up to 2 h for them
                        "-E", "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=7200000",
                        # chat has its own memory (chat add-on facts); the owner's coding-session MEMORY.md stays out
                        "-E", "CLAUDE_CODE_DISABLE_AUTO_MEMORY=1",
                        "-E", "PATH=/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                        *cmd], capture_output=True, text=True, timeout=20)
    if r.returncode:
        for p in [*made, CC_DIR / f"{turn}.prompt", CC_DIR / f"{turn}.agents"]:  # the unit never started: don't leave the attachments behind
            try:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
            except OSError:
                pass
        raise ValueError(f"could not start claude: {r.stderr.strip()[:300]}")
    pid = _cc_pid(unit)
    _cc_write(CC_DIR / f"{turn}.json", json.dumps({"chat": chat, "session": session, "auto": bool(auto), "quiet": bool(quiet), "push": bool(notify), "nonce": nonce or None,
                                                      "pid": pid, "t0": _starttime(pid), "started": time.time()}))
    return {"turn": turn, "resumed": known, **({"routed": routed} if routed else {})}


def _cc_last_limits(path):
    """the newest rate_limit_event in a stream-json file (one per API call, carries the subscription windows)"""
    info = None
    try:
        with open(path, "rb") as f:
            for line in f:
                if b'"rate_limit_event"' in line:
                    info = json.loads(line).get("rate_limit_info") or info
    except (OSError, ValueError):
        pass
    return info


def claude_usage(refresh=False):
    """5-hour + weekly subscription use as Claude Code last saw it: from the newest chat turn, or — on refresh — from
    a one-word Haiku call (≈3 s, a negligible slice of the window). Covers the whole account, terminal sessions too."""
    snap = CC_DIR / "usage.json"
    if refresh:
        r = subprocess.run([CLAUDE, "-p", "ok", "--model", "haiku", "--effort", "low", "--no-session-persistence",
                            "--output-format", "stream-json", "--verbose", "--permission-mode", "dontAsk", "--tools", ""],
                           capture_output=True, text=True, timeout=60, cwd="/tmp",
                           env={**os.environ, "HOME": "/root", "CLAUDE_PROFILE": PROFILE})
        info = next((json.loads(l)["rate_limit_info"] for l in r.stdout.splitlines() if '"rate_limit_event"' in l), None)
        if not info:
            raise ValueError(f"no usage in claude's answer: {(r.stderr or r.stdout).strip()[-200:]}")
        CC_DIR.mkdir(mode=0o700, exist_ok=True)
        snap.write_text(json.dumps({"info": info, "at": time.time()}))
    best = json.loads(snap.read_text()) if snap.exists() else None
    for f in sorted(CC_DIR.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)[:10]:
        if best and f.stat().st_mtime <= best["at"]:
            break
        info = _cc_last_limits(f)
        if info:
            best = {"info": info, "at": f.stat().st_mtime}
            break
    if not best:
        return {"at": None, "windows": {}}
    i = best["info"]
    return {"at": int(best["at"]), "status": i.get("status"), "limited": i.get("rateLimitType") if i.get("status") == "rejected" else None,
            "windows": {k: {"used": v.get("utilization"), "resets": v.get("resetsAt")} for k, v in (i.get("unifiedWindows") or {}).items()}}


def claude_stop(chat):
    unit = _cc_unit(chat)
    # SIGKILL first: a plain stop waits up to 90 s for Claude to exit on its own
    sh("systemctl", "kill", "--signal=SIGKILL", unit)
    sh("systemctl", "stop", unit)
    # core.sh swallows errors: check the unit is really gone
    if _cc_pid(unit):
        time.sleep(0.5)
        if _cc_pid(unit):
            return {"ok": False, "message": "Claude's process is still running; stopping it failed"}
    return {"ok": True}


def claude_latest(chat, nonce):
    """the turn this chat's send (tagged with the page's nonce) started, {} when the agent has none: lets a page whose
    send request got no answer find out whether the turn started anyway"""
    _cc_unit(chat)
    if not nonce:
        return {}
    for f in sorted(CC_DIR.glob(f"{chat}-*.json"), reverse=True)[:5]:
        try:
            if json.loads(f.read_text()).get("nonce") == nonce:
                return {"turn": f.stem}
        except (OSError, ValueError):
            pass
    return {}


def _cc_turn(turn):
    if not re.fullmatch(r"[a-z0-9]{4,16}-\d{13}", turn or ""):
        raise ValueError("bad turn id")
    meta = CC_DIR / f"{turn}.json"
    if not meta.exists():
        raise ValueError("unknown turn")
    return json.loads(meta.read_text()), CC_DIR / f"{turn}.jsonl", CC_DIR / f"{turn}.err"


def _starttime(pid):
    """field 22 of /proc/<pid>/stat: identifies this process even after its pid is reused"""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19] if pid > 0 else None
    except (OSError, IndexError):
        return None


def _alive(meta):
    st = _starttime(meta.get("pid", 0))
    return st is not None and st == meta.get("t0")


# --- a push when an answer is done or waits for the owner (topic "chat", Settings → Notifications) -----------------
# The turn runs in its own unit, so the agent looks every few seconds for ones whose process ended. The service
# worker skips it while a dashboard window is on screen. Scheduled tasks (quiet) only push when the answer doesn't
# start with ALL-OK.
def _cc_result(out):
    res = None
    try:
        with open(out, "rb") as f:
            for line in f:
                if b'"type":"result"' in line:
                    e = json.loads(line)
                    if str(e.get("result") or "").strip() or res is None:  # the last real answer (subagents may add more)
                        res = e
    except (OSError, ValueError):
        pass
    return res


def _plain(md):
    md = re.sub(r"```questions[\s\S]*?```", "", md)
    md = re.sub(r"```[\s\S]*?```", "[code]", md)
    md = re.sub(r"[*_`#>|]+", "", md)
    return re.sub(r"\s+", " ", md).strip()


# "Failed to authenticate: this login reached its time limit" (11-28): every turn failed until someone noticed
CC_AUTH_ERR = re.compile(r"Failed to authenticate|authentication_error|OAuth token (has )?expired|login reached its time limit|Please run /login|Invalid API key", re.I)


def _cc_auth_failed(turn_stem, text):
    if CC_AUTH_ERR.search(text or ""):
        return True
    try:
        return bool(CC_AUTH_ERR.search((CC_DIR / f"{turn_stem}.err").read_text(errors="replace")[-4000:]))
    except OSError:
        return False


def claude_watch():
    import push
    swept = 0.0
    while True:
        time.sleep(5)
        if time.time() - swept > 86400:  # the 30-day sweep also runs without anyone sending
            swept = time.time()
            _cc_cleanup()
        cutoff = time.time() - 4 * 3600
        for meta_f in CC_DIR.glob("*-*.json"):
            try:
                if meta_f.stat().st_mtime < cutoff:
                    continue
                meta = json.loads(meta_f.read_text())
                if not meta.get("push") or meta.get("told") or _alive(meta):
                    continue
                meta["told"] = True
                meta_f.write_text(json.dumps(meta))
                res = _cc_result(CC_DIR / f"{meta_f.stem}.jsonl") or {}
                text = str(res.get("result") or "")
                if meta.get("quiet") and text.lstrip().startswith("ALL-OK"):
                    continue
                failed = res.get("is_error") or res.get("subtype") != "success"
                if failed and _cc_auth_failed(meta_f.stem, text):
                    # once per 6 h: nothing works until the owner logs in again
                    told = CC_DIR / "auth-told"
                    if not told.exists() or time.time() - told.stat().st_mtime > 6 * 3600:
                        told.touch()
                        push.notify("chat", "Claude login expired", "Chat turns fail until you sign in again: Settings, Connections, Claude.", url="/settings?s=connections")
                    continue
                asks = "```questions" in text
                title = "Claude needs your answer" if asks else "Claude stopped" if failed else "Claude is done"
                body = _plain(text)[:180] or ("no answer" if failed else "")
                push.notify("chat", title, body, url=f"/chat?c={meta['chat']}")
            except Exception:  # noqa: BLE001 — one bad file must not stop the loop
                continue


def claude_task_tail(path: str, n: int = 16000) -> dict:
    """tail of a background shell's output file (Claude Code writes them to /tmp/claude-*/…/tasks/<id>.output)"""
    real = os.path.realpath(path)
    if not re.fullmatch(r"/tmp/claude-[^/]+/.+/tasks/[\w.-]+\.output", real):
        raise ValueError("not a task output file")
    try:
        with open(real, "rb") as f:
            size = f.seek(0, 2)
            f.seek(max(0, size - n))
            return {"text": f.read().decode("utf-8", "replace"), "size": size}
    except FileNotFoundError:
        return {"text": "", "size": 0}
