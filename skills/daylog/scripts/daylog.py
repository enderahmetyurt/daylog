#!/usr/bin/env python3
"""daylog: digest of what you did in Claude Code over a day (or a range of days).

Reads the session transcripts Claude Code keeps under ~/.claude/projects
(CLI, desktop app and IDE sessions all write there) and prints a compact
Markdown digest per session: title, project, branch, time span, your own
prompts, files changed, commits, pull requests and Claude's last reply.

Only the standard library is used. Nothing leaves your machine.

Usage (the date can be free text, English or Turkish):
  daylog.py                     # today
  daylog.py yesterday           # also: dün
  daylog.py 2026-12-14          # also: "14 Dec", "Dec 14", "14 Aralık", 14.12, 14/12/2026
  daylog.py last friday         # also: "geçen cuma", "pazartesi"
  daylog.py 3 days ago          # also: "3 gün önce", "evvelsi gün"
  daylog.py this week           # also: "bu hafta", "last week", "geçen hafta", "son 5 gün", "this month"
  daylog.py 1-7 Aralık          # also: "Dec 1 to Dec 7", "1.12 - 7.12"
  daylog.py --days 3            # last 3 days including today
  daylog.py --from 2026-12-01 --to 2026-12-07
Options:
  --root PATH        transcripts folder (default ~/.claude/projects or $CLAUDE_CONFIG_DIR/projects)
  --max-prompts N    prompts shown per session (default 12)
  --json             machine-readable output instead of Markdown
  --no-git           skip `git log` lookups
  --exclude ID       skip a session id (repeatable), e.g. the one asking for the report
"""

import argparse
import datetime as dt
import glob
import json
import os
import re
import subprocess
import sys
from collections import Counter, OrderedDict

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
TAG_RE = re.compile(r"<(system-reminder|local-command-stdout|local-command-stderr|command-message|command-args|task-notification|user-prompt-submit-hook)[^>]*>.*?</\1>", re.S)
CMD_RE = re.compile(r"<command-name>(.*?)</command-name>", re.S)
ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.S)
PASTE_RE = re.compile(r"<pasted_content[^>]*>.*?</pasted_content[^>]*>", re.S)
COMMIT_MSG_RE = re.compile(r"git\s+commit[^\n]*?-m\s+(?:\"((?:[^\"\\]|\\.)*)\"|'([^']*)')")
NOISE_PREFIXES = ("Something went wrong while you were working", "[Request interrupted", "Caveat: The messages below")
PR_URL_RE = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")


def local_tz():
    return dt.datetime.now().astimezone().tzinfo


def parse_ts(s):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(local_tz())
    except ValueError:
        return None


def day_start(d):
    return dt.datetime.combine(d, dt.time.min, tzinfo=local_tz())


FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")
MONTHS = {
    "january": 1, "jan": 1, "ocak": 1, "oca": 1,
    "february": 2, "feb": 2, "subat": 2, "sub": 2,
    "march": 3, "mar": 3, "mart": 3,
    "april": 4, "apr": 4, "nisan": 4, "nis": 4,
    "may": 5, "mayis": 5, "may.": 5,
    "june": 6, "jun": 6, "haziran": 6, "haz": 6,
    "july": 7, "jul": 7, "temmuz": 7, "tem": 7,
    "august": 8, "aug": 8, "agustos": 8, "agu": 8,
    "september": 9, "sep": 9, "sept": 9, "eylul": 9, "eyl": 9,
    "october": 10, "oct": 10, "ekim": 10, "eki": 10,
    "november": 11, "nov": 11, "kasim": 11, "kas": 11,
    "december": 12, "dec": 12, "aralik": 12, "ara": 12,
}
WEEKDAYS = {
    "monday": 0, "mon": 0, "pazartesi": 0, "pzt": 0,
    "tuesday": 1, "tue": 1, "tues": 1, "sali": 1,
    "wednesday": 2, "wed": 2, "carsamba": 2, "crs": 2,
    "thursday": 3, "thu": 3, "thurs": 3, "persembe": 3, "prs": 3,
    "friday": 4, "fri": 4, "cuma": 4,
    "saturday": 5, "sat": 5, "cumartesi": 5, "cmt": 5,
    "sunday": 6, "sun": 6, "pazar": 6,
}
NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10, "fourteen": 14,
             "bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7, "on": 10, "ondort": 14}
LAST = r"(?:last|past|previous|gecen|onceki|son)"
_MON = "|".join(sorted(MONTHS, key=len, reverse=True)).replace(".", r"\.")
_WD = "|".join(sorted(WEEKDAYS, key=len, reverse=True))


def normalize(text):
    t = (text or "").lower().replace("İ", "i").replace("I", "ı").lower().translate(FOLD)
    t = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", t)
    t = re.sub(r"[?!,]", " ", t)
    # Turkish case endings: "aralik'ta", "pazartesi gunu", "dunku", "14'unde"
    t = re.sub(r"'\w+", "", t)
    for w, n in NUM_WORDS.items():
        t = re.sub(rf"\b{w}\b(?=\s+(?:days?|gun|gundur|weeks?|hafta))", str(n), t)
    return re.sub(r"\s+", " ", t).strip()


def _year_for(month, day, today, explicit):
    if explicit:
        return int(explicit) if len(explicit) == 4 else 2000 + int(explicit)
    y = today.year
    try:
        return y - 1 if dt.date(y, month, day) > today else y
    except ValueError:
        return y


def parse_date(t, today):
    """One calendar date in t, or None."""
    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t)
    if m:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"\b(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?\b", t)
    if m:
        a, b = int(m[1]), int(m[2])
        d, mo = (b, a) if b > 12 and a <= 12 else (a, b)  # day-first unless that is impossible
        return dt.date(_year_for(mo, d, today, m[3]), mo, d)
    m = re.search(rf"\b(\d{{1,2}})\s*(?:of\s+)?({_MON})\w*\.?(?:\s+(\d{{4}}))?", t)
    if m:
        mo, d = MONTHS[m[2]], int(m[1])
        return dt.date(_year_for(mo, d, today, m[3]), mo, d)
    m = re.search(rf"\b({_MON})\w*\.?\s+(\d{{1,2}})\b(?:\s+(\d{{4}}))?", t)
    if m:
        mo, d = MONTHS[m[1]], int(m[2])
        return dt.date(_year_for(mo, d, today, m[3]), mo, d)
    return None


def parse_when(text, today=None):
    """Turn 'today', 'dün', '14 Aralık', 'last week', 'geçen pazartesi', '3 gün önce'... into (first_day, last_day)."""
    today = today or dt.date.today()
    t = normalize(text)
    day = dt.timedelta(days=1)
    if not t or re.fullmatch(r"(today|bugun|this day|bu gun|so far today)( ne yaptim| what did i do)?", t):
        return today, today

    # explicit ranges: "from X to Y", "X - Y", "X ile Y arasi", "1-7 aralik"
    m = re.search(rf"\b(\d{{1,2}})\s*[-–]\s*(\d{{1,2}})\s+({_MON})\w*(?:\s+(\d{{4}}))?", t)
    if m:
        mo = MONTHS[m[3]]
        y = _year_for(mo, int(m[1]), today, m[4])
        return dt.date(y, mo, int(m[1])), dt.date(y, mo, int(m[2]))
    for sep in (r"\s+(?:to|until|till|through|and|ile|ve|-|–)\s+", r"\s*(?:\.\.|–)\s*"):
        parts = re.split(sep, re.sub(r"^(?:from|between)\s+|\s+(?:arasi|arasinda)\b.*$", "", t), maxsplit=1)
        if len(parts) == 2:
            a, b = parse_date(parts[0], today), parse_date(parts[1], today)
            if a and b:
                return min(a, b), max(a, b)

    if re.search(r"\b(day before yesterday|evvelsi gun|evvelki gun|onceki gun|dunden once)\b", t):
        return today - 2 * day, today - 2 * day
    if re.search(r"\b(yesterday|dun|dunku|dunki)\b", t):
        return today - day, today - day
    m = re.search(r"\b(\d+)\s*(days?|gun)\s*(ago|once|evvel)\b", t)
    if m:
        d = today - int(m[1]) * day
        return d, d
    m = re.search(rf"\b(?:{LAST}|in the last)\s+(\d+)\s*(days?|gun)\b", t) or re.search(r"\b(\d+)\s*(?:days|gundur)\b", t)
    if m:
        return today - (int(m[1]) - 1) * day, today
    m = re.search(rf"\b(?:{LAST})\s+(\d+)\s*(weeks?|hafta)\b", t)
    if m:
        return today - (7 * int(m[1]) - 1) * day, today
    monday = today - today.weekday() * day
    if re.search(r"\b(last week|previous week|gecen hafta|onceki hafta)\b", t):
        return monday - 7 * day, monday - day
    if re.search(r"\b(this week|bu hafta|week so far)\b", t):
        return monday, today
    if re.search(r"\b(week|weekly|hafta|haftalik|7 days|7 gun)\b", t):
        return today - 6 * day, today
    first = today.replace(day=1)
    if re.search(r"\b(last month|previous month|gecen ay|onceki ay)\b", t):
        prev_last = first - day
        return prev_last.replace(day=1), prev_last
    if re.search(r"\b(this month|bu ay|month|aylik)\b", t):
        return first, today

    d = parse_date(t, today)
    if d:
        return d, d
    m = re.search(rf"\b({_WD})\b", t)
    if m:
        target = WEEKDAYS[m[1]]
        back = (today.weekday() - target) % 7
        if re.search(rf"\b{LAST}\s+({_WD})\b", t) and back == 0:
            back = 7
        d = today - back * day
        return d, d
    if re.search(r"\b(today|bugun|tonight|bu aksam|bu sabah|this morning)\b", t):
        return today, today
    raise ValueError(f"could not understand the date: {text!r} (try YYYY-MM-DD)")


def resolve_range(args):
    today = dt.date.today()
    if args.date_from or args.date_to:
        a = parse_when(args.date_from, today)[0] if args.date_from else today
        b = parse_when(args.date_to, today)[1] if args.date_to else today
    elif args.days:
        a, b = today - dt.timedelta(days=args.days - 1), today
    else:
        a, b = parse_when(" ".join(args.when or []), today)
    if a > today:
        raise ValueError(f"{a} is in the future")
    return day_start(a), day_start(min(b, today) + dt.timedelta(days=1))


def short(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def home(p):
    if not p:
        return p
    if "/scratch-workspaces/" in p:
        tail = p.split("/scratch-workspaces/", 1)[1].split("/")
        return "(app scratch folder) " + "/".join(tail[2:])
    h = os.path.expanduser("~")
    return "~" + p[len(h):] if p.startswith(h) else p


def tool_name(n):
    if n.startswith("mcp__"):
        parts = n.split("__")
        return "mcp:" + parts[-1]
    return n


def prompt_text(content):
    if isinstance(content, str):
        raw = content
    else:
        if any(isinstance(x, dict) and x.get("type") == "tool_result" for x in content):
            return None
        raw = "\n".join(x.get("text", "") for x in content if isinstance(x, dict) and x.get("type") == "text")
    m = CMD_RE.search(raw)
    if m:
        a = ARGS_RE.search(raw)
        return (m.group(1).strip() + " " + (a.group(1).strip() if a else "")).strip()
    raw = PASTE_RE.sub("[pasted text]", raw)
    raw = TAG_RE.sub("", raw).strip()
    if raw.startswith(NOISE_PREFIXES):
        return None
    return raw or None


def git_log(cwd, start, end):
    try:
        top = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=5)
        if top.returncode:
            return None, []
        email = subprocess.run(["git", "-C", cwd, "config", "user.email"], capture_output=True, text=True, timeout=5).stdout.strip()
        cmd = ["git", "-C", cwd, "log", "--all", "--no-merges", "--format=%h %ad %s", "--date=format:%H:%M",
               "--since", start.isoformat(), "--until", end.isoformat()]
        if email:
            cmd += ["--author", email]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
        return top.stdout.strip(), [l for l in out.splitlines() if l.strip()]
    except (OSError, subprocess.SubprocessError):
        return None, []


def scan_session(path, start, end, max_prompts):
    s = {
        "id": os.path.splitext(os.path.basename(path))[0], "title": None, "cwd": None, "branch": None,
        "first": None, "last": None, "prompts": [], "prompt_count": 0, "scheduled": False,
        "files": OrderedDict(), "commits": [], "prs": OrderedDict(), "tools": Counter(), "last_reply": None,
    }
    try:
        fh = open(path, encoding="utf-8", errors="replace")
    except OSError:
        return None
    with fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            t = d.get("type")
            if t == "custom-title":
                s["title"] = d.get("customTitle") or s["title"]
                continue
            if t == "summary" and not s["title"]:
                s["title"] = d.get("summary")
                continue
            ts = parse_ts(d.get("timestamp"))
            if t == "pr-link" and d.get("prUrl"):
                if ts is None or start <= ts < end:
                    s["prs"][d["prUrl"]] = True
                continue
            if t not in ("user", "assistant") or d.get("isSidechain"):
                continue
            if ts is None or not (start <= ts < end):
                continue
            s["cwd"] = d.get("cwd") or s["cwd"]
            if d.get("gitBranch") and d["gitBranch"] != "HEAD":
                s["branch"] = d["gitBranch"]
            msg = d.get("message") or {}
            content = msg.get("content")
            if t == "user":
                origin = d.get("origin") or {}
                kind = origin.get("kind") if isinstance(origin, dict) else None
                if kind == "task-notification" and origin.get("subkind") == "scheduled-trigger":
                    s["scheduled"] = True
                if d.get("isMeta") or kind not in (None, "human"):
                    continue
                text = prompt_text(content)
                if not text:
                    continue
                s["first"] = s["first"] or ts
                s["last"] = ts
                s["prompt_count"] += 1
                if len(s["prompts"]) < max_prompts:
                    s["prompts"].append((ts.strftime("%H:%M"), short(text, 220)))
            else:
                s["first"] = s["first"] or ts
                s["last"] = ts
                if not isinstance(content, list):
                    continue
                texts = []
                for b in content:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "text" and b.get("text", "").strip():
                        texts.append(b["text"])
                    elif b.get("type") == "tool_use":
                        name = b.get("name", "")
                        s["tools"][tool_name(name)] += 1
                        inp = b.get("input") or {}
                        if name in EDIT_TOOLS:
                            fp = inp.get("file_path") or inp.get("notebook_path")
                            if fp:
                                s["files"][fp] = True
                        elif name == "Bash":
                            cmd = inp.get("command", "")
                            for m in COMMIT_MSG_RE.finditer(cmd):
                                s["commits"].append(short(m.group(1) or m.group(2), 120))
                            if "gh pr create" in cmd:
                                s["tools"]["gh pr create"] += 1
                if texts:
                    s["last_reply"] = "\n".join(texts)
    if not s["first"]:
        return None
    return s


def collect(root, start, end, max_prompts, excludes):
    files = [f for f in glob.glob(os.path.join(root, "*", "*.jsonl"))]
    out = []
    for f in files:
        try:
            if dt.datetime.fromtimestamp(os.path.getmtime(f), local_tz()) < start:
                continue
        except OSError:
            continue
        s = scan_session(f, start, end, max_prompts)
        if s and s["id"] not in excludes and (s["prompt_count"] or s["scheduled"]):
            out.append(s)
    out.sort(key=lambda s: s["first"])
    return out


def render_md(sessions, start, end, git):
    days = (end - start).days
    label = start.strftime("%Y-%m-%d") if days == 1 else f"{start:%Y-%m-%d} → {(end - dt.timedelta(days=1)):%Y-%m-%d}"
    lines = [f"# Claude Code activity: {label}", ""]
    if not sessions:
        lines.append("No sessions with activity in this range.")
        return "\n".join(lines)
    total_prompts = sum(s["prompt_count"] for s in sessions)
    projects = Counter(home(s["cwd"]) for s in sessions)
    lines += [f"{len(sessions)} sessions, {total_prompts} prompts, {len(projects)} folders.", ""]
    fmt = "%H:%M" if days == 1 else "%m-%d %H:%M"
    for s in sessions:
        title = s["title"] or (s["prompts"][0][1] if s["prompts"] else s["id"])
        tag = " [scheduled]" if s["scheduled"] else ""
        lines.append(f"## {short(title, 90)}{tag}")
        meta = [f"{s['first']:{fmt}}–{s['last']:{fmt}}", f"folder `{home(s['cwd'])}`"]
        if s["branch"]:
            meta.append(f"branch `{s['branch']}`")
        meta.append(f"{s['prompt_count']} prompts")
        meta.append(f"session {s['id']}")
        lines.append("- " + " · ".join(meta))
        if s["prompts"]:
            lines.append("- Your prompts:")
            for t, p in s["prompts"]:
                lines.append(f"  - {t} {p}")
            if s["prompt_count"] > len(s["prompts"]):
                lines.append(f"  - … {s['prompt_count'] - len(s['prompts'])} more")
        if s["files"]:
            names = [home(f) for f in s["files"]]
            more = f" (+{len(names) - 15} more)" if len(names) > 15 else ""
            lines.append(f"- Files changed ({len(names)}): " + ", ".join(f"`{n}`" for n in names[:15]) + more)
        if s["commits"]:
            lines.append("- Commits made in session: " + "; ".join(s["commits"][:10]))
        if s["prs"]:
            lines.append("- Pull requests: " + ", ".join(s["prs"]))
        top = ", ".join(f"{k}×{v}" for k, v in s["tools"].most_common(6))
        if top:
            lines.append(f"- Tools: {top}")
        if s["last_reply"]:
            lines.append(f"- Claude's last reply: {short(s['last_reply'], 600)}")
        lines.append("")
    if git:
        repos = OrderedDict()
        for s in sessions:
            if s["cwd"] and os.path.isdir(s["cwd"]):
                top, log = git_log(s["cwd"], start, end)
                if top and top not in repos:
                    repos[top] = log
        repos = {k: v for k, v in repos.items() if v}
        if repos:
            lines.append("## Git commits by you in touched repos")
            for top, log in repos.items():
                lines.append(f"- `{home(top)}`")
                for l in log[:20]:
                    lines.append(f"  - {l}")
            lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("when", nargs="*", help="free text in English or Turkish: today, yesterday, 14 Dec, last week, geçen pazartesi, 3 gün önce, 2026-12-01 to 2026-12-07 ...")
    ap.add_argument("--days", type=int)
    ap.add_argument("--from", dest="date_from")
    ap.add_argument("--to", dest="date_to")
    cfg = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    ap.add_argument("--root", default=os.path.join(cfg, "projects"))
    ap.add_argument("--max-prompts", type=int, default=12)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-git", action="store_true")
    ap.add_argument("--exclude", action="append", default=[])
    args = ap.parse_args()
    try:
        start, end = resolve_range(args)
    except ValueError as e:
        sys.exit(f"daylog: {e}")
    if not os.path.isdir(args.root):
        sys.exit(f"daylog: no transcripts folder at {args.root}")
    sessions = collect(args.root, start, end, args.max_prompts, set(args.exclude))
    if args.json:
        def enc(o):
            if isinstance(o, dt.datetime):
                return o.isoformat()
            if isinstance(o, (OrderedDict, Counter)):
                return list(o) if isinstance(o, OrderedDict) else dict(o)
            raise TypeError
        print(json.dumps({"from": start, "to": end, "sessions": sessions}, default=enc, ensure_ascii=False, indent=1))
    else:
        print(render_md(sessions, start, end, not args.no_git))


if __name__ == "__main__":
    main()
