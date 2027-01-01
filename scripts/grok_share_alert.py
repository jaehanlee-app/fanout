#!/usr/bin/env python3
"""Grok 주간 몫 경보(270102 team-infra): 검색 전담 자리마다 주간 한도 몫(limits.json `grok_share`)이 있고, **자기 몫의 80%를 넘으면 그 직원에게만** 편지한다.
계산: 창 = 주간 한도 초기화 시각 − 7일. 창 안 대장의 grok 추정 $를 호출자별로 나눠(비용 비율로 안분) 전체 사용률(100−남은%)에 곱한다 →
호출자 사용률 ÷ 몫. 몫에 없는 호출자는 「기타」로만 센다(경보 없음). 창마다 한 번만 보낸다(상태: ~/.brain_runs/grok_share_alert.json).
  python3 scripts/grok_share_alert.py [--dry-run] [--json]"""
import argparse, datetime, json, os, pathlib, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "src"))
RUN = pathlib.Path.home() / ".brain_runs"
STATE = RUN / "grok_share_alert.json"
HANDOFFS = pathlib.Path(os.environ.get("BRAIN_ROOT") or pathlib.Path.home() / "Brain") / "_meta" / "handoffs"
BOARD_SEND = pathlib.Path.home() / "dev" / "board-mail" / "client" / "board_send.py"
THRESH = 0.8


def compute():
    import quota
    lim = json.loads((HERE / "config" / "limits.json").read_text(encoding="utf-8"))
    share = lim.get("grok_share") or {}
    rows = [r for r in quota.cached("grok", RUN / "quota_cache.json") if "Premium" in (r.get("window") or "")]
    if not rows or rows[0].get("remaining") is None or not rows[0].get("reset"):
        return {"error": "grok 주간 한도를 못 읽었다"}
    r0 = rows[0]
    used_total = 100.0 * (1 - float(r0["remaining"]))
    reset = datetime.datetime.fromisoformat(r0["reset"]).replace(tzinfo=datetime.timezone(datetime.timedelta(hours=9)))
    start = reset - datetime.timedelta(days=7)
    usd = {}
    for l in (RUN / "ledger.jsonl").open(encoding="utf-8", errors="replace"):
        try:
            r = json.loads(l)
        except Exception:
            continue
        if r.get("vendor") != "grok" or r.get("smoke"):
            continue
        try:
            t = datetime.datetime.strptime(r["ts"], "%Y-%m-%dT%H:%M:%S%z") if "+" in r["ts"][19:] and ":" not in r["ts"][-5:] else datetime.datetime.fromisoformat(r["ts"])
        except Exception:
            continue
        if t >= start:
            c = r.get("caller") or "(미상)"
            usd[c] = usd.get(c, 0.0) + float(r.get("usd") or 0)
    tot = sum(usd.values()) or 1e-9
    out = []
    for c, v in sorted(usd.items(), key=lambda kv: -kv[1]):
        used = used_total * v / tot
        sh = share.get(c)
        out.append({"caller": c, "usd": round(v, 2), "used_pct_of_total": round(used, 1), "share_pct": None if sh is None else round(sh * 100),
                    "of_share": None if not sh else round(used / (sh * 100), 2)})
    return {"window_start": start.isoformat(timespec="minutes"), "reset": reset.isoformat(timespec="minutes"), "used_total_pct": round(used_total, 1), "rows": out}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    res = compute()
    if a.json or a.dry_run:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    if "error" in res or a.dry_run:
        return 0
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    for r in res["rows"]:
        if r["of_share"] is None or r["of_share"] < THRESH:
            continue
        key = f"{res['reset']}|{r['caller']}"
        if key in st:
            continue
        name = "alert_" + r["caller"].replace(":", "-").replace("@", "-")
        f = HANDOFFS / f"{datetime.date.today():%y%m%d}_wiring-to-{name[6:]}_grok-share-80.md"
        f.write_text(f"---\nfrom: <주소>\nto: {r['caller']}\ncc: <주소>\nsubject: Grok 주간 몫의 {round(r['of_share'] * 100)}% 를 썼다 — 초기화 {res['reset']}\nimpact: medium\n---\n"
                     f"이번 창(시작 {res['window_start']})에서 Grok 전체 한도의 {res['used_total_pct']}% 가 쓰였고, 그중 **{r['caller']} 분은 약 {r['used_pct_of_total']}% — 몫 {r['share_pct']}% 의 {round(r['of_share'] * 100)}%** 다(대장 추정 $ 비율로 안분, ${r['usd']}). "
                     "남은 기간은 X·최신 웹 검색에만 쓰고 요약·정리·분류는 Gemini·codex 로 돌려라(`fanout --plan`).\n", encoding="utf-8")
        subprocess.run([sys.executable, str(BOARD_SEND), str(f)], capture_output=True, text=True)
        st[key] = datetime.datetime.now().isoformat(timespec="seconds")
        print("경보:", r["caller"], r["of_share"])
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
