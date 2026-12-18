#!/usr/bin/env python3
"""그림자(직접 대화) 사용량의 **정책 시점 전후 비교** — `shadow_usage.py` 의 짝.

claude 세션 기록(`~/.claude/projects/**/*.jsonl`)을 호출 단위로 읽어, 정책 시점(`--cut`)을 경계로 구간을 나누고
**직원(세션 에이전트 이름)별 · 모델별**로 구간을 나란히 낸다. 낸 것:
  정가 환산$ · $/일 · 호출/일 · 토큰(새 입력·캐시 읽기·캐시 쓰기·출력) · 호출당 문맥 크기(중앙·90%) ·
  사람 턴/일 · 비사람 기상(알림·교차 세션 메시지 등)/일 · 압축(compact_boundary) 횟수와 압축 직전 크기.
구간 길이가 달라도 비교되도록 **하루당 값**을 같이 낸다.

분류: fanout 자식(`sdk-cli` 또는 cwd 가 ~/.brain_runs/fanout*)은 **뺀다** — 직접 대화만 본다(261021 정정).
⚠️ 정책이 여러 개면 효과가 섞인다. 구간이 하루 미만이거나 컷이 서로 하루 안이면 「섞임」으로 표시한다.
⚠️ 정가 환산이며 구독 청구액이 아니다. 이 기기의 기록만 본다.

    python3 scripts/shadow_compare.py --cut "감시교체=2026-10-22T09:00" --cut "모델변경=2026-10-22T07:00" \\
        --cut "압축상한=2026-10-22T12:00" --before-days 3 --after-days 3 [--json out.json] [--employee food-log]
시각은 이 기기의 로컬 시각이다. 컷은 몇 개든 받는다(시각순으로 정렬해 구간을 나눈다).
"""
import re, argparse, collections, datetime, glob, json, os, re, statistics, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
sys.path.insert(0, HERE)
import fanout            # noqa: E402
import shadow_usage as su  # noqa: E402

UTC = datetime.timezone.utc


def parse_local(s):
    d = datetime.datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.astimezone()          # 로컬 시각으로 해석
    return d.astimezone(UTC)


def parse_cut(s):
    if "=" not in s:
        raise SystemExit("--cut 은 `라벨=YYYY-MM-DDTHH:MM` 형식이다: %r" % s)
    lab, t = s.split("=", 1)
    return lab.strip(), parse_local(t.strip())


def _ts(x):
    try:
        x = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", str(x).replace("Z", "+00:00"))   # 3.9 는 +0900 을 못 읽는다(대장 형식)
        return datetime.datetime.fromisoformat(x).astimezone(UTC)
    except (ValueError, TypeError):
        return None


def scan(t_start, t_end, pricing, only_emp=None):
    """호출·턴·압축 사건을 모은다. 반환: calls, turns, compacts (각각 dict 목록)."""
    calls, turns, comps = [], [], []
    t0 = t_start.timestamp()
    for f in glob.glob(os.path.expanduser("~/.claude/projects/*/**/*.jsonl"), recursive=True):
        if "brain-runs-fanout" in f:
            continue                                    # fanout 격리 폴더는 통째로 건너뛴다(속도)
        try:
            if os.path.getmtime(f) < t0:
                continue
            fh = open(f, errors="replace")
        except OSError:
            continue
        sid = os.path.basename(f)[:-6]
        recs, name = [], None
        with fh:
            for l in fh:
                try:
                    d = json.loads(l)
                except ValueError:
                    continue
                if d.get("type") == "agent-name":
                    name = d.get("agentName") or name
                recs.append(d)
        # 🔴 한 세션 파일 안에서 직원 이름이 바뀌기도 한다(261022 실측: 한 파일에 tabcodec→progcodec).
        # 이름은 **그 기록이 찍힌 시점에 유효한 마지막 agent-name** 으로 붙인다(파일 전체에 마지막 이름을 씌우지 않는다).
        first = next((d.get("agentName") for d in recs if d.get("type") == "agent-name" and d.get("agentName")), None)
        emp = first or "(이름 없음)"
        seen = set()
        for d in recs:
            t = d.get("type")
            if t == "agent-name" and d.get("agentName"):
                emp = d["agentName"]
            if only_emp and only_emp not in emp:
                continue
            ts = _ts(d.get("timestamp"))
            if ts is None or not (t_start <= ts < t_end):
                continue
            if "/.brain_runs/fanout" in (d.get("cwd") or "") or d.get("entrypoint") == "sdk-cli":
                continue
            if t == "system" and d.get("subtype") == "compact_boundary":
                m = d.get("compactMetadata") or {}
                comps.append({"ts": ts, "emp": emp, "sid": sid, "pre": m.get("preTokens"), "trigger": m.get("trigger")})
            elif t == "assistant":
                m = d.get("message") or {}
                u = m.get("usage")
                key = (d.get("requestId") or d.get("uuid"), m.get("id"))
                mod = m.get("model") or ""
                if not u or key in seen or mod.startswith("<"):
                    continue
                seen.add(key)
                uu = {"input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
                      "cache_read_input_tokens": u.get("cache_read_input_tokens"),
                      "cache_creation_input_tokens": u.get("cache_creation_input_tokens"),
                      "cache_creation": u.get("cache_creation")}
                bd = su.breakdown("claude", uu, mod, fanout, pricing)
                ctx = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                calls.append({"ts": ts, "emp": emp, "model": mod, "ctx": ctx, "sid": sid,
                              "usd": sum(v[1] for v in bd.values()) if bd else 0.0, "priced": bool(bd),
                              "tok": {k: bd[k][0] if bd else 0 for k in su.TYPES}})
            elif t == "user" and not d.get("isCompactSummary"):
                kind = (d.get("origin") or {}).get("kind") or ("human" if not d.get("isMeta") else "meta")
                c = (d.get("message") or {}).get("content")
                if isinstance(c, list) and c and all(isinstance(x, dict) and x.get("type") == "tool_result" for x in c):
                    continue                               # 도구 결과는 턴이 아니다
                turns.append({"ts": ts, "emp": emp, "sid": sid, "human": kind == "human"})
    return calls, turns, comps


def segments(cuts, before_days, after_days):
    """컷 목록 → [(라벨, 시작, 끝)]. 첫 컷 앞 before_days, 마지막 컷 뒤 after_days."""
    cs = sorted(cuts, key=lambda c: c[1])
    t_first, t_last = cs[0][1], cs[-1][1]
    segs = [("전(%s 앞)" % cs[0][0], t_first - datetime.timedelta(days=before_days), t_first)]
    for (la, ta), (lb, tb) in zip(cs, cs[1:]):
        segs.append(("%s~%s" % (la, lb), ta, tb))
    segs.append(("후(%s 뒤)" % cs[-1][0], t_last, t_last + datetime.timedelta(days=after_days)))
    return segs


def _pct(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))]


def cell(seg, calls, turns, comps, now):
    """한 구간의 지표. 아직 안 끝난 구간은 지금까지로 하루당 값을 낸다."""
    la, a, b = seg
    end = min(b, now)
    days = max((end - a).total_seconds() / 86400, 1e-9)
    ctxs = [c["ctx"] for c in calls]
    tok = {k: sum(c["tok"][k] for c in calls) for k in su.TYPES}
    return {"seg": la, "days": round(days, 3), "calls": len(calls), "calls_day": round(len(calls) / days, 1),
            "usd": round(sum(c["usd"] for c in calls), 2), "usd_day": round(sum(c["usd"] for c in calls) / days, 2),
            "tok": tok, "ctx_p50": _pct(ctxs, 0.5), "ctx_p90": _pct(ctxs, 0.9),
            "turns_human_day": round(sum(1 for t in turns if t["human"]) / days, 1),
            "turns_other_day": round(sum(1 for t in turns if not t["human"]) / days, 1),
            "compacts": len(comps), "compact_pre_p50": _pct([c["pre"] for c in comps if c["pre"]], 0.5)}


def build(cuts, before_days, after_days, only_emp=None):
    now = datetime.datetime.now(UTC)
    segs = segments(cuts, before_days, after_days)
    t_start, t_end = min(s[1] for s in segs), max(s[2] for s in segs)
    pricing = fanout.load_pricing()
    calls, turns, comps = scan(t_start, min(t_end, now), pricing, only_emp)
    inseg = lambda items, s: [x for x in items if s[1] <= x["ts"] < s[2]]
    out = {"host": os.uname().nodename, "cuts": [(l, t.isoformat()) for l, t in cuts],
           "segments": [(s[0], s[1].isoformat(), s[2].isoformat()) for s in segs],
           "mixed": [], "by_emp": {}, "by_model": {}, "total": []}
    # 섞임 표시: 구간이 하루 미만이거나 컷끼리 하루 안
    for s in segs:
        span = (min(s[2], now) - s[1]).total_seconds()
        if span <= 0:
            out["mixed"].append("%s 구간은 아직 시작 전(컷이 미래)이다" % s[0])
        elif span < 86400:
            out["mixed"].append("%s 구간이 하루 미만(%.1f시간) — 하루당 값은 과장되고 표본이 작다" % (s[0], span / 3600))
    emps = sorted({c["emp"] for c in calls} | {t["emp"] for t in turns})
    for e in emps:
        out["by_emp"][e] = [cell(s, [c for c in inseg(calls, s) if c["emp"] == e], [t for t in inseg(turns, s) if t["emp"] == e],
                                 [c for c in inseg(comps, s) if c["emp"] == e], now) for s in segs]
    for m in sorted({c["model"] for c in calls}):
        out["by_model"][m] = [cell(s, [c for c in inseg(calls, s) if c["model"] == m], [], [], now) for s in segs]
    out["total"] = [cell(s, inseg(calls, s), inseg(turns, s), inseg(comps, s), now) for s in segs]
    return out


def _f(x, n=0):
    return "-" if x is None else ("%.*f" % (n, x))


def render(o, top=12):
    L = ["호스트 %s · 컷(로컬): %s" % (o["host"], ", ".join("%s@%s" % (l, datetime.datetime.fromisoformat(t).astimezone().strftime("%m-%d %H:%M")) for l, t in o["cuts"]))]
    if len(o["cuts"]) > 1:
        L.append("⚠️ 정책 시점이 %d개라 효과가 섞인다 — 구간별(아래)로만 읽고 단일 원인으로 단정하지 마라." % len(o["cuts"]))
    for m in o["mixed"]:
        L.append("⚠️ " + m)
    head = "%-24s %5s %7s %8s %7s %9s %9s %6s %6s %5s"
    cols = ("구간", "일수", "호출/일", "$/일", "$합", "문맥p50", "문맥p90", "턴/일", "기타/일", "압축")

    def block(title, rows):
        L.append("")
        L.append(title)
        L.append(head % cols)
        for c in rows:
            L.append(head % (c["seg"][:24], _f(c["days"], 2), _f(c["calls_day"], 0), _f(c["usd_day"], 1), _f(c["usd"], 0),
                             _f(c["ctx_p50"]), _f(c["ctx_p90"]), _f(c["turns_human_day"], 0), _f(c["turns_other_day"], 0), c["compacts"]))
    block("■ 전체", o["total"])
    for m, rows in sorted(o["by_model"].items(), key=lambda kv: -sum(c["usd"] for c in kv[1])):
        if sum(c["usd"] for c in rows) >= 1:
            block("■ 모델 " + m, rows)
    L.append("")
    L.append("■ 직원별 (정가 환산 $ 합계 상위 %d)" % top)
    for e, rows in sorted(o["by_emp"].items(), key=lambda kv: -sum(c["usd"] for c in kv[1]))[:top]:
        block("▸ " + e, rows)
    L.append("")
    L.append("토큰 구성(전체, 구간별 새입력/캐시읽기/캐시쓰기/출력 · M):")
    for c in o["total"]:
        t = c["tok"]
        L.append("  %-24s %s" % (c["seg"][:24], " / ".join("%.1f" % (t[k] / 1e6) for k in su.TYPES)))
    L.append("⚠️ 문맥=호출당 새 입력+캐시 읽기+캐시 쓰기 토큰. 턴=사람이 보낸 메시지, 기타=알림·교차 세션 메시지 등 비사람 기상. 정가 환산이며 청구액이 아니다.")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="그림자 사용량의 정책 시점 전후 비교")
    ap.add_argument("--cut", action="append", required=True, metavar="라벨=시각", help="정책 시점(로컬). 여러 번 줄 수 있다")
    ap.add_argument("--before-days", type=float, default=3.0)
    ap.add_argument("--after-days", type=float, default=3.0)
    ap.add_argument("--employee", help="직원 이름에 이 문자열이 든 세션만")
    ap.add_argument("--top", type=int, default=12, help="직원별 표 상위 N")
    ap.add_argument("--json", metavar="FILE")
    a = ap.parse_args(argv)
    o = build([parse_cut(c) for c in a.cut], a.before_days, a.after_days, a.employee)
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(o, fh, ensure_ascii=False, indent=1)
    print(render(o, a.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
