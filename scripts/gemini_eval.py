#!/usr/bin/env python3
"""Gemini 대 1순위 비교 — 실제 문서·원장에서 뽑은 과제 20개(종류 4 × 5), 기계 채점 (270102 team-infra 지시 5번).
종류: 정리(긴 자료 읽고 정리) · 번역·다듬기 · 분류·형식 · 초안(여러 안 중 하나). 그림·화면 읽기는 fanout 이 이미지를 못 넘겨 잴 수 없다(제외).
각 과제를 **같은 레벨(-1)의 codex 1순위 칸**과 **Gemini 칸**에 한 번씩 보내 합격률·걸린 시간을 비교한다. 결과: reports/gemini_eval_<날짜>.json
사용: python3 scripts/gemini_eval.py [--level -1] [--codex-rank 1] [--gemini-rank 2]"""
import argparse, concurrent.futures as cf, json, os, pathlib, re, subprocess, sys, tempfile, time, collections

HERE = pathlib.Path(__file__).resolve().parent.parent
PROJ = pathlib.Path(os.environ.get("FANOUT_PROJECT") or pathlib.Path.home() / "Brain" / "Code" / "d260817_multivendor_cli_wiring")
FANOUT = PROJ / "src" / "fanout.py"
CH = (PROJ / "CHANGELOG.md").read_text(encoding="utf-8")
RD = (PROJ / "README.md").read_text(encoding="utf-8")


def entries():
    parts = re.split(r"\n(?=## )", CH)
    return [p for p in parts if p.startswith("## ") and re.search(r"— (2\.\d+\.\d+)", p)]


def ver(p):
    return re.search(r"— (2\.\d+\.\d+)", p).group(1)


def jload(txt):
    m = re.search(r"\[.*\]|\{.*\}", txt or "", re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except Exception:
        return None


def tasks():
    E = entries()[:12]
    T = []
    # ① 정리 — 변경기록 3건을 주고 버전별 핵심어 포함 여부로 채점
    for i in range(5):
        chunk = E[i * 2:(i * 2) + 3]
        body = "\n\n".join(c[:1500] for c in chunk)
        vers = [ver(c) for c in chunk]
        kw = {}
        for c in chunk:
            m = re.findall(r"`([^`]{3,30})`", c)
            kw[ver(c)] = m[0] if m else ver(c)
        p = (f"아래는 변경 기록 {len(chunk)}건이다. 버전마다 **한 문장**으로 핵심만 정리해 JSON 객체 하나로만 답하라. 키는 버전 번호({', '.join(vers)}), 값은 한국어 한 문장(60자 이내). "
             f"각 문장에는 그 항목에 나온 고유 이름(백틱으로 묶인 것 하나 이상)을 넣어라. JSON 외의 글은 쓰지 마라.\n\n{body}")

        def chk(txt, vers=vers, kw=kw, chunk=chunk):
            j = jload(txt)
            if not isinstance(j, dict) or set(j) != set(vers):
                return False
            for v, c in zip(vers, chunk):
                s = str(j[v])
                names = set(re.findall(r"`([^`]{3,30})`", c))
                if not s.strip() or len(s) > 90 or not any(n in s for n in names):
                    return False
            return True
        T.append(("정리", p, chk))
    # ② 번역·다듬기 — 보존해야 할 고유 토큰과 영어 여부
    srcs = []
    for line in RD.splitlines():
        if 40 < len(line) < 220 and re.search(r"`[^`]+`", line) and re.search(r"[가-힣]", line) and not line.startswith("|"):
            srcs.append(line.strip("- *>").strip())
    for s in srcs[:5]:
        toks = re.findall(r"`([^`]+)`", s)
        p = f"다음 한국어 문장을 자연스러운 영어로 번역하라. 백틱 안의 토큰은 **글자 그대로** 남겨라. 번역문 한 줄만 출력하라.\n\n{s}"

        def chk(txt, toks=toks):
            t = (txt or "").strip()
            return bool(t) and not re.search(r"[가-힣]", t) and all(k in t for k in toks) and "\n" not in t.strip()
        T.append(("번역·다듬기", p, chk))
    # ③ 분류·형식 — 오류 문장을 규칙대로 분류해 JSON 배열
    rules = [("타임아웃", ["timed out", "timeout"]), ("한도", ["quota", "rate limit", "429"]), ("샌드박스", ["operation not permitted", "sandbox"]),
             ("로그인", ["not logged in", "401"]), ("기타", [])]
    pool = [("request timed out after 600s", "타임아웃"), ("HTTP 429 too many requests", "한도"), ("sandbox_apply: Operation not permitted", "샌드박스"),
            ("Error: Not logged in", "로그인"), ("quota exceeded for this window", "한도"), ("Timeout waiting for response", "타임아웃"),
            ("segmentation fault", "기타"), ("401 unauthorized", "로그인"), ("refusing to start: sandbox could not be applied", "샌드박스"),
            ("unexpected EOF in json", "기타"), ("rate limit reached, retry later", "한도"), ("connection timed out", "타임아웃")]
    import random
    rnd = random.Random(7)
    for i in range(5):
        items = rnd.sample(pool, 8)
        lst = "\n".join(f"{k + 1}. {t}" for k, (t, _) in enumerate(items))
        p = ("오류 메시지 8개를 다음 범주 중 하나로 분류하라: 타임아웃, 한도, 샌드박스, 로그인, 기타. 규칙 — 'timed out'·'timeout' 은 타임아웃, 'quota'·'rate limit'·'429' 는 한도, "
             "'operation not permitted'·'sandbox' 는 샌드박스, 'not logged in'·'401' 은 로그인, 나머지는 기타. 번호 순서대로 범주 이름만 담은 JSON 배열 하나로 답하라(원소 8개).\n\n" + lst)

        def chk(txt, items=items):
            j = jload(txt)
            return isinstance(j, list) and [str(x).strip() for x in j] == [a for _, a in items]
        T.append(("분류·형식", p, chk))
    # ④ 초안 — 제목안 3개 + 선택, 형식 제약
    themes = ["fanout 창구가 재기동해도 도는 호출을 이어받게 된 변경", "codex 자리 대기 시간을 마감에서 빼지 않게 한 변경", "긴 프롬프트를 표준입력으로 보내 명령줄 한계를 피한 변경",
              "판 폴더를 통째로 만들고 링크를 한 번에 바꾸는 내보내기", "직원별 클로드 비용 순위를 주간으로 내는 보고"]
    for th in themes:
        p = (f"다음 변경에 대한 공지 제목 초안을 **서로 다른 3안** 내고 그중 가장 좋은 하나를 골라라. 변경: {th}.\n"
             "조건: 각 안은 한국어 12~28자, 마침표로 끝내지 않는다, 3안은 서로 다른 말로 시작한다. 출력은 JSON 객체 하나만: {\"안\": [\"...\",\"...\",\"...\"], \"선택\": 1~3 정수}")

        def chk(txt):
            j = jload(txt)
            if not isinstance(j, dict) or not isinstance(j.get("안"), list) or len(j["안"]) != 3:
                return False
            a = [str(x).strip() for x in j["안"]]
            return all(12 <= len(x) <= 28 and not x.endswith(".") for x in a) and len({x[:2] for x in a}) == 3 and j.get("선택") in (1, 2, 3)
        T.append(("초안", p, chk))
    return T


def call(prompt, vendor, level, rank, caller):
    d = pathlib.Path(tempfile.mkdtemp(prefix="gem_eval_"))
    (d / "p.txt").write_text(prompt, encoding="utf-8")
    t0 = time.time()
    r = subprocess.run([sys.executable, str(FANOUT), "--caller", caller, "--vendor", vendor, "--level", str(level), "--rank", str(rank), "--stage", "research",
                        "--write-mode", "readonly", "--no-retry", "--deadline", "420", "--prompt-file", str(d / "p.txt"), "--out", str(d / "out")],
                       capture_output=True, text=True, timeout=600)
    el = time.time() - t0
    f = d / "out" / f"{vendor}.txt"
    return (f.read_text(encoding="utf-8") if f.exists() else ""), el, r.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", default="-1"); ap.add_argument("--codex-rank", type=int, default=1); ap.add_argument("--gemini-rank", type=int, default=2)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    T = tasks()
    jobs = [(i, k, v, r) for i, _ in enumerate(T) for k, v, r in (("codex", "codex", a.codex_rank), ("gemini", "agy", a.gemini_rank))]

    def run(j):
        i, k, v, r = j
        kind, prompt, chk = T[i]
        try:
            txt, el, rc = call(prompt, v, a.level, r, "<주소>")
            ok = bool(chk(txt))
        except Exception as e:
            txt, el, ok = f"ERR {e}", 0.0, False
        return {"task": i, "kind": kind, "side": k, "ok": ok, "sec": round(el, 1), "chars": len(txt)}
    with cf.ThreadPoolExecutor(a.workers) as ex:
        rows = list(ex.map(run, jobs))
    out = {"level": a.level, "codex_rank": a.codex_rank, "gemini_rank": a.gemini_rank, "rows": rows, "by_kind": {}}
    for kind in dict.fromkeys(x[0] for x in T):
        out["by_kind"][kind] = {}
        for side in ("codex", "gemini"):
            rs = [r for r in rows if r["kind"] == kind and r["side"] == side]
            out["by_kind"][kind][side] = {"n": len(rs), "pass": sum(r["ok"] for r in rs), "pass_pct": round(100 * sum(r["ok"] for r in rs) / max(1, len(rs))),
                                          "avg_sec": round(sum(r["sec"] for r in rs) / max(1, len(rs)), 1)}
    tot = {s: [r for r in rows if r["side"] == s] for s in ("codex", "gemini")}
    out["total"] = {s: {"pass_pct": round(100 * sum(r["ok"] for r in v) / max(1, len(v))), "avg_sec": round(sum(r["sec"] for r in v) / max(1, len(v)), 1)} for s, v in tot.items()}
    p = PROJ / "reports" / f"gemini_eval_{time.strftime('%y%m%d')}.json"
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"total": out["total"], "by_kind": out["by_kind"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
