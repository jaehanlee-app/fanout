#!/usr/bin/env python3
"""codex 동시 자리 수를 12→16→20 으로 한 단계씩 올려 재고, 나빠지면 앞 단계로 되돌린다 (270101 team-infra).
단계마다 WINDOW 초 동안: 분당 끝난 호출 수·실패율·속도제한(429) 수·메모리 여유·부하. 실제 일감(대장)으로 잰다.
되돌리는 조건: 실패율 +2%p 이상 · 429 늘어남 · 메모리 여유 8GB 미만 · 분당 끝난 수가 앞 단계보다 5%도 안 늚.
⚠️ 판 체제(270101~): config 는 읽기 전용 판 안이다 — 이 스크립트는 작업본 limits.json 을 고친 뒤 release 하는 흐름에 맞게 다시 써야 쓴다(옛 체제용).
결과: reports/slot_ramp_<날짜>.json  (사용: python3 scripts/slot_ramp.py [--window 1200] [--steps 16,20])"""
import json, os, re, subprocess, sys, time, pathlib, datetime
HERE = pathlib.Path(__file__).resolve().parent.parent
LIM = HERE / "config" / "limits.json"
LED = pathlib.Path.home() / ".brain_runs" / "ledger.jsonl"
W = int(sys.argv[sys.argv.index("--window") + 1]) if "--window" in sys.argv else 1200
STEPS = [int(x) for x in (sys.argv[sys.argv.index("--steps") + 1] if "--steps" in sys.argv else "16,20").split(",")]

def _proj():
    """프로젝트 폴더(reports/·문서가 사는 곳). 코드는 판 폴더(읽기 전용)에서 돌므로 산출물은 여기로 쓴다 — FANOUT_PROJECT 로 바꿀 수 있다."""
    import os
    p = pathlib.Path(os.environ.get("FANOUT_PROJECT") or pathlib.Path.home() / "Brain" / "Code" / "d260817_multivendor_cli_wiring")
    return p if p.is_dir() else pathlib.Path(__file__).resolve().parent.parent

def setcap(n):
    s = LIM.read_text(encoding="utf-8")
    s2 = re.sub(r'("max_concurrent":\s*\{\s*"codex":\s*)\d+', lambda m: m.group(1) + str(n), s, 1)
    assert s2 != s or f'"codex": {n}' in s, "limits.json 에서 codex 캡 줄을 못 찾음"
    LIM.write_text(s2, encoding="utf-8")

def mem_free_gb():
    o = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout
    g = lambda k: int(re.search(k + r":\s+(\d+)", o).group(1))
    return (g("Pages free") + g("Pages inactive") + g("Pages speculative")) * 16384 / 2**30

def rows(t0, t1):
    out = []
    for l in LED.read_text(encoding="utf-8", errors="replace").splitlines()[-40000:]:
        try: r = json.loads(l)
        except Exception: continue
        if r.get("vendor") != "codex" or r.get("smoke"): continue
        ts = datetime.datetime.fromisoformat(r["ts"]).timestamp() if isinstance(r.get("ts"), str) else None
        if ts and t0 <= ts < t1: out.append(r)
    return out

def stats(rs, secs, mems, loads):
    n = len(rs); bad = sum(1 for r in rs if r.get("error"))
    r429 = sum(1 for r in rs if (r.get("rate_retries") or 0) > 0 or "429" in str(r.get("err_kind")))
    return {"calls": n, "per_min": round(n / (secs / 60), 2), "fail_pct": round(100 * bad / n, 2) if n else None, "r429": r429,
            "mem_free_min_gb": round(min(mems), 1) if mems else None, "load_max": round(max(loads), 1) if loads else None,
            "slot_wait_avg": round(sum(r.get("slot_wait_sec") or 0 for r in rs) / n, 1) if n else None}

def window(cap):
    setcap(cap); t0 = time.time(); mems, loads = [], []
    while time.time() - t0 < W:
        time.sleep(30); mems.append(mem_free_gb()); loads.append(os.getloadavg()[0])
        if mems[-1] < 8: break                                  # 메모리 여유 8GB 미만이면 창을 일찍 끝낸다
    t1 = time.time(); return {"cap": cap, **stats(rows(t0, t1), t1 - t0, mems, loads)}

def main():
    start = LIM.read_text(encoding="utf-8"); base_cap = int(re.search(r'"max_concurrent":\s*\{\s*"codex":\s*(\d+)', start).group(1))
    res = {"started": time.strftime("%Y-%m-%dT%H:%M:%S+09:00"), "window_sec": W, "steps": []}
    prev = window(base_cap); res["steps"].append({**prev, "verdict": "기준"})
    keep = base_cap
    for cap in STEPS:
        cur = window(cap); why = []
        if prev["fail_pct"] is not None and cur["fail_pct"] is not None and cur["fail_pct"] >= prev["fail_pct"] + 2: why.append("실패율 +2%p 이상")
        if cur["r429"] > prev["r429"]: why.append("429 늘어남")
        if cur["mem_free_min_gb"] is not None and cur["mem_free_min_gb"] < 8: why.append("메모리 여유 8GB 미만")
        if not (cur["per_min"] >= prev["per_min"] * 1.05): why.append("분당 끝난 수 +5% 미만")
        cur["verdict"] = "되돌림: " + ", ".join(why) if why else "통과"
        res["steps"].append(cur)
        if why: break
        keep, prev = cap, cur
    setcap(keep); res["final_cap"] = keep
    (_proj() / "reports").mkdir(exist_ok=True)
    p = _proj() / "reports" / f"slot_ramp_{time.strftime('%y%m%d')}.json"; p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))

if __name__ == "__main__": main()
