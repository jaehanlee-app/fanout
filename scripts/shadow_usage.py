#!/usr/bin/env python3
"""그림자 호출 측정 — 팬아웃 대장에 안 잡히는 **직접 대화** 사용량을 세션 기록에서 추산한다.

claude 는 `~/.claude/projects/**/*.jsonl`, codex 는 `~/.codex/sessions/YYYY/MM/DD/*.jsonl` 에
호출마다 토큰 수가 남는다. 이것을 fanout 과 같은 단가표(`estimate_cost`)로 환산한다.
다른 벤더(agy·grok·mimo)는 fanout 으로만 쓰므로 그림자가 없다.

분류(정본):
  claude  entrypoint == "sdk-cli" 또는 cwd 가 ~/.brain_runs/fanout* -> fanout 이 띄운 자식(제외)
          그 밖(claude-desktop·cli 등, 서브에이전트 포함) -> 직접 대화
  codex   originator == "codex_exec" · source == "exec" -> fanout (제외)
          그 밖(Codex Desktop·vscode·서브에이전트)       -> 직접 대화
⚠️ 반환 금액은 **정가 환산 추정**이다. 구독 청구액이 아니다.
⚠️ 이 기기의 기록만 본다. 다른 기기는 거기서 돌려 JSON 을 모은다(--merge).

    python3 scripts/shadow_usage.py                     # 최근 7일
    python3 scripts/shadow_usage.py --since 2026-10-13 --json out.json
    python3 scripts/shadow_usage.py --merge mba.json mbp.json
"""
import argparse, collections, datetime, glob, json, os, pathlib, socket, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))


def _day(ts):
    """UTC 시각 문자열 → **로컬** 날짜(codex 폴더·대장과 같은 기준, 감사 261023)."""
    try:
        return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().date().isoformat()
    except (AttributeError, ValueError):
        return (ts or "")[:10]


_T = collections.defaultdict(lambda: [0, 0.0])   # (벤더, 구분, 모델, 유형) -> [토큰, USD]
TYPES = ("fresh_in", "cache_read", "cache_write", "output")


def breakdown(vendor, usage, model, fanout, pricing):
    """한 호출의 금액을 유형별로 쪼갠다: 새 입력 · 캐시 읽기 · 캐시 쓰기(5분+1시간) · 출력.
    {유형: (토큰, USD)} 또는 단가가 없으면 None. estimate_cost 와 같은 단가·구간을 쓴다."""
    tok = fanout.token_counts(vendor, usage or {})
    rates, _ = fanout._rates_for(vendor, model, pricing, input_tokens=fanout.prompt_tokens(vendor, usage or {}))
    if rates is None or rates.get("input_per_mtok") is None or rates.get("output_per_mtok") is None:
        return None
    n_in, n_out = tok.get("input") or 0, tok.get("output") or 0
    n_r, n_w = tok.get("cache_read") or 0, tok.get("cache_write") or 0
    if fanout.CACHE_IN_INPUT.get(vendor):
        n_in = max(n_in - n_r - n_w, 0)
    w1h = min(((usage or {}).get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0, n_w)
    r1h = rates.get("cache_write_1h_per_mtok")
    w_usd = ((n_w - w1h) * (rates.get("cache_write_per_mtok") or 0) + w1h * (r1h if r1h is not None else (rates.get("cache_write_per_mtok") or 0))) / 1e6
    return {"fresh_in": (n_in, n_in * rates["input_per_mtok"] / 1e6),
            "cache_read": (n_r, n_r * (rates.get("cache_read_per_mtok") or 0) / 1e6),
            "cache_write": (n_w, w_usd),
            "output": (n_out, n_out * rates["output_per_mtok"] / 1e6)}


def scan_claude(since, until, fanout, pricing):
    """(day, 분류, 모델) -> [호출수, 금액, 단가없음]"""
    seen, agg = set(), collections.defaultdict(lambda: [0, 0.0, 0])
    t0 = time.mktime(datetime.date.fromisoformat(since).timetuple())
    for f in glob.glob(os.path.expanduser("~/.claude/projects/*/**/*.jsonl"), recursive=True):
        try:
            if os.path.getmtime(f) < t0:
                continue
            fh = open(f, errors="replace")
        except OSError:
            continue
        with fh:
            for l in fh:
                if '"usage"' not in l or '"assistant"' not in l:
                    continue
                try:
                    d = json.loads(l)
                except ValueError:
                    continue
                if d.get("type") != "assistant":
                    continue
                m = d.get("message") or {}
                u = m.get("usage")
                key = (d.get("requestId") or d.get("uuid"), m.get("id"))
                if not u or key in seen:
                    continue
                seen.add(key)
                day = _day(d.get("timestamp"))
                mod = m.get("model") or ""
                if not (since <= day <= until) or mod.startswith("<"):
                    continue
                # 🔴 fanout 이 띄운 claude 는 환경변수를 물려받아 entrypoint 가 claude-desktop 으로 찍히기도 한다(261021 실측:
                # 격리 작업 폴더 기록 7,296건 중 sdk-cli 는 143건뿐). 그래서 작업 디렉터리로도 가른다.
                kind = "fanout" if (d.get("entrypoint") == "sdk-cli" or "/.brain_runs/fanout" in (d.get("cwd") or "")) else "direct"
                c = fanout.estimate_cost("claude", {
                    "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
                    "cache_read_input_tokens": u.get("cache_read_input_tokens"),
                    "cache_creation_input_tokens": u.get("cache_creation_input_tokens"),
                    "cache_creation": u.get("cache_creation")}, pricing, mod)
                a = agg[(day, kind, mod)]
                a[0] += 1
                if c is None:
                    a[2] += 1
                else:
                    a[1] += c
                    bd = breakdown("claude", {
                        "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
                        "cache_read_input_tokens": u.get("cache_read_input_tokens"),
                        "cache_creation_input_tokens": u.get("cache_creation_input_tokens"),
                        "cache_creation": u.get("cache_creation")}, mod, fanout, pricing)
                    for ty, (tk, us) in (bd or {}).items():
                        x = _T[("claude", kind, mod, ty)]
                        x[0] += tk; x[1] += us
    return agg


def scan_codex(since, until, fanout, pricing):
    agg = collections.defaultdict(lambda: [0, 0.0, 0])
    d0, d1 = datetime.date.fromisoformat(since), datetime.date.fromisoformat(until)
    day = d0
    while day <= d1:
        pat = os.path.expanduser("~/.codex/sessions/%04d/%02d/%02d/*.jsonl" % (day.year, day.month, day.day))
        for f in glob.glob(pat):
            orig = mod = None
            prev, deltas = None, []
            try:
                fh = open(f, errors="replace")
            except OSError:
                continue
            with fh:
                for l in fh:
                    if orig is None and '"session_meta"' in l:
                        try:
                            p = json.loads(l)["payload"]
                            orig = "%s/%s" % (p.get("originator"), p.get("source"))
                        except (ValueError, KeyError):
                            orig = "?"
                    elif mod is None and '"turn_context"' in l:
                        try:
                            mod = json.loads(l)["payload"].get("model")
                        except (ValueError, KeyError):
                            pass
                    elif '"token_count"' in l:
                        try:
                            tt = (json.loads(l)["payload"].get("info") or {}).get("total_token_usage")
                        except (ValueError, KeyError):
                            tt = None
                        if tt and tt != prev:        # 같은 누적값이 되풀이 기록되기도 한다
                            deltas.append({k: (tt.get(k) or 0) - ((prev or {}).get(k) or 0)
                                           for k in ("input_tokens", "cached_input_tokens", "output_tokens")})
                            prev = tt
            kind = "fanout" if orig == "codex_exec/exec" else "direct"
            a = agg[(day.isoformat(), kind, mod or "?")]
            a[0] += 1
            # 🔴 단가 구간(272K)은 **요청 1건** 입력으로 판정한다(감사 261023). 누적값으로 고르면 긴 세션이 구간을 넘어 2배로 계산된다.
            # 누적값 차이 = 요청 1건분이므로 건별로 비용을 구해 더한다.
            tot, ok = 0.0, bool(deltas)
            for dt in deltas:
                c = fanout.estimate_cost("codex", dt, pricing, mod)
                if c is None:
                    ok = False
                    break
                tot += c
                bd = breakdown("codex", dt, mod, fanout, pricing)
                for ty, (tk, us) in (bd or {}).items():
                    x = _T[("codex", kind, mod or "?", ty)]
                    x[0] += tk; x[1] += us
            if ok:
                a[1] += tot
            else:
                a[2] += 1
        day += datetime.timedelta(days=1)
    return agg


def ledger_usd(fanout, since, until):
    out = collections.defaultdict(lambda: [0, 0.0])
    import ledger_share      # 이 기기 원장 + 다른 기기가 내보낸 파일(합본, 읽기 전용)
    if True:
        for l in ledger_share.lines():
            try:
                r = json.loads(l)
            except ValueError:
                continue
            if since <= r.get("ts", "")[:10] <= until and r.get("vendor") in ("claude", "codex"):
                a = out[r["vendor"]]
                a[0] += 1
                a[1] += r.get("usd") or 0
    return out


def collect(since, until):
    import fanout
    pricing = fanout.load_pricing()
    rows = []
    for vendor, fn in (("claude", scan_claude), ("codex", scan_codex)):
        for (day, kind, mod), (n, usd, nc) in fn(since, until, fanout, pricing).items():
            rows.append({"vendor": vendor, "day": day, "kind": kind, "model": mod,
                         "calls": n, "usd": round(usd, 4), "no_price": nc})
    led = {k: {"calls": v[0], "usd": round(v[1], 2)} for k, v in ledger_usd(fanout, since, until).items()}
    types = [{"vendor": k[0], "kind": k[1], "model": k[2], "type": k[3], "tokens": v[0], "usd": round(v[1], 4)}
             for k, v in _T.items()]
    return {"host": socket.gethostname(), "since": since, "until": until,
            "tool": getattr(fanout, "TOOL_VERSION", "?"), "rows": rows, "types": types, "ledger": led}


def summarize(docs):
    """여러 기기 JSON 을 합쳐 벤더별 표를 만든다."""
    tot = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0.0, 0]))
    led = collections.defaultdict(lambda: [0, 0.0])
    mods = collections.defaultdict(lambda: [0, 0.0])
    for d in docs:
        for r in d["rows"]:
            a = tot[r["vendor"]][r["kind"]]
            a[0] += r["calls"]; a[1] += r["usd"]; a[2] += r["no_price"]
            if r["kind"] == "direct":
                m = mods[(r["vendor"], r["model"])]
                m[0] += r["calls"]; m[1] += r["usd"]
        for v, x in (d.get("ledger") or {}).items():
            led[v][0] += x["calls"]; led[v][1] += x["usd"]
    lines = ["호스트: " + ", ".join(d["host"] for d in docs) + "  기간: %s ~ %s" % (docs[0]["since"], docs[0]["until"]),
             "%-7s %-22s %8s %11s" % ("벤더", "구분", "호출", "정가환산$")]
    for v in ("claude", "codex"):
        fo, di = tot[v]["fanout"], tot[v]["direct"]
        lines.append("%-7s %-22s %8d %11.1f" % (v, "fanout(기록파일)", fo[0], fo[1]))
        lines.append("%-7s %-22s %8d %11.1f" % (v, "fanout(대장)", led[v][0], led[v][1]))
        lines.append("%-7s %-22s %8d %11.1f" % (v, "직접 대화(그림자)", di[0], di[1]))
        allv = led[v][1] + di[1]
        lines.append("        그림자 비중 %.0f%%  (대장 + 그림자 = $%.1f)%s" % (
            100 * di[1] / allv if allv else 0, allv,
            "  ⚠️ 단가 없는 호출 %d건 제외" % (di[2] + fo[2]) if di[2] + fo[2] else ""))
    lines.append("직접 대화 상위 모델:")
    for (v, m), (n, u) in sorted(mods.items(), key=lambda x: -x[1][1])[:8]:
        lines.append("  %-7s %-24s %7d회 $%.1f" % (v, m, n, u))
    # 유형별(직접 대화만) — 새 입력 · 캐시 읽기 · 캐시 쓰기 · 출력
    ty = collections.defaultdict(lambda: [0, 0.0])
    for d in docs:
        for r in d.get("types") or []:
            if r["kind"] == "direct":
                x = ty[(r["vendor"], r["model"], r["type"])]
                x[0] += r["tokens"]; x[1] += r["usd"]
    names = {"fresh_in": "새 입력", "cache_read": "캐시 읽기", "cache_write": "캐시 쓰기", "output": "출력"}
    if ty:
        lines.append("직접 대화 유형별 (토큰·$·비중):")
        for (v, m) in sorted({(k[0], k[1]) for k in ty}, key=lambda vm: -sum(ty[(vm[0], vm[1], t)][1] for t in names)):
            tot = sum(ty[(v, m, t)][1] for t in names)
            if tot < 1:
                continue
            lines.append("  %s %s  합 $%.1f" % (v, m, tot))
            for t in names:
                x = ty[(v, m, t)]
                lines.append("     %-8s %12.1fM토큰  $%8.1f  %3.0f%%" % (names[t], x[0] / 1e6, x[1], 100 * x[1] / tot))
    lines.append("⚠️ 정가 환산 추정이며 구독 청구액이 아니다. 대장과 기록파일의 fanout 금액 차이가 크면 "
                 "기록파일에 안 남는 호출이 있다는 뜻(claude 는 일부만 남는다) — 그림자는 직접 분류분만 쓴다.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="fanout 대장에 없는 직접 대화 사용량(그림자) 추산")
    ap.add_argument("--since", help="YYYY-MM-DD (기본: 7일 전)")
    ap.add_argument("--until", help="YYYY-MM-DD (기본: 오늘)")
    ap.add_argument("--json", metavar="FILE", help="결과를 JSON 으로 저장(다른 기기와 --merge 용)")
    ap.add_argument("--merge", nargs="+", metavar="FILE", help="여러 기기의 JSON 을 합쳐 요약")
    a = ap.parse_args(argv)
    if a.merge:
        docs = [json.load(open(f)) for f in a.merge]
    else:
        today = datetime.date.today()
        until = a.until or today.isoformat()
        since = a.since or (today - datetime.timedelta(days=7)).isoformat()
        docs = [collect(since, until)]
        if a.json:
            with open(a.json, "w") as fh:
                json.dump(docs[0], fh, ensure_ascii=False, indent=1)
    print(summarize(docs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
