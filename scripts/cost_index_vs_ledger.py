#!/usr/bin/env python3
"""비용 지수(audit r11/r19 cost_index.tsv) 대 fanout 대장 실측 — 칸별 표.

쓰는 법:  python3 cost_index_vs_ledger.py [--index <cost_index.tsv>] [--ledger <ledger.jsonl>] [--out <표.tsv>]
- 실측: 오류 없는 행의 호출당 `usd` 중앙값 (칸 = canon_model(모델)|노력 · audit joint_fit 규칙).
- 공정 비교: `caller` 가 `<주소>` 인 표준 실험 행만 따로 (같은 과제를 칸마다 반복 · 작업 크기 통제).
- 달러 환산: 지수 1.0 = K 달러. desk-core 칸들의 log(실측/지수) 중앙값(=K)으로 맞춘다.
- 배율 = 실측 ÷ (지수 × K).  1 이면 지수가 맞고, 1보다 작으면 지수가 비싸게, 크면 싸게 잡은 것.
- 제외: tool < 2.33 의 claude sonnet-5-5·haiku-5-5 행(CLI 가 금액을 부풀려 적던 시절 · 재계산 안 함) · usd 없는 행.
"""
import argparse, csv, json, math, os, statistics, sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import localcfg

HARNESS_NAME = "d260810_multivendor_audit_harness"


def find_harness(arg=None):
    """audit 하니스 폴더 — 인자 > 환경변수 AUDIT_HARNESS > 이 스크립트가 있는 볼트의 형제 > ~/Brain."""
    here = os.path.dirname(os.path.abspath(__file__))
    if arg and not os.path.isfile(os.path.join(arg, "scripts", "joint_fit.py")):
        sys.exit(f"--harness-dir {arg} 에 scripts/joint_fit.py 가 없다")
    cands = [arg, os.environ.get("AUDIT_HARNESS"),
             os.path.join(here, "..", "..", HARNESS_NAME),
             os.path.expanduser(f"~/Brain/Code/{HARNESS_NAME}")]
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "scripts", "joint_fit.py")):
            return os.path.abspath(c)
    sys.exit("audit 하니스를 못 찾았다 — --harness-dir 로 `" + HARNESS_NAME + "` 폴더를 준다")


def latest_index(harness):
    import glob
    fs = glob.glob(os.path.join(harness, "rounds", "r*", "extracted", "cost_index.tsv"))
    if not fs:
        sys.exit("하니스에 rounds/r*/extracted/cost_index.tsv 가 없다 — --index 로 준다")
    return max(fs, key=lambda f: int(os.path.basename(os.path.dirname(os.path.dirname(f)))[1:]))


def old_tool(t):
    try:
        a = [int(x) for x in str(t).split(".")[:2]]
        return a < [2, 33]
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--harness-dir", default=None, help="audit 하니스 폴더(기본: 자동 탐색 — 환경변수 AUDIT_HARNESS · 볼트 형제 · ~/Brain)")
    ap.add_argument("--index", default=None, help="cost_index.tsv (기본: 하니스의 가장 최근 회차)")
    ap.add_argument("--ledger", default=os.path.expanduser("~/.brain_runs/ledger.jsonl"))
    ap.add_argument("--out", default="-")
    ap.add_argument("--core-caller", default=localcfg.get("core_caller", ""))
    ap.add_argument("--k", type=float, default=None, help="지수 1.0 의 달러값을 직접 준다(기본: desk-core 겹침 칸 10개 이상이면 거기서 맞추고, 아니면 261009 값 0.0571)")
    a = ap.parse_args()
    harness = find_harness(a.harness_dir)
    sys.path.insert(0, os.path.join(harness, "scripts"))
    global canon_model
    from joint_fit import canon_model  # noqa: E402
    a.index = a.index or latest_index(harness)
    idx = {r["cell"]: float(r["cost_index"]) for r in csv.DictReader(open(a.index, encoding="utf-8"), delimiter="\t")}
    allv, core, vend, skipped = defaultdict(list), defaultdict(list), {}, 0
    for line in open(a.ledger, encoding="utf-8"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("error") or r.get("smoke") or r.get("usd") is None or not r.get("model"):
            continue
        if r.get("vendor") == "claude" and old_tool(r.get("tool")) and ("sonnet" in r["model"] or "haiku" in r["model"]):
            skipped += 1
            continue
        cell = f"{canon_model(r['model'])}|{r.get('effort') or 'none'}"
        vend[cell] = r.get("vendor")
        allv[cell].append(r["usd"])
        if r.get("caller") == a.core_caller:
            core[cell].append(r["usd"])
    logs = [math.log(statistics.median(core[c]) / idx[c]) for c in core if c in idx and statistics.median(core[c]) > 0]
    if a.k:
        K, ksrc = a.k, "인자"
    elif len(logs) >= 10:
        K, ksrc = math.exp(statistics.median(logs)), f"desk-core 겹침 {len(logs)}칸"
    else:
        K, ksrc = 0.0571, f"261009 값(이 대장엔 desk-core 겹침 칸이 {len(logs)}개뿐이라 못 맞춘다)"
    out = sys.stdout if a.out == "-" else open(a.out, "w", encoding="utf-8")
    out.write(f"# K(지수 1.0 = USD/회) = {K:.4f} ({ksrc}) · 제외 행(구버전 claude) {skipped} · 대장 {a.ledger}\n")
    out.write("cell\tvendor\tcost_index\tn_all\tmedian_all_usd\tn_core\tmedian_core_usd\tratio_core\tratio_all\n")
    for c in sorted(set(allv) | set(idx), key=lambda c: (vend.get(c, "~"), c)):
        i = idx.get(c)
        ma = statistics.median(allv[c]) if allv.get(c) else None
        mc = statistics.median(core[c]) if core.get(c) else None
        f = lambda x: "" if x is None else f"{x:.6g}"
        rc = mc / (i * K) if (mc and i) else None
        ra = ma / (i * K) if (ma and i) else None
        out.write("\t".join([c, vend.get(c, ""), f(i), str(len(allv.get(c, []))), f(ma), str(len(core.get(c, []))), f(mc), f(rc), f(ra)]) + "\n")


if __name__ == "__main__":
    main()
