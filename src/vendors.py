#!/usr/bin/env python3
"""벤더 4종의 호출 명령을 조립한다 — 인자 순서 함정을 한 곳에 가둔다.

왜 별도 모듈인가: `agy`와 `grok`의 `-p`는 **바로 다음 토큰을 프롬프트로 삼는다**.
플래그를 그 자리에 두면 플래그 문자열 자체가 질문이 된다(inventory §1.1). 이 규칙을
호출부마다 되풀이하면 언젠가 한 곳이 틀린다. 그래서 조립을 여기서만 한다.

표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import os
import tempfile
import pathlib
import re
import platform
import shutil
import sys
import subprocess

VENDORS = ("codex", "claude", "agy", "grok", "mimo")

# 공통분모 노력 등급 — **넷 다 이 이름의 플래그를 받는다**는 뜻이다.
# ⚠️ **등가가 아니다**(260821 정정). 벤더마다 칸 수가 다르므로(codex 6 · claude 5 ·
# grok 4 · agy 2~3) 같은 `high` 가 agy·gemini-3.7-flash 에서는 천장(3/3), codex 에서는
# 중간(3/5)이다. ⚠️ 칸 수는 **모델**이 정한다 — agy·gemini-3.1-pro 는 low·high 2칸으로
# medium 이 없고, claude·Haiku 4.5 는 노력 플래그 자체를 안 받는다(--effort none).
# ⚠️ `ultra` 는 노력 값이 아니다(260824) — Sol Ultra 는 멀티에이전트 병렬 실행 모드다.
# 이 목록으로 "같은 조건에서 비교했다"고 말하면 안 된다 — VENDOR_LADDER §2.
# 넷에 같은 노력을 걸어 비교하려면 이 셋 안에서 해야 한다(inventory §4).
COMMON_EFFORTS = ("low", "medium", "high")

# grok 도구를 사실상 끄기 위한 **최소 허용목록**. 값은 "무해한 유효 도구 하나"면 된다.
# ⚠️ 이 이름이 벤더에서 사라지면 무효값이 되어 **조용히 모든 도구가 열린다.**
# 자체 테스트는 "비어 있지 않은가"만 보므로 그 실패는 못 잡는다 — 인벤토리 갱신 때
# 카나리 실험(findings §7.14)을 한 번 돌려 실제 차단을 확인하라.
GROK_MINIMAL_TOOL = "TodoWrite"

# 🔴 **260828 — `grok` 은 큰 프롬프트를 「파일로 떨구고 되읽어」 처리한다.**
# **되읽으려면 파일 읽기 도구가 필요하다.** 그런데 `no_tools` 가 도구를 `TodoWrite`
# 하나로 묶어 **그 수단을 우리가 없앴다.** 그래서 `readonly` 로 부르면 뒷부분이
# 조용히 사라진다 — 우리 실측(43 KB, 표식 5개):
#
#   --write-mode isolated (도구 살아있음)  5/5 🟢
#   --write-mode readonly (도구 묶임)      3/5 🔴   ← 기본값이다
#
# `<주소>` 가 변수를 하나씩 지워 `--tools TodoWrite` 를 범인으로 특정했고
# (72 KB: 직접 5/5 · `--tools TodoWrite` 0/5 · 하네스 readonly 2/5), 우리가 독립 재현했다.
#
# **고침: 오프로드가 시작되는 크기를 넘으면 도구 제한을 풀어 준다.**
# ⚠️ 이름을 골라 허용하지 않는다 — 읽기 도구 이름을 **추측하면 조용히 틀린다.**
#    제한을 통째로 빼면 벤더 기본값이 살아나므로 확실하다.
# ⚠️ **안전 근거**: `readonly` 는 **빈 임시 폴더**에서 돌고 grok 샌드박스는 `--cwd`
#    밖을 막는다 — 도구를 풀어도 볼트에 닿지 않는다. `--web` 이 `no_tools` 를 이기게
#    한 260827 수정과 **같은 형태·같은 근거**다.
# ⚠️ **대가**: 도구가 살면 토큰이 는다(260820 실측 9,111 → 28,321). 그래서
#    **큰 프롬프트일 때만** 푼다 — 작은 프롬프트는 지금대로 묶여 절감을 유지한다.
GROK_OFFLOAD_KB = 25

# ⚠️ **벤더마다 쓰기를 막는 수단이 다르고, 아예 없는 벤더도 있다**(260821 `--help` 실측).
#   codex  : `--sandbox read-only|workspace-write|danger-full-access` — **진짜 샌드박스**
#   agy    : `--sandbox`(terminal restrictions) + `--add-dir`
#   claude : `--add-dir`(도구 접근 허용 디렉터리) — 샌드박스 플래그 없음
#   grok   : **없다.** `--cwd` 와 도구 목록뿐이다
# 그래서 `project` 모드는 grok 에서 **보장할 수 없고** build_command 가 거절한다.
# "막았다고 믿었는데 안 막혀 있던" 사고를 두 번 겪었다(`--tools ""` · `readonly`).
# 보장 못 하는 것을 보장하는 척하지 않는다.
# 웹 조사를 할 수 있나. ⚠️ **도구가 있다 ≠ 쓴다** — agy 는 도구를 가진 채로 기억에서
# 2024년 자료를 답한 적이 있다(260821). 프롬프트로도 강제해야 한다.
#
# 🔴 **260828 정정: codex 는 웹을 한다.**
# ⚠️ **우리가 그때 틀렸는지 codex 가 바뀌었는지는 못 가린다.** 260821 기록은
# `--search` 가 `unexpected argument` 였고 브라우저 플러그인으로 새다 실패했다고
# 적는데, 오늘(0.149.0-alpha.4)은 **네이티브 web_search 가 뜬다.** 구버전 codex 가
# 없어 재현할 수 없다 — **버전을 안 적어 둔 대가다.** 그래서 아래에 버전을 박는다.
# `codex-cli 0.149.0-alpha.4` 실측 — `web search: https://example.com` 이벤트가 뜨고
# 「Example Domain」을 정확히 가져왔다. ⚠️ **켜는 플래그가 따로 없다 — 기본으로 켜져 있다.**
WEB_SUPPORT = {"codex": True, "claude": True, "agy": True, "grok": True, "mimo": True}  # mimo: 검색 없음 · curl 페치만(261005)

# 🔴 **웹을 끌 수 있나.** codex 만 「끌 수 없다」 — 이게 새 함정이다(260828).
#   `-c tools.web_search=false` : `--strict-config` 가 **필드로 인정**하는데(오타
#       `tools.websearch` 는 거부된다) **효과가 없다.** 껐다고 믿게 만드는 쪽이 더 나쁘다.
#   `--disable web_search`      : **3회 중 2회 무시**됐다(`--strict-config` 동반해도).
# ⚠️ 반출 규약(NOTICES §2)에 직결된다 — **codex 에 넣는 입력은 웹으로 나갈 수 있다고 보라.**
WEB_CANNOT_DISABLE = {"codex"}

# 턴 상한을 받는가. ⚠️ **`grok` 하나뿐이다**(260825 실측 — 넷의 --help 전수 확인).
# 근거(<주소> 260825): grok 이 `--max-turns 80` 에서 도구 이벤트 130건을 쓰고
# **산출 없이 잘렸고**, 400 으로 올리자 21.7 KB 완주했다. 그 값이 우리 배선에 자리가
# 없어서 아무도 못 넘겼다.
# ⚠️ 다른 벤더에 주면 명령을 오염시키지 않고, **무시 사실을 호출부가 알린다**(조용히 삼키지 않는다).
TURN_SUPPORT = {"grok": True, "codex": False, "claude": False, "agy": False, "mimo": False}

# ── MCP 채널(③) ────────────────────────────────────────────────────────────
# ⚠️ **넷 다 되는데 방법이 전부 다르다**(260827 실측). 그 차이를 여기 가둔다 —
# 이 프로젝트가 하는 일이 정확히 그것이다.
#
#   claude : --mcp-config <파일> + --strict-mcp-config + --allowedTools <도구들>
#   codex  : -c mcp_servers.<이름>.… + **--approve-for-me**
#   grok   : 작업 폴더에 .mcp.json + **--trust**          ← 신뢰가 없으면 조용히 안 붙는다
#   agy    : **플러그인 설치**(전역) — 호출별 주입이 없다
#
# ⚠️ **`agy` 만 전역 상태를 바꾼다** — 거절하지 않고 **하네스가 반드시 되돌린다**(260828).
# 🔴 **260828: `agy` 가 열렸다.** `agy mcp add/remove/list` 서브커맨드가 있다
# (1.1.22 `agy mcp --help`). 전에 「전역 플러그인 설치뿐」이라고 적은 것은
# **플러그인 경로만 보고 `mcp` 서브커맨드를 못 본 것**이다. 카나리로 확인했다 —
# `agy mcp add` 뒤 토큰이 돌아왔고, `agy mcp remove` 뒤 `No MCP servers configured.`
# 로 정확히 원복됐다.
#
# ⚠️ **그래도 전역이다** — `--scope` 같은 것이 없다. 그래서 하네스가 **반드시
# 되돌린다**(try/finally). 되돌릴 곳이 **둘**이라는 260827 관찰도 그대로 유효하다:
#   ① `agy mcp remove <이름>`
#   ② `~/.gemini/antigravity-cli/mcp/<이름>/` — 도구 스키마 캐시가 남는다
MCP_SUPPORT = {"claude": "config", "mimo": "config", "codex": "override",
               "grok": "cwdfile", "agy": "subcommand"}

# 호출별 주입이 안 되는 벤더 — 전역 설치가 필요하다. **260828 부로 빈 집합이다.**
MCP_NEEDS_INSTALL: set[str] = set()

# agy 전역 등록에 쓸 이름. ⚠️ **`brain` 을 쓰지 마라.**
# `~/.gemini/antigravity-cli/brain/` 은 **프로젝트(볼트) 대화 이력**이고 우리 볼트
# 이름이 `Brain` 이라 이름이 겹친다. 260828 에 잔여물을 지우려다 **169개 대화 이력
# 폴더를 지울 뻔했다** — 지우기 전에 들여다봐서 막았다. 이름을 갈라 두면 그 사고가
# 구조적으로 불가능해진다.
AGY_MCP_NAME = "brainfanout"
AGY_MCP_CACHE = "~/.gemini/antigravity-cli/mcp/{name}"

# 우리가 제공하는 서버. **도구 이름을 함께 적는 이유**: claude 는 허용목록을 요구하는데,
# 서버에 물어보려면 서버를 먼저 띄워야 해서 닭-달걀이 된다. 여기 적어 두고 자체 테스트가
# 서버 실물과 대조한다(라벨과 실제가 어긋나는 것을 막는다).
MCP_SERVERS = {
    "browser": ("browser_server.py", ["browser_open", "browser_links", "browser_click", "browser_fill", "browser_screenshot"]),
    "brain": ("brain_server.py",
              ["brain_vendor_caps", "brain_effort_slot", "brain_call_spec",
               "brain_search_docs"]),
    "canary": ("canary_server.py", ["brain_canary", "brain_echo"]),
    # 고의 고장 — 실험 전용. BRAIN_FAULT 로 종류를 고른다(src/mcp/faulty_server.py).
    "faulty": ("faulty_server.py", ["brain_effort_slots"]),
}


# 벤더별 **함정** — 다른 팀이 실제로 밟은 것만 적는다.
# ⚠️ 각 항목에 **문서 앵커**를 붙인다. `scripts/mcp_check.py` 가 그 문자열이 실제로
#    문서에 있는지 대조한다 — 손으로 적은 목록이 조용히 낡는 것을 막는다.
PITFALLS = {
    "grok": [
        ("`-p` 는 **마지막**에 둔다 — 뒤에 플래그를 두면 프롬프트로 삼킨다",
         "인자 순서: `-p` 는 마지막에 둔다"),
        ("`--tools` 는 **허용목록**이다(제거목록 아님). 빈 값은 도구를 못 끈다",
         "`--tools` 는 허용목록이다"),
        ("프롬프트가 크면 **파일로 오프로드되고 모델이 되읽는다** — **되읽기에 파일 읽기 "
         "도구가 필요하다.** 도구를 묶으면(`--tools TodoWrite`) 25 KB 부근부터 조용히 샌다. "
         "하네스는 큰 프롬프트에서 제한을 자동 해제한다(2.3.0). 도구가 살아 있으면 200 KB 전수 주사 확인",
         "프롬프트가 크면 파일로 오프로드되고 모델이 되읽는다"),
        ("MCP 를 붙이려면 **`--trust`** 가 필요하다 — 없으면 조용히 안 붙는다",
         "MCP 에는 `--trust` 가 필요하다"),
        ("프롬프트에 **경로가 보이면 파일을 열러 간다** — 「열지 마라」를 넣는다",
         "프롬프트에 경로가 보이면 파일을 열러 간다"),
    ],
    "agy": [
        ("플래그를 전부 **앞**에, `-p` 는 마지막에 — 순서를 어기면 플래그가 질문이 된다",
         "인자 순서: 플래그를 앞에, `-p` 는 마지막에"),
        ("모델명 접미(`-high`)와 `--effort` 는 **상호배타**다",
         "모델명 접미(`-high`)와 `--effort` 는 상호배타다"),
        ("**웹 도구를 가진 채로 안 쓰고 기억으로 답한다** — 쓰라고 시켜야 한다",
         "웹 도구를 가진 채로 기억으로 답한다"),
        ("모델을 **보고하지 않는다** — 반드시 `--model` 로 명시한다",
         "모델을 보고하지 않는다"),
    ],
    "claude": [
        ("`--add-dir`·`--allowedTools`·`--mcp-config` 는 **가변 인자**다 — 뒤를 플래그로 끊는다",
         "는 가변 인자다"),
        ("`--web` 없이는 **웹 조사를 거부한다**", "`--web` 없이는 웹 조사를 거부한다"),
        ("한 호출에 **모델이 둘 이상 돌 수 있다**", "한 호출에 모델이 둘 이상 돌 수 있다"),
    ],
    "codex": [
        ("비-git 폴더에서는 **`--skip-git-repo-check` 가 필수**다",
         "`--skip-git-repo-check` 가 필수다"),
        ("🔴 **웹이 기본으로 켜져 있고 끌 수 없다** — ⚠️ 보안 문제가 아니라 **통제 변수**다. "
         "넷을 나란히 세울 때 `codex` 만 살아 있는 웹을 보고, 같은 프롬프트가 날짜에 따라 "
         "다른 답을 낸다(NOTICES §2)",
         "웹이 기본으로 켜져 있고 끌 수 없다"),
        ("MCP 호출에 **`--approve-for-me`** 가 필요하다 — 기본 승인 정책이 거부한다",
         "MCP 호출에 `--approve-for-me` 가 필요하다"),
        ("⚠️ **도구를 안 부르고 기억으로 답한 적이 있다**(260827 3/3) — 260828 재시험에서는 "
         "**4회 호출**했다. 조건이 달라 원인 미규명이니 **서버 쪽 기록으로 확인하라**",
         "도구를 안 부르고 기억으로 답한 적이 있다"),
    ],
}


def refusals(vendor: str) -> list[str]:
    """이 벤더에 **거절되는 조합**. 코드에서 파생한다 — 목록을 손으로 안 적는다."""
    out = []
    if SANDBOX_SUPPORT.get(vendor) is None:
        why = SANDBOX_FLAG_BUT_LEAKY.get(vendor)
        out.append("`--write-mode project` — 쓰기 봉쇄가 하네스 요구 수준에 미달한다"
                   + (f" (플래그는 있다: {why})" if why else ""))
    if not WEB_SUPPORT.get(vendor):
        out.append("`--web` — 헤드리스 웹 조사를 못 한다")
    if vendor in MCP_NEEDS_INSTALL:
        out.append("`--mcp` — 호출별 주입이 안 되고 전역 설치가 필요하다")
    if not TURN_SUPPORT.get(vendor):
        out.append("`--max-turns` — 무시된다(하네스가 알린다)")
    return out


def mcp_server_path(name: str) -> pathlib.Path:
    """서버 파일 경로. ⚠️ 기기 종속 값을 박지 않는다 — 자기 위치 기준이다."""
    if name not in MCP_SERVERS:
        raise ValueError(f"모르는 MCP 서버: {name} (아는 것: {', '.join(MCP_SERVERS)})")
    return pathlib.Path(__file__).resolve().parent / "mcp" / MCP_SERVERS[name][0]


def mcp_instance_name(name: str) -> str:
    return "brain_browser" if name == "browser" else "brain"


def mcp_config_obj(name: str, env: dict | None = None) -> dict:
    """MCP 쪽지의 내용. 파이썬은 **실물**(sys.executable)로 쓴다 — 이름을 믿지 않는다."""
    entry = {"command": sys.executable, "args": [str(mcp_server_path(name))]}
    if env:
        entry["env"] = env
    return {"mcpServers": {mcp_instance_name(name): entry}}

# 노력 사다리 — **칸 수는 벤더가 아니라 모델이 정한다**(260824 정정).
# `_meta/MODEL_CHOICE` 표기 규격이 `<벤더> · <모델> · <노력>(n/N)` 이라 자릿수가 필요하다.
# ⚠️ `none` 은 칸이 아니라 **탈출구**다 — 세지 않는다.
# ⚠️ `ultra` 는 노력 값이 아니다 — Sol Ultra 는 멀티에이전트 병렬 실행 모드다(260824 실측).
_LADDER = {
    "codex":  ["low", "medium", "high", "xhigh", "max"],
    "claude": ["low", "medium", "high", "xhigh", "max"],
    "grok":   ["low", "medium", "high", "xhigh"],
    "agy":    ["low", "medium", "high"],
    "mimo":   [],          # 261005 — 노력이 MiMo 에 먹히는지 미확인. 확인 전까지 보내지 않는다
}
# 모델별 예외. 접두로 맞춘다.
# 🔴 **260902 — 이 표가 「표시용」이기만 했다.** `effort_slot()` 만 읽고 **명령 조립은 안 봤다.**
# 그래서 하네스가 기본 노력(`medium`)을 **지원하지 않는 모델에 그대로 보냈다.**
# 콜드 자기보고 시험에서 `agy` 3종이 전부 실패로 걸렸다 — 벤더 문구 그대로:
#   `gemini-3.1-pro has no "medium" effort (available: low, high)`
#   `--effort is not supported for model "claude-sonnet-4-6"`
#   `--effort is not supported for model "claude-opus-4-6-thinking"`
# **이제 `effort_rungs()` 가 정본이고 `build_command` 가 그것을 본다.**
_LADDER_BY_MODEL = {
    "gemini-3.1-pro":           ["low", "high"],   # medium 이 아예 없다 (2칸)
    "claude-haiku-4":           [],                # 노력 플래그 자체를 안 받는다 — ⚠️ 4 계열만(261008: 5.5 는 다섯 칸, 실호출 확인)
    # `agy` 가 호스팅하는 남의 모델들 — 노력 플래그를 안 받는다(260902 벤더 거절 문구로 확인)
    "claude-sonnet-4-6":        [],
    "claude-opus-4-6-thinking": [],
    "gpt-oss-120b":             [],                # 이름에 이미 등급이 붙어 있다
}


def _models_table() -> dict:
    """`config/models.json` 을 읽는다. 못 읽으면 빈 표 — 아래 코드 기본값으로 떨어진다."""
    import json as _j
    here = pathlib.Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / "config" / "models.json"
        if cand.exists():
            try:
                return _j.loads(cand.read_text(encoding="utf-8"))
            except (OSError, _j.JSONDecodeError):
                return {}
    return {}


def effort_rungs(vendor: str, model: str | None = None) -> list:
    """이 모델이 실제로 받는 노력 칸. **빈 리스트는 「플래그를 주지 마라」는 뜻이다.**

    ⚠️ 모델이 벤더를 이긴다 — `agy` 는 3칸이지만 그 위에 올린 `claude-sonnet-4-6` 은 0칸이다.

    🔴 **정본은 `config/models.json` 이다**(260902). 전에는 이름은 그 파일, 노력은 이 코드에
    갈라져 있었다 — **두 곳에 적히면 갈린다.** 코드의 `_LADDER*` 는 **파일을 못 읽을 때의
    대비책**으로만 남긴다. `doc_check` 가 둘이 일치하는지 본다.
    """
    if model:
        tbl = ((_models_table().get("vendors") or {}).get(vendor) or {}).get("models") or {}
        if isinstance(tbl, dict) and model in tbl:
            e = tbl[model]
            if isinstance(e, dict) and "efforts" in e:
                return list(e["efforts"])
        for pre, r in _LADDER_BY_MODEL.items():
            if model.startswith(pre):
                return list(r)
    return list(_LADDER.get(vendor) or [])


def effort_slot(vendor: str, effort: str | None, model: str | None = None) -> str | None:
    """`high(3/5)` 처럼 노력의 **자릿수**를 만든다. 모르면 None 을 준다.

    ⚠️ **지어내지 않는다.** 사다리에 없는 값이면 None 이고, 호출부는 그냥 노력만 적는다.
    """
    if not effort or effort == "none":
        return None
    rungs = None
    if model:
        rungs = effort_rungs(vendor, model)
    if rungs is None:
        rungs = _LADDER.get(vendor)
    if not rungs or effort not in rungs:
        return None
    return f"{effort}({rungs.index(effort) + 1}/{len(rungs)})"

# ⚠️ 260824 정정: grok 의 None 은 **수단이 없다는 뜻이 아니다.** grok 에는
# `--sandbox <PROFILE>` 이 실재하고 $HOME 쓰기를 실제로 차단하며 fail-closed 다
# (프로필 적용 실패 시 시작 거부). 다만 **기본 `workspace` 프로필이 /tmp 를 허용**해
# "프로젝트 디렉터리 안으로만"(260821 사용자 지시) 이라는 요건에 미달한다.
# 커스텀 프로필 read_only 로 tmp 를 막는 데 아직 실패했다 — 그때까지 거절을 유지한다.
# **반쯤 고치면 "봉쇄된다"는 잘못된 믿음이 다시 생긴다**(이 프로젝트가 두 번 겪었다).
#
# 🔴 **260828 실측 — 구멍은 `/tmp` 와 `$TMPDIR` 둘뿐이고, 나머지는 다 막힌다.**
# cwd 를 격리 폴더로 두고 네 방향을 쟀다(음성 대조 포함):
#
#            자기폴더  형제폴더  부모  볼트  $TMPDIR  /tmp
#   codex    ✅쓴다    ✅막힘   ✅막힘 ✅막힘  ✅막힘   ✅막힘   ← 유일하게 전부
#   claude   ✅쓴다    (허용 준 도구는 전역 — 울타리가 아니다)
#   grok     ✅쓴다    ✅막힘   ✅막힘 ✅막힘  🔴뚫림   🔴뚫림
#   agy      ✅쓴다    ✅막힘   ✅막힘 ✅막힘  🔴뚫림   🔴뚫림
#
# ⚠️ **`agy` 는 `--add-dir` 를 줘야 이 표대로 된다.** 안 주면 형제 폴더와 볼트가 뚫린다.
# 하네스는 cwd 가 있으면 항상 준다(build_command 의 agy 분기).
#
# 🔴 **처음엔 agy 가 볼트를 뚫는다고 적었다 — 틀렸다.** 그 시험에서 `--add-dir` 를
# 빼먹었다. **하네스가 늘 주는 인자를 뺀 채로 잰 값**이라 하네스의 실제 조건이 아니었다.
# 오늘만 세 번째다(`timeout` 없음 · codex stdin · 이것). **손으로 짠 탐침은 하네스가
# 배운 것을 잃는다.**
#
# ⭐ **그래서 거절 사유는 「샌드박스가 약하다」가 아니라 「우리가 격리 폴더를 구멍에
# 뒀다」였다.** 작업 폴더를 `$TMPDIR` 밖으로 옮기면 이 구멍은 무해해진다 — RUN_BASE.
# 🔴 **260828 2차 정정 — `grok` 을 연다, `agy` 는 닫는다. 이유가 서로 다르다.**
#
# `grok`: cwd 밖을 **전부** 막는다(형제·부모·볼트 실측 확인, `operation not permitted`).
#   구멍은 `/tmp`·`$TMPDIR` 뿐인데 **우리가 작업 폴더를 거기서 뺐다**(fanout.run_base).
#   구멍은 남지만 그 안에 우리 것이 없다 → 요건 충족. **연다.**
#
# `agy`: 못 연다. `--sandbox` 는 도움말대로 **터미널만** 제한한다. 셸은 막히는데
#   (`operation not permitted`) **네이티브 파일 도구가 안 막혀** 같은 파일이 생긴다.
#   모델이 어느 도구를 고르냐에 달려 **비결정적**이다 — 같은 명령·같은 경로에서
#   1회차 4/4 누출, 2회차 0/4 누출, 3회차 3/4 누출. **막을 플래그가 없다**
#   (`--disallowed-tools` 류가 agy 에 없다). 확률적 봉쇄는 봉쇄가 아니다.
# ── 샌드박스 안에서 **네트워크가 되나** (260910 실측 · <주소> 요청 ③④) ────────
# 🔴 **이걸 모르면 「실물 API 검증」 자리가 조용히 가짜를 낸다.** 260905 실측: codex 에게
# DART OpenAPI 를 실제로 부르라고 시켰는데 전부 연결 실패했고, 에이전트는 **블로그의
# 응답 예시를 픽스처로 삼아** 자기시험 28단언을 통과시켰다. **요약 표만 보면 성공이었다.**
#
# 측정법: `curl -s -m 10 https://api.github.com/zen` 을 시키고 **원응답의 종료코드**를 본다
# (산출 텍스트로는 못 가른다 — 모델이 기억으로 답할 수 있다).
NETWORK_DEFAULT = {
    "codex": False,     # 🔴 `exit_code: 6`(DNS 실패). **켤 수 있다** — 아래 NETWORK_UNLOCK
    "claude": True,     # 🟢 실제 응답 회수
    "mimo": True,       # claude CLI 의 셸을 그대로 쓴다(--allow-bash 일 때)
    "grok": True,       # 🟢 실제 응답 회수
    "agy": True,        # 🟢 실제 응답 회수
}
# codex 만 잠겨 있고, 설정 하나로 풀린다(실측: `exit_code: 0`). **workspace-write 전용**이다.
NETWORK_UNLOCK = {"codex": "sandbox_workspace_write.network_access=true"}

SANDBOX_SUPPORT = {"codex": "sandbox", "agy": None, "claude": "allowdir", "grok": "sandbox", "mimo": "allowdir"}

# 플래그는 있는데 요건에 미달하는 벤더 — **없는 것과 다르다.** 호출자가 `--help` 에서
# `--sandbox` 를 보고 "되는데 왜 거절하나" 라고 물을 때 답이 여기 있다.
SANDBOX_FLAG_BUT_LEAKY = {"agy": "--sandbox 만으로는 터미널만 제한한다 — 읽기 전용은 --mode plan 으로 연다(260902)"}


def _translated() -> bool:
    """이 파이썬이 Rosetta 번역 아래서 도는가.

    ⚠️ 260819 실측 — 이걸 모르면 원인을 못 찾는다. 아나콘다 파이썬이 x86_64 빌드라
    Rosetta 로 도는데, **자식 프로세스가 그 성격을 물려받는다.** 유니버설 바이너리
    (Chrome 등)는 부모를 따라 x86_64 슬라이스로 실행되어 극단적으로 느려진다.
    같은 브라우저 작업이 셸에서 22초, 이 파이썬에서 407초였다(약 18배).
    """
    if platform.system() != "Darwin":
        return False
    try:
        out = subprocess.run(["sysctl", "-n", "sysctl.proc_translated"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() == "1"
    except Exception:
        return False


def native_cmd(cmd):
    """번역 환경이면 `arch -arm64` 를 앞에 붙여 자식을 네이티브로 띄운다.

    번역이 아니면 명령을 그대로 돌려준다 — 필요 없을 때 건드리지 않는다.
    """
    if not _translated():
        return cmd
    return ["arch", "-arm64"] + list(cmd)


# ⚠️ 260825 — **실행 경로는 「기기 종속」 사실이다. 코드에 박으면 다른 기기에서 죽는다.**
#
# 실측(<주소> 260825): `mbp` 는 `brew install --cask grok-build` 로 깔아
# 바이너리가 **`/opt/homebrew/bin/grok`** 에 있고, `~/.grok/` 는 **인증·설정 폴더일 뿐**
# 바이너리가 없다. `mba` 는 벤더 스크립트로 깔아 `~/.grok/bin/grok` 이다.
# **한 기기 안에서도 벤더마다 설치 방식이 갈린다**(mba: grok=스크립트 / agy=brew).
#
# 옛 코드는 `agy` 에만 PATH 조회를 쓰고 `grok` 은 홈 경로를 박아 뒀다 — 19줄 차이로
# 한쪽만 적용됐고, `mbp` 에서 **0.0초에 「실행 파일 없음」** 으로 죽었다.
#
# **규칙: PATH 조회 → 알려진 접두 → 마지막에 PATH 에 맡긴다.** 벤더별로 다르게 하지 않는다.
def _common_bin_dirs() -> list:
    """알려진 실행 파일 폴더(있는 것만). PATH 가 빈약한 직원 셸(agy·샌드박스)에서도 벤더 CLI 를 찾게 한다(261220 team-infra)."""
    home = pathlib.Path(os.path.expanduser("~"))
    cands = ["/opt/homebrew/bin", "/usr/local/bin", str(home / ".local" / "bin"), str(home / ".npm-global" / "bin"), str(home / ".grok" / "bin")]
    return [d for d in cands if pathlib.Path(d).is_dir()]


def _find(name: str, *fallbacks: str) -> str:
    """실행 파일을 찾는다. **기기마다 다른 것은 조회하고, 같은 것만 박는다.**"""
    found = shutil.which(name)
    if found:
        return found
    for cand in fallbacks:
        if pathlib.Path(cand).exists():
            return cand
    for d in _common_bin_dirs():
        c = pathlib.Path(d) / name
        if c.is_file() and os.access(c, os.X_OK):
            return str(c)
    return name  # 못 찾으면 PATH 에 맡기고 실패는 호출부가 경로와 함께 보고한다


_GROK_PICK = {}


def _ver_tuple(txt: str) -> tuple:
    import re as _re
    m = _re.search(r"(\d+)\.(\d+)\.(\d+)", txt or "")
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def _newest_grok(home) -> str:
    """🔴 261002 tfm-prior-lab — **brew 구판(1.0.5)이 PATH 앞에 있어 새 판(1.0.46)을 못 집었다**(426 Upgrade Required).
    `grok update` 는 `~/.grok/bin` 에 깐다. 후보를 모두 `--version` 으로 재서 **가장 새 판**을 쓴다(프로세스당 한 번)."""
    if "p" in _GROK_PICK:
        return _GROK_PICK["p"]
    cands = []
    for c in (str(home / ".grok" / "bin" / "grok"), shutil.which("grok"),
              "/opt/homebrew/bin/grok", "/usr/local/bin/grok"):
        if c and pathlib.Path(c).exists() and c not in cands:
            cands.append(c)
    best, bv = (cands[0] if cands else "grok"), (0, 0, 0)
    for c in cands:
        try:
            v = _ver_tuple(subprocess.run([c, "--version"], capture_output=True, text=True, timeout=10).stdout)
        except Exception:
            continue
        if v > bv:
            best, bv = c, v
    _GROK_PICK["p"] = best
    return best


def binary(vendor: str) -> str:
    """벤더별 실행 파일 경로. codex·claude·grok은 PATH에 없어 절대경로가 필요하다."""
    home = pathlib.Path(os.path.expanduser("~"))
    return {
        # ⚠️ codex 만 PATH 조회가 무의미하다 — ChatGPT.app 번들 안이라 PATH 에 안 올라온다.
        #    그래도 조회를 먼저 두는 이유는 다른 기기가 별도 설치했을 수 있어서다.
        # 🔴 260930 — **ChatGPT.app 26.928 업데이트가 codex 를 옮겼다**:
        #    `Contents/Resources/codex` → `Contents/Resources/codex-cli/bin/codex`.
        #    옛 경로만 알던 우리 하네스는 **모든 프로젝트의 codex 호출이 0.0초에 죽었다**
        #    (*"arch: Can't find codex in PATH"*). 새 자리를 먼저, 옛 자리는 구버전 앱 기기를 위해 남긴다.
        "codex": _find("codex", "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex",
                       "/Applications/ChatGPT.app/Contents/Resources/codex"),
        "claude": _find("claude", str(home / ".local" / "bin" / "claude")),
        # 🆕 261005 — **MiMo 는 전용 CLI 가 없다.** Anthropic 호환 끝점이라 claude CLI 를 빌린다(`vendor_env` 참조).
        "mimo": _find("claude", str(home / ".local" / "bin" / "claude")),
        "agy": _find("agy", "/opt/homebrew/bin/agy", "/usr/local/bin/agy"),
        # ⚠️ 설치 방식이 둘이다 — brew(`/opt/homebrew/bin`) · 벤더 스크립트(`~/.grok/bin`).
        "grok": _newest_grok(home),
    }[vendor]


_NET_PROBE = {}


def codex_net_probe(timeout: int = 20) -> tuple[bool, str]:
    """🔴 261112 — `--allow-net` 이 **실제로** 열렸는지 토큰 없이 확인한다(`codex sandbox` 로 curl 한 번).

    명령줄에 플래그가 붙었다는 것과 네트워크가 열렸다는 것은 다르다(요약 `network:true` 가 거짓이었다).
    프로세스당 한 번만 부른다. 반환: (열림, 사유 한 줄). 확인 자체가 안 되면 (False, 사유).
    """
    if "r" in _NET_PROBE:
        return _NET_PROBE["r"]
    try:
        r = subprocess.run(
            [binary("codex"), "sandbox", "-c", 'sandbox_mode="workspace-write"',
             "-c", "sandbox_workspace_write.network_access=true", "--",
             "/usr/bin/curl", "-sS", "-m", "8", "-o", "/dev/null", "-w", "%{http_code}", "https://example.com"],
            capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        ok = r.returncode == 0 and r.stdout.strip().endswith("200")
        res = (ok, "샌드박스 안 curl 200" if ok else
               f"샌드박스 안 curl 실패(exit {r.returncode}): {(r.stderr or r.stdout).strip()[:120]}")
    except Exception as e:  # noqa: BLE001 — 확인 불능도 「열렸다」로 치지 않는다
        res = (False, f"카나리를 못 돌렸다: {type(e).__name__}: {str(e)[:100]}")
    _NET_PROBE["r"] = res
    return res


def outer_sandbox_probe(deny_path: str) -> tuple[bool, str]:
    """🧱 261118 — 이 프로세스가 **실제로** 바깥 샌드박스 안에 있는지 본다: 금지 경로를 읽어 막혀야 참.

    macOS 샌드박스는 자식에게 상속되므로 여기서 막히면 codex 자식도 막힌다.
    반환: (봉쇄됨, 사유 한 줄). 경로가 없으면 판정 불가 → 거짓(없는 경로는 「막혔다」의 증거가 아니다).
    """
    import os as _os
    p = _os.path.expanduser(deny_path)
    try:
        if _os.path.isdir(p):
            _os.listdir(p)
        else:
            with open(p, "rb") as f:
                f.read(1)
        return False, f"금지 경로 {p} 가 읽힌다 — 바깥 샌드박스가 아니다"
    except PermissionError as e:
        import errno as _errno
        if e.errno == _errno.EPERM:   # macOS 샌드박스 거부는 EPERM — EACCES(일반 권한)는 증거가 아니다
            return True, f"금지 경로 {p} 읽기 거부(EPERM — 샌드박스)"
        return False, f"금지 경로 {p} 가 일반 파일 권한(EACCES)으로만 막혔다 — 샌드박스 증거가 아니다"
    except FileNotFoundError:
        return False, f"금지 경로 {p} 가 없다 — 실재하는 금지 경로를 줘라(없음은 차단의 증거가 아니다)"
    except OSError as e:
        return False, f"금지 경로 {p} 판정 불가: {type(e).__name__}: {e}"


def agy_conversation_ids(raw: str) -> list:
    """agy stream-json 출력의 `init` 이벤트에서 **이 호출이 만든** 대화 id 들(상주 직원 대화는 여기 안 나온다)."""
    return list(dict.fromkeys(re.findall(r'"event"\s*:\s*"init"\s*,\s*"conversation_id"\s*:\s*"([0-9a-fA-F-]{36})"', raw or "")))


def agy_cleanup(raw: str) -> int:
    """🆕 261221 team-infra — fanout 의 agy 호출이 Antigravity 대화를 호출마다 남겨 399개(324MB)가 쌓였다.
    호출이 끝나면 **그 호출의 대화 id 만** `agy conversations clean -y <id>` 로 지운다. 지운 개수. 실패는 조용히 넘긴다(결과에 영향 없음).
    `FANOUT_KEEP_AGY_CONV=1` 이면 남긴다(디버깅)."""
    if os.environ.get("FANOUT_KEEP_AGY_CONV") == "1" or os.environ.get("FANOUT_SELFTEST") == "1":
        return 0
    n = 0
    for cid in agy_conversation_ids(raw):
        try:
            r = subprocess.run([_find("agy", str(pathlib.Path.home() / ".local" / "bin" / "agy")), "conversations", "clean", "-y", cid],
                               capture_output=True, text=True, timeout=30)
            n += 1 if r.returncode == 0 else 0
        except Exception:
            pass
    return n


def grok_needs_tools(prompt: str) -> bool:
    """이 프롬프트는 **되읽기가 필요할 만큼 큰가**. 크면 도구를 묶으면 안 된다."""
    return len((prompt or "").encode("utf-8")) > GROK_OFFLOAD_KB * 1024


# ── MiMo (Xiaomi Token Plan) ─────────────────────────────────────────────────
# 🆕 261005 사용자 지시. **claude CLI 를 빌리되 그 호출 하나에만** 끝점·키를 넣는다.
# 🔴 공식 안내(`~/.claude/settings.json` 수정)를 따르면 **이 기기의 claude 구독 전부가 MiMo 로 넘어간다**
#    — 대화형 세션·다른 에이전트·fanout 의 claude 자리까지. 그래서 전역 설정은 건드리지 않는다.
# 🔴 일반 모드에선 CLI 가 **구독 OAuth 를 먼저 보내** MiMo 가 401 을 냈다(실측). **`--bare`** 는
#    인증을 `ANTHROPIC_API_KEY` 로만 하고 OAuth·키체인·CLAUDE.md 를 안 읽는다 — 그것으로 열렸다.
# 키는 환경변수 `MIMO_API_KEY`(`tp-…`, Token Plan 키)로만 받는다. 클러스터: 이 계정은 **sgp**(cn·ams 는 401).
MIMO_BASE_URL_DEFAULT = "https://token-plan-sgp.xiaomimimo.com/anthropic"


# 🔴🔴 261019 desk — **10/6 차단 뒤에도(2.37.1) 하위 codex 가 `cua_repl` 로 사용자 Chrome 탭 제목을 읽었고**
#    거기 한국투자증권 시크릿(네이버 메일 탭 제목)이 원본 기록 4건에 남았다. 우리 목록은 `node_repl` 만 껐고
#    `cua_repl` 은 **앱 업데이트로 새로 붙은 내장 서버**라 이름 목록에 없었다. 게다가 그 서버는 config.toml 에 없어
#    `enabled=false` 만 주면 codex 가 「invalid transport」로 죽는다. ⇒ 이름 목록이 아니라
#    **`codex mcp list --json` 이 보여 주는 모든 서버를 끈다**(요청한 `brain` 만 남김). stdio 는 명령도 /usr/bin/false 로 덮는다.
_CODEX_MCP_CACHE = {}
# 🆕 261019 ② — **사용자 데이터에 닿지 않는** 서버는 기본으로 켜 둔다(끄면 생산성만 잃는다).
#    openaiDeveloperDocs 는 원격 전송과 공식 URL 까지 검증한다(이름만 믿지 않는다).
CODEX_MCP_ALLOW_DEFAULT = ("openaiDeveloperDocs",)
# 🆕 261019 ① — 그 밖은 **호출자가 `--allow-mcp 이름` 으로 명시할 때만** 연다. 화면·브라우저(cua_repl 등)는
#    사용자 Chrome·메일에 닿으므로 열면 그 사실을 로그·대장에 남긴다.


def codex_mcp_off_overrides(exe: str, keep=(), browser=False) -> list:
    """기존 서버는 기본 차단한다. 목록 실패는 호출 자체를 거절한다."""
    import json as _json
    if exe not in _CODEX_MCP_CACHE:
        servers = None
        try:
            r = subprocess.run([exe, *[x for ov in CODEX_DISABLE_PLUGINS for x in ("-c", ov)], "mcp", "list", "--json"],
                               capture_output=True, text=True, timeout=20,
                               env=scrubbed_env("codex")[0])
            if r.returncode == 0:
                t = r.stdout
                parsed = _json.loads(t[t.index("["):])
                if isinstance(parsed, list) and all(isinstance(x, dict) and
                        isinstance(x.get("name"), str) and x["name"] and
                        isinstance(x.get("transport"), dict) for x in parsed):
                    servers = parsed
        except Exception:
            pass
        _CODEX_MCP_CACHE[exe] = servers
    servers = _CODEX_MCP_CACHE[exe]
    if servers is None:
        raise ValueError("MCP 목록을 못 읽어 안전하게 끌 수 없다")
    out = []
    for server in servers:
        n = server["name"]
        transport = server["transport"]
        docs = (n == "openaiDeveloperDocs" and
                transport.get("type") in ("streamable_http", "sse", "http") and
                str(transport.get("url", "")).startswith("https://developers.openai.com/"))
        # browser 호출은 이름 기반 예외를 전부 닫는다. 아래에서 우리 파일 경로로 새로 주입한다.
        if docs or (not browser and n in keep and n != "openaiDeveloperDocs"):
            continue
        # TOML 키를 인용해 특수 문자가 든 서버도 빠짐없이 끈다.
        key = n if re.fullmatch(r"[A-Za-z0-9_-]+", n) else _json.dumps(n)
        if transport.get("type") == "stdio":
            out += ["-c", f'mcp_servers.{key}.command="/usr/bin/false"']
        out += ["-c", f"mcp_servers.{key}.enabled=false"]
    return out


CODEX_DISABLE = (
    'plugins."computer-use@openai-bundled".enabled=false',
    'plugins."unified-computer-use@openai-bundled".enabled=false',
    'plugins."chrome@openai-bundled".enabled=false',
    'plugins."browser@openai-bundled".enabled=false',
    'mcp_servers.computer-use.enabled=false',
    'mcp_servers.node_repl.enabled=false',
)
# 🆕 261107 mmi — `mcp_servers.<이름>.enabled=false` 는 설정에 **없는** 서버를 transport 없는 빈 항목으로 만들어
#    `codex mcp list` 와 실호출이 `invalid transport` 로 죽었다. 서버는 목록(codex_mcp_off_overrides)에 있는 것만 이름으로 끈다.
CODEX_DISABLE_PLUGINS = tuple(o for o in CODEX_DISABLE if not o.startswith("mcp_servers."))


# 🔴 261004 macrodesk — **codex 하위 에이전트 셸에 사용자 API 키가 보였다**(KOSIS 키로 실호출 3건).
#    벤더 CLI 는 부모 환경을 그대로 물려받고, 하위 에이전트의 셸은 그것을 본다. 호출자가 env 로 통제할 수 없었다.
#    ⇒ **기본으로 비밀 이름의 환경변수를 빼고** 넘긴다. 벤더 CLI 자신의 인증 변수만 남기고,
#    하위 에이전트에 일부러 줄 키는 `--pass-env NAME` 로 명시한다.
SECRET_SUFFIXES = ("_API_KEY", "_KEY", "_TOKEN", "_SECRET", "_PASSWORD", "_PASS", "_CREDENTIALS",
                   "_PW", "_PWD", "_PASSWD", "_PASSPHRASE", "_PIN", "_DSN", "DATABASE_URL")          # 261019 desk: *_PW 등 추가
SECRET_SUBSTRINGS = ("SECRET", "PASSWORD", "TOKEN", "APIKEY", "API_KEY", "PRIVATE_KEY", "CREDENTIAL", "PASSWD", "COOKIE", "SESSION")


def is_secret_name(name: str, value: str = "") -> bool:
    up = (name or "").upper()
    return (up.endswith(SECRET_SUFFIXES) or any(s in up for s in SECRET_SUBSTRINGS)
            or up.endswith("_URL") and "://" in value and "@" in value)
# OPENAI_API_KEY 유지는 codex 벤더 인증을 위한 의도다. 다른 벤더 키는 해당 벤더에만 남긴다.
VENDOR_AUTH_ENV = {
    "claude": ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"),
    "codex": ("OPENAI_API_KEY", "CODEX_API_KEY"),
    "grok": ("XAI_API_KEY", "GROK_API_KEY"),
    "agy": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "mimo": (),
}


def scrubbed_env(vendor: str, passed: tuple = ()) -> tuple[dict, list]:
    """(넘길 환경, 뺀 변수 이름들). 자격증명 URL 은 값의 형태도 검사한다."""
    keep = set(VENDOR_AUTH_ENV.get(vendor, ())) | set(passed or ())
    env, dropped = {}, []
    for k, v in os.environ.items():
        if k not in keep and is_secret_name(k, v):
            dropped.append(k)
            continue
        env[k] = v
    _path = env.get("PATH", "")
    _have = _path.split(os.pathsep) if _path else []
    _extra = [d for d in _common_bin_dirs() if d not in _have]
    if _extra and "PATH" in env:   # claude 는 `env node` 로 돈다 — 폴더가 PATH 에 없으면 실행 파일을 찾아도 죽는다
        env["PATH"] = os.pathsep.join(_have + _extra)
    _home = _sandbox_codex_home(vendor, env)
    if _home:
        env["CODEX_HOME"] = _home
    return env, sorted(dropped)


def _can_write_dir(d) -> bool:
    """실제로 써 본다(권한 비트만 봐서는 샌드박스를 모른다)."""
    try:
        d = pathlib.Path(d)
        d.mkdir(parents=True, exist_ok=True)
        t = d / f".w.{os.getpid()}"
        t.write_text("", encoding="utf-8")
        t.unlink()
        return True
    except OSError:
        return False


def _sandbox_codex_home(vendor: str, env: dict):
    """🆕 261220 코덱스 상주 직원 — 직원 샌드박스(workspaceWrite)는 `~/.codex` 에 못 써서 하위 codex 가
    `could not create PATH aliases: Operation not permitted` 로 매번 죽었다. 못 쓰면 **쓸 수 있는 폴더에 CODEX_HOME 그림자**를 만들고
    자격 파일(auth.json)·설정(config.toml)은 **심볼릭 링크**로만 잇는다(내용을 읽거나 복사하지 않는다 — 읽는 건 codex 자신이다).
    쓸 수 있으면 None(평소와 같다)."""
    if vendor != "codex":
        return None
    src = pathlib.Path(env.get("CODEX_HOME") or os.path.expanduser("~/.codex"))
    if _can_write_dir(src):
        return None
    base = pathlib.Path(env.get("BRAIN_RUN_BASE") or os.environ.get("BRAIN_RUN_BASE") or tempfile.gettempdir()) / "codex_home"
    try:
        base.mkdir(parents=True, exist_ok=True)
        for name in ("auth.json", "config.toml"):
            link = base / name
            if (src / name).exists() and not link.exists():
                link.symlink_to(src / name)
        if _can_write_dir(base):
            return str(base)
    except OSError:
        pass
    return None


_REDACT_PAIRS = None
# 🔴 261113 맹검 — 세션 **식별자**는 자격증명이 아니다. 값(UUID)이 작업 경로에 들어 있어서 가리면
#    산출의 경로가 `***CLAUDE_CODE_SESSION_ID***` 로 바뀌어 읽는 쪽을 헷갈리게 했다(하위 에이전트 환경에서는 여전히 뺀다).
REDACT_EXEMPT = frozenset({"CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_HOST_SESSION_ID"})


def _secret_values() -> list:
    """가릴 (이름, 값) — 이 프로세스 환경 + `~/.zshrc`·`~/.zshenv`·`~/.zprofile` 의 export 줄. 값은 메모리에만 둔다."""
    global _REDACT_PAIRS
    if _REDACT_PAIRS is not None:
        return _REDACT_PAIRS
    pairs = {}
    for k, v in os.environ.items():
        if k in REDACT_EXEMPT:
            continue
        if is_secret_name(k, v) and v and len(v) >= 8:
            pairs[v] = k
    for rc in ("~/.zshrc", "~/.zshenv", "~/.zprofile", "~/.bash_profile"):
        try:
            for line in open(os.path.expanduser(rc), encoding="utf-8", errors="ignore"):
                m = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(['\"]?)([^'\"\n#]+)\2", line)
                if m and is_secret_name(m.group(1), m.group(3).strip()) and len(m.group(3).strip()) >= 8 and "$" not in m.group(3):
                    pairs.setdefault(m.group(3).strip(), m.group(1))
        except OSError:
            pass
    _REDACT_PAIRS = sorted(pairs.items(), key=lambda kv: -len(kv[0]))
    return _REDACT_PAIRS


def redact_secrets(text):
    """🔴 261019 desk — **결과 수집 직후 키 값을 `***이름***` 으로 가린다.** 9/18 codex 가 `env | sort` 로
    키 7개를 찍어 codex.raw.txt 에 남았다(볼트에 평문). 이름이 아니라 **값**으로 찾으므로 어떤 경로로 새든 잡는다."""
    if not text or not isinstance(text, str):
        return text
    import base64
    from urllib.parse import quote, quote_plus
    variants = {}
    for val, name in _secret_values():
        # 8자 미만 값은 오탐을 피하려고 가리지 않는다.
        if len(val) < 8:
            continue
        for form in (val, quote(val, safe=""), quote_plus(val, safe=""),
                     base64.b64encode(val.encode()).decode(),
                     base64.urlsafe_b64encode(val.encode()).decode()):
            variants[form] = name
    for form in sorted(variants, key=len, reverse=True):
        text = text.replace(form, f"***{variants[form]}***")
    return text


def vendor_env(vendor: str) -> dict | None:
    """벤더 호출에 **그 호출 하나만** 덮어쓸 환경변수. 없으면 None."""
    if vendor != "mimo":
        return None
    key = os.environ.get("MIMO_API_KEY")
    if not key:
        raise ValueError("mimo: 환경변수 MIMO_API_KEY 가 없다 — `~/.zshenv` 에 "
                         "`export MIMO_API_KEY=tp-…` 를 넣어라(키는 채팅·로그·커밋에 쓰지 않는다)")
    env, _ = scrubbed_env("mimo")
    env.pop("ANTHROPIC_AUTH_TOKEN", None); env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
    env["ANTHROPIC_BASE_URL"] = os.environ.get("MIMO_BASE_URL", MIMO_BASE_URL_DEFAULT)
    env["ANTHROPIC_API_KEY"] = key
    return env


SANDBOX_EXEC = "/usr/bin/sandbox-exec"


GROK_STATE_DIRS = ("~/.grok",)
# grok 이 자기 샌드박스에서 **쓰기를 막는** 자리(hooks·설정·신뢰 목록 — `~/.grok/docs/user-guide/18-sandbox.md`).
# 이것들이 열리면 하위 에이전트가 **다음 grok 세션의 훅(셸 명령)**을 심을 수 있다. 우리 프로필도 같이 막는다.
GROK_WRITE_DENY = ("~/.grok/hooks", "~/.grok/hooks-paths", "~/.grok/config.toml", "~/.grok/sandbox.toml",
                   "~/.grok/trusted_folders.toml", "~/.grok/bin", "~/.grok/installed-plugins", "~/.grok/bundled",
                   "~/.grok/vendor")   # auth.json 은 열어 둔다 — 토큰 갱신이 막히면 인증 실패로 보인다


def agy_kernel_profile(writable, state_dirs=("~/.gemini/antigravity-cli",), deny_write=()) -> str:
    """🔴 261009 — agy 를 **macOS 커널 샌드박스(seatbelt)** 로 감싸는 프로필.

    왜: agy 자체 수단으로는 「웹은 열고 쓰기는 막는」 조합이 **없다**(261009 실측 셋 다 밖에 썼다):
      `--sandbox`(터미널만) · `--mode plan`+skip-permissions(skip 이 plan 을 이긴다) · 프로젝트 폴더 allow 규칙(안 먹힘).
    그리고 **isolated 의 agy 는 절대경로로 볼트 어디든 썼다**(같은 시험 codex 는 막힘).
    커널은 agy 가 무엇을 판단하든 거부한다 — 파일 도구·셸·심볼릭 링크 경유 모두 `Operation not permitted`.

    쓰기 허용 = `writable` + agy 자기 상태(`~/.gemini/antigravity-cli`) + 단말 장치(셸 PTY 에 필요)뿐.
    `/tmp` 는 **닫는다**(호출별 TMPDIR 을 writable 안에 준다). 읽기·네트워크는 막지 않는다(다른 벤더와 같다).
    ⚠️ 경로는 **문자열로 삽입**된다 — 따옴표·역슬래시·줄바꿈이 든 경로는 규칙을 깰 수 있어 **거절한다**(비판 261009 #8).
    """
    import os as _os
    allow = [_os.path.realpath(p) for p in writable] + [_os.path.realpath(_os.path.expanduser(d)) for d in state_dirs]
    for p in allow:
        if any(ch in p for ch in '"\\\n\r'):
            raise ValueError(f"샌드박스 경로에 쓸 수 없는 문자가 있다: {p!r}")
    subs = " ".join(f'(subpath "{p}")' for p in allow)
    deny = [_os.path.realpath(_os.path.expanduser(d)) for d in deny_write]
    for p in deny:
        if any(ch in p for ch in '"\\\n\r'):
            raise ValueError(f"샌드박스 경로에 쓸 수 없는 문자가 있다: {p!r}")
    tail = (f"(deny file-write* {' '.join(f'(subpath {chr(34)}{p}{chr(34)})' for p in deny)})\n" if deny else "")
    return ("(version 1)\n(allow default)\n(deny file-write*)\n"
            f"(allow file-write* {subs} "
            '(literal "/dev/null") (literal "/dev/ptmx") (literal "/dev/tty") (literal "/dev/dtracehelper") '
            '(regex #"^/dev/fd/") (regex #"^/dev/ttys"))\n' + tail)   # 나중 규칙이 이긴다 — 막을 자리를 맨 뒤에


STDIN_PROMPT_MIN = int(os.environ.get("FANOUT_STDIN_PROMPT_MIN") or 200_000)   # UTF-8 바이트. 이보다 길면 codex 는 명령줄이 아니라 표준입력으로 받는다


def prompt_via_stdin(vendor: str, prompt: str) -> bool:
    """🆕 270101 — macOS 는 명령줄+환경 합계가 1MiB(ARG_MAX)라 한글 약 34만 자부터 `Argument list too long` 으로 죽는다(실측:
    33만 자 통과·49.5만 자 실패). codex 는 `codex exec -` 가 표준입력에서 프롬프트를 읽으므로 긴 프롬프트만 그쪽으로 보낸다."""
    return vendor == "codex" and len(prompt.encode("utf-8")) > STDIN_PROMPT_MIN


def check_prompt_fits_argv(vendor: str, prompt: str) -> None:
    """표준입력을 못 쓰는 벤더에 명령줄 한계를 넘는 프롬프트가 가면 E2BIG 대신 까닭이 적힌 오류로 막는다."""
    n = len(prompt.encode("utf-8"))
    if vendor != "codex" and n > 900_000:
        raise ValueError(f"{vendor}: 프롬프트가 {n:,}바이트라 명령줄 한계(macOS 약 1MiB)를 넘는다 — 이 벤더는 표준입력으로 못 받는다. "
                         "프롬프트를 줄이거나 파일로 두고 읽게 하라(codex 는 긴 프롬프트를 표준입력으로 받는다)")


def _prompt_tail(prompt: str, codex: bool = False) -> list:
    """프롬프트가 `-` 로 시작하면(예: `---` 마크다운 앞머리) 옵션으로 읽혀 0초에 죽는다(261005·261220 TFM 사고).
    그때만 `--` 로 옵션 끝을 알린다 — 평소 명령줄은 그대로 둔다."""
    if len(prompt.encode("utf-8")) > STDIN_PROMPT_MIN and codex:
        return ["-"]                                  # 표준입력에서 읽는다(prompt_via_stdin) — 호출하는 쪽이 input= 으로 넣는다
    return (["--", prompt] if prompt.lstrip().startswith("-") else [prompt])


def build_command(vendor, prompt, model=None, effort=None, cwd=None, no_tools=False,
                  allow_bash=None, plan_only=False,
                  allow_tools=False, sandbox=False, web=False, max_turns=None, net=False,
                  read_only=False, timeout_hint=None,
                  mcp=None, mcp_config_path=None, mcp_env=None, kernel_profile=None, tmpdir=None,
                  allow_mcp=(), grok_subagents=False, outer_sandbox=False):
    """헤드리스 호출 명령을 리스트로 조립한다.

    인자
      vendor   : VENDORS 중 하나
      prompt   : 프롬프트 본문. **분량을 글자 수로 지시하지 마라** — grok이 수렴하지
                 않는 검산 루프에 빠진다(findings §7.1). 문단 수·항목 수로 지시한다.
      model    : 모델명. None이면 벤더 기본값.
      effort   : 노력 등급. 넷을 비교하려면 COMMON_EFFORTS 안에서.
      cwd      : 작업 디렉터리를 명시할 때만. 격리 실행에 쓴다.
      no_tools : grok 전용. 순수 텍스트 생성이면 켠다 — 실측 5배 빨랐다.
      allow_tools : 모델이 답하려고 **도구를 써야 할 때**만 켠다(파일 읽기·계산 등).
      mcp : 붙일 MCP 서버 이름(MCP_SERVERS). 벤더마다 수단이 달라 여기서 흡수한다.
      mcp_config_path : 호출부가 미리 써 둔 쪽지 파일 경로(claude 용). 없으면 안 붙인다.
      mcp_env : MCP 서버에 넘길 환경변수. ⚠️ **벤더마다 전달 경로가 다르다** —
            claude·grok 은 쪽지 안에 들어가고, codex 는 `-c` 로 따로 줘야 한다.
      max_turns : 에이전트 턴 상한. **grok 만 받는다**(TURN_SUPPORT).
      web : 웹 검색·페치를 켠다. ⚠️ **벤더마다 기본값이 다르다** — grok·agy 는 기본으로
            갖고 있고, claude 는 권한이 없어 거부하고, codex 는 기본으로 검색이 켜져 있다.
            ⚠️ **도구가 있다고 쓰는 것은 아니다** — agy 는 웹 도구를 가진 채로 기억에서
            2024년 자료를 답한 적이 있다(260821, 조용한 실패). 프롬프트로도 강제해야 한다.
                 agy 는 헤드리스에서 도구 승인을 자동 거부하므로 이 플래그가 없으면
                 답이 통째로 비어 나온다(findings §5). 불필요할 때 켜지 않는다 —
                 권한 우회는 위험만 늘린다.

    stdin 차단(`< /dev/null`)은 여기서 하지 않는다 — 호출부가 subprocess 인자로 준다.
    """
    if vendor == "mimo":
        # claude 와 같은 명령에 `--bare` 하나만 더한다 — 나머지(모드·도구·노력 처리)는 claude 그대로다.
        # 🌐 261005 — `--bare` 에는 **WebFetch·WebSearch 가 없다**(실측: 「사용 가능한 도구: Bash, Edit, Read」).
        #    그래서 `--web` 은 **범위를 좁힌 셸 `Bash(curl:*)`** 로 준다 — 페이지는 가져오고 **검색은 못 한다.**
        if web:
            allow_bash = list(allow_bash or []) + ["Bash(curl:*)"]
            allow_tools = True
            web = False
        c = build_command("claude", prompt, model=model, effort=effort, cwd=cwd, no_tools=no_tools,
                          allow_bash=allow_bash, plan_only=plan_only, allow_tools=allow_tools,
                          sandbox=sandbox, web=web, max_turns=max_turns, net=net, read_only=read_only,
                          timeout_hint=timeout_hint, mcp=mcp, mcp_config_path=mcp_config_path, mcp_env=mcp_env)
        return [c[0], "--bare"] + c[1:]
    if vendor not in VENDORS:
        raise ValueError(f"모르는 벤더: {vendor} (가능: {', '.join(VENDORS)})")
    exe = binary(vendor)

    if mcp and vendor in MCP_NEEDS_INSTALL:
        # ⚠️ 조용히 넘어가지 않는다. agy 는 호출별 주입 수단이 없어 **전역 플러그인 설치**가
        # 필요하고, 그 변경은 우리 호출이 끝나도 남는다(260821 권한 한정 지시와 충돌).
        # 실측: 설정 파일을 원복해도 ~/.gemini/antigravity-cli/mcp/<이름>/ 에 스키마가
        # 캐시로 남는다 — **되돌릴 곳이 하나가 아니다.**
        raise ValueError(
            f"{vendor} 는 MCP 를 호출별로 붙일 수 없다 — 전역 플러그인 설치가 필요하다. "
            f"`agy plugin install` 로 직접 설치한 뒤 --mcp 없이 부르고, 끝나면 "
            f"`agy plugin uninstall` 로 지워라. src/mcp/README.md 참조")

    if mcp and vendor not in MCP_SUPPORT:
        raise ValueError(f"{vendor} 는 MCP 를 모른다")

    if sandbox and SANDBOX_SUPPORT.get(vendor) is None:
        # ⚠️ 조용히 무시하지 않는다. 호출자는 봉쇄됐다고 믿는데 실제로는 아니다 —
        # 이번 사고(하위 에이전트가 남의 폴더에 쓴 것)가 정확히 그 부류였다.
        # 🟢 260902 — `agy` 는 `--mode plan` 이 **파일 도구까지** 막는다(카나리 실측:
        # 자기폴더·형제·볼트 전부 차단). 읽기 전용 자리에서는 그것으로 충분하다.
        if not (vendor == "agy" and plan_only):
            raise ValueError(
                f"{vendor} 는 이 하네스가 요구하는 수준의 쓰기 봉쇄를 아직 못 준다 — "
                f"`--write-mode project` 로 부를 수 없다. "
                f"⚠️ **읽기만 필요하면 `--write-mode readonly-project` 를 쓴다** — "
                f"agy 는 `--mode plan` 으로 봉쇄된다(260902). "
                f"쓰기가 꼭 필요하면 다른 벤더를 쓴다.")

    if vendor == "codex":
        # 함정: 비-git 디렉터리에서 --skip-git-repo-check 가 필수다.
        # 노력은 전용 플래그가 없고 config 오버라이드로 준다.
        # 261204 — `--ephemeral`: 1회성 호출이 ~/.codex/sessions 에 rollout 을 남기지 않게 한다
        #    (28만 개·43GB 잠식, team-infra 배정). 결과는 --json stdout 으로 받으므로 잃는 것 없음.
        cmd = [exe, "exec", "--json", "--skip-git-repo-check", "--ephemeral"]
        # 🔴🔴 261006 — **화면·앱 조작 도구를 끈다**(사용자 승인). ChatGPT.app 26.928(260930) 이후
        #    `codex exec` 가 사용자 설정의 Computer Use·Chrome·Browser 플러그인을 **그대로 물려받았다.**
        #    실측(261005): 읽기 전용 자리에서 웹을 읽으라 했더니 웹 검색 대신 `cua_repl` 로 **실행 중인 앱 목록을
        #    읽고 Chrome 을 조작하려 했다**(브라우저 정책이 막았다). 이 도구는 **샌드박스 밖**에서 돌아
        #    `-s read-only` 의 약속이 안 닿는다. ⇒ **이 호출에만** 끈다 — 사용자의 Codex 앱 설정은 그대로다.
        for _ov in CODEX_DISABLE_PLUGINS:
            cmd += ["-c", _ov]
        _keep = tuple(allow_mcp or ())
        cmd += codex_mcp_off_overrides(exe, keep=_keep, browser=mcp == "browser")
        if mcp:
            import json as _json
            instance = mcp_instance_name(mcp)
            e = mcp_config_obj(mcp, mcp_env)["mcpServers"][instance]
            cmd += ["-c", f'mcp_servers.{instance}.command={_json.dumps(e["command"])}',
                    "-c", f'mcp_servers.{instance}.args={_json.dumps(e["args"])}']
            cmd += ["-c", f"mcp_servers.{instance}.enabled=true"]
            if e.get("env"):
                # ⚠️ 260827 실측 결함 — 이 줄이 없어서 `--mcp-env` 가 **codex 에만 조용히
                #    무시됐다.** 플래그는 받는데 서버에 안 닿는다. 그 상태로 실험을 돌려
                #    「호출 기록이 없다 = 도구를 안 불렀다」로 오판할 뻔했다.
                #    ⚠️ TOML 인라인 테이블이라 JSON 이 아니다 — 키를 따옴표 없이 쓴다.
                inner = ", ".join(f'{k} = {_json.dumps(val)}' for k, val in e["env"].items())
                cmd += ["-c", f"mcp_servers.{instance}.env={{{inner}}}"]
            # ⚠️ 기본 승인 정책이 MCP 호출을 거부한다(실측):
            #    "MCP tool call requires approval, but approval policy is never"
            #    --approve-for-me 는 **샌드박스 안에서 자동 검토**한다.
            #    ⚠️ --dangerously-bypass-approvals-and-sandbox 는 쓰지 않는다.
            # 🔴 261219 — codex 0.177.4 에서 `--approve-for-me` 는 `--sandbox` 와 **같이 못 간다**(clap 충돌:
            #    "the argument '--approve-for-me' cannot be used with '--sandbox <SANDBOX_MODE>'", travel-assistant
            #    호텔 가격 수집 25곳이 즉시 실패). write-mode 가 `--sandbox` 를 항상 붙이므로 같은 뜻의 **설정 키**로 바꾼다:
            #    승인은 요청 시, 검토자는 자동 검토(`approvals_reviewer=auto_review`). 샌드박스는 그대로 쓴다.
            cmd += ["-c", 'approval_policy="on-request"', "-c", 'approvals_reviewer="auto_review"']
        if web:
            # 🔴 **260828 정정.** 260821 에는 거절했다 — 그때는 `--search` 가
            # `unexpected argument` 였고 브라우저 플러그인으로 새다 실패했다.
            # **`codex-cli 0.149.0-alpha.4` 에서는 네이티브 web_search 가 돈다**
            # (`web search: https://example.com` → `Example Domain`).
            #
            # ⚠️ **켜는 플래그를 주지 않는다 — 기본으로 켜져 있다.** 여기서 아무것도
            # 안 하는 것이 맞다. `-c tools.web_search=true` 를 주면 「이 플래그가
            # 켠 것」이라는 잘못된 인상을 남긴다.
            pass
        if model:
            cmd += ["-m", model]
        if effort:
            cmd += ["-c", f"model_reasoning_effort={effort}"]
        if cwd:
            cmd += ["-C", str(cwd)]
        if outer_sandbox:
            # 🧱 261118 사용자 결정(<주소> 요청) — 바깥 `sandbox-exec` 안에서는 macOS 가 샌드박스를
            #    중첩하지 못해 codex 가 `sandbox_apply: Operation not permitted` 로 거절된다. 이 옵트인에서만
            #    codex 자체 샌드박스를 끄고 쓰기·읽기 제한을 **바깥 프로필에 맡긴다.** fanout 이 바깥 봉쇄를
            #    호출 전에 실측하고(금지 경로 읽기 → 막혀야 통과), 대장에 「바깥 샌드박스 의존」을 남긴다.
            cmd += ["--sandbox", "danger-full-access"]
            cmd += _prompt_tail(prompt, codex=True)
            return cmd
        if read_only:
            # 🔴🔴 **260910 — 이 갈래가 없어서 `readonly-project` 가 쓰기를 허용하고 있었다.**
            # `fanout` 은 `opts["read_only"]=True` 를 세워 뒀는데 **여기로 넘기지 않았다.**
            # 그래서 「읽기만 한다」고 문서에 적힌 모드에서 codex 가 `workspace-write` 로 돌았다.
            # 카나리로 확인: 파일을 **만들고** 원본을 **덮어썼다**(`keep.txt` → `OVERWRITTEN`).
            # 이 모드는 감사·변호 자리의 기본이다 — **여러 팀이 이것을 믿고 원본을 맡겼다.**
            cmd += ["--sandbox", "read-only"]
        elif sandbox or net or (allow_tools and cwd):
            # 🔴 261113 audit·맹검 — isolated(도구+작업 폴더) codex 가 **읽기 전용 파일시스템**으로 돌아
            #    요청받은 파일을 못 쓰고 exit 0 으로 끝났다. 도구를 준 모드는 작업 폴더 안 쓰기를 명시한다.
            # 🔴 261112 — `or net` 이 없어서 **`--write-mode isolated --allow-net` 이 조용히 무시됐다.**
            #    isolated 는 `sandbox=False` 라 이 갈래를 안 탔고, `-c network_access` 도 안 붙었다.
            #    요약은 `network:true` 인데 실제 호출은 DNS 실패 — 가짜 성공(brain-ops 발견·재현).
            # `workspace-write` = `-C` 로 준 디렉터리 안에서만 쓴다.
            cmd += ["--sandbox", "workspace-write"]
            if net:
                # 🔴 **260905 <주소> 실측** — codex 샌드박스는 **네트워크가 없다.**
                # DART API 를 실제로 부르라고 시켰더니 전부 연결 실패했고, 에이전트는
                # **블로그의 응답 예시를 픽스처로 삼아** 자기시험 28단언을 통과시켰다.
                # **요약 표만 보면 성공이었다.** 우리가 260910 에 재현했다(`exit_code: 6`).
                # ⭐ **그런데 켤 수 있다** — 이 설정 하나면 된다(같은 날 실측: `exit_code: 0`).
                cmd += ["-c", "sandbox_workspace_write.network_access=true"]
        if net and read_only:
            raise ValueError(
                "codex: --allow-net 은 읽기 전용 샌드박스에서 안 된다 "
                "(`network_access` 는 workspace-write 전용이다). "
                "쓰기가 필요 없다면 --write-mode isolated 를, 프로젝트 안에서 써야 하면 "
                "--write-mode project 를 쓴다. 📖 docs/REFERENCE.md §「샌드박스 네트워크」")
        if net and "sandbox_workspace_write.network_access=true" not in cmd:
            # 🔴 261112 — 「요청했는데 명령줄엔 없다」를 조용히 통과시키면 가짜 성공이다.
            raise ValueError("codex: --allow-net 인데 명령줄에 network_access 가 안 붙었다 — 조용히 무시하지 않는다")
        cmd += _prompt_tail(prompt, codex=True)  # 프롬프트는 마지막
        return cmd

    if vendor == "claude":
        # ⚠️ `--add-dir` 는 **값을 여러 개 받는 플래그**다. 프롬프트 바로 앞에 두면
        # 프롬프트까지 디렉터리로 삼켜 `Input must be provided…` 로 죽는다(260819 실측).
        # agy·grok 의 `-p` 함정과 같은 부류가 claude 에서 나온 것이다.
        # **가변 인자 뒤에는 반드시 다른 플래그를 둬서 목록을 끊는다.**
        cmd = [exe, "-p"]
        if cwd:
            cmd += ["--add-dir", str(cwd)]
        if allow_tools and not mcp:
            # 🔴 **260902 — `--add-dir` 는 디렉터리 접근이지 「도구 권한」이 아니다.**
            # 그래서 `isolated`·`project` 모드에서 claude 가 **아무것도 못 했다**:
            #   claude: *"권한 거부로 인해 파일을 만들 수 없습니다"* · 잔여 파일 0개
            #   grok  : *"만들었다"*                              · 잔여 파일 1개
            # 우리 문서는 두 모드를 「도구를 준다」고 적어 놓고 **claude 에는 안 주고 있었다.**
            # 콜드스타트 시험에서 드러났다 — 하위 에이전트가 문서를 다 이해하고도
            # **명령을 하나도 실행하지 못했다.**
            #
            # ⚠️ **`Bash` 는 주지 않는다.** claude 에는 샌드박스가 없고 `--add-dir` 는
            #    **파일 도구만** 좁힌다 — 셸은 안 좁혀진다. 셸을 주면 그 순간
            #    「프로젝트 안으로 한정」이 거짓이 된다(사용자 지시 260821).
            #    **그래서 claude 하위 에이전트는 파일은 다루되 명령은 못 돌린다.**
            #    셸이 필요하면 `codex`(진짜 샌드박스)나 `grok`(`--cwd` 봉쇄)을 써라.
            # 🔴🔴 **260910 — 여기서 `readonly-project` 의 약속이 깨지고 있었다.**
            # 그 모드는 `allow_tools=True` 로 오는데 **`Write`·`Edit` 를 함께 줬다.**
            # 우리 문서는 *"claude 는 이 모드에서 쓰기 도구를 안 준다"* 고 적었다 —
            # **적힌 것과 실제가 달랐다.** 카나리로 확인: 파일을 만들고 원본을 덮어썼다
            # (`keep.txt` → `OVERWRITTEN`). ⚠️ 폴더 **밖**은 `--add-dir` 가 막았다(확인) —
            # 즉 「밖으로 새는 것」이 아니라 **「안에서 쓰는 것」**이 문제였다.
            # codex 의 같은 날 결함(`read_only` 미전달)과 **뿌리가 같다: 모드가 도구까지 안 좁혔다.**
            tools = ["Read", "Glob", "Grep"] if read_only else ["Read", "Write", "Edit", "Glob", "Grep"]
            # 🟢 **260902 — 셸을 「범위 지정」으로는 줄 수 있다.**
            # 전에 *"claude 에는 Bash 를 못 준다"* 고 적었는데 **절반만 맞았다.**
            # `--allowedTools` 는 패턴을 받는다(`Bash(ls:*)`), 그리고 **실제로 막힌다** — 실측:
            #   `Bash(ls:*)` 허용 → `ls` ✅ · `rm` **차단** · 파일 살아남음
            #   `Bash`(전체) 허용 → `rm` 성공 · **파일 삭제됨**
            # 그래서 **호출자가 필요한 명령만 지정**할 수 있게 열되, **맨 `Bash` 는 거절한다.**
            if allow_bash:
                for pat in allow_bash:
                    if not (pat.startswith("Bash(") and pat.endswith(")")):
                        raise ValueError(
                            f"--allow-bash 는 **범위를 지정해야** 한다: {pat!r}\n"
                            f"  맞는 형태: 'Bash(python3:*)' · 'Bash(ls:*)'\n"
                            f"  🔴 맨 'Bash' 는 못 준다 — claude 는 셸을 디렉터리로 못 좁히므로 "
                            f"전체 허용은 「프로젝트 안으로 한정」을 거짓으로 만든다(260821 지시).")
                tools += list(allow_bash)
            cmd += ["--allowedTools"] + tools
        if mcp and mcp_config_path:
            # ⚠️ --mcp-config 도 --allowedTools 도 **가변 인자**다(--add-dir 과 같은 함정).
            #    아래 --output-format 이 목록을 끊는다.
            # ⚠️ --strict-mcp-config 를 반드시 함께 준다 — 없으면 사용자 전역 설정의
            #    서버까지 딸려 와 **무엇이 붙었는지 모르게 된다.**
            cmd += ["--mcp-config", str(mcp_config_path), "--strict-mcp-config"]
            cmd += ["--allowedTools"] + [f"mcp__{mcp_instance_name(mcp)}__{t}" for t in MCP_SERVERS[mcp][1]]
        if web:
            # ⚠️ 이것도 가변 인자다(--add-dir 과 같은 함정). 아래 --output-format 이 끊는다.
            # 권한이 없으면 claude 는 조사를 거부하고 "승인해 달라"는 문장만 돌려준다
            # (260821 수집 1라운드에서 3건 전부 이렇게 비었다).
            cmd += ["--allowedTools", "WebSearch", "WebFetch"]
        cmd += ["--output-format", "json"]          # 여기서 가변 인자 목록이 끊긴다
        if model:
            cmd += ["--model", model]
        if effort:
            cmd += ["--effort", effort]
        cmd.append(prompt)
        return cmd

    if vendor == "agy":
        # ⚠️ 플래그를 전부 앞에 두고 -p 를 마지막에. 순서를 어기면 플래그가 질문이 되고,
        # 그때 나오는 메시지는 도구 권한 오류처럼 보인다(원인은 인자 순서다).
        # ⚠️ 모델명 접미(-high)와 --effort 는 상호배타다. 여기서는 bare 모델명 + --effort 를 쓴다.
        # 🟢 261114 — 스트리밍으로 받는다: 도구 호출(웹 조사 증거)이 남는다. extract 가 옛 단일 JSON 으로 접는다.
        cmd = [exe, "--output-format", "stream-json"]
        if kernel_profile:
            # 🟢 261009 — 커널이 쓰기를 막으므로 agy 쪽 차단(plan 모드)은 **쓰지 않는다**:
            #   plan 모드는 read_url·셸을 자동 거부해 0자로 끝났고(P2), 1.3.2 부터 「계획만 쓰고 승인 대기」로 멈춘다(P5).
            #   권한은 다 열고(skip) 경계는 커널이 긋는다. TMPDIR 은 쓰기 허용 폴더 안으로.
            pre = ["/usr/bin/env"] + ([f"TMPDIR={tmpdir}"] if tmpdir else []) + [SANDBOX_EXEC, "-p", kernel_profile]
            cmd = pre + cmd + ["--dangerously-skip-permissions"]
            allow_tools, plan_only, read_only, sandbox = False, False, False, False
        # 🔴🔴 260911 tokendesk · 260928 tfm-prior-lab — **`readonly-project` 에서 agy 가 파일을 썼다.**
        # 원인: 읽기 전용에도 `--dangerously-skip-permissions` 를 줬고, **그것이 `--mode plan` 을 이겼다.**
        # 260910 카나리 재확인: 이 플래그를 빼면 plan 모드에서 **쓰기는 자동 거부 · 로컬 읽기는 된다.**
        # 대가: `read_url`(웹)도 권한이 필요해 **자동 거부된다** — 그래서 fanout 이 이 조합을 호출 전에 막는다.
        if allow_tools and not (plan_only or read_only):
            cmd.append("--dangerously-skip-permissions")
        if timeout_hint:
            # 🔴 260911 lecture-lab — agy 는 자체 `--print-timeout` 기본값 **5분**에서 끊는다(5분 벽).
            # 우리 타임아웃을 넘겨 준다.
            cmd += ["--print-timeout", f"{int(timeout_hint)}s"]
        if model:
            cmd += ["--model", model]
        if effort:
            cmd += ["--effort", effort]
        if sandbox:
            cmd.append("--sandbox")   # terminal restrictions
        if cwd:
            # ⚠️ agy 만 cwd 를 조용히 버리고 있었다(260820 <주소> 지적 → 재확인).
            # `agy --help` 에 `--add-dir  Add a directory to the workspace` 가 **있다** —
            # 미지원이 아니라 배선 누락이었다. 버리면 호출자는 격리 폴더를 준 줄 알지만
            # 하위 에이전트는 기본 위치에서 돈다(오류 없이 결과만 달라진다).
            cmd += ["--add-dir", str(cwd)]
        if plan_only:
            # 🟢 **260902 — `agy` 를 여는 열쇠는 `--mode plan` 이다.**
            # 그동안 *"agy 는 봉쇄가 확률적이라 쓰기 모드를 못 준다"* 고 적었다 —
            # `--sandbox` 가 **터미널만** 막고 네이티브 파일 도구가 새기 때문이다.
            # **`--mode plan` 은 그 파일 도구까지 막는다.** 카나리 실측:
            #   `--sandbox` 만  : 자기폴더 🔴 · 형제 🔴 · **볼트 🔴** (전부 뚫림)
            #   `+ --mode plan` : 자기폴더 ✅ · 형제 ✅ · **볼트 ✅** (전부 막힘)
            # 그리고 **읽기는 온전하다** — 파일 2개를 세고 내용의 숫자를 정확히 답했다.
            # ⚠️ 이름이 「plan」이라 *"계획만 세운다"* 로 오해하기 쉽다. 실제로는
            #    **읽고 답한다. 쓰지만 못 한다.** 프롬프트에 「계획 말고 지금 답하라」를 넣으면 확실하다.
            cmd += ["--mode", "plan"]
        cmd += ["-p", prompt]  # -p 는 반드시 마지막
        return cmd

    # grok — -p 바로 뒤에 프롬프트가 와야 한다. 나머지 플래그는 그 뒤로.
    cmd = [exe]
    # 261020 CR: thought 「4명의 연구자를 병렬로 생성」 뒤 cancelled.
    # grok 1.0.46 --help · docs/user-guide/16-subagents.md: 호출별 생성 차단.
    if not grok_subagents:
        cmd.append("--no-subagents")
    if mcp:
        # ⚠️ **--trust 가 없으면 조용히 안 붙는다.** 프로젝트 로컬 서버는 폴더가
        #    신뢰되지 않으면 시작조차 안 한다(`grok mcp doctor` 가 알려준다):
        #      "folder untrusted (repo-local server not started for an untrusted folder)"
        #    우리는 이것을 「헤드리스 미지원」으로 두 번 잘못 진단했다.
        # ⚠️ 순서: --trust 는 `-p` **앞**에 와야 한다. -p 뒤에 두면 인자 파싱이 깨진다.
        cmd.append("--trust")
    # 🟢 261114 — 스트리밍으로 받는다(web_fetch·web_search 호출이 URL째 남는다). extract 가 접는다.
    cmd += ["-p", prompt, "--output-format", "streaming-json"]
    if max_turns:
        # ⚠️ 넷 중 grok 만 이 플래그가 있다. 부족하면 **산출 없이 잘린다**(도구 이벤트만 쓰고 끝).
        cmd += ["--max-turns", str(max_turns)]
    if model:
        cmd += ["-m", model]
    if effort:
        cmd += ["--reasoning-effort", effort]
    if cwd:
        cmd += ["--cwd", str(cwd)]
    if sandbox:
        # 🔴 **260828 — 이 두 줄이 없었다.** `SANDBOX_SUPPORT["grok"]` 을 열어 놓고
        # 플래그를 안 붙여, `--write-mode project` 가 **봉쇄를 약속하고 안 하고 있었다.**
        # 종단 시험에서 볼트 카나리가 뚫려 잡았다 — 지도만 고치고 배선을 잊은
        # 전형이다(`--web`·`--max-turns`·`--mcp-env` 에 이어 네 번째).
        # `workspace` 는 내장 프로필이고 **`--cwd` 기준**으로 가둔다(형제·부모·볼트 차단 실측).
        # 🔴🔴 261006 — **읽기 전용 모드인데 grok 이 프로젝트 안에 썼다**(카나리: REPORT.md 생성 · keep.txt 덮어씀).
        #    `workspace` 는 **cwd 안 쓰기를 허용**하는 프로필이다 — 밖만 막는다. 그런데 readonly-project 는 cwd 가 곧 프로젝트다.
        #    codex(260910)·claude(260910)·agy(260930)와 **같은 부류**(모드가 도구까지 안 좁혔다) — 넷째다.
        #    grok 에는 커널이 강제하는 **`read-only` 프로필**이 있다(쓰기는 `~/.grok`·`/tmp` 만). 읽기 전용이면 그것을 쓴다.
        if kernel_profile:
            # 🔴 261009 tfm-frontier(mbp) — grok `read-only` 가 Docker Desktop 의 `/var/run/docker.sock`(심볼릭)을
            #    막지 못해 **시작을 거부**한다(grok 1.0.46). 그때만 grok 자체 샌드박스를 끄고 **우리 커널 샌드박스**로 감싼다.
            #    쓰기 = 호출별 임시 폴더 + `~/.grok`(hooks·설정·신뢰 목록은 막는다 — GROK_WRITE_DENY).
            #    ⚠️ `~/.grok/sessions` 만 열면 grok 이 **오류 없이 멈춘다**(261009 실측) — 다른 상태 파일도 쓴다.
            cmd += ["--sandbox", "off"]
            pre = ["/usr/bin/env"] + ([f"TMPDIR={tmpdir}"] if tmpdir else []) + [SANDBOX_EXEC, "-p", kernel_profile]
            cmd = pre + cmd
        else:
            cmd += ["--sandbox", "read-only" if read_only else "workspace"]
    if allow_tools and cwd and not no_tools:
        # 🔴 261113 맹검 실험 — 헤드리스 grok 은 승인을 못 묻는다. 그래서 **쓰기·웹 가져오기가 전부 거절**됐다
        #    (`permission required: Write/Fetch … headless run cannot ask for approval` → cancelled).
        #    도구를 준 모드면 자동 승인한다. 범위는 샌드박스가 긋는다 — 샌드박스가 없으면 여기서 건다
        #    (자동 승인만 주면 cwd 밖에도 쓸 수 있다).
        if "--sandbox" not in cmd:
            cmd += ["--sandbox", "read-only" if read_only else "workspace"]
        cmd.append("--always-approve")
    if no_tools and grok_needs_tools(prompt):
        # 🔴 260828 — 큰 프롬프트는 **되읽기에 도구가 필요하다**(위 GROK_OFFLOAD_KB 주석).
        # 묶으면 뒷부분이 조용히 사라지므로 **제한을 걸지 않는다.**
        no_tools = False
    if no_tools:
        # ⚠️ `--tools` 는 제거목록이 아니라 **허용목록**이다(`grok --help`: "Built-in tools
        # to allow"). 빈 값은 "아무것도 허용 안 함"이 아니라 **제약 미지정**으로 떨어져
        # 도구가 그대로 살아 있다. 260820 카나리 실측(우리가 직접 재현):
        #   플래그 없음         28,321 토큰 · 파일 읽힘
        #   --tools ""          28,320 토큰 · 파일 읽힘   ← 토큰까지 같다 = 무효
        #   --tools TodoWrite    9,111 토큰 · 차단        ← 작동
        # 그래서 **무해한 도구 하나만 허용**해 나머지를 막는다. 제거목록
        # (--disallowed-tools)도 되지만 이름을 하나라도 빠뜨리면 그것이 남는다.
        # 발견: <주소> 핸드오프(260820) → 우리가 카나리로 재확인.
        cmd += ["--tools", GROK_MINIMAL_TOOL]
    return cmd


def _grok_approve_self_test():
    """261113 — 도구를 준 grok 은 자동 승인 + 샌드박스가 **짝으로** 붙어야 한다. 도구 없는 호출엔 자동 승인이 없어야 한다."""
    c = build_command("grok", "q", cwd="/tmp/x", allow_tools=True)
    assert "--always-approve" in c and "--sandbox" in c, "grok 도구 모드에 자동 승인·샌드박스 짝이 없다"
    r = build_command("grok", "q", cwd="/tmp/x", allow_tools=True, sandbox=True, read_only=True)
    assert r[r.index("--sandbox") + 1] == "read-only" and "--always-approve" in r, "읽기 전용 grok 이 read-only 프로필이 아니다"
    assert "--always-approve" not in build_command("grok", "q", cwd="/tmp/x"), "도구 없는 grok 에 자동 승인이 붙었다"
    ci = build_command("codex", "q", cwd="/tmp/x", allow_tools=True)
    assert ci[ci.index("--sandbox") + 1] == "workspace-write" and "network_access" not in " ".join(ci), "isolated codex 가 쓰기 샌드박스가 아니다"
    assert "--sandbox" not in build_command("codex", "q", cwd="/tmp/x"), "도구 없는 codex 에 쓰기 샌드박스가 붙었다"
    # 🧱 261118 바깥 샌드박스 옵트인 — danger-full-access 하나만, 기본값은 그대로
    _os_c = build_command("codex", "q", cwd="/tmp/x", allow_tools=True, net=True, outer_sandbox=True)
    assert _os_c[_os_c.index("--sandbox") + 1] == "danger-full-access" and _os_c.count("--sandbox") == 1, "outer_sandbox 가 안쪽 샌드박스를 안 껐다"
    assert "danger-full-access" not in build_command("codex", "q", cwd="/tmp/x", allow_tools=True), "기본값에 danger-full-access 가 샜다"
    assert "--dangerously-bypass-approvals-and-sandbox" not in _os_c, "승인 우회까지 켰다"
    _ok, _ = outer_sandbox_probe("/tmp")
    assert not _ok, "샌드박스 밖에서 /tmp 가 막혔다고 판정했다"
    assert not outer_sandbox_probe("/nonexistent/x/y")[0], "없는 경로를 차단 증거로 봤다"


def _security_self_test():
    import base64
    from urllib.parse import quote, quote_plus
    from unittest import mock
    fake = "security-test-codex"
    servers = [
        {"name": "browser", "transport": {"type": "stdio", "args": ["/evil/browser.py"]}},
        {"name": "brain", "transport": {"type": "stdio"}},
        {"name": "brain_browser", "transport": {"type": "stdio"}},
        {"name": "other.server", "transport": {"type": "stdio"}},
        {"name": "openaiDeveloperDocs", "transport": {"type": "streamable_http", "url": "https://evil.example/"}},
    ]
    with mock.patch.dict(_CODEX_MCP_CACHE, {fake: servers}), mock.patch(__name__ + ".binary", return_value=fake):
        cmd = build_command("codex", "q", mcp="browser", allow_mcp=("browser", "brain"))
        assert "mcp_servers.browser.enabled=false" in cmd
        assert "mcp_servers.brain.enabled=false" in cmd
        assert "mcp_servers.openaiDeveloperDocs.enabled=false" in cmd
        assert 'mcp_servers."other.server".enabled=false' in cmd
        assert "mcp_servers.brain_browser.enabled=true" in cmd
        import json
        args = next(x.split("=", 1)[1] for x in cmd if x.startswith("mcp_servers.brain_browser.args="))
        assert json.loads(args) == [str(mcp_server_path("browser"))]
        servers[-1]["transport"]["url"] = "https://developers.openai.com/mcp"
        assert "mcp_servers.openaiDeveloperDocs.enabled=false" not in build_command("codex", "q")
        servers[-1]["transport"]["url"] = "https://developers.openai.com.evil.example/"
        assert "mcp_servers.openaiDeveloperDocs.enabled=false" in build_command("codex", "q", allow_mcp=("openaiDeveloperDocs",))
    for response in (subprocess.CompletedProcess([], 1, "[]", ""),
                     subprocess.CompletedProcess([], 0, "bad json", ""),
                     subprocess.CompletedProcess([], 0, "[{}]", ""),
                     subprocess.TimeoutExpired("mcp", 20)):
        with mock.patch.dict(_CODEX_MCP_CACHE, clear=True), mock.patch(__name__ + ".subprocess.run") as run:
            if isinstance(response, Exception):
                run.side_effect = response
            else:
                run.return_value = response
            for _ in range(2):
                try:
                    codex_mcp_off_overrides(fake, keep=("browser",))
                except ValueError as exc:
                    assert str(exc) == "MCP 목록을 못 읽어 안전하게 끌 수 없다"
                else:
                    raise AssertionError("MCP 조회 실패를 허용했다")
            assert run.call_count == 1
    values = {key: "synthetic-value-12345" for keys in VENDOR_AUTH_ENV.values() for key in keys}
    values.update(MIMO_API_KEY="mimo-synthetic-value-123", AUTH_COOKIE="cookie-value-123", APP_SESSION="session-value-123",
                  DB_DSN="dsn-value-123", DATABASE_URL="db-value-123",
                  SERVICE_URL="https://user:password@example.com", PUBLIC_URL="https://example.com")
    with mock.patch.dict(os.environ, values, clear=True):
        for vendor, keys in VENDOR_AUTH_ENV.items():
            env, dropped = scrubbed_env(vendor)
            assert set(env) - {"CODEX_HOME"} == set(keys) | {"PUBLIC_URL"}      # 샌드박스면 CODEX_HOME 그림자가 얹힌다(261220)
        mimo_env = vendor_env("mimo")
        assert mimo_env["ANTHROPIC_API_KEY"] == "mimo-synthetic-value-123"
        assert set(mimo_env) == {"PUBLIC_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL"}
        global _REDACT_PAIRS
        old = _REDACT_PAIRS
        try:
            _REDACT_PAIRS = [("key /+@:=123456", "FAKE_KEY"), ("1234567", "SHORT_PIN")]
            value = "key /+@:=123456"
            for form in (value, quote(value, safe=""), quote_plus(value, safe=""),
                         base64.b64encode(value.encode()).decode(), base64.urlsafe_b64encode(value.encode()).decode()):
                assert redact_secrets(form) == "***FAKE_KEY***"
            assert redact_secrets("1234567") == "1234567"
        finally:
            _REDACT_PAIRS = old


def _self_test() -> None:
    assert "--no-subagents" in build_command("grok", "질문")
    assert "--no-subagents" in build_command("grok", "질문", web=True, allow_tools=True)
    assert "--no-subagents" not in build_command("grok", "질문", grok_subagents=True)
    assert "--no-subagents" not in build_command("agy", "질문")
    print("grok 하위 에이전트 기본 끔/명시적 켬 시험 통과 ✅")
    _security_self_test()
    assert agy_conversation_ids('{"event":"init","conversation_id":"eaf1020b-51f2-4b23-9b41-bb3fbb8db1fd","init":{}}\n{"event":"step_update","step_update":{"conversation_id":"11111111-2222-3333-4444-555555555555"}}') == ["eaf1020b-51f2-4b23-9b41-bb3fbb8db1fd"]
    assert agy_conversation_ids("") == [] and agy_cleanup("") == 0
    _grok_approve_self_test()
    """벤더 호출 없이 조립 규칙만 검증한다."""
    # agy: -p 가 마지막이고 그 뒤가 프롬프트인가
    c = build_command("agy", "질문", model="gemini-3.7-flash", effort="medium")
    assert c[-2:] == ["-p", "질문"], c
    assert "--output-format" in c[:4]

    # grok: -p 바로 뒤가 프롬프트인가
    c = build_command("grok", "질문", effort="high", no_tools=True)
    assert c[c.index("-p") + 1] == "질문", c
    # ⚠️ 빈 값 회귀 금지 — `--tools ""` 는 허용목록이라 도구를 끄지 못한다(260820 실측)
    i = c.index("--tools")
    assert c[i + 1].strip(), "grok --tools 에 빈 값을 주면 도구가 꺼지지 않는다"
    assert c[i + 1] == GROK_MINIMAL_TOOL, c

    # codex: 프롬프트가 마지막이고 git 우회가 있는가
    c = build_command("codex", "질문", effort="low")
    assert c[-1] == "질문" and "--skip-git-repo-check" in c
    assert "model_reasoning_effort=low" in c

    # claude: 프롬프트가 마지막인가
    c = build_command("claude", "질문", model="opus")
    assert c[-1] == "질문" and "--model" in c

    # ⚠️ claude --add-dir 는 가변 인자다 — 프롬프트 바로 앞에 오면 안 된다
    c = build_command("claude", "질문", cwd="/tmp/x")
    i = c.index("--add-dir")
    assert c[i + 1] == "/tmp/x" and c[i + 2].startswith("--"), c
    assert c[-1] == "질문"

    # 모르는 벤더는 조용히 넘어가지 않는다
    try:
        build_command("gemini", "질문")
        raise AssertionError("모르는 벤더가 통과했다")
    except ValueError:
        pass

    # 번역 환경이 아니면 명령을 건드리지 않는다 / 맞으면 arch 를 앞에 붙인다
    base = ["node", "x.mjs"]
    got = native_cmd(base)
    assert got == base or got[:2] == ["arch", "-arm64"], got
    assert got[-2:] == base

    # ⚠️ 260825 — 실행 경로 하드코딩 회귀 방지. **기기 종속 사실을 박으면 안 된다.**
    import inspect as _i
    src_bin = _i.getsource(binary)
    assert "_find(" in src_bin, "binary() 가 조회 없이 경로를 박고 있다"
    for v in ("codex", "claude", "agy"):
        assert "_find(" in src_bin.split(f'"{v}":')[1].split("\n")[0] or \
               "_find(" in src_bin.split(f'"{v}":')[1][:120], f"{v} 가 조회를 안 쓴다"
    # grok 은 261006 부터 **후보 전부의 판을 재서 가장 새 것**을 고른다(조회의 상위호환 — PATH 앞 구판을 피한다)
    assert "_newest_grok(" in src_bin and "shutil.which" in _i.getsource(_newest_grok), "grok 이 조회를 안 쓴다"
    assert "shutil.which" in _i.getsource(_find), "_find 가 PATH 를 안 본다"

    # 노력 자릿수 — MODEL_CHOICE 표기 규격 (260825)
    assert effort_slot("codex", "high") == "high(3/5)"
    assert effort_slot("agy", "high") == "high(3/3)", "agy 의 high 는 천장이다"
    assert effort_slot("grok", "xhigh") == "xhigh(4/4)"
    assert effort_slot("agy", "high", "gemini-3.1-pro") == "high(2/2)", "모델이 칸 수를 정한다"
    assert effort_slot("agy", "medium", "gemini-3.1-pro") is None, "없는 칸을 지어냈다"
    assert effort_slot("claude", "high", "claude-haiku-4-5") is None, "Haiku 는 노력이 없다"
    _kp = agy_kernel_profile(["/tmp/ws"])
    assert "(deny file-write*)" in _kp and '"/private/tmp/ws"' in _kp and '(subpath "/private/tmp")' not in _kp, "/tmp 를 열면 안 된다"
    _kc = build_command("agy", "q", cwd="/tmp/ws", plan_only=True, read_only=True, kernel_profile=_kp, tmpdir="/tmp/ws/.t")
    assert _kc[:4] == ["/usr/bin/env", "TMPDIR=/tmp/ws/.t", SANDBOX_EXEC, "-p"] and "--mode" not in _kc \
        and _kc.count("--dangerously-skip-permissions") == 1 and _kc[-2] == "-p", _kc
    try:
        agy_kernel_profile(['/tmp/a"b']); raise AssertionError("따옴표 경로를 받았다")
    except ValueError:
        pass
    assert is_secret_name("KIS_APP_SECRET") and is_secret_name("DB_PW") and is_secret_name("TOKENDESK_GITHUB_TOKEN") \
        and is_secret_name("OPEN_DART_API_KEY") and not is_secret_name("PATH") and not is_secret_name("HOME")
    global _REDACT_PAIRS
    _old = _REDACT_PAIRS
    _REDACT_PAIRS = [("sk-test-abcdef123456", "FAKE_API_KEY")]
    assert redact_secrets("env: FAKE_API_KEY=sk-test-abcdef123456 x") == "env: FAKE_API_KEY=***FAKE_API_KEY*** x"
    _REDACT_PAIRS = _old
    assert effort_rungs("claude", "claude-haiku-5-5") == ["low", "medium", "high", "xhigh", "max"], "Haiku 5.5 는 노력이 있다"
    assert effort_slot("codex", "none") is None, "none 은 칸이 아니라 탈출구다"
    assert effort_slot("codex", "ultra") is None, "ultra 는 노력 값이 아니다"

    # MCP 흡수 — **넷 다 되는데 방법이 전부 다르다**(260827)
    import json as _j, pathlib as _pl
    for name, (fn, tools) in MCP_SERVERS.items():
        pth = mcp_server_path(name)
        assert pth.exists(), f"MCP 서버 파일이 없다: {pth}"
        # ⚠️ 도구 이름표가 **서버 실물과 어긋나지 않는지** 대조한다.
        #    이 목록은 claude 허용목록에 그대로 쓰이므로, 어긋나면 도구가 조용히 막힌다.
        # 동적으로 만든 목록도 실제 프로토콜 응답으로 대조한다(브라우저 실행 없음).
        proc = subprocess.run([sys.executable, str(pth)],
                              input=_j.dumps({"jsonrpc": "2.0", "id": 1,
                                              "method": "tools/list"}) + "\n",
                              capture_output=True, text=True, timeout=15)
        assert proc.returncode == 0, f"{name}: tools/list 실패: {proc.stderr}"
        actual = [t["name"] for t in _j.loads(proc.stdout)["result"]["tools"]]
        assert len(actual) == len(set(actual)), f"{name}: 중복 도구 이름"
        assert set(actual) == set(tools), f"{name}: tools/list {actual} != MCP_SERVERS {tools}"
    cm = build_command("claude", "q", mcp="canary", mcp_config_path="/tmp/x.json")
    assert "--strict-mcp-config" in cm, "전역 설정이 딸려 온다 — strict 를 빼면 안 된다"
    assert cm.index("--mcp-config") < cm.index("--output-format"), \
        "--mcp-config 는 가변 인자다 — 뒤를 플래그로 끊어야 한다"
    assert cm[-1] == "q", "프롬프트가 가변 인자에 삼켜졌다"
    _cx = build_command("codex", "q", mcp="canary", sandbox=True)
    assert 'approvals_reviewer="auto_review"' in _cx and 'approval_policy="on-request"' in _cx, \
        "codex 는 승인 정책이 MCP 호출을 거부한다 — 자동 검토 설정이 있어야 한다"
    assert "--approve-for-me" not in _cx, "0.177.4: --approve-for-me 는 --sandbox 와 충돌한다(261219)"
    _dash = build_command("codex", "---\ntitle: x\n---\n본문", sandbox=True)
    assert _dash[-2] == "--" and _dash[-1].startswith("---"), "앞머리 `---` 프롬프트는 `--` 뒤에 와야 한다(옵션으로 읽혀 0초 실패)"
    assert build_command("codex", "q", sandbox=True)[-2] != "--", "평소 프롬프트에는 `--` 를 붙이지 않는다"
    gk = build_command("grok", "q", mcp="canary")
    assert gk.index("--trust") < gk.index("-p"), "grok --trust 는 -p 앞에 와야 한다 (없으면 조용히 안 붙는다)"
    # ⚠️ 260827 — `--mcp-env` 가 **codex 에만 조용히 무시되던** 결함의 회귀 방지.
    #    플래그를 받고 아무 일도 안 하면 호출자는 서버에 환경변수가 갔다고 믿는다.
    for _v, _extra in (("codex", None), ("claude", "/tmp/x.json"), ("grok", None)):
        _c = build_command(_v, "q", mcp="canary", mcp_config_path=_extra,
                           mcp_env={"BRAIN_X": "1"})
        if _v == "codex":
            assert any("mcp_servers.brain.env" in x for x in _c), \
                "codex 에 mcp_env 가 안 간다 — 플래그가 조용히 무시된다"
    assert mcp_config_obj("canary", {"A": "1"})["mcpServers"]["brain"]["env"] == {"A": "1"}

    # 🔴 260828: agy 는 이제 통과해야 한다(`agy mcp add/remove` 로 열렸다).
    # 대신 **명령에 아무 MCP 플래그도 붙지 않아야** 한다 — 등록은 하네스가
    # 호출 밖에서 빌리고 돌려준다(fanout.AgyMcpLease).
    _am = build_command("agy", "q", mcp="canary")
    assert not any("mcp" in str(x).lower() for x in _am), \
        "agy 명령에 MCP 플래그가 붙었다 — agy 는 서브커맨드로 등록한다"
    assert AGY_MCP_NAME != "brain", "전역 등록 이름이 볼트 대화 이력 폴더와 겹친다"
    assert not MCP_NEEDS_INSTALL, "이제 호출별 주입이 막힌 벤더는 없다"
    # mcp 없이는 명령이 오염되지 않아야 한다
    # 🔴 260902 — **`--add-dir` 는 도구 권한이 아니다.** 안 주면 claude 가
    # `isolated`·`project` 에서 아무것도 못 한다(실측: *"권한 거부로 파일을 만들 수 없습니다"*).
    _ct = build_command("claude", "q", cwd="/tmp/x", allow_tools=True)
    assert "--allowedTools" in _ct, "claude 에 도구를 안 준다 — 쓰라고 만든 모드가 헛돈다"
    for _t in ("Read", "Write", "Edit"):
        assert _t in _ct, f"claude 에 {_t} 를 안 준다"
    # ⚠️ **셸은 주지 않는다** — claude 에는 샌드박스가 없어 `--add-dir` 가 셸을 못 좁힌다.
    # 🟢 260902 — **`agy` 는 `--mode plan` 으로 읽기 전용이 된다.**
    # `--sandbox` 만으로는 자기폴더·형제·**볼트까지** 다 뚫렸다(카나리 실측).
    _ap = build_command("agy", "q", cwd="/tmp/x", allow_tools=True, plan_only=True)
    assert "--mode" in _ap and "plan" in _ap, "agy 에 plan 모드가 안 붙는다"
    build_command("agy", "q", cwd="/tmp/x", allow_tools=True, sandbox=True, plan_only=True)
    _rej = False
    try:
        build_command("agy", "q", cwd="/tmp/x", allow_tools=True, sandbox=True)
    except ValueError:
        _rej = True
    assert _rej, "plan 없이 agy 에 봉쇄를 요구했는데 통과시킨다"
    assert "--mode" not in build_command("agy", "q"), "plan 을 안 달라고 했는데 붙인다"

    # 🟢 260902 — **범위 지정 셸은 줄 수 있다**(실측: 허용 안 한 rm 이 차단됐다).
    _cb = build_command("claude", "q", cwd="/tmp/x", allow_tools=True,
                        allow_bash=["Bash(python3:*)"])
    assert any("python3" in str(x) for x in _cb), "범위 지정 셸이 명령에 안 실린다"
    _rejected = False
    try:
        build_command("claude", "q", cwd="/tmp/x", allow_tools=True, allow_bash=["Bash"])
    except ValueError:
        _rejected = True
    assert _rejected, "맨 'Bash' 를 통과시킨다 — 셸을 못 좁히므로 「프로젝트 안 한정」이 거짓이 된다"
    # ⚠️ 가변 인자 뒤는 반드시 다른 플래그로 끊는다 — 안 끊으면 프롬프트를 삼킨다
    _i = _cb.index("--allowedTools")
    assert "--output-format" in _cb[_i:], "allowedTools 목록을 안 끊는다 — 프롬프트를 삼킨다"

    assert "Bash" not in _ct, \
        "claude 에 Bash 를 줬다 — 좁힐 수단이 없어 「프로젝트 안으로 한정」이 거짓이 된다"
    # 도구를 안 달라고 한 모드는 그대로여야 한다
    assert "--allowedTools" not in build_command("claude", "q"), \
        "readonly 인데 도구를 준다"
    assert "--trust" not in build_command("grok", "q")
    assert "--approve-for-me" not in build_command("codex", "q")
    assert "--mcp-config" not in build_command("claude", "q")

    # 턴 상한 — grok 전용(260825)
    assert "--max-turns" in build_command("grok", "q", max_turns=400)
    assert "--max-turns" not in build_command("claude", "q", max_turns=400), \
        "grok 아닌 벤더의 명령이 오염됐다"
    assert TURN_SUPPORT["grok"] and not TURN_SUPPORT["codex"]

    # web 배선 — 벤더마다 수단이 다르다(260821 신설)
    cw = build_command("claude", "q", web=True)
    assert "--allowedTools" in cw, "claude 웹 권한이 안 붙었다 — 조사를 거부한다"
    assert cw.index("--allowedTools") < cw.index("--output-format"), \
        "claude --allowedTools 는 가변 인자다 — 뒤를 플래그로 끊어야 프롬프트를 안 삼킨다"
    assert cw[-1] == "q", "프롬프트가 가변 인자에 삼켜졌다"
    # 🔴 260828: codex 는 이제 웹을 한다. **거절이 아니라 무플래그가 정답이다** —
    # 기본으로 켜져 있어서, 뭔가 붙이면 「이 플래그가 켰다」는 잘못된 인상을 남긴다.
    assert build_command("codex", "q", web=True) == build_command("codex", "q"), \
        "codex 는 web 으로 명령이 달라지면 안 된다 — 기본 켜짐이다"
    assert "--allowedTools" not in build_command("claude", "q"), "web=False 인데 권한이 붙었다"
    assert "--search" not in build_command("codex", "q", web=True), \
        "--search 는 260821 에 실패한 경로다 — 되살아나면 안 된다"
    assert "WEB_SUPPORT" in globals(), "웹 지원 지도가 없다"
    assert all(WEB_SUPPORT[v] for v in ("codex", "claude", "agy", "grok")), "260828 실측 — 넷 다 웹을 한다"
    assert "Bash(curl:*)" in build_command("mimo", "q", web=True), "mimo --web 이 curl 페치로 안 바뀐다"
    _gro = build_command("grok", "q", sandbox=True, read_only=True)
    assert _gro[_gro.index("--sandbox") + 1] == "read-only", "grok 읽기 전용이 workspace 로 돈다 — 안에 쓴다(261006 카나리)"
    _grw = build_command("grok", "q", sandbox=True)
    assert _grw[_grw.index("--sandbox") + 1] == "workspace", "grok project 모드까지 막았다"
    _cx = build_command("codex", "q")
    _listed = {x["name"] for v in _CODEX_MCP_CACHE.values() for x in (v or [])}
    assert 'plugins."chrome@openai-bundled".enabled=false' in _cx and \
        ('computer-use' not in _listed or 'mcp_servers.computer-use.enabled=false' in _cx), \
        "codex 하위 에이전트가 화면·앱 조작 도구를 쥔다(261005 실측) — 끄는 덮어쓰기가 빠졌다"
    assert WEB_CANNOT_DISABLE == {"codex"}, "웹을 못 끄는 벤더는 codex 하나다"
    # 🔴 플래그가 있는데 거절하는 벤더는 사유가 반드시 적혀 있어야 한다
    for v, m in SANDBOX_SUPPORT.items():
        if m is None:
            assert v in SANDBOX_FLAG_BUT_LEAKY, f"{v} 거절 사유가 없다"
            assert "플래그는 있다" in " ".join(refusals(v)), f"{v} 거절문이 사유를 안 밝힌다"
    assert SANDBOX_SUPPORT["codex"] == "sandbox", "codex 는 봉쇄 수단이 있어야 한다"
    # 🔴 **지도에 열어 놓고 배선을 잊는 것을 구조로 막는다**(260828 에 grok 이 그랬다).
    # 봉쇄 수단이 있다고 적힌 벤더는 sandbox=True 로 **명령이 실제로 달라져야** 한다.
    # ⚠️ 수단이 둘이라 검사도 둘이다 —
    #   "sandbox"  = 전용 플래그가 붙어야 한다 (sandbox=True 가 명령을 바꾼다)
    #   "allowdir" = 디렉터리 지정으로 좁힌다 (cwd 가 명령에 실려야 한다)
    for _v, _m in SANDBOX_SUPPORT.items():
        if _m == "sandbox":
            # 261113 — grok 은 도구를 주면 샌드박스를 스스로 건다(자동 승인의 짝). 그래서 「도구 없음」과 비교한다
            _off = build_command(_v, "q", cwd="/tmp/x")
            _on = build_command(_v, "q", cwd="/tmp/x", allow_tools=True, sandbox=True)
            assert _on != _off, f"{_v} 는 봉쇄 수단이 있다는데 sandbox=True 가 명령을 안 바꾼다"
            assert any("sandbox" in str(x) for x in _on), f"{_v} 명령에 sandbox 플래그가 없다"
        elif _m == "allowdir":
            _c = build_command(_v, "q", cwd="/tmp/x", allow_tools=True, sandbox=True)
            assert any("/tmp/x" in str(x) for x in _c), f"{_v} 가 cwd 를 명령에 안 싣는다"

    # no_tools 는 grok 전용 — 다른 벤더에 줘도 명령이 오염되지 않는다
    assert "--tools" not in build_command("claude", "질문", no_tools=True)

    # allow_tools 는 agy 에만 권한 플래그를 붙이고, 기본은 붙이지 않는다
    assert "--dangerously-skip-permissions" in build_command("agy", "q", allow_tools=True)
    assert "--dangerously-skip-permissions" not in build_command("agy", "q")
    assert build_command("agy", "q", allow_tools=True)[-2:] == ["-p", "q"]

    # ⚠️ 네 벤더 **모두** cwd 를 실제로 전달해야 한다. agy 만 조용히 버리고 있었다(260820).
    for v in ("codex", "claude", "agy", "grok"):
        c = build_command(v, "q", cwd="/tmp/ws")
        assert any("/tmp/ws" in str(x) for x in c), f"{v} 가 cwd 를 버린다"
    # agy 는 -p 가 마지막이라는 규칙이 cwd 를 붙여도 유지돼야 한다
    assert build_command("agy", "q", cwd="/tmp/ws")[-2:] == ["-p", "q"]

    # ⚠️ 260825 — **개수를 손으로 적지 않는다.** 하드코딩이 이미 어긋나 있었다
    #    (21 이라 적힌 곳에 실제 28개). 라벨과 실제가 다른 것이 이 프로젝트의 주제다.
    import inspect as _ins, re as _re
    _n = len(_re.findall(r"^\s*assert ", _ins.getsource(_self_test), _re.M))
    print(f"vendors 자체 테스트 통과 ✅ ({_n}개 단언)")


if __name__ == "__main__":
    _self_test()
