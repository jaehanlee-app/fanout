#!/usr/bin/env python3
"""MCP 서버가 **틀린 답을 내지 않는지** 검사한다.

## 왜 필요한가

🟢 260827 실측: 도구가 거짓말하면 **부른 벤더가 전부 그대로 믿는다.** 참값을 아는
모델도 그랬다. **도구는 모델의 기억을 이긴다.**

그러면 **우리 서버가 새로운 단일 실패점**이 된다 — 버그 하나에 여러 벤더가 같이 틀리고,
서로 답이 같으니 **교차검증도 통과한다.** 밖에서는 안 보인다.

## ⚠️ 순환을 피하는 것이 설계의 핵심이다

서버도 검사기도 `vendors.py` 를 보면 **둘이 사이좋게 틀린다.** 그래서 층을 나눈다.

| 층 | 무엇과 대조하나 | 순환인가 | 잡는 것 |
|---|---|---|---|
| **1 계약** | 아무것도 — **불변식**만 본다 | 아니다 | 빈 답·지어내기·누락 |
| **2 삼각** | **문서**(사람이 쓴 표) ↔ 코드 ↔ 서버 | **아니다** — 출처가 다르다 | 셋 중 하나가 어긋남 |
| **3 실물** | **벤더 CLI 에 직접 물음** | 아니다 | 우리 기록이 세상과 어긋남 |

⚠️ **1·2 층은 「우리가 적은 것끼리 맞나」만 본다.** 「세상과 맞나」는 3층뿐이고,
3층도 **CLI 가 목록을 알려주는 값만** 확인할 수 있다.
**검사기는 정답을 만들어내지 못한다 — 어긋남만 찾는다.**

    python3 scripts/mcp_check.py           # 1·2층 (벤더 호출 없음, 몇 초)
    python3 scripts/mcp_check.py --live    # + 3층 (실제 CLI 호출)
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import vendors  # noqa: E402

SERVER = ROOT / "src" / "mcp" / "brain_server.py"


def ask(tool: str, args: dict) -> str:
    """서버를 실제로 띄워 도구를 부른다. **함수 직접 호출이 아니라 프로토콜로** 묻는다.

    ⚠️ 함수를 직접 부르면 서버의 배선(스키마·직렬화·오류 처리)을 안 지나간다.
    거기가 어긋나도 못 잡는다.
    """
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": tool, "arguments": args}},
    ]
    proc = subprocess.run(
        [sys.executable, str(SERVER)],
        input="\n".join(json.dumps(m) for m in msgs) + "\n",
        capture_output=True, text=True, timeout=30)
    for line in proc.stdout.splitlines():
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if d.get("id") == 2:
            c = (d.get("result") or {}).get("content") or []
            return c[0].get("text", "") if c else ""
    raise RuntimeError(f"서버가 응답하지 않았다: {proc.stderr[-200:]}")


def main() -> int:
    bad: list[str] = []

    def need(cond, msg):
        if not cond:
            bad.append(msg)

    # ── 1층 · 계약 — 정답을 몰라도 잡을 수 있는 것 ────────────────────
    for v in ("codex", "claude", "agy", "grok"):
        t = ask("brain_vendor_caps", {"vendor": v})
        need(t.strip(), f"[1층] {v}: 답이 비었다")
        need(v in t, f"[1층] {v}: 물어본 벤더가 답에 없다")
        need("노력 사다리" in t, f"[1층] {v}: 노력 사다리 줄이 빠졌다")

    # 모르는 것에 숫자를 지어내면 안 된다
    unk = ask("brain_vendor_caps", {"vendor": "mistral"})
    need("모르는 벤더" in unk, f"[1층] 모르는 벤더에 답을 지어냈다: {unk[:60]}")
    slot = ask("brain_effort_slot", {"vendor": "agy", "effort": "medium",
                                     "model": "gemini-3.1-pro"})
    need("모름" in slot, f"[1층] 없는 칸(gemini-3.1-pro medium)에 값을 지어냈다: {slot[:40]}")
    need("모름" in ask("brain_effort_slot", {"vendor": "codex", "effort": "ultra"}),
         "[1층] ultra 는 노력 값이 아닌데 자릿수를 냈다")

    # ── 2층 · 삼각 대조 — 문서 ↔ 코드 ↔ 서버 ─────────────────────────
    # ⚠️ 문서의 표는 **사람이 손으로** 적고 코드는 기계가 쓴다. 출처가 다르므로
    #    셋을 맞대면 순환이 아니다.
    ladder_doc = (ROOT / "VENDOR_LADDER.md").read_text(errors="ignore")
    for v, rungs in vendors._LADDER.items():
        n = len(rungs)
        srv = ask("brain_vendor_caps", {"vendor": v})
        m = re.search(r"노력 사다리:.*?\((\d+)칸\)", srv)
        need(m, f"[2층] {v}: 서버 답에서 칸 수를 못 읽었다")
        if m:
            need(int(m.group(1)) == n,
                 f"[2층] {v}: 서버 {m.group(1)}칸 ≠ 코드 {n}칸")
        if "high" in rungs:
            slot_txt = ask("brain_effort_slot", {"vendor": v, "effort": "high"})
            expect = f"{rungs.index('high') + 1}/{n}"
            need(expect in slot_txt,
                 f"[2층] {v}: 서버 자릿수 '{slot_txt}' 에 {expect} 가 없다")
            # 문서에도 같은 자릿수가 있어야 한다 (세 번째 꼭짓점)
            need(expect in ladder_doc,
                 f"[2층] {v}: 자릿수 {expect} 가 **문서**에 없다 — 셋 중 하나가 어긋났다")

    # brain_call_spec — **명령이 코드에서 파생되는지**, **함정이 문서에 근거가 있는지**
    # ⚠️ 이 도구가 틀리면 남이 벤더를 잘못 부르고 "벤더가 죽었다"고 오판한다
    #    (260825 <주소> 실사례). 그래서 세 방향으로 본다.
    docs_all = "".join(
        (ROOT / f).read_text(errors="ignore")
        # ⚠️ **문서만 본다 — `src/vendors.py` 는 안 본다.** 그 파일이 PITFALLS 를
        #    정의하므로, 거기서 앵커를 찾으면 자기가 자기를 검사하는 순환이 된다.
        for f in ("findings/README.md", "VENDOR_LADDER.md", "inventory/README.md",
                  "src/mcp/README.md", "TOOL_CONTRACT.md", "PROJECT_PLAYBOOK.md")
        if (ROOT / f).exists())
    for v in ("codex", "claude", "agy", "grok"):
        spec = ask("brain_call_spec", {"vendor": v})
        need("하네스로 부른다" in spec, f"[1층] call_spec({v}): 하네스를 먼저 권하지 않는다")
        need(f"--vendor {v}" in spec, f"[1층] call_spec({v}): 하네스 명령이 없다")
        # 코드가 거절하는 조합이 답에도 나와야 한다
        for r in vendors.refusals(v):
            key = r.split("`")[1]
            need(key in spec, f"[2층] call_spec({v}): 거절 조합 {key} 가 답에 없다")
        # ⚠️ 손으로 적은 함정 목록이 **문서에 근거가 있는지** — 낡으면 잡힌다
        for text, anchor in vendors.PITFALLS.get(v, []):
            need(anchor in docs_all,
                 f"[2층] {v} 함정 앵커 '{anchor}' 가 문서에 없다 — 목록이 낡았거나 문서가 바뀌었다")
            need(text in spec, f"[1층] call_spec({v}): 함정 '{text[:24]}…' 가 답에 없다")

    # 명령이 build_command 와 실제로 같은가 (사본이 아닌지)
    spec_g = ask("brain_call_spec", {"vendor": "grok", "mcp": True})
    need("--trust" in spec_g, "[2층] call_spec: grok MCP 에 --trust 가 빠졌다")
    spec_c = ask("brain_call_spec", {"vendor": "codex", "mcp": True})
    need("--approve-for-me" in spec_c, "[2층] call_spec: codex MCP 에 --approve-for-me 가 빠졌다")

    # 웹 가부도 세 꼭짓점 대조
    for v, ok in vendors.WEB_SUPPORT.items():
        srv = ask("brain_vendor_caps", {"vendor": v})
        said_no = "⛔ 불가" in srv
        need(said_no == (not ok), f"[2층] {v}: 서버 웹 가부가 코드와 다르다")
    # 🔴 260828 — 「켤 수 있나」보다 **「끌 수 있나」**가 반출 규약에 걸린다.
    # 서버가 그 사실을 빠뜨리면 에이전트는 codex 에 아무거나 넣는다.
    for v in vendors.WEB_CANNOT_DISABLE:
        txt = ask("brain_vendor_caps", {"vendor": v})
        need("끌 수 없" in txt, f"[2층] {v}: 서버가 '웹을 끌 수 없다'를 안 알린다")
        # ⚠️ 260828 재작성 — 전에는 "반출" 을 요구했다. **보안 위계를 만드는 오해**였다
        # (네 벤더 모두 프롬프트 전문을 이미 밖으로 보낸다). 지금 요구하는 것은
        # **통제 변수라는 설명**이다 — 비교·재현에서 실제로 걸리는 지점.
        need("통제 변수" in txt or "재현" in txt,
             f"[2층] {v}: 서버가 '웹을 못 끈다'의 이유(통제 변수)를 안 밝힌다")
        need("반출" not in txt, f"[2층] {v}: 서버가 아직 반출 프레이밍을 쓴다 — 오해를 부른다")
    # 거절하는 벤더는 **사유**까지 답해야 한다 — 「안 된다」만 주면 왜인지 못 묻는다
    for v, why in vendors.SANDBOX_FLAG_BUT_LEAKY.items():
        txt = ask("brain_vendor_caps", {"vendor": v})
        need("거절" in txt and why[:12] in txt,
             f"[2층] {v}: 서버가 봉쇄 거절 사유를 안 밝힌다")

    # ── 3층 · 실물 — 벤더 CLI 에 직접 묻는다 (--live) ─────────────────
    live_ran = False
    if "--live" in sys.argv:
        # codex 는 잘못된 노력 값에 **지원 목록을 오류로 알려준다.** 그것과 대조한다.
        # ⚠️ **벤더가 안 뜨는 것은 검사 실패가 아니다.** 한도 소진·네트워크 문제는
        #    「우리 기록이 틀렸다」와 다르다. 예외로 죽지 말고 **건너뛰었다고 알린다** —
        #    검사기가 죽으면 앞 층 결과까지 못 본다(260827 실측: 실제로 그랬다).
        exe = vendors.binary("codex")
        blob = ""
        try:
            pr = subprocess.run([exe, "exec", "--json", "--skip-git-repo-check",
                                 "-c", "model_reasoning_effort=__bogus__", "ok"],
                                capture_output=True, text=True, timeout=120,
                                stdin=subprocess.DEVNULL)
            blob = (pr.stdout or "") + (pr.stderr or "")
        except (subprocess.TimeoutExpired, OSError) as e:
            print(f"  ⏭️ [3층] codex 를 부르지 못했다({type(e).__name__}) — 건너뜀")
        m = re.search(r"Supported values are: ([^\"\\\\]+)", blob)
        if not m:
            print("  ⏭️ [3층] codex 가 지원 목록을 안 알려줬다(한도 소진 등) — 건너뜀")
        else:
            live_ran = True
            live = {x.strip(" '.") for x in m.group(1).split(",")}
            ours = set(vendors._LADDER["codex"])
            missing = ours - live
            need(not missing,
                 f"[3층] 🔴 **우리 기록이 세상과 다르다** — 코드에 있는 {missing} 를 "
                 f"codex 가 안 받는다. 실물: {sorted(live)}")
            extra = live - ours - {"none", "minimal"}
            if extra:
                print(f"  ℹ️ [3층] codex 가 받는데 우리 사다리에 없는 값: {sorted(extra)}")

    if bad:
        print(f"MCP 서버 검사 실패 {len(bad)}건 🔴")
        for b in bad:
            print("  ✗", b)
        return 1
    # ⚠️ **돌지 않은 층을 「통과」라고 찍지 않는다.** 라벨과 실제가 다른 것이
    #    이 프로젝트가 계속 잡는 결함이고, 첫 판이 정확히 그랬다(260827).
    if live_ran:
        live = " · 3층 실물"
    elif "--live" in sys.argv:
        live = " · 3층 ⏭️ **건너뜀**(벤더를 못 불렀다 — 통과가 아니다)"
    else:
        live = ""
    print(f"MCP 서버 검사 통과 ✅ (1층 계약 · 2층 삼각{live})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
