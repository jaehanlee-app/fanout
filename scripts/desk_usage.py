#!/usr/bin/env python3
"""데스크(프로젝트)별 **직접(그림자) claude vs fanout(claude·codex)** 사용량 — 일별·갈래별.

직접 = `~/.claude/projects/**/*.jsonl` 의 fanout 아닌 호출. 데스크는 **세션 agent-name(기록 시점별)** 으로 가르고(대부분의 데스크 세션은
Brain 루트에서 열린다), 이름이 없으면 프로젝트 폴더(`...-Code-d260819-stockdesk`, 하위 `-runs-…`·`-wt-…` 포함)로 가른다.
fanout = 대장 `caller`(프로젝트 이름) 기준 claude·codex 호출. 정가 환산이며 이 기기의 기록만 본다.

갈래(직접 호출 1건 = 그 응답이 쓴 도구로 한 칸): 코드 수정(Edit/Write 대상이 .py .sh .js .ts .json …) · 문서·집필(.md .html .txt …) ·
셸 실행(Bash) · 파일·웹 읽기(Read/Grep/Glob/Web*) · 조율(Agent·SendMessage 등) · 대화·보고(도구 없음).
⚠️ 갈래는 **응답 단위 추정**이다 — 한 응답이 읽기와 수정을 겸하면 수정이 우선이다(수정 > 셸 > 읽기 > 조율 > 대화).

    python3 scripts/desk_usage.py --since 2026-10-19 [--until 2026-10-26] [--json out.json]
전후 비교는 구간을 둘로 나눠 두 번 돌린다(예: --since 10/19 --until 10/26, --since 10/26).
"""
import argparse, collections, datetime, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
sys.path.insert(0, HERE)
import localcfg
import fanout            # noqa: E402
import shadow_usage as su  # noqa: E402
import shadow_compare as sc  # noqa: E402

# 데스크 → (프로젝트 폴더 키워드, 대장 caller). desk_schedule.tsv 의 데스크 이름과 같다.
desk_callers = localcfg.get("desk_callers", {})
DESKS = {
    "stock": ("stockdesk", desk_callers.get("stock")), "token": ("tokendesk", desk_callers.get("token")),
    "macro": ("macro-desk", desk_callers.get("macro")), "bond": ("bond-desk", desk_callers.get("bond")),
    "commodity": ("commodity-desk", desk_callers.get("commodity")), "discovery": ("d261001-discovery", desk_callers.get("discovery")),
    "fx": ("fx-desk", desk_callers.get("fx")), "property": ("property-desk", desk_callers.get("property")),
    "reit": ("reit-desk", desk_callers.get("reit")), "etf": ("etf-desk", desk_callers.get("etf")),
    "validation": ("desk-validation", desk_callers.get("validation")), "semi": ("semidesk", desk_callers.get("semi")),
}
CODE_EXT = (".py", ".sh", ".js", ".ts", ".tsx", ".json", ".tsv", ".yaml", ".yml", ".toml", ".css", ".sql", ".ipynb")
DOC_EXT = (".md", ".html", ".txt", ".csv", ".rst")
CATS = ("코드 수정", "문서·집필", "셸 실행", "파일·웹 읽기", "조율", "대화·보고")


def desk_of(dirname):
    d = dirname.lower()
    for k, (kw, _c) in DESKS.items():
        if kw in d.replace("_", "-"):
            return k
    return None


NAME_KW = (("stockdesk", "stock"), ("tokendesk", "token"), ("macrodesk", "macro"), ("macro desk", "macro"), ("bonddesk", "bond"),
           ("commoditydesk", "commodity"), ("discovery", "discovery"), ("fxdesk", "fx"), ("fx desk", "fx"),
           ("propertydesk", "property"), ("property desk", "property"), ("reitdesk", "reit"), ("etfdesk", "etf"),
           ("etf 데스크", "etf"), ("deskvalidation", "validation"), ("desk validation", "validation"), ("semidesk", "semi"))


def desk_of_name(name):
    n = (name or "").lower()
    for kw, k in NAME_KW:
        if kw in n:
            return k
    return None


def category(content):
    names, edit_kind = set(), None
    for b in content if isinstance(content, list) else []:
        if isinstance(b, dict) and b.get("type") == "tool_use":
            n = b.get("name") or ""
            names.add(n)
            if n in ("Edit", "Write", "NotebookEdit", "MultiEdit"):
                p = ((b.get("input") or {}).get("file_path") or "").lower()
                k = "코드 수정" if p.endswith(CODE_EXT) else "문서·집필"
                edit_kind = "코드 수정" if (edit_kind == "코드 수정" or k == "코드 수정") else k
    if edit_kind:
        return edit_kind
    if "Bash" in names:
        return "셸 실행"
    if names & {"Read", "Grep", "Glob", "WebFetch", "WebSearch", "LS"}:
        return "파일·웹 읽기"
    if names:
        return "조율"
    return "대화·보고"


def scan(t0, t1, pricing):
    seen = set()
    out = collections.defaultdict(lambda: [0, 0.0, {k: 0 for k in su.TYPES}])      # (desk, 날짜, 갈래) -> [호출, $, 토큰]
    for f in glob.glob(os.path.expanduser("~/.claude/projects/*/**/*.jsonl"), recursive=True):
        rel = f.split("/.claude/projects/")[1].split("/")[0]
        if "brain-runs-fanout" in rel:
            continue
        dir_desk = desk_of(rel)
        try:
            if os.path.getmtime(f) < t0.timestamp():
                continue
            fh = open(f, errors="replace")
        except OSError:
            continue
        recs = []
        with fh:
            for l in fh:
                if '"assistant"' not in l and '"agent-name"' not in l:
                    continue
                try:
                    recs.append(json.loads(l))
                except ValueError:
                    continue
        # 응답 1건(requestId)은 줄이 여러 개다(생각·글·도구 호출이 따로 찍힌다) — 도구 호출을 합쳐 갈래를 정한다.
        blocks = collections.defaultdict(list)
        for d in recs:
            if d.get("type") == "assistant":
                k = d.get("requestId") or d.get("uuid")
                c = (d.get("message") or {}).get("content")
                if isinstance(c, list):
                    blocks[k].extend(c)
        name_desk = None
        for d in recs:
            if d.get("type") == "agent-name":
                name_desk = desk_of_name(d.get("agentName")) or name_desk
                continue
            if d.get("type") != "assistant" or "/.brain_runs/fanout" in (d.get("cwd") or "") or d.get("entrypoint") == "sdk-cli":
                continue
            desk = name_desk or dir_desk       # 이름이 있으면 이름(시점별), 없으면 프로젝트 폴더
            if desk is None or not DESKS[desk][1]:
                continue
            m = d.get("message") or {}
            u = m.get("usage")
            rid = d.get("requestId") or d.get("uuid")
            key = (rid, m.get("id"))
            mod = m.get("model") or ""
            ts = sc._ts(d.get("timestamp"))
            if not u or key in seen or mod.startswith("<") or ts is None or not (t0 <= ts < t1):
                continue
            seen.add(key)
            bd = su.breakdown("claude", {"input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
                                         "cache_read_input_tokens": u.get("cache_read_input_tokens"),
                                         "cache_creation_input_tokens": u.get("cache_creation_input_tokens"),
                                         "cache_creation": u.get("cache_creation")}, mod, fanout, pricing)
            if not bd:
                continue
            a = out[(desk, ts.astimezone().date().isoformat(), category(blocks.get(rid)))]
            a[0] += 1
            a[1] += sum(v[1] for v in bd.values())
            for k in su.TYPES:
                a[2][k] += bd[k][0]
    return out


def ledger(t0, t1):
    out = collections.defaultdict(lambda: [0, 0.0, {k: 0 for k in su.TYPES}])      # (desk, 날짜, 벤더) -> ...
    by_caller = {c: k for k, (_kw, c) in DESKS.items() if c}
    import ledger_share      # 이 기기 원장 + 다른 기기가 내보낸 파일(합본, 읽기 전용)
    if True:
        for l in ledger_share.lines():
            if '"caller"' not in l:
                continue
            try:
                r = json.loads(l)
            except ValueError:
                continue
            desk = by_caller.get(r.get("caller"))
            ts = sc._ts(r.get("ts"))
            if desk is None or ts is None or not (t0 <= ts < t1) or r.get("vendor") not in ("claude", "codex"):
                continue
            t = r.get("tokens") or {}
            a = out[(desk, ts.astimezone().date().isoformat(), r["vendor"])]
            a[0] += 1
            a[1] += r.get("usd") or 0.0
            a[2]["fresh_in"] += max((t.get("input") or 0) - ((t.get("cache_read") or 0) if r["vendor"] == "codex" else 0), 0)
            a[2]["cache_read"] += t.get("cache_read") or 0
            a[2]["cache_write"] += t.get("cache_write") or 0
            a[2]["output"] += t.get("output") or 0
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", required=True, help="YYYY-MM-DD (로컬)")
    ap.add_argument("--until", help="YYYY-MM-DD (로컬, 이 날 0시 직전까지). 기본: 지금")
    ap.add_argument("--json")
    a = ap.parse_args()
    t0 = sc.parse_local(a.since + "T00:00")
    t1 = sc.parse_local(a.until + "T00:00") if a.until else datetime.datetime.now(datetime.timezone.utc)
    pricing = fanout.load_pricing()
    sh, lg = scan(t0, t1, pricing), ledger(t0, t1)
    days = max((t1 - t0).total_seconds() / 86400, 1e-9)

    def sums(d, desk, pick=lambda k: True):
        n, u, tk = 0, 0.0, {k: 0 for k in su.TYPES}
        for key, (c, usd, t) in d.items():
            if key[0] == desk and pick(key):
                n += c; u += usd
                for k in su.TYPES:
                    tk[k] += t[k]
        return n, u, tk

    rows = []
    for desk in DESKS:
        if not DESKS[desk][1]:
            continue
        sn, su_, stk = sums(sh, desk)
        cn, cu, ctk = sums(lg, desk, lambda k: k[2] == "claude")
        xn, xu, xtk = sums(lg, desk, lambda k: k[2] == "codex")
        cats = {c: round(sums(sh, desk, lambda k, c=c: k[2] == c)[1], 2) for c in CATS}
        tot_claude = su_ + cu
        rows.append({"desk": desk, "shadow_calls": sn, "shadow_usd": round(su_, 2), "shadow_tok": stk,
                     "fanout_claude_calls": cn, "fanout_claude_usd": round(cu, 2), "fanout_claude_tok": ctk,
                     "fanout_codex_calls": xn, "fanout_codex_usd": round(xu, 2), "fanout_codex_tok": xtk,
                     "shadow_share_of_claude": round(su_ / tot_claude, 3) if tot_claude else None, "by_category_usd": cats})
    daily = {}
    for (desk, day, c), (n, usd, _t) in sh.items():
        daily.setdefault(desk, {}).setdefault(day, {"shadow_usd": 0.0, "fanout_claude_usd": 0.0, "fanout_codex_usd": 0.0})["shadow_usd"] += usd
    for (desk, day, v), (n, usd, _t) in lg.items():
        daily.setdefault(desk, {}).setdefault(day, {"shadow_usd": 0.0, "fanout_claude_usd": 0.0, "fanout_codex_usd": 0.0})["fanout_%s_usd" % v] += usd
    doc = {"host": os.uname().nodename, "since": a.since, "until": a.until or "now", "days": round(days, 2),
           "tool": getattr(fanout, "TOOL_VERSION", "?"), "rows": rows, "daily": daily}
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=1)

    print("기간 %s ~ %s (%.1f일) · 정가 환산 $ · 호스트 %s" % (a.since, a.until or "지금", days, doc["host"]))
    print("%-10s %9s %9s %9s %7s | %s" % ("데스크", "직접claude", "fanoutCl", "fanoutCx", "직접%", "  ".join(CATS)))
    tot = [0.0, 0.0, 0.0]
    for r in sorted(rows, key=lambda r: -r["shadow_usd"]):
        p = "-" if r["shadow_share_of_claude"] is None else "%.0f%%" % (r["shadow_share_of_claude"] * 100)
        print("%-10s %9.1f %9.1f %9.1f %7s | %s" % (r["desk"], r["shadow_usd"], r["fanout_claude_usd"], r["fanout_codex_usd"], p,
                                                  "  ".join("%.0f" % r["by_category_usd"][c] for c in CATS)))
        tot[0] += r["shadow_usd"]; tot[1] += r["fanout_claude_usd"]; tot[2] += r["fanout_codex_usd"]
    print("%-10s %9.1f %9.1f %9.1f" % ("합계", *tot))
    print("⚠️ 정가 환산이며 청구액이 아니다. 직접 = 데스크 프로젝트 폴더의 세션(하위 작업 폴더 포함). Codex 앱 직접 사용은 못 센다.")


if __name__ == "__main__":
    main()
