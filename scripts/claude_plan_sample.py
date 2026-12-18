#!/usr/bin/env python3
"""claude 구독 한도(5시간·주간) 시각별 기록 — `claude -p /usage` 를 읽어 한 줄 덧붙인다.

클라우드(claude.ai/code) 세션이 구독 한도를 얼마나 깎는지 재는 용도(261105 team-infra 의뢰).
크레딧 잔액($)은 이 출력에 없다 — 화면(설정 > 사용량)에서만 보인다.
사용: python3 scripts/claude_plan_sample.py            # 한 번 재고 기록
기록: ~/.brain_runs/claude_plan_samples.jsonl  {ts, session_pct, week_pct, week_fable_pct, *_reset}
"""
import datetime, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import quota

OUT = os.path.expanduser("~/.brain_runs/claude_plan_samples.jsonl")
PAT = {"session": r"Current session: (\d+)% used · resets ([^\n]+)",
       "week": r"Current week \(all models\): (\d+)% used · resets ([^\n]+)",
       "week_fable": r"Current week \(Fable\): (\d+)% used · resets ([^\n]+)"}


def sample():
    raw = quota._run(["claude", "-p", "--output-format", "json", "/usage"], timeout=150)
    res = (json.loads(raw) or {}).get("result") if raw else ""
    rec = {"ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
    for k, p in PAT.items():
        m = re.search(p, res or "")
        rec[k + "_pct"], rec[k + "_reset"] = (int(m.group(1)), m.group(2).strip()) if m else (None, None)
    return rec


if __name__ == "__main__":
    r = sample()
    if r["session_pct"] is None:
        sys.exit("조회 실패 — 응답 없음 또는 형식 변경")
    with open(OUT, "a") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps(r, ensure_ascii=False))
