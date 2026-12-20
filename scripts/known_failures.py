#!/usr/bin/env python3
"""알려진 실패 측정 (team-infra 261220) — 최근 7일 실패 호출·시작 단계 거부 수와 호출자 상위 5.
대장(`ledger.jsonl`)에는 실패 원문이 없어(`error` 는 참/거짓, 종류는 `err_kind`) **실패한 호출 수**로 센다.
시작 전에 거부된 것(통과표·사다리·쓰기충돌 등)은 `~/.brain_runs/guard_rejects.jsonl` 에서 센다(2.47.1 부터 쌓인다).
`--send` 면 team-infra 에 게시판 편지로 보낸다. 사용: python3 scripts/known_failures.py [--days 7] [--send]
"""
import datetime, pathlib, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import localcfg

if "--send" in sys.argv:
    report_from = localcfg.get("report_from")
    report_to = localcfg.get("report_to")
    if not report_from or not report_to:
        print("config/local.json 에 report_from·report_to 를 적어라(config/local.example.json 참고)")
        sys.exit(0)
import guards
days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 7
since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
r = guards.known_failures(pathlib.Path.home() / ".brain_runs/ledger.jsonl", since)
L = [f"# 알려진 실패 측정 — {since} 이후 {days}일", "",
     f"- 호출 {r['calls']:,}건 중 **실패 {r['failed']}건** · 종류 {r['by_kind']}",
     f"- **시작 단계 거부 {r['start_rejects']}건**(통과표·사다리·쓰기충돌 등 — 대장에 안 남는 것)", "",
     "| 호출자(실패 상위 5) | 건 |", "|---|---|"] + [f"| {c} | {n} |" for c, n in r["top_failed"]] + \
    ["", "| 호출자(거부 상위 5) | 건 |", "|---|---|"] + [f"| {c} | {n} |" for c, n in r["top_rejects"]]
body = "\n".join(L) + "\n"
print(body)
if "--send" in sys.argv:
    f = pathlib.Path(__file__).resolve().parents[3] / "_meta/handoffs" / f"{datetime.date.today():%y%m%d}_wiring-to-team-infra_known-failures.md"
    f.write_text(f"---\nfrom: {report_from}\nto: {report_to}\nsubject: 주간 — 알려진 실패 측정\nimpact: low\n---\n\n" + body, encoding="utf-8")
    print(subprocess.run([sys.executable, str(next(c for c in (pathlib.Path.home()/"dev/board-mail/client/board_send.py", pathlib.Path.home()/"work/board-mail/client/board_send.py") if c.exists())), str(f)], capture_output=True, text=True).stdout)
