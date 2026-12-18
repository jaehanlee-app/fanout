#!/usr/bin/env python3
"""Brain MCP 서버 — **우리 실측값을 하위 에이전트가 직접 조회**하게 한다.

## 왜 만드나

지금은 벤더 사실을 물으려면 인벤토리를 **프롬프트에 통째로 붙여야** 한다.
그런데 `grok` 은 25 KB 를 넘으면 **조용히 잘린다**(260825 실측). 즉 자료가 커질수록
질문 자체가 성립하지 않는다.

    붙이기 전: "아래는 우리 인벤토리다 [30 KB] … grok 노력 칸이 몇 개인가"
    붙인 뒤:   "grok 노력 칸이 몇 개인가"      ← 한 줄. 에이전트가 스스로 조회한다

## ⚠️ 값을 여기 베껴 적지 않는다

이 서버는 **`vendors.py` 와 `config/` 를 그때그때 읽는다.** 사본을 만들면 원본이
바뀔 때 조용히 어긋난다 — 이 프로젝트가 반복해 잡아 온 **「적힌 것과 실제가 다름」**
이 여기서 재발한다. **정본은 하나여야 한다.**

⚠️ stdout 은 프로토콜 전용이다. 진단은 stderr 로만 보낸다.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve()
ROOT = HERE.parent.parent.parent          # 프로젝트 루트
sys.path.insert(0, str(ROOT / "src"))
import vendors  # noqa: E402

CALL_LOG = os.environ.get("BRAIN_MCP_LOG")

TOOLS = [
    {
        "name": "brain_vendor_caps",
        "description": (
            "벤더 CLI 의 실측 능력을 돌려준다 — 웹 조사 가능 여부, 턴 상한 지원, "
            "쓰기 봉쇄 수단, 노력(effort) 사다리와 칸 수. "
            "벤더 능력을 물으면 추측하지 말고 반드시 이 도구를 불러라."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"vendor": {
                "type": "string",
                "description": "codex | claude | agy | grok. 비우면 넷 전부"}},
            "required": [],
        },
    },
    {
        "name": "brain_effort_slot",
        "description": (
            "노력 등급의 **자릿수**를 돌려준다(예: high → 3/5). "
            "⚠️ 칸 수는 벤더가 아니라 모델이 정한다 — 모델명을 함께 주면 정확해진다. "
            "사다리에 없으면 '모름'을 돌려준다(지어내지 않는다)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "vendor": {"type": "string"},
                "effort": {"type": "string", "description": "low|medium|high|xhigh|max"},
                "model": {"type": "string", "description": "선택. 예: gemini-3.1-pro"},
            },
            "required": ["vendor", "effort"],
        },
    },
    {
        "name": "brain_call_spec",
        "description": (
            "벤더 CLI 를 **어떻게 부르는지** 정확한 명령과 함정을 돌려준다. "
            "벤더를 직접 부르려 하기 전에 반드시 이 도구를 불러라 — "
            "인자 순서를 틀리면 플래그가 프롬프트로 삼켜지고, 그 증상은 "
            "'벤더가 죽었다'처럼 보인다."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "vendor": {"type": "string", "description": "codex | claude | agy | grok"},
                "effort": {"type": "string", "description": "선택. low|medium|high|xhigh|max"},
                "web": {"type": "boolean", "description": "선택. 웹 조사가 필요한가"},
                "mcp": {"type": "boolean", "description": "선택. MCP 도구를 붙이는가"},
            },
            "required": ["vendor"],
        },
    },
    {
        "name": "brain_search_docs",
        "description": (
            "이 프로젝트의 실측 문서(findings·inventory·VENDOR_LADDER)에서 검색어가 "
            "든 줄을 찾아 파일·줄번호와 함께 돌려준다. 함정·판정·근거를 찾을 때 쓴다."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "찾을 문자열"},
                "limit": {"type": "integer", "description": "최대 줄 수 (기본 12)"},
            },
            "required": ["query"],
        },
    },
]

SEARCH_TARGETS = [
    "findings/README.md", "inventory/README.md", "VENDOR_LADDER.md",
    "TOOL_CONTRACT.md", "NOTICES.md",
]


def _log(msg: str) -> None:
    print(f"[brain-mcp] {msg}", file=sys.stderr, flush=True)


def _send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _record(name: str, args: dict) -> None:
    if not CALL_LOG:
        return
    try:
        with open(CALL_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": time.time(), "tool": name, "args": args},
                                ensure_ascii=False) + "\n")
    except OSError as e:
        _log(f"기록 실패: {e}")


def _caps(vendor: str | None) -> str:
    names = [vendor] if vendor else ["codex", "claude", "agy", "grok"]
    out = []
    for v in names:
        if v not in vendors.WEB_SUPPORT:
            out.append(f"{v}: 모르는 벤더다 (아는 것: codex, claude, agy, grok)")
            continue
        ladder = vendors._LADDER.get(v, [])
        sb = vendors.SANDBOX_SUPPORT.get(v)
        out.append(
            f"{v}\n"
            f"  웹 조사   : {'가능' if vendors.WEB_SUPPORT[v] else '⛔ 불가'}"
            + ("  (도구는 있으나 프롬프트로 강제해야 쓴다)" if v == "agy" else "")
            + ("  (--web 필요, 없으면 조사를 거부한다)" if v == "claude" else "")
            + ("  🔴 기본 켜짐 — 끌 수 없다" if v in vendors.WEB_CANNOT_DISABLE else "")
            + "\n"
            f"  턴 상한   : {'--max-turns 있음' if vendors.TURN_SUPPORT.get(v) else '없음'}\n"
            f"  쓰기 봉쇄 : {sb or '⛔ project 모드 거절 — ' + vendors.SANDBOX_FLAG_BUT_LEAKY.get(v, '수단 없음')}\n"
            f"  노력 사다리: {' < '.join(ladder) if ladder else '없음'} ({len(ladder)}칸)"
        )
    out.append("\n⚠️ 칸 수는 모델이 정한다 — gemini-3.1-pro 는 low·high 2칸(medium 없음), "
               "claude-haiku 는 노력 플래그 자체가 없다.")
    if not vendor or vendor in vendors.WEB_CANNOT_DISABLE:
        out.append("🔴 codex 는 웹이 기본으로 켜져 있고 끌 수 없다(260828 실측). "
                   "⚠️ 보안이 아니라 통제 변수다 — 네 벤더 모두 프롬프트 전문을 이미 밖으로 보낸다. "
                   "문제는 비교·재현이다: codex 만 살아 있는 웹을 보고, 같은 질문이 날짜에 따라 달라진다.")
    return "\n".join(out)


def _call_spec(vendor: str, effort: str | None, web: bool, mcp: bool) -> str:
    """부르는 법. ⚠️ **명령은 `vendors.build_command()` 에서 파생한다** — 사본을 적으면
    코드가 바뀔 때 조용히 어긋나고, 그러면 이 도구가 **틀린 명령을 자신 있게** 준다.
    """
    if vendor not in vendors.WEB_SUPPORT:
        return f"{vendor} 는 모르는 벤더다 (아는 것: codex, claude, agy, grok)"

    out = ["## 권장 — **하네스로 부른다**", ""]
    h = [f"python3 src/fanout.py --vendor {vendor}"]
    if effort:
        h.append(f"--effort {effort}")
    if web:
        h.append("--web")
    if mcp:
        h.append("--mcp brain")
    h.append("--write-mode isolated --out DIR --prompt-file 파일")
    out += ["```bash", " ".join(h), "```", ""]
    out += ["**하네스가 아래 함정을 대신 막아 준다.** 직접 부르면 전부 직접 지켜야 한다.", ""]

    # 실제 명령 — 코드에서 파생
    try:
        cmd = vendors.build_command(vendor, "프롬프트", effort=effort,
                                    web=web, mcp="brain" if mcp else None,
                                    mcp_config_path="/경로/mcp.json" if mcp else None)
        shown = " ".join(("'" + c + "'" if " " in c else c) for c in cmd)
        out += ["## 참고 — 직접 부른다면", "", "```bash", shown, "```",
                "⚠️ 첫 항목의 경로는 **이 기기 값**이다. 다른 기기는 다를 수 있다.", ""]
    except ValueError as e:
        out += ["## ⛔ 이 조합은 **거절된다**", "", f"> {e}", ""]

    pit = vendors.PITFALLS.get(vendor) or []
    if pit:
        out += [f"## ⚠️ {vendor} 의 함정 ({len(pit)}건)", ""]
        out += [f"{i}. {t}" for i, (t, _) in enumerate(pit, 1)]
        out.append("")
    ref = vendors.refusals(vendor)
    if ref:
        out += ["## ⛔ 하네스가 거절하는 조합", ""] + [f"- {r}" for r in ref]
    return "\n".join(out)


def _search(query: str, limit: int) -> str:
    hits = []
    for rel in SEARCH_TARGETS:
        p = ROOT / rel
        if not p.exists():
            continue
        for i, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
            if query in line:
                hits.append(f"{rel}:{i}  {line.strip()[:180]}")
                if len(hits) >= limit:
                    return "\n".join(hits) + f"\n\n({limit}줄에서 끊었다 — 더 있을 수 있다)"
    return "\n".join(hits) if hits else f"'{query}' 를 찾지 못했다."


def _call(name: str, args: dict) -> dict:
    _record(name, args)
    try:
        if name == "brain_vendor_caps":
            text = _caps(args.get("vendor") or None)
        elif name == "brain_effort_slot":
            slot = vendors.effort_slot(args.get("vendor", ""), args.get("effort"),
                                       args.get("model"))
            text = slot or ("모름 — 그 조합은 우리 사다리에 없다. 지어내지 마라.")
        elif name == "brain_call_spec":
            text = _call_spec(args.get("vendor", ""), args.get("effort"),
                              bool(args.get("web")), bool(args.get("mcp")))
        elif name == "brain_search_docs":
            text = _search(args.get("query", ""), int(args.get("limit") or 12))
        else:
            return {"isError": True,
                    "content": [{"type": "text", "text": f"알 수 없는 도구: {name}"}]}
    except Exception as e:                      # 서버가 죽으면 채널이 통째로 사라진다
        _log(f"도구 오류: {type(e).__name__}: {e}")
        return {"isError": True,
                "content": [{"type": "text", "text": f"도구 오류: {type(e).__name__}: {e}"}]}
    return {"content": [{"type": "text", "text": text}]}


def main() -> int:
    _log(f"시작 — 루트 {ROOT}")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        method, rid = msg.get("method"), msg.get("id")
        if rid is None:
            continue
        if method == "initialize":
            ver = (msg.get("params") or {}).get("protocolVersion", "2025-06-18")
            _send({"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": ver, "capabilities": {"tools": {}},
                "serverInfo": {"name": "brain", "version": "1.0.0"}}})
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            p = msg.get("params") or {}
            _send({"jsonrpc": "2.0", "id": rid,
                   "result": _call(p.get("name", ""), p.get("arguments") or {})})
        elif method == "ping":
            _send({"jsonrpc": "2.0", "id": rid, "result": {}})
        else:
            _send({"jsonrpc": "2.0", "id": rid,
                   "error": {"code": -32601, "message": f"미지원: {method}"}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
