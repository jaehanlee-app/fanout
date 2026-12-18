#!/usr/bin/env python3
"""구독 할당 100% 는 몇 달러어치인가 — **이 기기의 모든 사용**으로 잰다 (261005 신설 · 사용자 지시).

`ledger.py --quota-rate` 는 **fanout 을 지난 호출만** 금액에 넣는다. 그런데 사용자는 대부분 **대화형
claude 세션**을 쓰고 가끔 **Codex 앱**을 쓴다 — 그 사용은 할당을 깎는데 금액에 안 잡혀 결과가 **하한**이었다.

두 CLI 는 **모든 요청을 이 기기에 남긴다**(261005 확인):

| 벤더 | 요청 기록 | 할당 스냅숏 |
|---|---|---|
| claude | `~/.claude/projects/**/*.jsonl` — 요청마다 모델·토큰(캐시 5분/1시간 구분) | fanout 대장의 `quota_before/after` + `quota_log.jsonl`(`fanout --quota` 가 남긴다) |
| codex  | `~/.codex/sessions/**/*.jsonl` 의 `token_usage_record` — 응답마다 토큰 | **같은 파일**의 `rate_limits` (앱·exec 모두) |

fanout 이 부른 `claude -p`·`codex exec` 도 같은 곳에 남으므로 **이 기록 하나만** 쓰면 대화형과 fanout 이
**둘 다** 들어가고 **두 번 세지 않는다.** 금액은 **API 정가 환산**이다(구독은 정가를 안 낸다 — 그 환율을 재는 것이 목적이다).

방법: 할당 스냅숏을 시간순으로 이어 「내려간 만큼」을 쓴 몫으로, 그 구간 안의 로컬 요청 금액을 분자로 더한다.
올라간 구간(리셋)은 쓴 몫과 금액을 **둘 다** 버린다.

⚠️ 남는 빈틈: **다른 기기·claude.ai 웹·모바일**(이 기기 기록에 없다) · claude 는 **계정을 기록하지 않는다**
(구독 둘을 같은 시간대에 섞어 쓰면 못 가른다) · claude `/usage` 는 **정수 %** — 표본이 쌓여야 한다.
다른 기기에서도 그 기기에서 이 스크립트를 돌리면 그 기기 몫이 나온다.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import glob
import json
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import fanout  # noqa: E402


def ts(s) -> float | None:
    if not s:
        return None
    try:
        return datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# ── claude ───────────────────────────────────────────────────────────────────
def claude_cost(model: str, u: dict, table: dict) -> float | None:
    m = (model or "").split("[")[0]
    r = table.get(m)
    if not r:
        return None
    cc = u.get("cache_creation") or {}
    if r.get("tiers"):                                # 261008 haiku-5-5: 프롬프트 길이로 구간이 갈린다
        n = sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        r = next((t for t in r["tiers"] if t.get("max_input_tokens") is None or n <= t["max_input_tokens"]),
                 r["tiers"][-1])
    w1h = cc.get("ephemeral_1h_input_tokens") or 0
    w5m = cc.get("ephemeral_5m_input_tokens")
    if w5m is None:                                   # 구분이 없으면 전부 5분으로
        w5m = max((u.get("cache_creation_input_tokens") or 0) - w1h, 0)
    return ((u.get("input_tokens") or 0) * r["input_per_mtok"]
            + (u.get("output_tokens") or 0) * r["output_per_mtok"]
            + (u.get("cache_read_input_tokens") or 0) * r["cache_read_per_mtok"]
            + w5m * r["cache_write_per_mtok"]
            + w1h * r.get("cache_write_1h_per_mtok", r["cache_write_per_mtok"] * 1.6)) / 1e6


def claude_requests(since: float, root=None) -> tuple[list, collections.Counter]:
    table = (fanout.load_pricing()["vendors"]["claude"].get("models") or {})
    root = pathlib.Path(root or os.path.expanduser("~/.claude/projects"))
    seen, out, unknown = set(), [], collections.Counter()
    for f in root.glob("**/*.jsonl"):
        try:
            if f.stat().st_mtime < since:
                continue
            fh = open(f, encoding="utf-8")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"usage"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                m = d.get("message")
                if not isinstance(m, dict) or not m.get("usage"):
                    continue
                t = ts(d.get("timestamp"))
                if t is None or t < since:
                    continue
                key = d.get("requestId") or m.get("id")      # 이어 연 대화가 같은 줄을 되풀이한다
                if key in seen:
                    continue
                seen.add(key)
                c = claude_cost(m.get("model"), m["usage"], table)
                if c is None:
                    unknown[m.get("model")] += 1
                    continue
                out.append((t, c, m.get("model")))
    return sorted(out), unknown


# ── codex ────────────────────────────────────────────────────────────────────
def codex_scan(since: float, root=None) -> tuple[list, list, collections.Counter]:
    pricing = fanout.load_pricing()
    root = pathlib.Path(root or os.path.expanduser("~/.codex/sessions"))
    seen, reqs, snaps, unknown = set(), [], [], collections.Counter()
    for f in glob.glob(str(root / "**" / "*.jsonl"), recursive=True):
        try:
            if os.path.getmtime(f) < since:
                continue
            fh = open(f, encoding="utf-8")
        except OSError:
            continue
        model = None
        with fh:
            for line in fh:
                if '"turn_context"' not in line and '"token_usage_record"' not in line and '"rate_limits"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                p = d.get("payload") or {}
                t = ts(d.get("timestamp"))
                if d.get("type") == "turn_context":
                    model = p.get("model") or model
                elif d.get("type") == "token_usage_record":
                    rid = p.get("response_id")
                    if t is None or t < since or rid in seen:
                        continue
                    seen.add(rid)
                    c = fanout.estimate_cost("codex", p.get("usage") or {}, pricing, model)
                    if c is None:
                        unknown[model] += 1
                        continue
                    reqs.append((t, c, model))
                rl = p.get("rate_limits") if isinstance(p, dict) else None
                if rl and t and t >= since:
                    for slot in ("primary", "secondary"):
                        w = rl.get(slot)
                        if w and w.get("used_percent") is not None:
                            win = {300: "5h", 10080: "weekly"}.get(w.get("window_minutes"), f"{w.get('window_minutes')}분")
                            snaps.append((t, ("codex", rl.get("limit_id") or "codex", win),
                                          1 - float(w["used_percent"]) / 100, w.get("resets_at")))
    return sorted(reqs), sorted(snaps), unknown


# ── 스냅숏 (claude) ──────────────────────────────────────────────────────────
def claude_snaps(since: float) -> list:
    out = []
    base = fanout.run_base()
    for path in (fanout.ledger_path(), base / "quota_log.jsonl"):
        try:
            fh = open(path, encoding="utf-8")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"claude"' not in line:
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if r.get("vendor") != "claude":
                    continue
                for key in ("quota_before", "quota_after"):
                    for q in r.get(key) or []:
                        if len(q) >= 5 and q[2] is not None:
                            t = ts(q[4]) or ts(r.get("ts"))
                            if t and t >= since:
                                out.append((t, ("claude", q[0], q[1]), q[2], reset_epoch(q[3], t)))
    return sorted(out)


def reset_epoch(x, ref: float | None = None) -> float | None:
    """리셋 시각을 epoch 로. codex 는 숫자, agy 는 ISO, claude 는 「Oct 9 at 4pm (Asia/Seoul)」 같은 문장."""
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    t = ts(x)
    if t:
        return t
    import re
    m = re.match(r"([A-Z][a-z]{2})\s+(\d{1,2})\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)", str(x))
    if not m:
        return None
    mon = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"].index(m.group(1)) + 1
    h = int(m.group(3)) % 12 + (12 if m.group(5) == "pm" else 0)
    year = datetime.datetime.fromtimestamp(ref or datetime.datetime.now().timestamp()).year
    kst = datetime.timezone(datetime.timedelta(hours=9))     # claude 문장은 사용자 시간대(Asia/Seoul)로 온다
    return datetime.datetime(year, mon, int(m.group(2)), h, int(m.group(4) or 0), tzinfo=kst).timestamp()


# ── 계산 ────────────────────────────────────────────────────────────────────
WINDOW_MERGE_SEC = 15 * 60     # 리셋 시각 표기가 몇 분 흔들린다(「2:59am」↔「3am」) — 같은 창으로 묶는다


def calibrate(snaps: list, reqs: list) -> list:
    """🔴 **창(리셋 시각) 단위로** 잰다 — 창 안에서는 사용량이 **줄지 않는다**(단조).

    처음엔 스냅숏을 시간순으로 이어 「내려간 만큼」을 더했는데, codex 는 **병렬 세션이 저마다 스냅숏을 써서
    순서가 몇 초씩 뒤섞인다** — 36.1→36.0→36.2 같은 흔들림이 「쓴 몫」을 부풀리고 가짜 리셋을 만들었다
    (실측: 72시간에 리셋 184회 · 쓴 몫 259%). ⇒ 같은 창 안에서는 **최대 − 최소**(흔들림에 강하다),
    금액은 그 창의 첫 스냅숏 ~ 마지막 스냅숏 사이 로컬 요청의 합.
    """
    import bisect
    times = [r[0] for r in reqs]
    pref = [0.0]
    for r in reqs:
        pref.append(pref[-1] + r[1])

    def dollars(a, b):
        return pref[bisect.bisect_right(times, b)] - pref[bisect.bisect_left(times, a)]

    wins = collections.defaultdict(list)          # (버킷, 창) → [(t, 남은비율)]
    anchors = collections.defaultdict(list)       # 버킷 → 창 기준 시각들(흔들림 병합용)
    for t, k, rem, rst in snaps:
        key = None
        for a in anchors[k]:
            if rst is not None and abs(a - rst) <= WINDOW_MERGE_SEC:
                key = a
                break
        if key is None:
            key = rst if rst is not None else -1.0
            anchors[k].append(key)
        wins[(k, key)].append((t, rem))
    agg = collections.defaultdict(lambda: {"windows": 0, "snaps": 0, "used": 0.0, "usd": 0.0, "hours": 0.0})
    for (k, _), pts in wins.items():
        a = agg[k]
        a["windows"] += 1
        a["snaps"] += len(pts)
        if len(pts) < 2:
            continue
        t0, t1 = min(p[0] for p in pts), max(p[0] for p in pts)
        a["used"] += max(p[1] for p in pts) - min(p[1] for p in pts)
        a["usd"] += dollars(t0, t1)
        a["hours"] += (t1 - t0) / 3600
    out = []
    for k, a in agg.items():
        out.append({"vendor": k[0], "group": k[1], "window": k[2], "snaps": a["snaps"], "resets": a["windows"],
                    "hours": a["hours"], "used": a["used"], "usd": a["usd"],
                    "per100": a["usd"] / a["used"] if a["used"] > 0 else None})
    return sorted(out, key=lambda x: (x["vendor"], str(x["group"]), str(x["window"])))


def _self_test() -> int:
    K = ("codex", "codex", "weekly")
    snaps = [(0, K, 0.90, 1000.0), (5, K, 0.89, 1000.0), (6, K, 0.895, 1000.0),   # 병렬 흔들림
             (10, K, 0.85, 1000.0),
             (20, K, 1.00, 9000.0), (30, K, 0.95, 9000.0)]                          # 다음 창
    reqs = [(3, 10.0, "m"), (15, 99.0, "m"), (25, 5.0, "m")]
    r = calibrate(snaps, reqs)[0]
    assert abs(r["used"] - 0.10) < 1e-9, r            # (0.90−0.85) + (1.00−0.95), 흔들림 무시
    assert abs(r["usd"] - 15.0) < 1e-9, r             # 창 밖(15초) 99 는 버린다
    assert r["resets"] == 2 and abs(r["per100"] - 150.0) < 1e-6
    assert abs(reset_epoch("Oct 5 at 2:59am (Asia/Seoul)", 1.79e9) - reset_epoch("Oct 5 at 3am (Asia/Seoul)", 1.79e9)) == 60
    u = {"input_tokens": 1_000_000, "output_tokens": 0, "cache_read_input_tokens": 0,
         "cache_creation": {"ephemeral_1h_input_tokens": 1_000_000, "ephemeral_5m_input_tokens": 0}}
    tb = {"claude-opus-5-5": {"input_per_mtok": 4, "output_per_mtok": 20, "cache_read_per_mtok": 0.2,
                              "cache_write_per_mtok": 5, "cache_write_1h_per_mtok": 8}}
    assert abs(claude_cost("claude-opus-5-5", u, tb) - 12.0) < 1e-9, "1시간 캐시 쓰기를 5분 단가로 매긴다"
    assert claude_cost("<synthetic>", u, tb) is None
    print("subscription_rate 자체 테스트 통과 ✅ (7개 단언)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="구독 할당 100% 의 달러 환산 — 이 기기의 모든 사용 기준")
    ap.add_argument("--vendor", choices=["claude", "codex", "all"], default="all")
    ap.add_argument("--days", type=int, default=14, help="최근 며칠(기본 14)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return _self_test()
    since = (datetime.datetime.now() - datetime.timedelta(days=a.days)).timestamp()
    rows, notes = [], []
    if a.vendor in ("claude", "all"):
        reqs, unk = claude_requests(since)
        rows += calibrate(claude_snaps(since), reqs)
        notes.append(f"claude 로컬 요청 {len(reqs):,}건 · 정가 환산 ${sum(r[1] for r in reqs):,.2f}"
                     + (f" · 단가 모름 {sum(unk.values())}건({', '.join(str(k) for k in unk)})" if unk else ""))
    if a.vendor in ("codex", "all"):
        reqs, snaps, unk = codex_scan(since)
        rows += calibrate(snaps, reqs)
        notes.append(f"codex 로컬 응답 {len(reqs):,}건 · 정가 환산 ${sum(r[1] for r in reqs):,.2f} · 할당 스냅숏 {len(snaps):,}개"
                     + (f" · 단가 모름 {sum(unk.values())}건({', '.join(str(k) for k in unk)})" if unk else ""))
    print(f"\n구독 할당 100% 의 달러 환산 — **이 기기의 모든 사용** 기준 (최근 {a.days}일)")
    print("-" * 100)
    print(f"{'벤더 · 묶음 · 창':<46}{'스냅숏':>7}{'창수':>5}{'기간h':>7}{'쓴몫':>8}{'정가$':>10}{'$/100%':>10}")
    for x in rows:
        p = f"{x['per100']:,.0f}" if x["per100"] is not None else "-"
        flag = " ⚠️ 쓴 몫 5% 미만" if x["used"] < 0.05 else ""
        print(f"{x['vendor']+' · '+str(x['group'])+' · '+str(x['window']):<46}{x['snaps']:>7}{x['resets']:>5}"
              f"{x['hours']:>7.1f}{x['used']*100:>7.1f}%{x['usd']:>10.2f}{p:>10}{flag}")
    print()
    for n in notes:
        print("  ℹ️ " + n)
    print("  ⚠️ 이 기기 기록만이다 — 다른 기기·claude.ai 웹·모바일 사용은 쓴 몫에만 잡힌다(그만큼 $/100% 가 작게 나온다).")
    print("  ℹ️ claude 금액 기록엔 계정이 없다 — **기기마다 계정이 하나면 안 섞인다**(이 스크립트는 그 기기 기록만 본다). 한 기기에서 계정을 바꿔 쓸 때만 섞인다.")
    print("  ℹ️ 할당 스냅숏이 드물면 구간이 길어져 정확도가 떨어진다 — `fanout --quota` 를 가끔 돌리면 기록이 촘촘해진다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
