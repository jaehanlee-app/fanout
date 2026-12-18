#!/usr/bin/env python3
"""MCP 쪽지(`mcp.json`)를 **그 기기에 맞게** 만든다.

## 왜 필요한가

쪽지에는 「이 프로그램을 실행해라」는 **절대 경로**가 들어간다. 손으로 박으면
**기기가 바뀔 때 조용히 틀린다** — `grok` 경로를 박아 두었다가 brew 설치 기기에서
0.0초에 죽은 것과 **같은 부류**다(260825).

그래서 두 값을 **묻지 않고 알아낸다**:

| 값 | 어디서 |
|---|---|
| 파이썬 | **`sys.executable`** — 지금 이 코드를 돌리고 있는 바로 그 인터프리터 |
| 서버 | **`__file__`** — 자기 위치 기준 |

> ⚠️ **`sys.executable` 이 중요한 이유**: `mbp` 의 PATH 에는 **아나콘다 python3
> (3.9.12 x86_64)** 가 먼저 잡힌다. 그것으로 돌면 Rosetta 번역이라 **브라우저 채널이
> 18배 느려진 실측**이 있다(`_meta/resources/mbp.md`). `sys.executable` 은
> **실제로 도는 것**이라 그 함정에 빠질 수가 없다 — 이름을 믿지 않고 실물을 쓴다.

## 쓰는 법

    python3 src/mcp/make_config.py > /tmp/mcp.json          # brain 서버 (기본)
    python3 src/mcp/make_config.py --server canary > /tmp/c.json
    python3 src/mcp/make_config.py --env BRAIN_MCP_LOG=/tmp/calls.jsonl

    # 그대로 이어 붙이기
    claude -p --mcp-config <(python3 src/mcp/make_config.py) --strict-mcp-config \\
      --allowedTools "mcp__brain__brain_vendor_caps" --output-format json "질문" < /dev/null

⚠️ **`--strict-mcp-config` 를 함께 준다** — 안 주면 사용자 전역 설정의 서버까지 딸려 와
**무엇이 붙었는지 모르게 된다.**
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent

SERVERS = {
    "brain": ("brain", HERE / "brain_server.py"),
    "canary": ("brain", HERE / "canary_server.py"),   # 이름을 같게 둬 도구 접두가 안 바뀐다
}


def build(server: str, env: dict[str, str]) -> dict:
    if server not in SERVERS:
        raise SystemExit(f"모르는 서버: {server} (아는 것: {', '.join(SERVERS)})")
    name, path = SERVERS[server]
    if not path.exists():
        raise SystemExit(f"서버 파일이 없다: {path}")
    entry: dict = {
        # ⚠️ 이름('python3')이 아니라 **실물**을 쓴다.
        "command": sys.executable,
        "args": [str(path)],
    }
    if env:
        entry["env"] = env
    return {"mcpServers": {name: entry}}


def main() -> int:
    p = argparse.ArgumentParser(
        description="이 기기에 맞는 MCP 쪽지를 표준출력으로 낸다.",
        epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--server", default="brain", choices=sorted(SERVERS),
                   help="brain=실측값 조회 · canary=붙었는지만 판별")
    p.add_argument("--env", action="append", default=[], metavar="K=V",
                   help="서버에 넘길 환경변수 (여러 번 가능)")
    a = p.parse_args()

    env = {}
    for item in a.env:
        if "=" not in item:
            raise SystemExit(f"--env 는 K=V 형식이다: {item}")
        k, v = item.split("=", 1)
        env[k] = v

    json.dump(build(a.server, env), sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


def _self_test() -> None:
    """⚠️ 기기 종속 값을 **박지 않았는지** 구조로 확인한다."""
    import inspect
    src = inspect.getsource(build)
    assert "sys.executable" in src, "파이썬 경로를 박고 있다 — 기기가 바뀌면 틀린다"
    assert "/opt/homebrew" not in src and "/Users/" not in src, \
        "절대 경로가 박혔다"
    cfg = build("brain", {})
    e = cfg["mcpServers"]["brain"]
    assert e["command"] == sys.executable
    assert e["args"][0].endswith("brain_server.py")
    assert pathlib.Path(e["args"][0]).exists(), "서버 파일이 실제로 있어야 한다"
    assert "env" not in e, "env 를 안 줬는데 붙었다"
    assert build("brain", {"A": "1"})["mcpServers"]["brain"]["env"] == {"A": "1"}
    print(f"make_config 자체 테스트 통과 ✅ (6개 단언 · {sys.executable})")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _self_test()
    else:
        sys.exit(main())
