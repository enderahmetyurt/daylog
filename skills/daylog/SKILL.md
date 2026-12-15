---
name: daylog
description: End-of-day report of what the user did in Claude Code - lists every session in a day or range (today, yesterday, a date, a weekday, last week...) across all projects with what got done, files, commits, PRs and what is still open. Use when the user asks what they did on some day, in English or Turkish - "what did I do today", "what did I work on yesterday", "what did I do on Dec 14", "last week's summary", "end of day report", "standup notes", "bugün ne yaptım", "dün ne yaptım", "14 Aralık'ta ne yaptım", "geçen hafta neler yaptım", "gün sonu raporu" - or invokes /daylog [when].
argument-hint: "[today | yesterday | 14 Dec | last friday | last week | dün | 14 Aralık | geçen hafta ...]"
allowed-tools: Bash(python3 *)
---

# daylog

Build a short end-of-day report from the user's Claude Code session transcripts.

## 1. Collect

Run the bundled script with the time phrase from the user's request, quoted, as written. It understands English and Turkish free text, so pass the words, not your own conversion:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/daylog.py" "<when>" --exclude "${CLAUDE_SESSION_ID}"
```

`<when>` examples it accepts: `today` / `bugün` (also when no time is named), `yesterday` / `dün`, `day before yesterday` / `evvelsi gün`, `3 days ago` / `3 gün önce`, `2026-12-14`, `14 Dec`, `Dec 14`, `14 Aralık`, `14.12`, `14/12/2026`, `monday`, `last friday` / `geçen cuma`, `this week` / `bu hafta`, `last week` / `geçen hafta`, `last 5 days` / `son 5 gün`, `this month` / `bu ay`, `last month` / `geçen ay`, `1-7 Aralık`, `Dec 1 to Dec 7`.

Arguments given to `/daylog` count as the phrase. If the script answers `could not understand the date`, work out the dates yourself and rerun with `--from YYYY-MM-DD --to YYYY-MM-DD`. If the phrase points to the future, say there is nothing to report yet.

If `${CLAUDE_SKILL_DIR}` is not substituted, find the script next to this SKILL.md. If `${CLAUDE_SESSION_ID}` is not substituted, drop `--exclude` and leave the session that asked for the report out of the result yourself.

The script reads `~/.claude/projects/*/*.jsonl` locally and prints one section per session: title, time span, folder, branch, the user's prompts, files changed, commits, PRs, tools and Claude's last reply, plus `git log` of the user's own commits in each repo touched. It sends nothing anywhere.

## 2. Write the report

Write in the language the user wrote the request in (English request → English report, Turkish → Turkish), whatever language the sessions themselves were in. Write dates in that language too ("14 Aralık Pazartesi", "Monday, Dec 14"). For a range of several days, add the day to each item or group items by day. Base every line on the digest; never invent work. Keep it scannable, one line per item:

```
## <date or range>: <N> sessions

### Done
- **<project or topic>**: <outcome in plain words> (<PR link / commit if any>)

### In progress / waiting
- **<project>**: <what is left, or who/what it waits on>

### Ran on schedule
- <scheduled task>: <one-line result>

<one line: busiest project, rough hours, count of PRs/commits>
```

Rules:
- Group sessions about the same project or topic into one item (forks, worktrees, a session and the sub-sessions it started).
- Say what came out, not what was asked: "Shipped 1.35 to the App Store", not "talked about 1.35".
- Use the last reply and the late prompts to judge whether something finished. If unsure, put it under "In progress".
- Q&A-only sessions with no lasting result go in one closing line ("Also: 3 quick questions about …") or are dropped.
- Skip sessions where nothing happened (a single "hi", an aborted start).
- Mention PRs and commits by link or short hash; do not list every file.
- No preamble, no closing offer beyond one line.

## 3. Optional follow-ups

Offer these only if they fit, in one line:
- Save the report as a file (e.g. `~/daylog/<date>.md`) or into a notes tool the user has connected.
- Turn it into standup notes (Yesterday / Today / Blockers).
- Run it automatically every evening with a scheduled task.
