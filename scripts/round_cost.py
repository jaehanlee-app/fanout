#!/usr/bin/env python3
"""라운드 비용 측정 — 팀의 한 라운드(시작~끝) 동안 **직원별 토큰 4유형·정가 환산 $ 와 claude 대 codex 비중**.

두 출처를 합친다:
  ① 직접 대화(그림자) — claude 세션 기록, 직원 = 세션의 `agent-name`(시점별 이름) [shadow_compare.scan]
  ② 하위 호출(fanout) — 대장 `ledger.jsonl`, 직원 = `caller` 이름 [토큰은 대장 값, 환산은 같은 단가표]
직원 이름 대응은 `--emp 이름` (agent-name 에 그 문자열이 들어간 세션 + caller 가 그 이름인 호출).

    python3 scripts/round_cost.py --since "2026-10-22T10:00" [--until "2026-10-22T18:00"] \\
        --emp <주소> --emp <주소> --emp <주소> [--json out.json]
시각은 이 기기 로컬. 직접 대화(claude 세션)는 이 기기만, 하위 호출 원장은 `ledger_share/` 에 내보낸 다른 기기 것까지 합친다. 정가 환산이며 청구액이 아니다.
⚠️ codex 직접 대화(Codex 앱 등)는 직원 이름이 기록에 없어 여기 못 넣는다 — 하위 호출(fanout)의 codex 만 센다.
"""
import argparse, collections, datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
sys.path.insert(0, HERE)
import fanout              # noqa: E402
import shadow_usage as su  # noqa: E402
import shadow_compare as sc  # noqa: E402

UTC = datetime.timezone.utc


def ledger_calls(t0, t1, emps, pricing):
    out = []
    import ledger_share      # 이 기기 원장 + 다른 기기가 내보낸 파일(합본, 읽기 전용)
    if True:
        for l in ledger_share.lines():
            if '"caller"' not in l:
                continue
            try:
                r = json.loads(l)
            except ValueError:
                continue
            ts = sc._ts(r.get("ts"))
            if ts is None or not (t0 <= ts < t1) or r.get("caller") not in emps or (r.get("error") and not (r.get("tokens") or {}).get("input")):
                continue
            t = r.get("tokens") or {}
            if r["vendor"] == "claude":
                u = {"input_tokens": t.get("input"), "output_tokens": t.get("output"),
                     "cache_read_input_tokens": t.get("cache_read"), "cache_creation_input_tokens": t.get("cache_write"),
                     "cache_creation": {"ephemeral_1h_input_tokens": t.get("cache_write") or 0}}
            elif r["vendor"] == "codex":
                u = {"input_tokens": t.get("input"), "cached_input_tokens": t.get("cache_read"), "output_tokens": t.get("output")}
            else:
                u = None
            bd = su.breakdown(r["vendor"], u, r.get("model"), fanout, pricing) if u else None
            out.append({"emp": r["caller"], "vendor": r["vendor"], "model": r.get("model") or "?",
                        "usd": sum(v[1] for v in bd.values()) if bd else (r.get("usd") or 0.0),
                        "tok": {k: bd[k][0] if bd else 0 for k in su.TYPES}, "src": "fanout"})
    return out


def build(t0, t1, emps):
    pricing = fanout.load_pricing()
    now = datetime.datetime.now(UTC)
    calls, _, _ = sc.scan(t0, min(t1, now), pricing)
    rows = []
    for c in calls:
        for e in emps:
            if e in c["emp"]:
                rows.append({"emp": e, "vendor": "claude", "model": c["model"], "usd": c["usd"], "tok": c["tok"], "src": "직접"})
                break
    rows += ledger_calls(t0, t1, set(emps), pricing)
    return {"host": os.uname().nodename, "since": t0.isoformat(), "until": min(t1, now).isoformat(), "emps": emps, "rows": rows}


def _agg(rows, keyf):
    g = collections.defaultdict(lambda: {"n": 0, "usd": 0.0, "tok": {k: 0 for k in su.TYPES}})
    for r in rows:
        a = g[keyf(r)]
        a["n"] += 1
        a["usd"] += r["usd"]
        for k in su.TYPES:
            a["tok"][k] += r["tok"][k]
    return g


def render(o):
    L = ["호스트 %s · 구간(로컬) %s ~ %s" % (o["host"], datetime.datetime.fromisoformat(o["since"]).astimezone().strftime("%m-%d %H:%M"),
                                         datetime.datetime.fromisoformat(o["until"]).astimezone().strftime("%m-%d %H:%M")),
         "직원: " + ", ".join(o["emps"])]
    cols = "%-30s %-7s %-6s %6s %9s  %8s %8s %8s %8s"
    hdr = cols % ("직원 · 모델", "벤더", "출처", "호출", "$", "새입력M", "캐시읽M", "캐시쓰M", "출력M")

    def line(name, vendor, src, a):
        t = a["tok"]
        return cols % (name[:30], vendor, src, a["n"], "%.2f" % a["usd"], *["%.2f" % (t[k] / 1e6) for k in su.TYPES])
    for e in o["emps"]:
        rs = [r for r in o["rows"] if r["emp"] == e]
        L += ["", "▸ " + e, hdr]
        for (m, v, s), a in sorted(_agg(rs, lambda r: (r["model"], r["vendor"], r["src"])).items(), key=lambda kv: -kv[1]["usd"]):
            L.append(line("  " + m, v, s, a))
        tot = _agg(rs, lambda r: "t")["t"] if rs else {"n": 0, "usd": 0.0, "tok": {k: 0 for k in su.TYPES}}
        L.append(line("  합계", "", "", tot))
    allr = o["rows"]
    L += ["", "■ 벤더별 (직원 전체)", cols % ("", "벤더", "", "호출", "$", "새입력M", "캐시읽M", "캐시쓰M", "출력M")]
    tot_usd = sum(r["usd"] for r in allr) or 1e-9
    tot_tok = sum(sum(r["tok"].values()) for r in allr) or 1
    for v, a in sorted(_agg(allr, lambda r: r["vendor"]).items(), key=lambda kv: -kv[1]["usd"]):
        L.append(line("", v, "", a) + "   $비중 %.0f%% · 토큰비중 %.0f%%" % (100 * a["usd"] / tot_usd, 100 * sum(a["tok"].values()) / tot_tok))
    cl = sum(r["usd"] for r in allr if r["vendor"] == "claude"); cx = sum(r["usd"] for r in allr if r["vendor"] == "codex")
    L.append("claude 대 codex $비중: claude %.0f%% · codex %.0f%% (그 외 벤더 포함 전체 $ %.2f)" % (100 * cl / tot_usd, 100 * cx / tot_usd, tot_usd))
    L.append("⚠️ 정가 환산이며 청구액이 아니다. 직접 대화는 claude 만 센다(Codex 앱 직접 사용은 직원 이름이 없어 제외). 직원 이름은 세션 agent-name 의 시점별 값이다.")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="라운드 비용 측정(직원별 토큰·$, claude 대 codex)")
    ap.add_argument("--since", required=True, help="라운드 시작(로컬 YYYY-MM-DDTHH:MM)")
    ap.add_argument("--until", help="라운드 끝(기본: 지금)")
    ap.add_argument("--emp", action="append", required=True, help="직원 이름(여러 번). agent-name 부분문자열 = caller 이름")
    ap.add_argument("--json", metavar="FILE")
    a = ap.parse_args(argv)
    t0 = sc.parse_local(a.since)
    t1 = sc.parse_local(a.until) if a.until else datetime.datetime.now(UTC)
    o = build(t0, t1, a.emp)
    if a.json:
        json.dump(o, open(a.json, "w"), ensure_ascii=False, indent=1, default=str)
    print(render(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
