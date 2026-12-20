#!/usr/bin/env python3
"""예약 보고(team-infra 261220): 12/22 아침 「사다리 자리 없이 부르는 호출자」 · 12/28 「통과표 없는 호출자」 · 매주 월요일 「알려진 실패 측정」.
`~/.brain_runs/guard_rejects.jsonl`(거부·경고 기록)과 대장을 센다. 날짜가 아니면 아무것도 안 한다(`--force` 로 시험). `--send` 면 team-infra 에 게시판 편지."""
import collections, datetime, json, pathlib, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import localcfg

if "--send" in sys.argv:
    report_from = localcfg.get("report_from")
    report_to = localcfg.get("report_to")
    if not report_from or not report_to:
        print("config/local.json 에 report_from·report_to 를 적어라(config/local.example.json 참고)")
        sys.exit(0)

HOME = pathlib.Path.home()
VAULT = pathlib.Path(__file__).resolve().parents[3]
today = datetime.date.today()
force = "--force" in sys.argv
which = None
if today.isoformat() == "2026-12-22": which = "ladder"
# 12-28 통과표 보고는 team-infra 지시(261220)로 없앴다
elif today.weekday() == 0: which = "weekly"
if "--kind" in sys.argv: which = sys.argv[sys.argv.index("--kind") + 1]
if not which and not force:
    print("오늘은 보고일이 아니다"); sys.exit(0)
which = which or "weekly"
rej = collections.Counter(); warn = collections.Counter()
rp = HOME / ".brain_runs/guard_rejects.jsonl"
cut = (today - datetime.timedelta(days=1)).isoformat() if which != "weekly" else (today - datetime.timedelta(days=7)).isoformat()
if rp.exists():
    for l in rp.read_text(encoding="utf-8").splitlines():
        try: r = json.loads(l)
        except Exception: continue
        if r["ts"][:10] < cut: continue
        k, c = r.get("kind"), r.get("caller") or "(없음)"
        if k in ("ladder", "plan", "fix"): rej[(k, c)] += 1
        elif k == "plan_warn": warn[c] += 1
import guards
L = []
if which == "ladder":
    callers = sorted({c for (k, c) in rej if k == "ladder"})
    subj = f"12/22 아침 — 사다리 자리 없이 아직 부르는 호출자 {len(callers)}곳(거부된 호출자)"
    L = [f"# {subj}", "", "거부된 호출자(오늘 0시 이후 기록 기준):", ""] + [f"- {c} · {sum(n for (k, cc), n in rej.items() if k=='ladder' and cc==c)}건" for c in callers]
elif which == "plan":
    callers = sorted(warn)
    subj = f"12/29 전날 — 통과표 없이 부른 호출자 {len(callers)}곳(최근 24시간 경고 기록)"
    L = [f"# {subj}", ""] + [f"- {c} · {warn[c]}건" for c in sorted(warn, key=lambda c: -warn[c])]
else:
    r = guards.known_failures(HOME / ".brain_runs/ledger.jsonl", cut)
    subj = f"주간 — 알려진 실패 측정 (실패 {r['failed']}건 · 시작 단계 거부 {r['start_rejects']}건)"
    L = [f"# {subj}", "", f"- 호출 {r['calls']:,}건 · 종류 {r['by_kind']}", "", "| 호출자(실패 상위 5) | 건 |", "|---|---|"] + [f"| {c} | {n} |" for c, n in r["top_failed"]] + ["", "| 호출자(거부 상위 5) | 건 |", "|---|---|"] + [f"| {c} | {n} |" for c, n in r["top_rejects"]]
body = "\n".join(L) + "\n"
print(body)
if "--send" in sys.argv:
    f = VAULT / "_meta/handoffs" / f"{today:%y%m%d}_wiring-to-team-infra_{which}-report.md"
    f.write_text(f"---\nfrom: {report_from}\nto: {report_to}\nsubject: {subj}\nimpact: {'medium' if which != 'weekly' else 'low'}\n---\n\n" + body, encoding="utf-8")
    print(subprocess.run([sys.executable, str(next(c for c in (pathlib.Path.home()/"dev/board-mail/client/board_send.py", pathlib.Path.home()/"work/board-mail/client/board_send.py") if c.exists())), str(f)], capture_output=True, text=True).stdout)
