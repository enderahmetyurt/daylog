# daylog

**"What did I do today?"** for Claude Code.

You jump between projects all day: a bug fix here, a PR there, a quick question, a scheduled task running in the background. At 6 pm it's a blur. `daylog` reads your local Claude Code transcripts and writes a short end-of-day report: what got done, what's still open, which PRs and commits came out of it.

```
/daylog
```

```
## 15 Dec: 8 sessions

### Done
- **acme-api**: fixed the token refresh race, PR #212 merged
- **mobile-app**: 2.4 submitted to the App Store; release notes written
- **blog**: draft "Why we moved off cron" finished, cover image made (a1b2c3d)

### In progress / waiting
- **acme-api**: rate-limit migration written, waits for staging DB access
- **side project**: compared three pricing models, nothing picked yet

### Ran on schedule
- Morning inbox brief: sent

Busiest: acme-api (~3h). 1 PR merged, 4 commits.
```

## Install

```
/plugin marketplace add enderahmetyurt/daylog
/plugin install daylog@daylog
```

Needs Python 3 (already on macOS and most Linux). No other dependencies.

## Use

Ask in plain words, in English or Turkish:

- *"What did I do today?"* / *"Bugün ne yaptım?"*
- *"What did I work on yesterday?"* / *"Dün ne yaptım?"*
- *"What did I do on Dec 14?"* / *"14 Aralık'ta ne yaptım?"*
- *"Last week's summary"* / *"Geçen hafta neler yaptım?"*
- *"Standup notes for last Friday"* / *"Geçen cuma için standup notu"*

Or use the command with any of these phrases:

```
/daylog
/daylog yesterday
/daylog 14 Dec
/daylog geçen hafta
```

Understood date phrases:

| | English | Turkish |
|---|---|---|
| A day | `today`, `yesterday`, `day before yesterday`, `3 days ago` | `bugün`, `dün`, `evvelsi gün`, `3 gün önce` |
| A date | `2026-12-14`, `14 Dec`, `Dec 14`, `December 14th`, `14/12` | `14 Aralık`, `Aralık 14`, `14.12`, `14.12.2026` |
| A weekday | `monday`, `last friday` | `pazartesi`, `geçen cuma` |
| A range | `this week`, `last week`, `last 5 days`, `this month`, `last month`, `Dec 1 to Dec 7` | `bu hafta`, `geçen hafta`, `son 5 gün`, `bu ay`, `geçen ay`, `1-7 Aralık` |

Numeric dates are read day first (`14/12`) unless that can't be a date (`12/14`). Anything else: Claude converts it to exact dates for you.

The report comes back in the language you asked in.

## How it works

Claude Code saves every session (CLI, desktop app, IDE) as JSONL under `~/.claude/projects/`. The bundled script `skills/daylog/scripts/daylog.py`:

1. Picks the sessions with activity in the date range (local time zone).
2. Keeps only **your** prompts: no tool results, system reminders, sub-agent chatter or messages from other sessions.
3. Adds the session title, folder, branch, files edited, commits and PRs made in the session, the tools used, and Claude's last reply.
4. Runs `git log --author=<you>` in each repo you touched, to catch commits.
5. Marks scheduled-task runs as `[scheduled]`.

Claude then turns that digest into the report: it groups related sessions, says what came *out* of each one, and splits done from open.

You can run the script yourself too:

```bash
python3 skills/daylog/scripts/daylog.py yesterday
python3 skills/daylog/scripts/daylog.py "geçen cuma"
python3 skills/daylog/scripts/daylog.py --from 2026-12-01 --to 2026-12-07 --json
```

Options: `--days N`, `--from/--to`, `--json`, `--no-git`, `--max-prompts N`, `--exclude <session-id>`, `--root <dir>` (defaults to `$CLAUDE_CONFIG_DIR/projects` or `~/.claude/projects`).

## Tests

```bash
python3 tests/test_when.py
```

## Privacy

Everything is read locally. The script makes no network calls. The digest goes to the Claude model of the session you run it in, just like any file Claude reads.

## Ideas

- Every evening at 18:30, automatically: create a scheduled task that runs `/daylog` and saves the report to a note.
- Standup: *"/daylog yesterday as standup notes"*.

## License

MIT
