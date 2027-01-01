#!/usr/bin/env python3
"""codex·gemini·grok 주간 사용량(직원별) → reports/vendor_usage_weekly.json (270101 cost-lead 요청).
주 = 금요일 16:00 KST 시작(클로드 주간 초기화와 같다). 출처 둘, **겹치지 않게** 따로 센다:
  · fanout 대장(~/.brain_runs/ledger.jsonl): 벤더·caller 별 토큰·추정 $ — source "fanout"  (codex 는 창구/직접 호출 모두 여기)
  · codex 다리 기록(~/Library/Logs/board-mail/codex-bridge-usage.jsonl): 상주 직원의 **직접 대화** 턴(last.totalTokens 합) — source "bridge"
    (다리는 fanout 을 거치지 않으니 대장과 겹치지 않는다.) thread_id→주소는 codex-bridge.json routes — 없는 옛 스레드는 who="thread:<앞 8자>", 토큰은 실측이라 token_known true.
gemini·grok 직접 대화(상주 직원)는 기록 경로가 없다 → 항목을 만들지 않고 notes 에 적는다(추정 금지).
"""
import collections, datetime, json, os, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent.parent
KST = datetime.timezone(datetime.timedelta(hours=9))
LED = pathlib.Path.home() / ".brain_runs" / "ledger.jsonl"
BR = pathlib.Path.home() / "Library/Logs/board-mail/codex-bridge-usage.jsonl"
RT = pathlib.Path.home() / ".config/board-mail/codex-bridge.json"
WEEKS = int(sys.argv[1]) if len(sys.argv) > 1 else 4

def _proj():
    """프로젝트 폴더(reports/·문서가 사는 곳). 코드는 판 폴더(읽기 전용)에서 돌므로 산출물은 여기로 쓴다 — FANOUT_PROJECT 로 바꿀 수 있다."""
    import os
    p = pathlib.Path(os.environ.get("FANOUT_PROJECT") or pathlib.Path.home() / "Brain" / "Code" / "d260817_multivendor_cli_wiring")
    return p if p.is_dir() else pathlib.Path(__file__).resolve().parent.parent

def week_start(dt):
    d = dt.astimezone(KST); base = d.replace(hour=16, minute=0, second=0, microsecond=0)
    back = (d.weekday() - 4) % 7                      # 금요일=4
    s = base - datetime.timedelta(days=back)
    return s if s <= d else s - datetime.timedelta(days=7)

def main():
    now = datetime.datetime.now(KST); cur = week_start(now)
    starts = [cur - datetime.timedelta(days=7 * i) for i in range(WEEKS)]
    W = {s: {"codex": collections.defaultdict(lambda: {"tokens": 0, "usd": 0.0, "calls": 0, "known": True}),
             "gemini": collections.defaultdict(lambda: {"tokens": 0, "usd": 0.0, "calls": 0, "known": True}),
             "grok": collections.defaultdict(lambda: {"tokens": 0, "usd": 0.0, "calls": 0, "known": True})} for s in starts}
    fmap = {"codex": "codex", "agy": "gemini", "gemini": "gemini", "grok": "grok"}
    for l in LED.open(encoding="utf-8", errors="replace"):
        try: r = json.loads(l); t = datetime.datetime.fromisoformat(r["ts"])
        except Exception: continue
        v = fmap.get(r.get("vendor"))
        if not v or r.get("smoke"): continue
        s = week_start(t)
        if s not in W: continue
        a = W[s][v][(r.get("caller") or "(미상)", "fanout")]
        tk = r.get("tokens") or {}; n = sum(int(tk.get(k) or 0) for k in ("input", "output"))
        a["calls"] += 1; a["tokens"] += n; a["usd"] += float(r.get("usd") or 0)
        if not tk: a["known"] = False
    who = {}
    try:
        for x in json.loads(RT.read_text(encoding="utf-8")).get("routes", []): who[x["thread_id"]] = x["address"]
    except Exception: pass
    if BR.exists():
        for l in BR.open(encoding="utf-8", errors="replace"):
            try: r = json.loads(l); t = datetime.datetime.fromisoformat(r["at"]); n = int(r["usage"]["last"]["totalTokens"])
            except Exception: continue
            s = week_start(t)
            if s not in W: continue
            tid = r.get("thread_id", "")
            a = W[s]["codex"][(who.get(tid) or "thread:" + tid[:8], "bridge")]
            a["calls"] += 1; a["tokens"] += n
    out = {"as_of": now.isoformat(timespec="seconds"), "week_rule": "금요일 16:00 KST 시작", "weeks": [],
           "notes": ["source=fanout: 대장 기록(토큰=입력+출력, usd=추정). source=bridge: codex 상주 직원 직접 대화 턴(totalTokens 합, usd_est=null — 단가 환산을 하지 않았다).",
                     "gemini·grok 의 상주 직원 직접 대화는 기록 경로가 없어 항목이 없다(추정하지 않음).",
                     "다리 기록의 thread_id 가 현재 routes 에 없으면 who='thread:<앞 8자>'."]}
    for s in starts:
        vs = {}
        for v, d in W[s].items():
            rows = [{"who": w, "tokens": a["tokens"] if a["known"] else None, "usd_est": round(a["usd"], 4) if src == "fanout" else None,
                     "calls": a["calls"], "source": src, "token_known": bool(a["known"])} for (w, src), a in d.items()]
            rows.sort(key=lambda x: -(x["tokens"] or 0)); vs[v] = {"rows": rows}
        out["weeks"].append({"week_start": s.isoformat(timespec="seconds"), "vendors": vs})
    p = _proj() / "reports" / "vendor_usage_weekly.json"; p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for w in out["weeks"][:2]:
        print(w["week_start"], {v: (len(x["rows"]), sum(r["tokens"] or 0 for r in x["rows"])) for v, x in w["vendors"].items()})
main()
