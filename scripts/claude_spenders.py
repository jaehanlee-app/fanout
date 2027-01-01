#!/usr/bin/env python3
"""직원(주소)별 **클로드 비용 순위** — 직접 대화(그림자) + fanout 으로 부른 클로드, 정가 환산 $. (261231 team-infra 지시 · 조사 전용)

직접 대화 = `~/.claude/projects/**/*.jsonl` 의 어시스턴트 응답(하위 에이전트 파일 포함). 직원은 세션의 `agent-name`
(기록 시점별로 바뀐다)에서 `proj:…`·`role:…` 주소를 뽑아 가른다. 이름이 없으면 같은 sessionId 의 다른 파일, 그래도 없으면 프로젝트 폴더.
fanout = 원장(`ledger_share`) 의 claude 호출을 `caller` 로 가른다.

**두 번 세지 않는 법:** fanout 이 띄운 클로드(entrypoint=sdk-cli 또는 cwd 가 ~/.brain_runs/fanout*)는 직접 집계에서 **빼고**
원장으로만 센다(shadow_usage 와 같은 분류). 대조용으로 「빼놓은 자식 세션 $」와 「원장 claude $」를 같이 찍는다.

⚠️ 정가 환산이며 구독 청구액이 아니다 · **이 기기(맥미니)의 기록만** 본다(다른 기기 세션은 못 본다).

    python3 scripts/claude_spenders.py [--json out.json]
"""
import argparse, collections, datetime, glob, json, os, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE))
import fanout            # noqa: E402
import shadow_usage as su  # noqa: E402
import shadow_compare as sc  # noqa: E402

ADDR = re.compile(os.environ.get("SPENDERS_NAME_REGEX", r"(?:proj|role):[\w\-@.]+"))   # 세션 이름에서 직원(주소)을 뽑는 정규식 — 다른 조직은 환경변수로 바꾼다


def _proj():
    """프로젝트 폴더(reports/·문서가 사는 곳). 코드는 판 폴더(읽기 전용)에서 돌므로 산출물은 여기로 쓴다 — FANOUT_PROJECT 로 바꿀 수 있다."""
    import os
    p = pathlib.Path(os.environ.get("FANOUT_PROJECT") or pathlib.Path.home() / "Brain" / "Code" / "d260817_multivendor_cli_wiring")
    return p if p.is_dir() else pathlib.Path(__file__).resolve().parent.parent

def addr_of(name):
    m = ADDR.search(name or "")
    return m.group(0).rstrip(".") if m else None


def windows():
    """(주간 창 시작, 지금, 24시간 전). 주간 창 = 클로드 「week (all models)」 초기화 − 7일(캐시 값)."""
    now = datetime.datetime.now(datetime.timezone.utc)
    start = now - datetime.timedelta(days=7)
    try:
        import quota
        c = json.loads((pathlib.Path.home() / ".brain_runs" / "quota_cache.json").read_text(encoding="utf-8"))
        for r in (c.get("claude") or {}).get("rows") or []:
            if "all models" in str(r.get("window")):
                d = quota.reset_dt(r.get("reset"))
                if d:
                    start = d.astimezone(datetime.timezone.utc) - datetime.timedelta(days=7)
    except Exception:
        pass
    return start, now, now - datetime.timedelta(hours=24)


def scan(t0, t1, pricing):
    files = []
    for f in glob.glob(os.path.expanduser("~/.claude/projects/*/**/*.jsonl"), recursive=True):
        try:
            if os.path.getmtime(f) >= t0.timestamp():
                files.append(f)
        except OSError:
            pass
    # 1패스: sessionId → 마지막 agent-name (하위 에이전트 파일 대비)
    sess_name = {}
    for f in files:
        with open(f, errors="replace") as fh:
            for l in fh:
                if '"agent-name"' in l:
                    try:
                        d = json.loads(l)
                    except ValueError:
                        continue
                    if addr_of(d.get("agentName")):
                        sess_name[d.get("sessionId")] = addr_of(d["agentName"])
    rows = []       # dict(who, ts, usd, model, side, kind, tok)
    seen = set()
    child = collections.Counter()      # 빼놓은 fanout 자식 세션 $
    last_ts = {}                       # sessionId -> 직전 호출 시각(휴지 시간 계산)
    for f in files:
        rel = f.split("/.claude/projects/")[1].split("/")[0]
        recs = []
        with open(f, errors="replace") as fh:
            for l in fh:
                if '"assistant"' in l or '"agent-name"' in l:
                    try:
                        recs.append(json.loads(l))
                    except ValueError:
                        pass
        cur = None
        for d in recs:
            if d.get("type") == "agent-name":
                cur = addr_of(d.get("agentName")) or cur
                continue
            if d.get("type") != "assistant":
                continue
            m = d.get("message") or {}
            u, mod = m.get("usage"), m.get("model") or ""
            ts = sc._ts(d.get("timestamp"))
            key = (d.get("requestId") or d.get("uuid"), m.get("id"))
            if not u or mod.startswith("<") or ts is None or not (t0 <= ts < t1) or key in seen:
                continue
            seen.add(key)
            bd = su.breakdown("claude", {"input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
                                         "cache_read_input_tokens": u.get("cache_read_input_tokens"),
                                         "cache_creation_input_tokens": u.get("cache_creation_input_tokens"),
                                         "cache_creation": u.get("cache_creation")}, mod, fanout, pricing)
            if not bd:
                continue
            usd = sum(v[1] for v in bd.values())
            if "/.brain_runs/fanout" in (d.get("cwd") or "") or d.get("entrypoint") == "sdk-cli" or "brain-runs-fanout" in rel:
                child["usd"] += usd; child["n"] += 1
                continue
            gap = (ts - last_ts[d.get("sessionId")]).total_seconds() if d.get("sessionId") in last_ts else None
            last_ts[d.get("sessionId")] = ts
            _w, _r = bd["cache_write"][0], bd["cache_read"][0]
            rewrite = bool(gap is not None and gap > 3600 and _w > 0.5 * (_w + _r) and _w + _r > 50000)     # 1시간 넘게 쉰 뒤 대화 전체를 다시 쓴 호출
            w1h = ((u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens")) or 0
            who = cur or sess_name.get(d.get("sessionId")) or ("(이름 없음) " + re.sub(r"^-Users-[^-]+-", "", rel)[-34:])
            rows.append({"who": who, "ts": ts, "usd": usd, "model": mod, "side": bool(d.get("isSidechain")) or "/subagents/" in f,
                         "sid": d.get("sessionId"), "ctx": sum(bd[k][0] for k in ("fresh_in", "cache_read", "cache_write")), "rewrite": rewrite, "w1h": w1h, "w_tok": bd["cache_write"][0],
                         "bd": {k: v[1] for k, v in bd.items()}, "tok": {k: v[0] for k, v in bd.items()}})
    return sorted(rows, key=lambda r: r['ts']), child


def ledger(t0, t1):
    """원장 전체(벤더별) — claude 는 순위 합산에, 나머지 벤더는 「다른 벤더 fanout $」 칸에 쓴다."""
    out = []
    import ledger_share
    for l in ledger_share.lines():
        if '"caller"' not in l:
            continue
        try:
            r = json.loads(l)
        except ValueError:
            continue
        ts = sc._ts(r.get("ts"))
        if ts is None or not (t0 <= ts < t1):
            continue
        out.append({"who": r.get("caller") or "모름", "ts": ts, "usd": r.get("usd") or 0.0, "vendor": r.get("vendor") or "?",
                    "model": r.get("model") or "?"})
    return out


def rank(direct, fan, t0, t1):
    agg = collections.defaultdict(lambda: {"direct": 0.0, "fanout": 0.0, "calls": 0, "fcalls": 0, "side_usd": 0.0, "sessions": set(),
                                           "models": collections.Counter(), "bd": collections.Counter(), "ctx_sum": 0, "tok": collections.Counter(),
                                           "rewrite_usd": 0.0, "w_tok": 0, "w1h": 0, "other": collections.Counter()})
    for r in direct:
        if not (t0 <= r["ts"] < t1):
            continue
        a = agg[r["who"]]
        a["direct"] += r["usd"]; a["calls"] += 1; a["sessions"].add(r["sid"]); a["models"][r["model"]] += r["usd"]
        a["ctx_sum"] += r["ctx"]
        a["w_tok"] += r["w_tok"]; a["w1h"] += r["w1h"]
        if r["rewrite"]:
            a["rewrite_usd"] += r["bd"]["cache_write"]
        if r["side"]:
            a["side_usd"] += r["usd"]
        for k, v in r["bd"].items():
            a["bd"][k] += v
        for k, v in r["tok"].items():
            a["tok"][k] += v
    for r in fan:
        if not (t0 <= r["ts"] < t1):
            continue
        a = agg[r["who"]]
        if r["vendor"] == "claude":
            a["fanout"] += r["usd"]; a["fcalls"] += 1
        else:
            a["other"][r["vendor"]] += r["usd"]
    return agg


def cause(x):
    """원인 한 줄(쉬운 말) — 규칙으로 고른다(모델 안 씀). 가장 큰 것 하나."""
    tot = (x["direct"] + x["fanout"]) or 1e-9
    rw = x["rewrite_usd"] / tot
    avg = x["ctx_sum"] / x["calls"] if x["calls"] else 0
    if x["side_usd"] / tot > 0.3:
        return "하위 에이전트가 쓴 몫이 크다"
    if rw > 0.3:
        return f"1시간 넘게 쉬었다 깨어날 때마다 대화 전체를 다시 쓴다(비용의 {100*rw:.0f}%)"
    if avg > 200000:
        return f"대화를 길게(평균 {avg/10000:.0f}만 토큰) 들고 호출마다 다시 읽는다"
    if x["calls"] > 800:
        return f"호출 횟수가 많다({x['calls']:,}번)"
    return "특별한 쏠림 없음"


def table_for(agg, tot_total):
    items = sorted(agg.items(), key=lambda kv: -(kv[1]["direct"] + kv[1]["fanout"]))
    rows = []
    for who, x in items:
        s = x["direct"] + x["fanout"]
        rows.append({"who": who, "total": round(s, 2), "share": round(s / tot_total, 4), "direct": round(x["direct"], 2), "fanout": round(x["fanout"], 2),
                     "calls": x["calls"], "sessions": len(x["sessions"]), "fanout_calls": x["fcalls"],
                     "top_model": x["models"].most_common(1)[0][0] if x["models"] else "-",
                     "avg_ctx_tokens": round(x["ctx_sum"] / x["calls"]) if x["calls"] else 0, "side_usd": round(x["side_usd"], 2),
                     "cache_read_usd": round(x["bd"]["cache_read"], 2), "cache_write_usd": round(x["bd"]["cache_write"], 2),
                     "fresh_in_usd": round(x["bd"]["fresh_in"], 2), "output_usd": round(x["bd"]["output"], 2),
                     "rewrite_usd": round(x["rewrite_usd"], 2), "w1h_share": round(x["w1h"] / x["w_tok"], 3) if x["w_tok"] else None,
                     "other_vendors": {k: round(v, 2) for k, v in x["other"].items()}, "cause": cause(x)})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json")
    ap.add_argument("--no-snapshot", action="store_true", help="주차별 기록(reports/spenders_*) 을 쓰지 않는다")
    a = ap.parse_args()
    w0, now, d0 = windows()
    p0 = w0 - datetime.timedelta(days=7)
    pricing = fanout.load_pricing()
    direct, child = scan(p0, now, pricing)
    fan = ledger(p0, now)
    child_cut = [None]
    res = {"host": os.uname().nodename, "week_start": w0.astimezone().isoformat(timespec="minutes"), "now": now.astimezone().isoformat(timespec="minutes"),
           "child_excluded_usd": round(child["usd"], 2), "child_excluded_calls": child["n"], "windows": {}}
    prev = rank(direct, fan, p0, w0)
    prev_tot = {k: v["direct"] + v["fanout"] for k, v in prev.items()}
    res["prev_week_total_usd"] = round(sum(prev_tot.values()), 2)
    for label, t0 in (("week", w0), ("24h", d0)):
        agg = rank(direct, fan, t0, now)
        tot = sum(x["direct"] + x["fanout"] for x in agg.values()) or 1e-9
        rows = table_for(agg, tot)
        if label == "week":
            for r in rows:
                r["prev"] = round(prev_tot.get(r["who"], 0.0), 2)
        # 캐시 쓰기 종류(5분·1시간)·재쓰기 합계
        w_tok = sum(x["w_tok"] for x in agg.values()); w1h = sum(x["w1h"] for x in agg.values())
        res["windows"][label] = {"total_usd": round(tot, 2), "direct_usd": round(sum(x["direct"] for x in agg.values()), 2),
                                 "fanout_usd": round(sum(x["fanout"] for x in agg.values()), 2),
                                 "cache_write_1h_share": round(w1h / w_tok, 4) if w_tok else None,
                                 "rewrite_usd": round(sum(x["rewrite_usd"] for x in agg.values()), 2),
                                 "cache_write_usd": round(sum(x["bd"]["cache_write"] for x in agg.values()), 2), "rows": rows}
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if not a.no_snapshot:
        # 주차별 한 장 — 끝난 지난 주(확정)와 이번 주(진행 중)를 날짜 붙여 남긴다. 지난 주는 매번 같은 값으로 다시 쓴다.
        rep = _proj() / "reports"
        rep.mkdir(exist_ok=True)
        pw = {"week_start": p0.astimezone().isoformat(timespec="minutes"), "week_end": w0.astimezone().isoformat(timespec="minutes"),
              "total_usd": res["prev_week_total_usd"],
              "rows": table_for(prev, sum(prev_tot.values()) or 1e-9)}
        (rep / f"spenders_{p0.astimezone():%y%m%d}.json").write_text(json.dumps(pw, ensure_ascii=False, indent=1), encoding="utf-8")
        (rep / f"spenders_{w0.astimezone():%y%m%d}.json").write_text(json.dumps({**res["windows"]["week"], "week_start": res["week_start"], "as_of": res["now"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    W5 = res["windows"]["week"]
    print(f"기간: 주간 창 {res['week_start']} ~ {res['now']} · 호스트 {res['host']} · 정가 환산 $ · 지난주 합계 ${res['prev_week_total_usd']}")
    print(f"두 번 세기 점검: 직접 집계에서 뺀 fanout 자식 세션 ${res['child_excluded_usd']} / {res['child_excluded_calls']}호출 (이 둘은 원장으로만 센다)")
    print(f"캐시 쓰기: 1시간 종류 {100*(W5['cache_write_1h_share'] or 0):.1f}% · 1시간 넘게 쉰 뒤 재쓰기 ${W5['rewrite_usd']} / 캐시 쓰기 ${W5['cache_write_usd']}")
    for label in ("week", "24h"):
        W = res["windows"][label]
        print(f"\n== {label} · 합계 ${W['total_usd']} (직접 ${W['direct_usd']} · fanout ${W['fanout_usd']})")
        for r in W["rows"][:15]:
            print(f"{r['who'][:34]:34} ${r['total']:>7,.0f} {100*r['share']:5.1f}% 지난주 {r.get('prev', 0):>6,.0f}  {r['cause'][:50]}")


if __name__ == "__main__":
    main()
