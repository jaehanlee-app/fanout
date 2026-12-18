#!/usr/bin/env python3
"""풀실험 — 예술성 프롬프트 생성 → 이미지 27장 → 블라인드 평가 243개.

설계 (사용자 지시 260819):
  1단계  3벤더 × 3회 = 프롬프트 9개 (동일 주제·동일 분량 규격)
  2단계  프롬프트당 3장 = 이미지 27장 (그록 웹, 브라우저 채널)
  3단계  27장을 출처를 숨겨 3벤더 × 3회 = 평가 243개
  4단계  집계

이 프로젝트 캐논을 그대로 지킨다:
  * 분량은 **요소 개수**로 지시한다. 글자 수를 세게 하면 grok 이 멈춘다(§7.1).
  * agy 에는 **절대경로 + 검색 금지**를 준다. 파일명만 주면 찾으러 나서다 209초를 태운다(§7.8).
  * 평가 폴더에는 **이미지만** 둔다. 하위 에이전트는 폴더에 있는 것을 스스로 읽는다(§7.7).
  * 네이티브 arm64 파이썬으로 돈다(§7.5).

**중간에 끊겨도 다시 돌리면 안 된 것만 한다** — 27회 생성은 반드시 하나쯤 실패한다.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import pathlib
import random
import re
import platform
import statistics
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import fanout    # noqa: E402
import vendors   # noqa: E402

GROK_WEB = HERE / "browser" / "grok_web.mjs"
EXP_CONFIG = HERE.parent / "config" / "experiments.json"


def load_round(round_id: str):
    """회차 정의를 기계 정본에서 읽는다.

    주제·지시문을 코드에 박지 않는 이유: 규격은 EXPERIMENT_SPEC.md 가 사람에게 설명하고
    실제 값은 config/experiments.json 하나가 갖는다. **두 곳에 적으면 반드시 어긋난다.**
    """
    cfg = json.loads(EXP_CONFIG.read_text(encoding="utf-8"))
    r = cfg["rounds"][round_id]
    return r, cfg["eval_task"]


def native_python() -> str:
    return sys.executable


def write_manifest(root: pathlib.Path, round_id: str, rd: dict, cfg: dict, stage: str,
                   extra: dict = None):
    """실행 조건을 산출물 옆에 남긴다 (Code 세칙 D — 다단계 파이프라인의 decision_log).

    **왜 필요한가**: 260819 에 우리는 P3·P5·풀실험을 돌리고도 *"어느 모델이 돌았는지"*
    를 몰랐다(§7.10). 결과 파일에는 점수만 있고 **그 점수를 만든 조건**이 없었기 때문이다.
    조건이 산출물과 함께 있지 않으면 재현도 비교도 못 한다.

    회차마다 덮어쓰지 않고 **단계별로 누적**한다 — 중간에 설정을 바꾸면 그 사실이 남아야 한다.
    """
    mf = root / "RUN_MANIFEST.json"
    log = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {"entries": []}
    log["entries"].append({
        "stage": stage,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "round_id": round_id,
        "theme": rd["theme"],
        "score_scale": rd.get("score_scale"),
        "call_defaults": cfg.get("call_defaults"),
        "run_limits": {k: v for k, v in (cfg.get("run_limits") or {}).items()
                       if not k.startswith("_")},
        "vendors_enabled": {v: (cfg.get("vendors") or {}).get(v, {}).get("enabled")
                            for v in vendors.VENDORS},
        "pricing_filled": {v: r.get("input_per_mtok") is not None
                           for v, r in (fanout.load_pricing().get("vendors") or {}).items()},
        "python": {"executable": sys.executable, "version": sys.version.split()[0],
                   "machine": platform.machine(), "translated": vendors._translated()},
        **(extra or {}),
    })
    mf.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    return mf


# ------------------------------------------------------------------ 1단계

def stage1(out: pathlib.Path, cfg, rounds: int, vendor_spec: str, rd: dict):
    """벤더마다 rounds 회씩 프롬프트를 받는다. 회차별로 병렬 호출한다."""
    out.mkdir(parents=True, exist_ok=True)
    done = out / "prompts.json"
    if done.exists():
        print("  이미 있음 — 건너뜀")
        return json.loads(done.read_text(encoding="utf-8"))

    task = rd["prompt_task"].format(theme=rd["theme"])
    picked, skipped = fanout.resolve_vendors(vendor_spec, cfg)
    prompts = []
    for r in range(1, rounds + 1):
        opts = {"model": None, "effort": None, "max_chars": None, "no_tools": True,
                "cwd": None, "proc_cwd": None, "allow_tools": False}
        res, budget = fanout.run(task, picked, opts, cfg, verify=False, retries=0)
        fanout.annotate_cost(res, fanout.load_pricing())
        fanout.report(res, budget, skipped, out / f"round{r}")
        for x in res:
            if x.get("error") or not x["text"].strip():
                print(f"  ⚠️ {x['vendor']} 회차{r} 실패: {x.get('error')}")
                continue
            body = [l.strip() for l in x["text"].strip().splitlines() if l.strip()]
            prompts.append({
                "id": f"P{len(prompts) + 1:02d}", "vendor": x["vendor"], "round": r,
                "text": body[-1].strip('"'),   # 프리앰블이 붙어도 본문은 마지막 줄이다
                "chars": len(body[-1]), "cost_usd": x.get("cost_usd"),
            })
    done.write_text(json.dumps(prompts, ensure_ascii=False, indent=2), encoding="utf-8")
    return prompts


# ------------------------------------------------------------------ 2단계

def gen_one(prompt: str, out_dir: pathlib.Path, wait: int, timeout: int):
    """이미지 한 장. 이미 성공해 있으면 다시 부르지 않는다(이어하기)."""
    res_file = out_dir / "result.json"
    if res_file.exists():
        prev = json.loads(res_file.read_text(encoding="utf-8"))
        if prev.get("images"):
            return prev, True                      # 재사용
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["node", str(GROK_WEB), "generate", "--prompt", prompt,
           "--out", str(out_dir), "--wait", str(wait)]
    try:
        subprocess.run(vendors.native_cmd(cmd), capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        pass
    if res_file.exists():
        return json.loads(res_file.read_text(encoding="utf-8")), False
    return {"error": "result.json 이 생기지 않았다", "images": []}, False


def stage2(prompts, out: pathlib.Path, cfg, per_prompt: int, wait: int):
    """프롬프트마다 per_prompt 장. 순차다 — Chrome 은 한 프로필을 한 프로세스만 쓴다."""
    out.mkdir(parents=True, exist_ok=True)
    limit = cfg["run_limits"].get("max_browser_calls_per_run", 30)
    ledger, used = [], 0
    for p in prompts:
        for k in range(1, per_prompt + 1):
            d = out / f"{p['id']}_{k}"
            res, reused = gen_one(p["text"], d, wait, cfg["run_limits"]["timeout_sec"] + 120)
            if not reused:
                used += 1
            ok = bool(res.get("images"))
            ledger.append({"prompt_id": p["id"], "vendor": p["vendor"], "take": k,
                           "ok": ok, "file": res["images"][0]["file"] if ok else None,
                           "elapsed": res.get("elapsed_sec"), "error": res.get("error"),
                           "reused": reused})
            mark = "♻️" if reused else ("✅" if ok else "❌")
            print(f"  {mark} {p['id']}_{k} ({p['vendor']}) "
                  f"{res.get('elapsed_sec', 0)}초 {'' if ok else res.get('error', '')}")
            if used >= limit:
                print(f"  ⛔ 브라우저 상한 {limit}회 도달 — 남은 것은 다시 돌리면 이어서 한다")
                (out / "ledger.json").write_text(
                    json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
                return ledger
    (out / "ledger.json").write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    return ledger


# ------------------------------------------------------------------ 3단계

def blind_pack(ledger, out: pathlib.Path, seed: int = 260819):
    """출처를 숨긴다 — 이름을 무작위로 섞어 붙이고, 대응표는 **평가 폴더 밖**에 둔다.

    평가 폴더에 이미지 말고 아무것도 두지 않는 것이 요점이다. 하위 에이전트는
    폴더에 있는 것을 스스로 읽으므로(§7.7), 프롬프트 원문이 거기 있으면 블라인드가 깨진다.
    """
    ok = [r for r in ledger if r["ok"]]
    order = list(range(len(ok)))
    random.Random(seed).shuffle(order)
    imgs = out / "images"
    imgs.mkdir(parents=True, exist_ok=True)
    mapping = []
    for new_i, src_i in enumerate(order, start=1):
        r = ok[src_i]
        name = f"IMG_{new_i:02d}.jpg"
        (imgs / name).write_bytes(pathlib.Path(r["file"]).read_bytes())
        mapping.append({"img": f"IMG_{new_i:02d}", "prompt_id": r["prompt_id"],
                        "vendor": r["vendor"], "take": r["take"]})
    (out / "mapping.json").write_text(          # ⚠️ images/ 밖이다
        json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")
    return imgs, mapping


# 점수는 소수 첫째 자리까지 받는다. R1 은 정수만 받아 7·8점에 179/243 이 몰렸다(양자화).
SCORE_RE = re.compile(r"(IMG_\d{2})\s*\|\s*(\d{1,2}(?:\.\d+)?|X|x)\s*\|\s*(.*)")


def parse_scores(text: str):
    """평가 본문에서 점수 줄만 뽑는다. 프리앰블이 붙어도 정규식이 걸러낸다."""
    out = []
    for line in text.splitlines():
        m = SCORE_RE.search(line)
        if not m:
            continue
        img, raw, why = m.group(1), m.group(2), m.group(3).strip()
        if raw.upper() == "X":
            out.append({"img": img, "score": None, "why": why})
        else:
            v = round(float(raw), 2)
            if 1 <= v <= 10:
                out.append({"img": img, "score": v, "why": why})
    return out


def stage_images(imgs: pathlib.Path) -> pathlib.Path:
    """평가용 이미지를 **짧고 공백 없는 로컬 경로**로 옮겨 놓는다.

    볼트 경로는 `~/Library/Mobile Documents/com~apple~CloudDocs/…` 라 **공백이 두 군데**
    있고 iCloud 동기화 대상이다. 260819 실측에서 agy 가 절대경로를 주고 "검색하지 마라"를
    붙였는데도 `Find command timed out` 으로 두 회차를 날렸다. 경로를 변수에서 빼 본다.
    정본 사본은 볼트에 그대로 남는다.
    """
    # ⚠️ **회차마다 다른 디렉터리를 쓴다.** 260819 아차 사고: 모든 회차가 `blind_eval`
    # 한 곳을 쓰고 "크기가 다르면 덮어쓴다"로 갱신했다. R1 과 R2 의 파일명이 같으므로
    # **크기가 우연히 같은 장이 있었다면 이전 회차 이미지가 조용히 평가됐다.**
    # 실측에선 27장 모두 크기가 달라 무사했지만 그건 운이었다.
    key = hashlib.sha1(str(imgs.resolve()).encode("utf-8")).hexdigest()[:10]
    dst = pathlib.Path(tempfile.gettempdir()) / f"blind_eval_{key}"
    dst.mkdir(parents=True, exist_ok=True)

    src = {f.name: f for f in imgs.glob("IMG_*.jpg")}
    # 원본에 없는 파일은 지운다 — 남아 있으면 평가 대상이 늘어난다.
    for old in dst.glob("*"):
        if old.name not in src:
            old.unlink()
    for name, f in sorted(src.items()):
        t = dst / name
        # 크기 비교로 넘기지 않는다. 내용으로 판정한다.
        if not t.exists() or hashlib.sha1(t.read_bytes()).digest() != \
                hashlib.sha1(f.read_bytes()).digest():
            t.write_bytes(f.read_bytes())
    return dst


def stage3(imgs: pathlib.Path, out: pathlib.Path, cfg, rounds: int, vendor_spec: str,
           rd: dict, eval_tpl: str, seed: int = 991, retries: int = 1):
    out.mkdir(parents=True, exist_ok=True)
    done = out / "ratings.json"
    if done.exists():
        print("  이미 있음 — 건너뜀")
        return json.loads(done.read_text(encoding="utf-8"))

    imgs = stage_images(imgs)
    print(f"  평가용 경로: {imgs}")
    files = sorted(imgs.glob("IMG_*.jpg"))
    picked, skipped = fanout.resolve_vendors(vendor_spec, cfg)
    # 평가는 이미지 27장을 읽으므로 오래 걸린다. 이 단계만 시간 상한을 늘린다.
    cfg_eval = copy.deepcopy(cfg)
    cfg_eval["run_limits"]["timeout_sec"] = 1200

    ratings = []
    for r in range(1, rounds + 1):
        shuffled = files[:]                       # 평가자마다 순서를 바꾼다(위치 편향 방지)
        random.Random(seed + r).shuffle(shuffled)
        paths = "\n".join(f"- {f}" for f in shuffled)
        task = eval_tpl.format(theme=rd["theme"], paths=paths, n=len(files))
        opts = {"model": None, "effort": None, "max_chars": None, "no_tools": False,
                "cwd": str(imgs), "proc_cwd": str(imgs), "allow_tools": True}
        # 평가 실패는 인자·검색 타임아웃 같은 **일시적 오류**다 — 재시도가 의미 있다.
        res, budget = fanout.run(task, picked, opts, cfg_eval, verify=False, retries=retries)
        fanout.annotate_cost(res, fanout.load_pricing())
        fanout.report(res, budget, skipped, out / f"round{r}")
        for x in res:
            if x.get("error"):
                print(f"  ⚠️ {x['vendor']} 회차{r} 실패: {x['error']}")
                continue
            got = parse_scores(x["text"])
            print(f"  {x['vendor']} 회차{r}: {len(got)}/{len(files)} 줄 파싱")
            for g in got:
                ratings.append({"rater": x["vendor"], "round": r, **g})
    done.write_text(json.dumps(ratings, ensure_ascii=False, indent=2), encoding="utf-8")
    return ratings


# ------------------------------------------------------------------ 4단계

def stage4(prompts, mapping, ratings, out: pathlib.Path, theme: str = ""):
    by_img = {m["img"]: m for m in mapping}
    pv = {p["id"]: p for p in prompts}
    valid = [r for r in ratings if r["score"] is not None and r["img"] in by_img]

    def agg(key):
        buckets = {}
        for r in valid:
            buckets.setdefault(key(r), []).append(r["score"])
        return {k: (round(statistics.mean(v), 2), len(v),
                    round(statistics.pstdev(v), 2) if len(v) > 1 else 0.0)
                for k, v in sorted(buckets.items())}

    per_img = agg(lambda r: r["img"])
    per_prompt = agg(lambda r: by_img[r["img"]]["prompt_id"])
    per_vendor = agg(lambda r: by_img[r["img"]]["vendor"])
    per_rater = agg(lambda r: r["rater"])

    # 자기 편애 — 평가자가 자기 벤더가 만든 프롬프트의 이미지에 후한가
    # ⚠️ 자기선호는 **정의가 둘이고 결론이 갈린다**(260820 발견 — 리포트 수치 검증에서).
    # 예전엔 naive 하나만 냈는데 어느 문서에도 정의가 없어, 그것을 consensus 라고
    # 부르는 오독이 실제로 났다. 라벨과 값의 출처가 달랐던 것이다.
    #   naive     : 내가 내 것 − 내가 남의 것   (평가자 같음 · **대상 다름**)
    #               → "내 것이 실제로 좋았을" 가능성과 편향을 못 가른다
    #   consensus : 내가 내 것 − 남들이 같은 것 (**대상 같음** · 평가자 다름)
    #               → 이미지 품질이 상쇄되어 **평가자 편향만** 남는다
    # 실측에서 부호까지 갈렸다(R2 claude: naive +0.14 · consensus −0.25). 둘 다 낸다.
    self_pref = {}
    for rv in sorted({r["rater"] for r in valid}):
        own = [r["score"] for r in valid if r["rater"] == rv and by_img[r["img"]]["vendor"] == rv]
        oth = [r["score"] for r in valid if r["rater"] == rv and by_img[r["img"]]["vendor"] != rv]
        peer = [r["score"] for r in valid if r["rater"] != rv and by_img[r["img"]]["vendor"] == rv]
        if own and oth and peer:
            self_pref[rv] = {
                "own_mean": round(statistics.mean(own), 2),
                "other_prompts_mean": round(statistics.mean(oth), 2),
                "peers_on_own_mean": round(statistics.mean(peer), 2),
                "naive": round(statistics.mean(own) - statistics.mean(oth), 2),
                "consensus": round(statistics.mean(own) - statistics.mean(peer), 2),
                "_정의": "naive=내가 내것−내가 남것(대상 다름) · consensus=내가 내것−남이 내것(대상 같음, 편향 측정은 이쪽)",
            }

    summary = {"theme": theme, "n_ratings": len(valid), "n_missing": len(ratings) - len(valid),
               "_조건": "실행 조건은 RUN_MANIFEST.json 을 본다 — 이 파일에는 결과만 있다.",
               "per_image": per_img, "per_prompt": per_prompt, "per_vendor": per_vendor,
               "per_rater": per_rater, "self_preference": self_pref,
               "prompt_chars": {p["id"]: p["chars"] for p in prompts}}
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description="예술성 풀실험 — 생성·평가·집계")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stage", default="all",
                    choices=["all", "1", "2", "3", "4"])
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--per-prompt", type=int, default=3)
    ap.add_argument("--vendors", default="claude,grok,agy")
    ap.add_argument("--wait", type=int, default=240)
    ap.add_argument("--round-id", default="R1", help="config/experiments.json 의 회차 id")
    a = ap.parse_args()

    root = pathlib.Path(a.out)
    root.mkdir(parents=True, exist_ok=True)
    cfg = fanout.load_config()
    rd, eval_tpl = load_round(a.round_id)
    print(f"회차 {a.round_id} · 주제: {rd['theme']}")
    print(f"  점수 척도: {rd['score_scale']}")
    t0 = time.time()

    prompts = mapping = ratings = None
    if a.stage in ("all", "1"):
        print(f"\n[1단계] 프롬프트 {a.rounds}회 × {a.vendors}")
        write_manifest(root, a.round_id, rd, cfg, "1_prompts", {"vendors": a.vendors})
        prompts = stage1(root / "01_prompts", cfg, a.rounds, a.vendors, rd)
        print(f"  → 프롬프트 {len(prompts)}개")
    else:
        f = root / "01_prompts" / "prompts.json"
        prompts = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []

    if a.stage in ("all", "2"):
        print(f"\n[2단계] 이미지 {len(prompts)}×{a.per_prompt}장 (순차)")
        write_manifest(root, a.round_id, rd, cfg, "2_images",
                       {"per_prompt": a.per_prompt, "wait_sec": a.wait})
        ledger = stage2(prompts, root / "02_images", cfg, a.per_prompt, a.wait)
        ok = sum(1 for r in ledger if r["ok"])
        print(f"  → 성공 {ok}/{len(ledger)}장")
    else:
        f = root / "02_images" / "ledger.json"
        ledger = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []

    if a.stage in ("all", "3"):
        print("\n[3단계] 블라인드 평가")
        write_manifest(root, a.round_id, rd, cfg, "3_eval", {"vendors": a.vendors})
        imgs, mapping = blind_pack(ledger, root / "03_blind")
        print(f"  → 익명화 {len(mapping)}장 · 대응표는 평가 폴더 밖")
        ratings = stage3(imgs, root / "03_blind", cfg, a.rounds, a.vendors, rd, eval_tpl)
        print(f"  → 평가 {len(ratings)}개")
    else:
        m = root / "03_blind" / "mapping.json"
        r = root / "03_blind" / "ratings.json"
        mapping = json.loads(m.read_text(encoding="utf-8")) if m.exists() else []
        ratings = json.loads(r.read_text(encoding="utf-8")) if r.exists() else []

    if a.stage in ("all", "4"):
        print("\n[4단계] 집계")
        s = stage4(prompts, mapping, ratings, root, rd["theme"])
        print(f"  유효 평가 {s['n_ratings']}개 (누락 {s['n_missing']})")
        print("\n  벤더별 평균:")
        for k, (m_, n, sd) in s["per_vendor"].items():
            print(f"    {k:<8} {m_:>5}  (n={n}, 편차 {sd})")
        print("\n  평가자 성향:")
        for k, (m_, n, sd) in s["per_rater"].items():
            print(f"    {k:<8} {m_:>5}  (n={n}, 편차 {sd})")
        print("\n  자기 편애 (자기 것 − 남의 것):")
        for k, (o, t, d) in s["self_preference"].items():
            print(f"    {k:<8} {o} vs {t}  →  {d:+}")

    print(f"\n전체 {round(time.time() - t0, 1)}초 · {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
