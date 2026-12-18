#!/usr/bin/env python3
"""호출 누적 대장을 집계한다 — **누가 얼마나 썼나**.

⚠️ **이것은 「쓴 양」이지 「남은 양」이 아니다.** 넷 다 잔량 조회 수단이 없다
(260828 서브커맨드 전수 확인). 한도를 모르면 잔량으로 바꿀 수 없다.

⚠️ **하네스를 지난 호출만 잡힌다.** CLI 를 직접 부르면 안 남는다.
⚠️ **기기별로 따로 쌓인다.** 합치려면 파일을 모아서 이 스크립트에 함께 넘긴다.
⚠️ **금액은 벤더보고와 추정이 섞인다** — `출처` 열로 갈라 본다. 섞어 합계를 내면
   정확한 값과 환산치가 한 숫자가 된다. 그래서 **출처별로도 따로 낸다.**
"""
import argparse
import collections
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
import fanout  # noqa: E402

_PRICING: dict = {}


def rows(paths):
    for p in paths:
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                # ⚠️ 깨진 줄은 **버리고 센다.** 조용히 넘기면 대장을 못 믿는다.
                yield {"_broken": True}


OLD_TIMEOUT, NEW_TIMEOUT = 900, 1200
# 🔴 상향 시각. **이 전의 행은 근거가 못 된다** — 다른 상한에서 돈 기록이다.
TIMEOUT_CHANGED_AT = "2026-09-01"


def quota_rate(all_rows) -> list:
    """📊 **구독 할당 100% 가 몇 달러어치인가** (261004 사용자 지시).

    🔴 **리셋 드리프트를 감안한다**(사용자 지적 261004). 창이 리셋되면 남은비율이 100% 로 **되돌아간다** —
    「처음 − 끝」으로 재면 그 사이 쓴 몫이 사라진다. 리셋 문구(시각)도 벤더에 따라 움직일 수 있어 그것으로만
    창을 가를 수도 없다. ⇒ **시간순으로 이어 붙여 「내려간 만큼만」 더한다**(올라간 칸 = 리셋으로 보고 버린다).
    ⚠️ **정수 % 해상도**(claude)는 작은 호출을 0 으로 만든다 — 큰 표본이 쌓여야 신뢰도가 오른다.
    ⚠️ **하네스 밖 사용은 금액에 안 잡힌다** → $/100% 는 **하한**이다.
    """
    import collections
    buckets = collections.defaultdict(lambda: {"pts": [], "usd": 0.0, "n": 0, "nousd": 0, "src": set(), "resets": set()})
    for r in all_rows:
        if r.get("_broken"):
            continue
        snaps = [q for key in ("quota_before", "quota_after") for q in (r.get(key) or [])
                 if len(q) >= 5 and q[2] is not None]
        seen = set()
        for g, w, rem, reset, as_of in snaps:
            k = (r.get("vendor"), g, w)
            b = buckets[k]
            b["pts"].append((as_of or r.get("ts") or "", rem))
            b["resets"].add(reset)
            if k not in seen:               # 금액은 칸마다 한 번만
                seen.add(k)
                b["n"] += 1
                if r.get("usd") is None:
                    b["nousd"] += 1
                else:
                    b["usd"] += r["usd"]
                    b["src"].add(r.get("usd_source"))
    out = []
    for (v, g, w), b in buckets.items():
        pts = sorted(b["pts"])
        used, jumps = 0.0, 0
        for (_, a), (_, c) in zip(pts, pts[1:]):
            if c < a:
                used += a - c
            elif c > a:
                jumps += 1                   # 리셋(또는 회복) — 버린다
        out.append({"vendor": v, "group": g, "window": w, "calls": b["n"], "usd": b["usd"],
                    "no_usd": b["nousd"], "used": used, "resets_seen": jumps,
                    "windows": len(b["resets"]),
                    "per100": (b["usd"] / used) if used > 0 else None,
                    "src": "/".join(sorted(x for x in b["src"] if x))})
    return sorted(out, key=lambda x: (x["vendor"] or "", str(x["group"]), str(x["window"])))


def _quota_rate(all_rows) -> int:
    res = quota_rate(all_rows)
    print("\n구독 할당 100% 의 달러 환산 (창 단위)")
    print("-" * 104)
    if not res:
        print("  아직 스냅숏이 든 호출이 없다 — 2.25.0 부터 쌓인다.")
        return 0
    print(f"{'벤더 · 묶음 · 창':<44}{'창수':>5}{'리셋':>5}{'호출':>6}{'금액$':>9}{'쓴몫':>8}{'$/100%':>10}  출처")
    for x in res:
        name = f"{x['vendor']} · {x['group']} · {x['window']}"
        p100 = f"{x['per100']:.2f}" if x["per100"] is not None else "-"
        flag = ""
        if x["used"] < 0.02:
            flag = " ⚠️ 쓴 몫 2% 미만 — 신뢰 낮음"
        if x["no_usd"]:
            flag += f" ⚠️ 금액 없는 호출 {x['no_usd']}건"
        print(f"{name:<44}{x['windows']:>5}{x['resets_seen']:>5}{x['calls']:>6}{x['usd']:>9.2f}{x['used']*100:>7.1f}%{p100:>10}  {x['src']}{flag}")
    print("\n  ℹ️ 리셋으로 남은비율이 되돌아간 구간은 버리고 **내려간 만큼만** 더했다(「리셋」 열 = 되돌아간 횟수).")
    print("  ⚠️ 정수 % 해상도(claude)는 작은 호출을 0 으로 만든다 — **큰 표본이 쌓여야** 신뢰도가 오른다.")
    print("  ⚠️ **하한이다** — 하네스 밖 사용(대화형 claude·Codex 앱)은 쓴 몫에는 잡히고 금액에는 안 잡힌다.")
    print("  ⚠️ codex 의 스냅숏은 「마지막 호출이 남긴 기록」이다. agy 비-Gemini 모델은 금액이 없다(단가 비공개).")
    return 0


def _rate_watch(all_rows, a) -> int:
    """🆕 261018 desk — **429(속도 제한)가 하드캡인지 소프트캡인지 추정할 재료**를 모은다(관찰용, 판정 아님).

    각 속도 제한 건마다 **그 순간 같은 벤더로 몇 호출이 동시에 돌고 있었나**를 대장에서 센다
    (모든 기기·프로세스의 행 = 끝난 시각 `ts` 와 `elapsed` 로 구간을 복원). 같은 벤더의 정상 호출 때의
    동시 수와 나란히 보여 준다 — 429 가 동시 수가 높을 때만 몰리면 **동시성 상한**일 가능성이 크다.
    ⚠️ 2.38.0 이전 행은 429 를 「한도」로 적었다 — 그때 것은 여기 안 잡힌다.
    """
    import datetime as _dt
    rs = [r for r in all_rows if not r.get("_broken") and r.get("ts") and r.get("vendor")]
    iv = collections.defaultdict(list)
    for r in rs:
        try:
            end = _dt.datetime.strptime(r["ts"], "%Y-%m-%dT%H:%M:%S%z").timestamp()
        except ValueError:
            continue
        r["_end"], r["_start"] = end, end - float(r.get("elapsed") or 0)
        iv[r["vendor"]].append((r["_start"], end))

    def conc(v, t):
        return sum(1 for s, e in iv[v] if s <= t <= e)

    hits = [r for r in rs if r.get("err_kind") == "속도" or r.get("rate_retries")]
    if not hits:
        print("속도 제한(429) 기록이 아직 없다 — 2.38.0 부터 쌓인다.")
        return 0
    print(f"속도 제한 {len(hits)}건 (실패로 끝난 것 + 기다렸다 성공한 것)\n")
    print(f"{'벤더':7} {'모델':22} {'건':>4} {'대기초 합':>8} {'동시(429때) 중앙':>14} {'동시(정상) 중앙':>14} {'시간대(KST)':>12}")
    by = collections.defaultdict(list)
    for r in hits:
        by[(r["vendor"], r.get("model") or "-")].append(r)
    for (v, m), xs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        c429 = sorted(conc(v, r["_start"]) for r in xs)
        ok = [r for r in rs if r["vendor"] == v and not r.get("error")][-500:]
        cok = sorted(conc(v, r["_start"]) for r in ok) or [0]
        hrs = collections.Counter(r["ts"][11:13] for r in xs).most_common(2)
        print(f"{v:7} {m[:22]:22} {len(xs):>4} {sum(r.get('rate_wait_sec') or 0 for r in xs):>8.0f} "
              f"{c429[len(c429)//2]:>14} {cok[len(cok)//2]:>14} {','.join(h for h, _ in hrs):>12}")
    print("\n읽는 법: 「동시(429때)」가 「동시(정상)」보다 뚜렷이 높으면 동시성 상한 쪽이다. 비슷하면 분당 토큰·요청 상한 쪽이다.")
    return 0


def _timeout_watch(all_rows, a) -> int:
    """🔴 260901 상향(900→1200)의 추이를 **눈대중이 아니라 수로** 판정한다.

    설정 자신이 경고한 함정이 있다 — *"「느리지만 수렴」과 「비수렴 루프」는 밖에서
    똑같이 타임아웃으로 보인다"*. 그래서 **상향 후 무엇을 보면 갈리는지**를 못박아 둔다:

      ① 실패가 **새 상한(1200)** 으로 옮겨 붙었다  → **비수렴** — 되돌리고 원인을 판다
      ② **900~1200 구간에서 완주**하는 건이 생겼다 → **시간 부족이 맞았다** — 유지한다
    """
    rs = [r for r in all_rows if not r.get("_broken") and r.get("elapsed") is not None]
    # 🔴 **260903 — 모델별 상한이 생겼다.** `timeout_by_model` 에 오른 최상위 모델은
    # 2400초에서 돈다. 그 행을 섞으면 1200초 위에서 죽은 것이 **「새 상한에서 죽었다」**
    # 로 세어져 **비수렴이 아닌데 비수렴 판정**이 난다. 다른 상한에서 돈 기록을 섞지
    # 않는다는 이 함수의 원칙(위 260901 주석)을 모델 축에도 그대로 적용한다.
    try:
        _by_model = (fanout.load_config().get("run_limits") or {}).get("timeout_by_model") or {}
    except Exception:
        _by_model = {}
    _raised = {m for m, v in _by_model.items() if v != NEW_TIMEOUT}
    def _model_of(r):
        # ⚠️ 대장 행의 필드는 `model` 하나다(`summary.json` 의 `models`/`requested_model`
        #    가 아니다). 여기를 틀리면 **전부 None 이 되어 제외가 조용히 0건**이 된다.
        return r.get("model")
    other = [r for r in rs if _model_of(r) in _raised]
    rs = [r for r in rs if _model_of(r) not in _raised]
    # 🔴 **260901 — 처음엔 이 필터가 없어 상향 전 행을 근거로 「시간 부족이 맞았다」고
    # 결론냈다.** 그 행은 `codex` 1021.9초 완주였는데 **상한이 900이던 때**의 기록이라
    # 애초에 이 판정에 못 쓴다. **다른 상한에서 돈 기록을 섞으면 무엇을 재는지 모른다.**
    cutoff = max(a.since or "", TIMEOUT_CHANGED_AT)
    before = len(rs)
    rs = [r for r in rs if (r.get("ts") or "") >= cutoff]
    dropped = before - len(rs)
    fail_old = [r for r in rs if r.get("error") and OLD_TIMEOUT <= r["elapsed"] < OLD_TIMEOUT + 30]
    fail_new = [r for r in rs if r.get("error") and r["elapsed"] >= NEW_TIMEOUT]
    band = [r for r in rs if not r.get("error") and OLD_TIMEOUT <= r["elapsed"] < NEW_TIMEOUT]
    ok = [r["elapsed"] for r in rs if not r.get("error")]

    print(f"\n타임아웃 추이 (상한 {OLD_TIMEOUT} → {NEW_TIMEOUT} · {TIMEOUT_CHANGED_AT} 상향)")
    print("-" * 64)
    print(f"  판정 대상: {cutoff} 이후 {len(rs)}건 "
          f"(상향 전 {dropped}건은 **다른 상한에서 돈 기록이라 제외**)")
    print(f"  옛 상한({OLD_TIMEOUT}s)에서 죽은 것   : {len(fail_old)}건")
    print(f"  🔴 새 상한({NEW_TIMEOUT}s)에서 죽은 것: {len(fail_new)}건")
    print(f"  🟢 {OLD_TIMEOUT}~{NEW_TIMEOUT}s 구간 완주  : {len(band)}건")
    if ok:
        print(f"  성공 소요 최대 {max(ok):.0f}s · 중앙값 {sorted(ok)[len(ok)//2]:.0f}s")
    if other:
        _of = [r for r in other if r.get("error")]
        print(f"  ⏸ **판정에서 뺀 {len(other)}건** — 모델별 상한(2400s)에서 돈 기록이다"
              f" (실패 {len(_of)}건). 대상 모델: {', '.join(sorted(_raised))}")
    print()
    odd = [r for r in all_rows
           if not r.get("_broken") and (r.get("elapsed") or 0) > OLD_TIMEOUT + 30
           and not r.get("error") and (r.get("ts") or "") < TIMEOUT_CHANGED_AT]
    if odd:
        print(f"  ⚠️ **미해명 {len(odd)}건** — 상한이 {OLD_TIMEOUT}초이던 때 그보다 오래 돌고도 "
              f"완주한 기록이 있다(최장 {max(r['elapsed'] for r in odd):.0f}s). "
              f"`elapsed` 는 시도별인데 상한을 넘겼다. **원인 미규명 — 설명을 지어내지 않는다.**")
        print()
    over = sorted((r["elapsed"] for r in rs if not r.get("error") and r["elapsed"] > NEW_TIMEOUT + 30),
                  reverse=True)
    if over:
        # ⚠️ 260903 — 상향 **후에도** 같은 현상이 있다(최장 1297s). 앞의 1022s 와 같은 부류로
        # 보이지만 **확인한 것이 아니다.** 세어서 보이기만 하고 설명을 지어내지 않는다.
        print(f"  ⚠️ **미해명 {len(over)}건 (상향 후)** — 상한 {NEW_TIMEOUT}초 칸인데 "
              f"그보다 오래 돌고도 완주했다(최장 {over[0]:.0f}s). **원인 미규명.**")
        print()
    if fail_new and not band:
        print("  🔴 **비수렴으로 보인다** — 실패가 새 상한으로 그대로 옮겨 붙었고 "
              "옛 상한 위에서 완주한 건이 없다. **되돌리고 원인을 따로 파라.**")
    elif band and not fail_new:
        print("  🟢 **시간 부족이 맞았다** — 옛 상한이면 죽었을 호출이 완주했다. 유지한다.")
    elif band and fail_new:
        print(f"  🟡 **섞여 있다** — 완주 {len(band)}건 · 새 상한 실패 {len(fail_new)}건. "
              "둘 다 존재하니 **과업 종류로 갈리는지** 보라(`--by model`).")
    else:
        print("  ⚪ **아직 판정할 표본이 없다** — 상향 뒤 긴 호출이 더 필요하다.")
    print("\n⚠️ 하네스를 지난 호출만 잡힌다.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="호출 누적 대장 집계")
    ap.add_argument("--file", action="append", default=[],
                    help="대장 파일(반복 가능). 기본은 이 기기의 것")
    ap.add_argument("--since", help="YYYY-MM-DD 이후만")
    ap.add_argument("--by", default="vendor", choices=["vendor", "model", "day", "host", "caller", "kind", "level"])
    ap.add_argument("--quota-rate", action="store_true",
                    help="구독 할당 100%% 가 몇 달러어치인지 — 호출 전후 할당 스냅숏과 금액으로 창 단위 계산(2.25.0~)")
    ap.add_argument("--rate-watch", action="store_true",
                    help="🆕 속도 제한(429) 건과 그때의 동시 호출 수 — 상한 추정용(관찰)")
    ap.add_argument("--timeout-watch", action="store_true",
                    help="타임아웃 상향의 추이를 판정한다 — 실패가 새 상한으로 옮겨 붙었나"
                         "(비수렴), 아니면 옛 상한 위에서 완주가 생겼나(시간 부족)")
    ap.add_argument("--recompute", action="store_true",
                    help="추정 금액을 **지금 단가표로 다시 환산**한다. ⚠️ 대장의 옛 행은 "
                         "그때 살아 있던 코드가 계산한 값이라 단가 수정 전후가 섞여 있다")
    a = ap.parse_args()

    paths = [pathlib.Path(x).expanduser() for x in a.file] or __import__("ledger_share").paths()
    global _PRICING
    _PRICING = json.loads(fanout.PRICING_PATH.read_text(encoding="utf-8"))
    print(f"대장: {', '.join(str(p) for p in paths)}")

    agg = collections.defaultdict(lambda: {"n": 0, "usd": 0.0, "unknown": 0, "err": 0,
                                           "in": 0, "out": 0, "reported": 0.0, "est": 0.0})
    broken = total = 0
    for r in rows(paths):
        if r.get("_broken"):
            broken += 1
            continue
        if a.since and (r.get("ts") or "") < a.since:
            continue
        total += 1
        key = {"vendor": r.get("vendor"), "model": r.get("model"),
               "day": (r.get("ts") or "")[:10], "host": r.get("host"),
               # ⚠️ 호출자를 모르는 옛 행은 「(기록전)」으로 묶는다 — 0 으로 뭉개면
               #    「아무도 안 불렀다」로 읽힌다.
               "caller": r.get("caller") or "(기록전)",
               # ⚠️ `err_kind` 는 260910 부터 적힌다 — 그 전 행은 「(기록전)」이다.
               #    성공 행까지 한 칸에 넣어야 비율이 보인다.
               "level": (f"{r.get('level')}·{r.get('rank') or '?'}번" if r.get("level") is not None else "(미표기)"),
               "kind": (r.get("err_kind") or ("성공" if not r.get("error") else "(기록전)"))}[a.by]
        s = agg[str(key)]
        s["n"] += 1
        s["err"] += 1 if r.get("error") else 0
        tok = r.get("tokens") or {}
        s["in"] += tok.get("input") or 0
        s["out"] += tok.get("output") or 0
        usd = r.get("usd")
        # ⚠️ 260902 — **「미제공」 행도 다시 잰다.** 단가표의 빈칸을 채웠는데
        #    추정 행만 재환산하면 **채운 보람이 없다**(그 행들은 계속 미제공으로 남는다).
        #    벤더보고 행은 건드리지 않는다 — 그건 벤더가 준 값이다.
        if a.recompute and r.get("usd_source") in ("추정", "미제공") and not r.get("error"):
            # ⚠️ 대장은 **그때 계산된 값**을 적는다. 단가나 회계가 고쳐지면 옛 행은 낡는다
            # (260829 캐시 이중 계상 · 260828 agy 오단가). 토큰은 남아 있으니 다시 잰다.
            usage = {}
            for k, v in (r.get("tokens") or {}).items():
                src = (fanout.USAGE_KEYS.get(r.get("vendor")) or {}).get(k)
                if src and v is not None:
                    usage[src] = v
            usd = fanout.estimate_cost(r.get("vendor"), usage, _PRICING, r.get("model"))
        if usd is None:
            s["unknown"] += 1
        else:
            s["usd"] += usd
            if r.get("usd_source") == "벤더보고":
                s["reported"] += usd
            else:
                s["est"] += usd

    if not total:
        print("기록 없음 — 아직 이 기기에서 하네스로 부른 적이 없다.")
        return 0

    if a.quota_rate:
        return _quota_rate(list(rows(paths)))
    if a.timeout_watch:
        return _timeout_watch(list(rows(paths)), a)
    if a.rate_watch:
        return _rate_watch(list(rows(paths)), a)

    print(f"\n{a.by:<22} {'호출':>5} {'실패':>4} {'입력tok':>10} {'출력tok':>9} "
          f"{'벤더보고$':>10} {'추정$':>9} {'미제공':>6}")
    print("-" * 84)
    tot = {"n": 0, "err": 0, "in": 0, "out": 0, "reported": 0.0, "est": 0.0, "unknown": 0}
    for k, s in sorted(agg.items(), key=lambda kv: -kv[1]["usd"]):
        print(f"{k:<22} {s['n']:>5} {s['err']:>4} {s['in']:>10,} {s['out']:>9,} "
              f"{s['reported']:>10.4f} {s['est']:>9.4f} {s['unknown']:>6}")
        for f in tot:
            tot[f] += s[f]
    print("-" * 84)
    print(f"{'합계':<22} {tot['n']:>5} {tot['err']:>4} {tot['in']:>10,} {tot['out']:>9,} "
          f"{tot['reported']:>10.4f} {tot['est']:>9.4f} {tot['unknown']:>6}")

    if a.by == "caller":
        # ⚠️ **명시와 추론을 갈라 보여 준다** — 섞으면 둘 다 못 믿는다.
        src = collections.Counter(r.get("caller_source") for r in rows(paths)
                                  if not r.get("_broken") and r.get("caller"))
        if src:
            print("\n  호출자 출처: " + " · ".join(f"{k} {v}건" for k, v in src.most_common()))
            print("  ⚠️ **「추론」은 작업 폴더에서 짐작한 값이다** — 정확히 남기려면 "
                  "`--caller <이름>` 을 주거나 `BRAIN_CALLER` 를 걸어라.")
    print(f"\n⚠️ **「쓴 양」이지 「남은 양」이 아니다** — 넷 다 잔량 조회 수단이 없다.")
    print(f"⚠️ 벤더보고 ${tot['reported']:.4f} 와 추정 ${tot['est']:.4f} 를 **합치지 마라** — "
          f"앞은 벤더가 준 값, 뒤는 토큰 x 단가 환산이다.")
    if tot["unknown"]:
        # 🔴 260901 — 전에는 전부 "단가표에 없는 모델" 이라고 적었다. **틀렸다.**
        # 실제로는 **실패한 호출**이 대부분이었다(타임아웃 5건 전부). 원인이 다르면
        # 처방도 다른데 한 문구로 뭉개면 **엉뚱한 곳을 고치게 된다.**
        print(f"⚠️ **{tot['unknown']}건은 금액을 모른다** — 그중 실패 {tot['err']}건은 "
              f"**산출이 없어서**다(단가 문제가 아니다). "
              f"나머지가 있으면 단가표에 없는 모델이니 config/pricing.json 을 채운다.")
    if broken:
        print(f"🔴 **깨진 줄 {broken}개** — 대장이 손상됐다. 원자 append 가 깨진 것인지 확인하라.")
    print(f"⚠️ 하네스를 지난 호출만 잡힌다. CLI 직접 호출은 안 남는다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
