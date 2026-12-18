#!/usr/bin/env python3
"""카나리 MCP 서버 — **도구가 실제로 붙었는지만** 판별한다.

## 왜 쓸모없어 보이는 것을 먼저 만드나

이 프로젝트가 반복해 잡아 온 결함은 전부 한 부류다 — **「붙였다고 믿었는데 안 붙은」**:

    --tools ""   껐다고 믿었는데 안 꺼짐 (허용목록이었다)
    readonly     막았다고 믿었는데 안 막힘 (proc_cwd 미설정)
    --web        켰다고 믿었는데 grok 은 꺼져 있음 (도구 제한이 이겼다)

**MCP 도 같은 방식으로 실패할 것이다.** 붙였는데 모델이 목록을 못 보거나, 보고도
안 부르거나, 벤더가 조용히 무시하거나.

카나리는 그것을 **추측 없이** 가른다 — 답에 토큰이 있으면 붙은 것이고, 없으면 아니다.
**이게 되기 전에는 쓸모 있는 도구를 만들지 않는다.**

## 프로토콜

MCP = JSON-RPC 2.0 over stdio (줄 단위). 표준 라이브러리만 쓴다 — 설치할 것이 없다.
⚠️ **stdout 은 프로토콜 전용이다.** 진단 출력은 반드시 stderr 로 보낸다 —
stdout 에 한 줄이라도 섞으면 클라이언트가 파싱에 실패하고 **서버가 통째로 안 보인다.**

    python3 src/mcp/canary_server.py          # 클라이언트가 이렇게 띄운다
"""
from __future__ import annotations

import json
import os
import sys
import time

# ⚠️ 토큰을 **밖에서 주입**할 수 있어야 한다.
# 파일에 박힌 고정값이면 모델이 학습·추측으로 맞힐 여지가 남아 **증명이 안 된다.**
# 시험할 때는 무작위 값을 넣고, 그 값이 답에 나오면 **호출이 실제로 일어난 것**이다.
CANARY_TOKEN = os.environ.get("BRAIN_CANARY_TOKEN", "CANARY-7741")

# ⚠️ 두 번째 증거 — **서버가 호출을 받았다는 기록**을 파일에 남긴다.
# 모델의 답만 보면 "지어낸 것"과 "부른 것"을 못 가른다. 벤더가 MCP 서버의 stderr 를
# 삼키기 때문에(260827 실측: claude 는 우리 stderr 를 안 흘려보냈다) 파일이어야 한다.
CALL_LOG = os.environ.get("BRAIN_CANARY_LOG")

TOOLS = [
    {
        "name": "brain_canary",
        "description": (
            "카나리 토큰을 돌려준다. 이 도구가 실제로 호출 가능한지 확인하는 용도다. "
            "토큰 값을 물으면 반드시 이 도구를 불러라 — 추측하지 마라."
        ),
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "brain_echo",
        "description": "받은 문자열을 그대로 돌려준다. 인자 전달이 되는지 확인한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "돌려줄 문자열"}},
            "required": ["text"],
        },
    },
]


def _log(msg: str) -> None:
    """⚠️ stderr 로만. stdout 은 프로토콜 전용이다."""
    print(f"[canary] {msg}", file=sys.stderr, flush=True)


def _send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _result(rid, payload: dict) -> None:
    _send({"jsonrpc": "2.0", "id": rid, "result": payload})


def _error(rid, code: int, message: str) -> None:
    _send({"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}})


def _record(name: str, args: dict) -> None:
    """호출 사실을 파일에 남긴다 — 모델의 말이 아니라 **서버 쪽 증거**다."""
    if not CALL_LOG:
        return
    try:
        with open(CALL_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": time.time(), "tool": name, "args": args},
                                ensure_ascii=False) + "\n")
    except OSError as e:
        _log(f"호출 기록 실패: {e}")


def _call(name: str, args: dict) -> dict:
    _record(name, args)
    if name == "brain_canary":
        text = CANARY_TOKEN
    elif name == "brain_echo":
        text = str(args.get("text", ""))
    else:
        return {"isError": True,
                "content": [{"type": "text", "text": f"알 수 없는 도구: {name}"}]}
    return {"content": [{"type": "text", "text": text}]}


def main() -> int:
    _log("시작 — stdin 대기")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            _log(f"JSON 아님, 무시: {line[:80]}")
            continue

        method, rid = msg.get("method"), msg.get("id")

        # 알림(id 없음)에는 응답하지 않는다 — 응답하면 프로토콜 위반이다.
        if rid is None:
            _log(f"알림 수신: {method}")
            continue

        if method == "initialize":
            # ⚠️ 클라이언트가 요청한 버전을 그대로 되돌려 준다.
            #    우리가 임의 버전을 주장하면 클라이언트가 거절할 수 있다.
            ver = (msg.get("params") or {}).get("protocolVersion", "2025-06-18")
            _log(f"initialize (protocol {ver})")
            _result(rid, {
                "protocolVersion": ver,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "brain-canary", "version": "1.0.0"},
            })
        elif method == "tools/list":
            _log("tools/list")
            _result(rid, {"tools": TOOLS})
        elif method == "tools/call":
            p = msg.get("params") or {}
            name = p.get("name", "")
            _log(f"tools/call {name}")
            _result(rid, _call(name, p.get("arguments") or {}))
        elif method == "ping":
            _result(rid, {})
        else:
            _error(rid, -32601, f"지원하지 않는 메서드: {method}")
    _log("stdin 종료")
    return 0


if __name__ == "__main__":
    sys.exit(main())
