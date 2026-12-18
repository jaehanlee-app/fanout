#!/usr/bin/env python3
"""6단계 이미지 파이프라인 — 사람이 하던 4·5단계를 없앤다.

  ① 프롬프트 생성 지시 → ② 멀티벤더 전달 → ③ 회수
  → ④ 그록웹에 그림 생성 지시 → ⑤ 결과 회수     ← 여기가 수작업이었다
  → ⑥ 멀티벤더에게 전달·평가 요구

④⑤는 CLI 로는 안 된다 — 그록 CLI 는 텍스트만 낸다. 이미지 생성은 웹 UI 에만 있어서
브라우저 채널(`src/browser/grok_web.mjs`)로 구동한다.

⑥의 평가는 **텍스트 채널로 되돌아온다.** 벤더 CLI 에 이미지를 넣지 않고, 우리가 이미지의
사실 정보(크기·바이트·파일명)와 원래 프롬프트를 주고 "지시가 지켜졌는지" 판단을 받는다.
이미지 자체를 벤더에 올리는 것은 egress 판단이 따로 필요하므로 이 판에서는 하지 않는다.

표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import fanout  # noqa: E402
import vendors  # noqa: E402

GROK_WEB = HERE / "browser" / "grok_web.mjs"

# ① 프롬프트 생성 지시. 분량은 문단 수가 아니라 **한 줄**로 못박는다 —
#    글자 수를 세게 하지 않으면서도 형식이 고정된다(findings §7.1).
PROMPT_TASK = """너는 이미지 생성 모델에 넣을 프롬프트를 만든다.

[주제] {theme}

[규칙]
- 영어로 쓴다.
- 사람·인물을 넣지 않는다.
- 실존 작가·아티스트 이름을 넣지 않는다.
- 모델 파라미터(--ar, seed, steps 등)를 넣지 않는다.
- 설명·머리말 없이 **프롬프트 본문 한 줄만** 출력한다."""

# ⑥ 평가 요구. 이미지를 보내지 않고 지시-대비-결과의 사실만 준다.
EVAL_TASK = """이미지 생성 파이프라인의 결과를 평가한다.

[원래 주제] {theme}

[생성에 쓴 프롬프트]
{prompt}

[생성 결과 — 우리가 실제로 회수한 파일]
{facts}

[평가 요구]
1. 프롬프트가 위 주제를 충실히 옮겼는가.
2. 프롬프트가 규칙(사람 없음·작가명 없음·파라미터 없음)을 지켰는가.
3. 회수된 산출물이 이미지로서 성립하는가(크기·용량 기준).

[근거 범위] 위에 적힌 사실만으로 판단하라. 파일을 찾아 열지 마라 — 이미지 자체는
너에게 주지 않았고, 주지 않은 것을 본 척 서술하면 그 평가는 무효다.

[형식] 각 항목을 한 문단씩, 총 3문단. 판단을 흐리지 말고 통과/미통과를 분명히 적어라."""


def run_vendors(task: str, vendor_spec: str, cfg, tag: str, out_root: pathlib.Path,
                isolate: bool = True):
    """멀티벤더에 같은 과업을 걸고 결과를 회수한다. 하네스를 그대로 쓴다.

    isolate=True 면 **빈 임시 디렉터리에서** 부른다. 하위 에이전트가 작업 디렉터리의
    파일을 스스로 읽기 때문이다 — 260819 실측에서 평가 단계에 파일명만 줬는데
    claude 가 그 이미지를 찾아 열었다(캐시 읽기 34만 토큰). 우리가 주기로 한 것만
    나가게 하려면 볼 수 있는 것 자체를 없애야 한다.
    """
    picked, skipped = fanout.resolve_vendors(vendor_spec, cfg)
    if not picked:
        raise SystemExit(f"부를 수 있는 벤더가 없다 (건너뜀: {', '.join(skipped)})")
    proc_cwd = tempfile.mkdtemp(prefix="fanout_iso_") if isolate else None
    opts = {"model": None, "effort": None, "max_chars": None, "no_tools": True,
            "cwd": None, "proc_cwd": proc_cwd}
    results, budget = fanout.run(task, picked, opts, cfg, verify=False, retries=0)
    fanout.annotate_cost(results, fanout.load_pricing())
    out = out_root / tag
    fanout.report(results, budget, skipped, out)
    return results


def generate_image(prompt: str, out_dir: pathlib.Path, wait_sec: int):
    """④⑤ — 브라우저 채널로 그록 웹에서 생성하고 파일을 회수한다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["node", str(GROK_WEB), "generate", "--prompt", prompt,
           "--out", str(out_dir), "--wait", str(wait_sec)]
    # stderr 를 삼키지 않는다 — 브라우저 단계는 오래 걸리므로 진행이 안 보이면
    # 멈춘 것인지 도는 것인지 구분할 수 없다(260819에 11분을 그렇게 날렸다).
    proc = subprocess.run(vendors.native_cmd(cmd), capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)
    for line in (proc.stderr or "").splitlines():
        if line.strip():
            print(f"  {line.rstrip()}")
    res_file = out_dir / "result.json"
    if res_file.exists():
        return json.loads(res_file.read_text(encoding="utf-8"))
    return {"error": (proc.stderr or proc.stdout or "result.json 이 생기지 않았다")[:400],
            "images": []}


def main() -> int:
    p = argparse.ArgumentParser(description="프롬프트 생성 → 이미지 생성 → 평가까지 한 번에 돈다.")
    p.add_argument("--theme", required=True, help="이미지 주제 (한국어로 줘도 된다)")
    p.add_argument("--prompt-vendors", default="claude,grok,agy", help="① 프롬프트를 만들 벤더들")
    p.add_argument("--eval-vendors", default="claude,agy", help="⑥ 평가할 벤더들")
    p.add_argument("--pick", default=None, help="어느 벤더의 프롬프트를 쓸까 (기본: 첫 성공)")
    p.add_argument("--out", required=True, help="산출물 디렉터리")
    p.add_argument("--wait", type=int, default=240, help="이미지 생성 대기 상한(초)")
    args = p.parse_args()

    out_root = pathlib.Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)
    cfg = fanout.load_config()
    log = {"theme": args.theme, "steps": []}
    t0 = time.time()

    # ①②③ 프롬프트를 여러 벤더에게 받아 회수한다
    print(f"\n[1-3] 프롬프트 생성 — {args.prompt_vendors}")
    made = run_vendors(PROMPT_TASK.format(theme=args.theme),
                       args.prompt_vendors, cfg, "01_prompts", out_root)
    ok = [r for r in made if not r.get("error") and r["text"].strip()]
    if not ok:
        print("프롬프트를 하나도 못 받았다."); return 1
    chosen = next((r for r in ok if r["vendor"] == args.pick), ok[0])
    prompt = chosen["text"].strip().splitlines()[0].strip().strip('"')
    print(f"\n채택: {chosen['vendor']}\n  {prompt[:150]}")
    log["steps"].append({"stage": "prompt", "chosen": chosen["vendor"], "prompt": prompt,
                         "candidates": {r["vendor"]: r["text"].strip() for r in ok}})

    # ④⑤ 브라우저 채널로 생성·회수 (예전에 사람이 하던 구간)
    print(f"\n[4-5] 그록 웹에서 이미지 생성·회수 (상한 {args.wait}초)")
    gen = generate_image(prompt, out_root / "02_image", args.wait)
    log["steps"].append({"stage": "image", **{k: v for k, v in gen.items() if k != "prompt"}})
    if gen.get("error"):
        print(f"  ❌ {gen['error']}")
        (out_root / "pipeline.json").write_text(
            json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
        return 1
    for im in gen["images"]:
        print(f"  ✅ {im['file']}  {im['w']}x{im['h']}  {im['bytes']:,}B")

    # ⑥ 평가를 멀티벤더에 요구한다
    facts = "\n".join(
        f"- {pathlib.Path(i['file']).name} · {i['w']}x{i['h']}px · {i['bytes']:,} bytes"
        for i in gen["images"])
    print(f"\n[6] 평가 — {args.eval_vendors}")
    evals = run_vendors(EVAL_TASK.format(theme=args.theme, prompt=prompt, facts=facts),
                        args.eval_vendors, cfg, "03_eval", out_root)
    log["steps"].append({"stage": "eval",
                         "results": {r["vendor"]: r["text"].strip() for r in evals
                                     if not r.get("error")}})

    log["elapsed_sec"] = round(time.time() - t0, 1)
    (out_root / "pipeline.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n전체 {log['elapsed_sec']}초 · 기록: {out_root / 'pipeline.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
