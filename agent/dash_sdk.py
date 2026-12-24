"""What an add-on's agent module (addons/<id>/agent/*.py) builds on, so it never hardcodes CT ids or
re-implements the plumbing:

    from dash_sdk import get, post, action, pct, sh, cached, ct, ip, CFG
    @get("/learn/job")
    def job(q): ...          # q = query dict; return something JSON-able, raise ValueError for a 400
    @post("/learn/start")
    def start(body): ...     # body = parsed JSON
    @post(r"/games/([a-z-]+)", regex=True)
    def do(body, m): ...     # m = the re.Match of the path
    @stream("/term/stream")
    def feed(h, q): ...      # h = the request handler: write server-sent events to h.wfile yourself
    @action("media_remove")
    def a(args): ...         # -> (description shown on Run, fixed argv, timeout seconds); validate everything
    services({"radarr": ("dl", "docker", "radarr")})   # what service_restart / service_uptime know about
    @on_start
    def reaper(): ...        # runs in a thread once the agent starts
    scoped_token("/files/pub", "/etc/dash/files-pub.token")   # a second bearer that only opens GET on that one path
    @chat_context("study")
    def ctx(id, q): ...      # -> {"prompt": str, "dirs": [str], "passages": str}; a chat sent with ctx="study:<id>" gets
                             # prompt appended to its system prompt and each existing dir as --add-dir; /chat/ctx?ctx=..&q=..
                             # returns prompt + passages (the passages ranked against q) for the local engine

    pct("dl", "docker", "ps")            # stdout inside a CT (lxc-attach: the same as `pct exec`, ~35x cheaper)
    env=claude_env() / *claude_unit_env()  # a headless `claude -p` (subprocess / systemd-run) with the configured profile

The agent answers these next to its own routes, with the same token and allowlist. Only what an installed and
switched-on add-on registers exists: removing or switching it off (/addons) drops its routes, actions and @on_start
loops on the next agent restart (switching restarts it). An add-on whose module fails to import is skipped and logged.
"""
import importlib.util, re, sys
from pathlib import Path

from config import CFG, DASHBOARD, DEVBOX, DEVBOX_IDS, DEVBOX_IPS, HOST_IP, ct, ip  # noqa: F401  (re-exported for add-ons)
from core import FAN, GH_TOKEN_FILE, GH_USER, GH_USER_FILE, POOL, PV, cached, ct_sh, http_json, in_ct, invalidate, js, sh  # noqa: F401
from metrics import cts, unit  # noqa: F401
from claude import CLAUDE, _alive as alive, _cc_pid as unit_pid, _starttime as starttime  # noqa: F401

ROUTES: dict[tuple[str, str], callable] = {}
ROUTES_RE: list[tuple[str, re.Pattern, callable]] = []
STREAMS: dict[str, callable] = {}
ACTIONS: dict[str, callable] = {}
SERVICES: dict[str, tuple[int, str, str]] = {}
STARTUP: list[callable] = []
SCOPED: dict[str, str] = {}  # path -> file holding a bearer token that opens only GET on that path
CHAT_CTX: dict[str, callable] = {}  # add-on id -> provider(id, q) for chats bound to a thing of that add-on
QUIET: set[str] = set()  # polled GET paths (or prefixes) the access log skips


def get(path, quiet=False, regex=False):
    def deco(fn):
        if regex:
            ROUTES_RE.append(("GET", re.compile(path), fn))
        else:
            ROUTES[("GET", path)] = fn
        if quiet:
            QUIET.add(path.split("(")[0])
        return fn
    return deco


def post(path, regex=False):
    def deco(fn):
        if regex:
            ROUTES_RE.append(("POST", re.compile(path), fn))
        else:
            ROUTES[("POST", path)] = fn
        return fn
    return deco


def chat_context(addon):
    def deco(fn):
        CHAT_CTX[addon] = fn
        return fn
    return deco


def stream(path):
    """a long-lived GET (server-sent events); the handler writes headers and data itself, see sse_start"""
    def deco(fn):
        STREAMS[path] = fn
        QUIET.add(path)
        return fn
    return deco


def sse_start(h):
    h.send_response(200)
    h.send_header("Content-Type", "text/event-stream")
    h.send_header("Cache-Control", "no-cache")
    h.send_header("X-Accel-Buffering", "no")
    h.end_headers()


def action(name):
    def deco(fn):
        ACTIONS[name] = fn
        return fn
    return deco


def services(entries: dict):
    """name -> (config.json cts key, "docker" | "systemd", container or unit); CTs this box lacks are skipped"""
    for name, (key, kind, ref) in entries.items():
        if ct(key):
            SERVICES[name] = (ct(key), kind, ref)


JOB_STALE: set[str] = set()


def stale_after_jobs(*names):
    """cached functions (by name) that may be out of date once any action finishes"""
    JOB_STALE.update(names)


def scoped_token(path, token_file):
    """accept the token in token_file (read per request, so rotating it applies at once) as a bearer for GET `path` only,
    for a public-facing helper that must never hold the agent's main token"""
    SCOPED[path] = str(token_file)


def on_start(fn):
    STARTUP.append(fn)
    return fn


def route(method, path):
    """(fn, match) for a path an add-on registered, else (None, None)"""
    fn = ROUTES.get((method, path))
    if fn:
        return fn, None
    for m_, rx, f in ROUTES_RE:
        m = m_ == method and rx.fullmatch(path)
        if m:
            return f, m
    return None, None


def setting(addon, key, default=None):
    """a value the owner set for this add-on on /settings (addon.yaml `settings:`)"""
    import settings
    return settings.setting(addon, key, default)


def secret(addon, key):
    """a secret the owner set on /settings; only ever read on the host, never sent anywhere but where it's for"""
    import settings
    return settings.secret(addon, key)


def notify(title, body="", url=None, topic="alerts"):
    """a Web Push to the owner's devices (Settings → Notifications topic, default Alerts); False if none took it.
    Plain-text titles, no emoji. Never raises: an add-on's alert must not break its loop."""
    try:
        import push
        return bool(push.notify(topic, title, body, url=url))
    except Exception:  # noqa: BLE001
        return False


CLAUDE_PATH = "/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


def claude_profile():
    """the Claude Code profile headless runs use: config.json `claude.profile` (fallback "noven", the original setup)"""
    return str((CFG.get("claude") or {}).get("profile") or "noven")


def claude_profiles():
    """profiles a person may pick (Dev's Claude button): config.json `claude.profiles`, else just claude_profile()"""
    got = [str(p) for p in (CFG.get("claude") or {}).get("profiles") or [] if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", str(p))]
    return got or [claude_profile()]


def claude_env(**extra):
    """the environment for a headless `claude -p` (subprocess env=): HOME, CLAUDE_PROFILE, TERM, PATH with ~/.local/bin"""
    return {"HOME": "/root", "CLAUDE_PROFILE": claude_profile(), "TERM": "dumb", "PATH": CLAUDE_PATH, **extra}


def claude_unit_env(**extra):
    """the same as systemd-run arguments: ["-E", "HOME=/root", "-E", "CLAUDE_PROFILE=…", …]"""
    return [x for k, v in claude_env(**extra).items() for x in ("-E", f"{k}={v}")]


def pct(name, *argv, timeout=20):
    """stdout of argv run inside the CT that config.json calls `name` (lxc-attach, same env as `pct exec`, ~35x
    cheaper; core.in_ct). For an action's visible argv write ["pct", "exec", ...] yourself."""
    return ct_sh(ct(name), *argv, timeout=timeout)


OFF_CACHE = Path("/var/lib/dash-agent/addons.json")  # last off list seen, for a boot where the dashboard CT is not up yet
LOADED: list[str] = []  # add-on ids whose agent modules are loaded
SKIPPED: dict[str, str] = {}  # add-on id -> why its agent modules are not (switched off, or the import error)


def addons_off():
    """ids switched off on /addons. The list lives in the dashboard CT (/var/lib/dash/addons.json, the app's
    addonsOff()); the agent reads it at start and keeps a copy here. None = never known (load everything)."""
    import json
    raw = ct_sh(ct("dash"), "cat", "/var/lib/dash/addons.json", timeout=10) if ct("dash") else ""
    try:
        off = json.loads(raw)["off"]
        if isinstance(off, list):
            save_off(off)
            return [str(x) for x in off]
    except (ValueError, KeyError, TypeError):
        pass
    try:
        return [str(x) for x in json.loads(OFF_CACHE.read_text())["off"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_off(off):
    import json
    try:
        OFF_CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp = OFF_CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"off": sorted(set(map(str, off)))}))
        tmp.replace(OFF_CACHE)
    except OSError:
        pass


def addon_on(addon):
    """True while an add-on's agent modules are loaded (installed and switched on)"""
    return addon in LOADED


def load_addons(root: Path):
    """import every addons/<id>/agent/*.py of an add-on that is switched on, once, under its own file name, so an
    add-on's modules can import each other (`from media import ...`) and get the same module; their decorators fill
    the registries above. A switched-off add-on is not imported at all (no routes, no @on_start loops). One add-on
    that fails to import is logged and skipped: it never takes the agent down."""
    import traceback
    off = set(addons_off() or [])
    files = sorted(root.glob("*/agent/*.py"))
    for d in {f.parent for f in files}:
        if str(d) not in sys.path:
            sys.path.append(str(d))  # appended: a core module of the same name would win, so names must be unique
    for f in files:
        addon = f.parents[1].name
        if addon in off:
            SKIPPED[addon] = "switched off"
            continue
        if addon in SKIPPED:
            continue  # an earlier module of it failed
        have = sys.modules.get(f.stem)
        if have is not None:
            if Path(getattr(have, "__file__", "") or "").resolve() != f.resolve():
                SKIPPED[addon] = f"module {f.name} clashes with {getattr(have, '__file__', f.stem)}: rename it"
                print(f"add-on {addon}: {SKIPPED[addon]}", file=sys.stderr, flush=True)
            continue
        n = (len(ROUTES), len(ROUTES_RE), len(STREAMS), len(ACTIONS), len(STARTUP))
        try:
            importlib.import_module(f.stem)
        except Exception as e:  # noqa: BLE001  (SyntaxError, ImportError, anything at import time)
            SKIPPED[addon] = f"{f.name}: {type(e).__name__}: {e}"[:300]
            print(f"add-on {addon} not loaded: {f.name}\n{traceback.format_exc()}", file=sys.stderr, flush=True)
            sys.modules.pop(f.stem, None)
            if n != (len(ROUTES), len(ROUTES_RE), len(STREAMS), len(ACTIONS), len(STARTUP)):
                print(f"add-on {addon}: some of its routes registered before the error stay until the next restart",
                      file=sys.stderr, flush=True)
            continue
        if addon not in LOADED:
            LOADED.append(addon)
    for a in SKIPPED:
        if a in LOADED:
            LOADED.remove(a)


def set_off(off):
    """the app switched an add-on on or off (POST /addons/state): keep the list, and restart the agent when the set
    of add-ons that should be loaded changed, so their routes and loops start or stop"""
    import subprocess
    if not isinstance(off, list):
        raise ValueError("off must be a list")
    off = {str(x) for x in off}
    save_off(off)
    was_off = {a for a, why in SKIPPED.items() if why == "switched off"}
    restart = bool(set(LOADED) & off) or bool(was_off - off)
    if restart:
        subprocess.Popen(["systemctl", "--no-block", "restart", "dash-agent"])
    return {"restart": restart}


@get("/addons/state", quiet=True)
def _state(q):
    return {"loaded": LOADED, "skipped": SKIPPED}


@post("/addons/state")
def _set_state(body):
    return set_off(body.get("off"))
