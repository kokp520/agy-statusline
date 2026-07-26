#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agy-statusline — Statusline for the Antigravity CLI (`agy`).

Reads a JSON payload from stdin (piped by `agy`), renders configurable
indicators, and prints to stdout.

See README.md for full documentation.
"""
from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import os
import re
import subprocess
import sys

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

__version__ = "1.0.0"

# --------------------------------------------------------------------------
# Theme
# --------------------------------------------------------------------------
class Presentation:
    """Encapsulates all ANSI truecolor theme and UI formatting logic. `classic` disables all color/escape codes."""
    def __init__(self, classic: bool = False):
        self.classic = classic
        self.nerd = not classic

        self.STATE_COLORS = {
            "idle": (80, 200, 120),
            "thinking": (90, 170, 240),
            "working": (240, 200, 80),
            "tool_use": (200, 120, 220),
            "initializing": (150, 150, 150),
        }
        self.STATE_LABELS = {
            "idle": "READY", "thinking": "THINK", "working": "WORK",
            "tool_use": "TOOL", "initializing": "INIT",
        }

    def fg(self, r, g, b):
        return "" if self.classic else f"\033[38;2;{r};{g};{b}m"

    def bg(self, r, g, b):
        return "" if self.classic else f"\033[48;2;{r};{g};{b}m"

    def bold(self):
        return "" if self.classic else "\033[1m"

    def reset(self):
        return "" if self.classic else "\033[0m"

    def glyph(self, nerd: str, ascii_: str) -> str:
        """Pick a Nerd Font glyph or an ASCII fallback."""
        return nerd if self.nerd else ascii_

    def make_bar(self, pct: float, width: int = 8) -> str:
        pct = max(0.0, min(100.0, float(pct)))
        filled = round(pct / 100.0 * width)
        if self.nerd:
            return "█" * filled + "░" * (width - filled)
        return "#" * filled + "-" * (width - filled)

    def pct_color(self, pct: float, invert: bool = False) -> str:
        """Color for a percentage. invert=True means a high value is bad
        (e.g. context window used); default means a low value is bad (quota)."""
        pct = max(0.0, min(100.0, float(pct)))
        if invert:
            if pct >= 80: return self.fg(240, 80, 80)
            if pct >= 60: return self.fg(240, 140, 60)
            if pct >= 40: return self.fg(240, 200, 80)
            return self.fg(80, 200, 120)
        if pct >= 70: return self.fg(80, 200, 120)
        if pct >= 40: return self.fg(240, 200, 80)
        if pct >= 20: return self.fg(240, 140, 60)
        return self.fg(240, 80, 80)

    def fmt_duration(self, secs) -> str:
        try:
            secs = int(secs)
        except (TypeError, ValueError):
            return "—"
        if secs < 0:
            return "—"
        h, rem = divmod(secs, 3600)
        m, s = divmod(rem, 60)
        if h:
            return f"{h}h{m:02d}m"
        if m:
            return f"{m}m{s:02d}s"
        return f"{s}s"



# --------------------------------------------------------------------------
# Payload (tolerant parsing of the agy JSON)
# --------------------------------------------------------------------------
class Payload:
    """Wraps the stdin JSON. Field locations have drifted across CLI versions,
    so every access is best-effort and never raises."""
    def __init__(self, data):
        self.data = data or {}

    def get(self, *keys, default=None):
        cur = self.data
        for k in keys:
            if isinstance(cur, dict) and k in cur:
                cur = cur[k]
            else:
                return default
        return cur

    @property
    def agent_state(self):
        return self.get("agent_state") or "idle"

    @property
    def cwd(self):
        return (self.get("cwd")
                or self.get("workspace", "current_dir")
                or self.get("working_dir")
                or "")

    @property
    def terminal_width(self):
        return self.get("terminal_width") or self.get("width") or 0

    @property
    def model_name(self) -> str | None:
        return (self.get("model", "display_name")
                or self.get("model", "id")
                or self.get("model_name"))

    @property
    def context_used_pct(self) -> float | None:
        return self.get("context_window", "used_percentage")

    @property
    def quota_remaining_pct(self) -> float | None:
        q = self.get("quota", "gemini-5h") or self.get("quota", "gemini-5m") or {}
        rem = q.get("remaining_fraction") if isinstance(q, dict) else None
        if rem is None:
            return None
        pct = rem * 100 if rem <= 1 else rem
        return max(0.0, min(100.0, float(pct)))

    @property
    def quota_reset_seconds(self) -> int | None:
        q = self.get("quota", "gemini-5h") or {}
        return q.get("reset_in_seconds") if isinstance(q, dict) else None

    @property
    def vcs_branch(self) -> str | None:
        branch = self.get("vcs", "branch")
        if not branch:
            branch = _git_branch()
        return branch

    @property
    def vcs_dirty(self) -> bool:
        branch = self.get("vcs", "branch")
        if branch:
            return bool(self.get("vcs", "dirty", default=False))
        return _git_dirty() if _git_branch() else False

    @property
    def sandbox_enabled(self) -> bool | None:
        return self.get("sandbox", "enabled")

    @property
    def sandbox_allow_network(self) -> bool:
        return bool(self.get("sandbox", "allow_network"))

    @property
    def plan_tier(self) -> str | None:
        return self.get("plan_tier") or self.get("plan")

    @property
    def project(self) -> str | None:
        return self.get("project") or self.get("gcp_project")

    @property
    def artifact_count(self) -> int | None:
        return self.get("artifact_count")

    @property
    def subagents_count(self) -> int | None:
        s = self.get("subagents")
        return len(s) if isinstance(s, list) else s

    @property
    def task_count(self) -> int | None:
        return self.get("task_count")

    @property
    def total_tokens(self) -> int | None:
        inp = self.get("context_window", "total_input_tokens") or 0
        out = self.get("context_window", "total_output_tokens") or 0
        if not inp and not out:
            inp = self.get("context_window", "current_usage", "input_tokens") or 0
            out = self.get("context_window", "current_usage", "output_tokens") or 0
        total = (inp or 0) + (out or 0)
        return total if total else None

    @property
    def current_tokens(self) -> dict | None:
        usage = self.get("context_window", "current_usage")
        if usage and isinstance(usage, dict):
            inp = usage.get("input_tokens", 0)
            out = usage.get("output_tokens", 0)
            if inp or out:
                return {"in": inp, "out": out}
        return None

    @property
    def cli_version(self) -> str | None:
        return self.get("version") or self.get("cli_version")

    @property
    def conversation_id(self) -> str | None:
        return self.get("conversation_id")



# --------------------------------------------------------------------------
# Indicator registry
# --------------------------------------------------------------------------
_REGISTRY: dict = {}

def indicator(name: str, description: str = ""):
    """Register a function as an indicator.

    The function signature is fn(payload: Payload, theme: Theme) -> str | None.
    Return a string to show the segment, or None/"" to hide it.
    """
    def deco(fn):
        _REGISTRY[name] = {"name": name, "description": description, "fn": fn}
        return fn
    return deco

def get_indicator(name):
    return _REGISTRY.get(name)

def list_indicators():
    return {n: m["description"] for n, m in _REGISTRY.items()}

DEFAULT_ORDER = [
    "agent_state", "model", "project", "plan_tier", "context", "quota", "quota_reset",
    "git_branch", "cwd", "sandbox", "artifacts",
    "subagents", "tasks", "tokens", "token_details", "ALIGN_RIGHT", "cpu", "memory", "cli_version", "conversation_id",
]


# --------------------------------------------------------------------------
# Small rendering helpers
# --------------------------------------------------------------------------
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

def visible_len(s: str) -> int:
    """Length of a string ignoring ANSI escape codes."""
    return len(_ANSI_RE.sub("", s))

def _run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              timeout=1).stdout.strip()
    except Exception:
        return ""

def _git_branch():
    return _run(["git", "rev-parse", "--abbrev-ref", "HEAD"]) or None

def _git_dirty():
    return _run(["git", "status", "--porcelain"]) != ""


# --------------------------------------------------------------------------
# Built-in indicators
#
# To add your own: copy any @indicator block below, give it a unique name,
# read what you need from `p` (Payload), format a string with `t` (Theme),
# and return it. Then toggle/order it from config.json. That's it.
# --------------------------------------------------------------------------
@indicator("agent_state", "Agent state (idle/thinking/working/tool_use)")
def ind_agent_state(p: Payload, t: Presentation):
    state = str(p.agent_state).lower()
    glyphs = {
        "idle": ("", "●"),
        "thinking": ("󰟷", "◆"),
        "working": ("", "⚙"),
        "tool_use": ("", "🔧"),
        "initializing": ("", "○"),
    }
    ng, ag = glyphs.get(state, ("", "○"))
    color = t.fg(*t.STATE_COLORS.get(state, (150, 150, 150)))
    label = t.STATE_LABELS.get(state, state.upper())
    return f"{color}{t.glyph(ng, ag)} {label}{t.reset()}"

@indicator("model", "Active model display name or id")
def ind_model(p, t):
    name = p.model_name
    if not name:
        return None
    return f"{t.fg(150,170,230)}{t.glyph('','M')} {name}{t.reset()}"

@indicator("context", "Context window used % with a bar")
def ind_context(p, t):
    used = p.context_used_pct
    if used is None:
        return None
    color = t.pct_color(used, invert=True)
    bar = t.make_bar(used, width=8)
    return (f"{t.fg(170,170,170)}{t.glyph('󱍏','ctx')} "
            f"{color}{bar} {used:.0f}%{t.reset()}")

@indicator("quota", "Gemini 5h quota remaining %")
def ind_quota(p, t):
    pct = p.quota_remaining_pct
    if pct is None:
        return None
    color = t.pct_color(pct)
    return f"{t.fg(170,170,170)}{t.glyph('󰓎','Q')} {color}{pct:.0f}%{t.reset()}"

@indicator("quota_reset", "Time until quota resets")
def ind_quota_reset(p, t):
    secs = p.quota_reset_seconds
    if secs is None:
        return None
    return f"{t.fg(170,170,170)}{t.glyph('⌛','⏱')} {t.fmt_duration(secs)}{t.reset()}"

@indicator("git_branch", "Current VCS branch + dirty state")
def ind_git(p, t):
    branch = p.vcs_branch
    if not branch:
        return None
    dirty = p.vcs_dirty
    color = t.fg(240, 120, 120) if dirty else t.fg(90, 170, 240)
    mark = "*" if dirty else ""
    return f"{color}{t.glyph('','⎇')} {branch}{mark}{t.reset()}"

@indicator("cwd", "Working directory basename")
def ind_cwd(p, t):
    cwd = p.cwd
    if not cwd:
        return None
    name = os.path.basename(cwd.rstrip("/")) or cwd
    return f"{t.fg(120,200,220)}{t.glyph('','~')} {name}{t.reset()}"

@indicator("sandbox", "Sandbox status (off / net / no-net)")
def ind_sandbox(p, t):
    enabled = p.sandbox_enabled
    if enabled is None:
        return None
    if enabled:
        label = "net" if p.sandbox_allow_network else "no-net"
        color = t.fg(90, 200, 160)
    else:
        label = "off"
        color = t.fg(150, 150, 150)
    return f"{color}{t.glyph('󰒙','SB')} {label}{t.reset()}"

@indicator("plan_tier", "Account plan tier")
def ind_plan(p, t):
    tier = p.plan_tier
    if not tier:
        return None
    return f"{t.fg(240,200,90)}{t.glyph('󰖟','*')} {tier}{t.reset()}"

@indicator("project", "Active Project (e.g. GCP)")
def ind_project(p, t):
    proj = p.project
    if not proj:
        return None
    return f"{t.fg(100,200,100)}{t.glyph('󱃾','P')} {proj}{t.reset()}"

@indicator("artifacts", "Artifact count")
def ind_artifacts(p, t):
    n = p.artifact_count
    if n is None:
        return None
    return f"{t.fg(200,170,120)}{t.glyph('','Art')} {n}{t.reset()}"

@indicator("subagents", "Active subagent count")
def ind_subagents(p, t):
    n = p.subagents_count
    if n is None:
        return None
    return f"{t.fg(180,140,220)}{t.glyph('󱙺','Ag')} {n}{t.reset()}"

@indicator("tasks", "Background task count")
def ind_tasks(p, t):
    n = p.task_count
    if n is None:
        return None
    return f"{t.fg(120,180,220)}{t.glyph('','Bg')} {n}{t.reset()}"

@indicator("tokens", "Total session tokens")
def ind_tokens(p, t):
    total = p.total_tokens
    if total is None:
        return None
    return f"{t.fg(170,170,170)}{t.glyph('','Tk')} {total}{t.reset()}"

def _format_k(num: int) -> str:
    if num >= 1000000:
        return f"{num/1000000:.1f}M"
    if num >= 1000:
        return f"{num/1000:.1f}k"
    return str(num)

@indicator("token_details", "Detailed token usage (In/Out)")
def ind_token_details(p, t):
    cur = p.current_tokens
    if not cur:
        return None
    i_str = _format_k(cur["in"])
    o_str = _format_k(cur["out"])
    return f"{t.fg(140,160,200)}In:{i_str} Out:{o_str}{t.reset()}"

@indicator("cli_version", "Antigravity CLI version")
def ind_version(p, t):
    v = p.cli_version
    if not v:
        return None
    return f"{t.fg(150,150,150)}{t.glyph('⚙','v')} {v}{t.reset()}"

@indicator("conversation_id", "Conversation id (first 8 chars)")
def ind_cid(p, t):
    cid = p.conversation_id
    if not cid:
        return None
    return f"{t.fg(150,150,150)}{t.glyph('󰍪','#')} {str(cid)[:8]}{t.reset()}"


@indicator("cpu", "System CPU usage")
def ind_cpu(p, t):
    if not HAS_PSUTIL:
        return f"{t.fg(240, 80, 80)}⚠️ CPU (pip install psutil){t.reset()}"
    pct = psutil.cpu_percent(interval=None) # Non-blocking if called repeatedly, but first call might be 0.0. To fix, interval=0.1, but that blocks. 
    # Actually, interval=0 is fine, it will return the usage since the last call or 0.
    # In a one-shot script, interval=None is 0.0, so we use a small interval or just accept it.
    # Let's use interval=0.1 to get a real reading for a CLI statusline.
    pct = psutil.cpu_percent(interval=0.1)
    color = t.pct_color(pct, invert=True)
    return f"{t.fg(170,170,170)}{t.glyph('','CPU')} {color}{pct:.1f}%{t.reset()}"

@indicator("memory", "System Memory usage")
def ind_memory(p, t):
    if not HAS_PSUTIL:
        return f"{t.fg(240, 80, 80)}⚠️ MEM (pip install psutil){t.reset()}"
    mem = psutil.virtual_memory()
    pct = mem.percent
    color = t.pct_color(pct, invert=True)
    return f"{t.fg(170,170,170)}{t.glyph('','MEM')} {color}{pct:.1f}%{t.reset()}"

# --------------------------------------------------------------------------
# Render
# --------------------------------------------------------------------------
def build_segments(p: Payload, t: Presentation, config: dict) -> list:
    order = config.get("order")
    toggles = config.get("indicators")  # optional {name: bool}
    if order:
        names = list(order)
        if toggles:
            for n in DEFAULT_ORDER:
                if n not in names and toggles.get(n, False):
                    names.append(n)
    else:
        names = list(DEFAULT_ORDER)
    out = []
    for name in names:
        if name == "ALIGN_RIGHT":
            out.append("ALIGN_RIGHT")
            continue
            
        if toggles is not None and not toggles.get(name, False):
            continue
        meta = get_indicator(name)
        if not meta:
            continue
        try:
            seg = meta["fn"](p, t)
        except Exception as e:
            seg = f"{t.fg(240, 80, 80)}⚠️ [{name}] Error{t.reset()}"
        if seg:
            out.append(seg)
    return out

def render(segments: list, config: dict, p: Payload) -> str:
    if not segments:
        return ""
    sep = config.get("separator", " │ ")
    width = config.get("max_width") or p.terminal_width or 0
    
    if "ALIGN_RIGHT" in segments:
        idx = segments.index("ALIGN_RIGHT")
        left_segs = segments[:idx]
        right_segs = segments[idx+1:]
        
        # Format left and right
        left_str = sep.join(left_segs)
        right_str = sep.join(right_segs)
        
        left_len = visible_len(left_str)
        right_len = visible_len(right_str)
        
        if width > 0 and width > (left_len + right_len):
            spaces = width - left_len - right_len
            return left_str + (" " * spaces) + right_str
        else:
            # Fallback if no width or not enough space
            return left_str + sep + right_str

    if width and width > 0:
        lines, cur = [], ""
        for seg in segments:
            piece = seg if not cur else sep + seg
            if cur and visible_len(cur) + visible_len(piece) > width:
                lines.append(cur)
                cur = seg
            else:
                cur = cur + piece
        if cur:
            lines.append(cur)
        return "\n".join(lines)
    return sep.join(segments)


# --------------------------------------------------------------------------
# Plugins
# --------------------------------------------------------------------------
def load_plugins():
    plugin_dirs = [
        os.path.expanduser("~/.config/agy-statusline/plugins"),
        os.path.expanduser("~/.agy-statusline/plugins"),
    ]
    for d in plugin_dirs:
        if os.path.isdir(d):
            for path in glob.glob(os.path.join(d, "*.py")):
                name = os.path.basename(path)[:-3]
                try:
                    spec = importlib.util.spec_from_file_location(f"agy_plugin_{name}", path)
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                except Exception as e:
                    print(f"Failed to load plugin {path}: {e}", file=sys.stderr)

# --------------------------------------------------------------------------
# Config + CLI
# --------------------------------------------------------------------------
def load_config(path):
    candidates = []
    if path:
        candidates.append(path)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    candidates += [
        os.path.join(script_dir, "config.json"),
        os.path.expanduser("~/.config/agy-statusline/config.json"),
        os.path.expanduser("~/.agy-statusline/config.json"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            try:
                with open(c, encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
    return {}

def load_payload(stream=None):
    raw = (stream or sys.stdin).read()
    if not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}

SAMPLE_PAYLOAD = {
    "agent_state": "working",
    "model": {"display_name": "Gemini 3 Pro", "id": "gemini-3-pro"},
    "context_window": {
        "used_percentage": 42.0,
        "total_input_tokens": 12345,
        "total_output_tokens": 678,
        "current_usage": {"input_tokens": 1200, "output_tokens": 80}
    },
    "vcs": {"branch": "main", "dirty": True, "type": "git"},
    "sandbox": {"enabled": True, "allow_network": False},
    "artifact_count": 3,
    "subagents": [{}, {}],
    "task_count": 1,
    "plan_tier": "Pro",
    "version": "1.4.2",
    "cwd": "/Users/adiwu/flutterApp/agy-statusline",
    "conversation_id": "a1b2c3d4e5f6",
    "terminal_width": 120,
    "quota": {
        "gemini-5h": {"remaining_fraction": 0.63, "reset_in_seconds": 8421},
        "gemini-weekly": {"remaining_fraction": 0.21, "reset_in_seconds": 259200}
    }
}

def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="agy-statusline",
        description="Extensible statusline renderer for the Antigravity CLI (agy).")
    ap.add_argument("--config", help="Path to config.json")
    ap.add_argument("--classic", action="store_true",
                    help="Disable Nerd Font glyphs and ANSI colors")
    ap.add_argument("--version", action="store_true", help="Print version and exit")
    ap.add_argument("--list", action="store_true",
                    help="List available indicators and exit")
    ap.add_argument("--self-test", action="store_true",
                    help="Render the built-in sample payload (no agy required)")
    args = ap.parse_args(argv)

    if args.version:
        print(f"agy-statusline {__version__}")
        return 0
    if args.list:
        load_plugins()
        for n, d in sorted(list_indicators().items()):
            print(f"  {n:<16} {d}")
        return 0

    load_plugins()
    config = load_config(args.config)
    classic = args.classic or (config.get("theme") == "classic")
    theme = Presentation(classic=classic)

    data = SAMPLE_PAYLOAD if args.self_test else load_payload()
    p = Payload(data)
    segments = build_segments(p, theme, config)
    output = render(segments, config, p)
    sys.stdout.write(output + "\n")
    return 0

if __name__ == "__main__":
    sys.exit(main())
