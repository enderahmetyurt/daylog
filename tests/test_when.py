import sys, datetime as dt
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skills", "daylog", "scripts"))
from daylog import parse_when
T = dt.date(2026, 12, 15)  # Tuesday
D = lambda m, d, y=2026: dt.date(y, m, d)
cases = {
    "": (T, T), "today": (T, T), "bugün": (T, T), "Bugün ne yaptım?": (T, T), "what did I do today?": (T, T),
    "yesterday": (D(12,14),)*2, "dün": (D(12,14),)*2, "Dün ne yaptım": (D(12,14),)*2, "what did i do yesterday": (D(12,14),)*2,
    "dünkü işler": (D(12,14),)*2,
    "day before yesterday": (D(12,13),)*2, "evvelsi gün": (D(12,13),)*2, "önceki gün": (D(12,13),)*2,
    "3 days ago": (D(12,12),)*2, "3 gün önce": (D(12,12),)*2, "two days ago": (D(12,13),)*2, "iki gün önce": (D(12,13),)*2,
    "2026-12-14": (D(12,14),)*2, "14 Aralık": (D(12,14),)*2, "14 aralık'ta ne yaptım": (D(12,14),)*2,
    "Aralık 14": (D(12,14),)*2, "14 Dec": (D(12,14),)*2, "Dec 14": (D(12,14),)*2, "December 14th": (D(12,14),)*2,
    "on the 14th of December": (D(12,14),)*2, "14.12": (D(12,14),)*2, "14.12.2026": (D(12,14),)*2, "14/12": (D(12,14),)*2,
    "12/14": (D(12,14),)*2, "5 Ocak 2026": (D(1,5),)*2, "20 Aralık": (D(12,20,2025),)*2,
    "Kasım'ın 3'ünde": (D(11,3),)*2, "3 kasım": (D(11,3),)*2,
    "last week": (D(12,7), D(12,13)), "geçen hafta": (D(12,7), D(12,13)), "this week": (D(12,14), T), "bu hafta": (D(12,14), T),
    "week": (D(12,9), T), "haftalık": (D(12,9), T), "last 3 days": (D(12,13), T), "son 3 gün": (D(12,13), T), "son 2 hafta": (D(12,2), T),
    "this month": (D(12,1), T), "bu ay": (D(12,1), T), "last month": (D(11,1), D(11,30)), "geçen ay": (D(11,1), D(11,30)),
    "monday": (D(12,14),)*2, "pazartesi": (D(12,14),)*2, "last friday": (D(12,11),)*2, "geçen cuma": (D(12,11),)*2,
    "cumartesi": (D(12,12),)*2, "pazar": (D(12,13),)*2, "tuesday": (T, T), "last tuesday": (D(12,8),)*2, "geçen salı": (D(12,8),)*2,
    "çarşamba ne yaptım": (D(12,9),)*2, "perşembe": (D(12,10),)*2,
    "1-7 Aralık": (D(12,1), D(12,7)), "1-7 Aralık arası": (D(12,1), D(12,7)), "Dec 1 to Dec 7": (D(12,1), D(12,7)),
    "from 2026-12-01 to 2026-12-07": (D(12,1), D(12,7)), "1.12 - 7.12": (D(12,1), D(12,7)),
    "1 Aralık ile 7 Aralık arası": (D(12,1), D(12,7)), "between Dec 1 and Dec 7": (D(12,1), D(12,7)),
}
bad = 0
for q, want in cases.items():
    try: got = parse_when(q, T)
    except Exception as e: got = repr(e)
    if got != tuple(want):
        bad += 1; print(f"FAIL {q!r}: got {got}, want {want}")
print(f"{len(cases)-bad}/{len(cases)} ok")
sys.exit(1 if bad else 0)
