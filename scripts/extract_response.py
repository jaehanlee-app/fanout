#!/usr/bin/env python3
"""벤더 4종의 구조화 출력에서 답변 본문·비용·토큰을 뽑아내는 추출기.

왜 필요한가: 네 벤더가 같은 `--output-format json`을 지원하지만 **답변이 담기는 키가 전부
다르다**(codex=JSONL 이벤트 스트림, claude=`result`, agy=`response`, grok=`text`).
팬아웃 결과를 한 자리에서 비교하려면 이 차이를 한 번 흡수해야 한다.

또한 이 추출기는 **정량 제약 검증의 전제**다 — 하위 에이전트의 자기보고 글자수는 틀린다
(260817 실측: Claude가 683자를 "599자"로 보고). 본문을 뽑아 우리가 직접 세야 한다.

표준 라이브러리만 쓴다. 사용법은 `--help` 참조.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

# 벤더별 답변 본문이 담기는 최상위 키. codex는 JSONL이라 별도 처리한다.
RESPONSE_KEY = {"claude": "result", "agy": "response", "grok": "text", "mimo": "result"}

# 벤더별 비용 필드. codex·agy는 비용을 제공하지 않는다(토큰만).
COST_KEY = {"claude": "total_cost_usd", "grok": "total_cost_usd"}

VENDORS = ("codex", "claude", "agy", "grok", "mimo")
# ⚠️ mimo 는 COST_KEY 에 **일부러 없다** — claude CLI 가 내는 `total_cost_usd` 는 **Anthropic 단가로 지은 값**이라
#    MiMo 크레딧과 무관하다. 「벤더보고」로 적으면 틀린 금액이 진짜처럼 남는다 → 크레딧 환산(「추정」)을 쓴다.

# ⚠️ 한도 소진이 **본문으로** 오는 경우가 있다. 260819 실측: claude 가 세션 한도에 걸리자
# `result` 에 "You've hit your session limit · resets 2:30pm" 만 담아 주고,
# `error` 는 null, 종료코드는 0, stderr 는 비어 있었다. **오류 신호가 하나도 없다.**
# 이걸 안 잡으면 한도 메시지가 정상 답변인 척 산출물에 저장된다(실제로 프롬프트로 저장됐다).
# codex 는 이벤트로, agy 는 error 필드로 알려주지만 claude 는 이 경로가 유일하다.
LIMIT_PATTERNS = (
    "hit your session limit",
    "hit your usage limit",
    "usage limit reached",
    "rate limit exceeded",
    "quota exceeded",
    "한도에 도달",
    # 🔴 260920 `<주소>` — claude **개인 지출 한도** 문구가 성공으로 집계됐다(144자, 판정 `-`)
    "spend limit",
    "hit your individual",
    "/usage-credits",
    # 🔴 260918 `<주소>` — grok **잔액 소진** 402
    "balance exhausted",
    "payment required",
)

# 🔴 **260831 — 인증 실패가 같은 경로로 들어왔다**(`<주소>` 신고).
# `claude` 자리 **11개가 전부 죽었는데 하네스는 11개 다 성공으로 셌다.** 본문은 이것뿐이었다:
#   `Failed to authenticate: OAuth session expired and could not be refreshed`  (72바이트)
# 종료코드 0 · `error` null · stderr 비어 있음 — **오류 신호가 하나도 없다.**
#
# ⚠️ 260819 에 한도 소진으로 **정확히 같은 사고**를 겪고 `LIMIT_PATTERNS` 를 만들었는데,
# **목록에 한도 문구만 넣었다.** 기전이 같은데 목록이 좁아 두 번째를 놓쳤다.
# **그래서 「한도」가 아니라 「본문으로 오는 실패」로 이름과 범위를 넓힌다.**
AUTH_PATTERNS = (
    "failed to authenticate",
    "oauth session expired",
    "could not be refreshed",
    "authentication failed",
    "invalid api key",
    "unauthorized",
    "please log in",
    "please run /login",
    "not logged in",
    "credentials",
    "인증에 실패",
    "로그인이 필요",
)

# 🔴 **260902 — 모델 오류도 같은 문으로 들어온다.**
# `claude-fable-5` 가 `5.1` 로 올라간 것을 확인하다 나왔다. 잘못된 모델명을 주면
# **본문에 오류가 담기고 판정은 성공**이었다(둘 다 종료코드 0 · `error` null):
#   `API Error: 400 Claude Code 2.1.233 does not support this model; version 2.1.251 or newer…`
#   `There's an issue with the selected model (claude-banana-9). It may not exist…`
# ⚠️ **이게 인증 실패보다 나쁘다** — 없는 모델을 불러도 「성공」이라 **하위 에이전트가
# 오류 문구를 산출물로 받는다.** 우리 카나리(`banana`)조차 통과했다.
MODEL_ERROR_PATTERNS = (
    "api error",
    "does not support this model",
    "may not exist or you may not have access",
    "issue with the selected model",
    "model not found",
    "invalid model",
    "unknown model",
)

# 본문이 사실은 실패 통보인 경우 — 종류별 라벨.
FAILURE_PATTERNS = (
    ("한도 소진", LIMIT_PATTERNS),
    ("인증 실패", AUTH_PATTERNS),
    ("모델 오류", MODEL_ERROR_PATTERNS),
)

# 짧은 본문만 검사하는 이유: 긴 글이 우연히 이 문구를 인용할 수 있다.
# 실패 통보는 항상 짧다(실측: 한도 안내 ~60자 · 인증 실패 72바이트).
FAILURE_MAX_CHARS = 300


def limit_message(text: str):
    """본문이 사실은 **실패 통보**인지 판정한다. 짧고 패턴이 맞을 때만 잡는다.

    ⚠️ 이름은 옛 것을 유지한다(호출부가 여럿). 범위는 한도 + 인증이다.
    """
    t = (text or "").strip()
    if len(t) > FAILURE_MAX_CHARS:
        return None
    low = t.lower()
    for label, pats in FAILURE_PATTERNS:
        for pat in pats:
            if pat.lower() in low:
                return (f"{label} — 벤더가 본문으로 알려왔다: {t[:200]}"
                        f"  📖 README.md §「뭔가 이상할 때」")
    return None


def _extract_codex(raw: str) -> dict:
    """codex의 JSONL 이벤트 스트림에서 마지막 agent_message·usage·오류를 뽑는다.

    ⚠️ **오류도 이벤트로 온다.** codex는 종료코드 1을 내면서 stdout에 `type:"error"`와
    `type:"turn.failed"` 줄을 싣는다(260819 실측: 사용 한도 소진). 이 줄을 안 읽으면
    본문이 빈 채로 error=None이 되어 **실패가 성공처럼 통과한다** — agy의 `error` 필드를
    처음에 안 읽어 조용한 실패로 오인했던 것과 같은 부류의 사고다.
    """
    text, usage, error = "", {}, None
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue  # "Reading additional input from stdin..." 같은 비-JSON 잡음
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        etype = event.get("type")
        if etype == "item.completed":
            item = event.get("item", {})
            if item.get("type") == "agent_message":
                text = item.get("text", "")
        elif etype == "turn.completed":
            usage = event.get("usage", {})
        elif etype == "error":
            error = event.get("message") or "error 이벤트 (메시지 없음)"
        elif etype == "turn.failed":
            error = (event.get("error") or {}).get("message") or error or "turn.failed"
    # 🔴 260926 `<주소>` — **끝나지 않은 스트림이 통과했다.**
    # `turn.started` 는 있는데 `turn.completed`·`turn.failed`·`error` 가 없으면 **중간에 끊긴 것**이다.
    # 그때 마지막 `agent_message` 는 「…하겠습니다」 같은 중간 보고일 수 있다(실측 228자).
    # 반대로 완주한 쪽은 `turn.completed` 가 있다 — **구조로 가른다.** 문구로 추측하지 않는다.
    started = '"turn.started"' in raw
    ended = any(k in raw for k in ('"turn.completed"', '"turn.failed"', '"type":"error"', '"type": "error"'))
    if started and not ended and not error:
        error = ("스트림이 끝나지 않았다 — `turn.started` 뒤 `turn.completed` 가 없다"
                 "(중간에 끊긴 호출이다. 마지막 메시지는 중간 보고일 수 있다)")
    return {"text": text, "cost_usd": None, "usage": usage,
            "error": error or limit_message(text), "models": []}


# 🟢 261114 — **grok·agy 웹 조사가 페이지를 실제로 열었는지 증명 못 했다**(단일 JSON 엔 도구 기록이 없다).
#    두 CLI 의 스트리밍 출력엔 도구 호출이 URL·검색어째로 남는다(grok `tool_call` · agy `step_update`).
#    스트리밍으로 받고, 여기서 **옛 단일 JSON 모양으로 접은 뒤** 웹 도구 호출만 `web_trace` 로 뽑는다.
WEB_TOOL_RE = re.compile(r"web|url|browser|search_web|fetch|x_keyword_search|x_semantic_search|x_user_search|x_thread", re.I)   # 261225 — X 검색 도구도 웹 도구로 센다(team-infra)
# 셸로 가져온 것도 웹 접속이다(261114 실측: agy 가 `curl -s https://…` 로 페이지를 읽었다 — 이름 필터만 보면 0건).
SHELL_NET_RE = re.compile(r"\b(curl|wget|http)\b|https?://", re.I)


def _is_web(name: str, params) -> bool:
    if name == "search_tool":          # grok 의 「도구 찾기」 — 웹 아님
        return False
    if WEB_TOOL_RE.search(name or ""):
        return True
    if re.search(r"command|terminal|shell|bash", name or "", re.I) and isinstance(params, dict):
        return bool(SHELL_NET_RE.search(" ".join(str(v) for v in params.values())))
    return False


def _web_arg(params) -> str:
    if not isinstance(params, dict):
        return ""
    for k in ("url", "Url", "URL", "query", "Query", "q", "search_query", "CommandLine", "command", "cmd"):
        if params.get(k):
            return str(params[k])[:300]
    return json.dumps(params, ensure_ascii=False)[:300]


def fold_stream(vendor: str, raw: str):
    """스트리밍 줄들 → (단일 JSON dict, web_trace). 스트림이 아니면 (None, [])."""
    lines = [ln for ln in (raw or "").splitlines() if ln.strip().startswith("{")]
    if len(lines) < 2:
        return None, []
    evs = []
    for ln in lines:
        try:
            evs.append(json.loads(ln))
        except json.JSONDecodeError:
            continue
    trace, final = [], None
    if vendor == "grok":
        texts, thoughts, calls = [], [], {}
        for e in evs:
            t = e.get("type")
            if t == "text":
                texts.append(str(e.get("data") or ""))
            elif t == "thought":
                thoughts.append(str(e.get("data") or ""))
            elif t == "tool_call":
                # 단일 JSON 의 text 는 **마지막 턴** 글만이다 — 도구 호출 앞의 「열어 보겠다」 문구는 버린다.
                texts = []
                name = e.get("toolName") or e.get("kind") or e.get("title") or ""
                if _is_web(name, e.get("rawInput")):
                    calls[e.get("toolCallId")] = {"tool": name, "arg": _web_arg(e.get("rawInput")), "ok": None}
            elif t == "tool_call_update" and e.get("toolCallId") in calls and e.get("status"):
                calls[e["toolCallId"]]["ok"] = e["status"] == "completed"
            elif t == "end":
                final = dict(e)
            elif t == "error" and final is None:
                final = dict(e)
        final = final or {}
        final.setdefault("text", "".join(texts))
        if thoughts:
            final.setdefault("thought", "".join(thoughts))
        trace = list(calls.values())
    elif vendor == "agy":
        seen = {}
        for e in evs:
            su = e.get("step_update") or {}
            name = su.get("tool_name") or ""
            if su.get("step_type") == "tool" and _is_web(name, (su.get("tool_info") or {}).get("parameters")):
                key = (su.get("conversation_id"), su.get("step_index"))
                ent = seen.setdefault(key, {"tool": name, "arg": _web_arg((su.get("tool_info") or {}).get("parameters")),
                                            "ok": None})
                if su.get("state") in ("DONE", "ERROR", "FAILED", "CANCELLED"):
                    ent["ok"] = su["state"] == "DONE"
            if e.get("event") == "result" and isinstance(e.get("result"), dict):
                final = e["result"]
            elif e.get("event") == "error" and final is None:
                final = {"status": "ERROR", "error": str(e.get("error") or e)}
        if final is None:
            final = {"response": "".join(str((e.get("step_update") or {}).get("text_delta") or "") for e in evs),
                     "status": "ERROR", "error": "스트림이 결과 없이 끝났다(중간에 끊김)"}
        trace = list(seen.values())
    else:
        return None, []
    return final, trace


def extract(vendor: str, raw: str) -> dict:
    """벤더 원문 출력을 공통 형태로 정규화한다.

    반환: {text, cost_usd, usage, error}. 파싱 실패도 예외 대신 error로 돌려준다
    (팬아웃 중 한 벤더가 죽어도 나머지 결과를 잃지 않기 위해).
    """
    if vendor not in VENDORS:
        raise ValueError(f"모르는 벤더: {vendor} (가능: {', '.join(VENDORS)})")

    if vendor == "codex":
        return _extract_codex(raw)

    folded, web_trace = fold_stream(vendor, raw) if vendor in ("grok", "agy") else (None, [])
    if folded is not None:
        out = _extract_data(vendor, folded)
        out["web_trace"] = web_trace
        return out
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {"text": "", "cost_usd": None, "usage": {}, "error": f"JSON 파싱 실패: {exc}"}
    return _extract_data(vendor, data)


def _extract_data(vendor: str, data: dict) -> dict:

    # agy는 실패 시 status=ERROR + error 필드를 채운다(조용히 죽지 않는다).
    err = data.get("error") or (None if data.get("status", "SUCCESS") != "ERROR" else "status=ERROR")
    # 🔴 260924 — **grok 은 거절을 `{"type":"error","message":…}` 로 stdout 에 준다.**
    # 이 모양을 안 읽어서 `error` 가 비었고, 하네스는 「본문 없음 · stderr: …」로 떨어졌는데
    # stderr 앞머리가 **설정 경고(WARN)** 라 진짜 사유가 300자 밖으로 잘렸다
    # (`<주소>` r15: `unknown effort level 'xhigh'` 23회가 전부 원인 불명으로 보였다).
    if not err and data.get("type") == "error" and data.get("message"):
        err = str(data["message"])
    # ⚠️ **무엇이 실제로 응답했는지 기록한다.** claude·grok 은 modelUsage 로 모델명과
    # 모델별 비용을 밝힌다. agy 는 밝히지 않으므로 빈 목록이 되고, 그때 비용 환산은
    # "기본 모델이 무엇이다"라는 **가정 위에 서게 된다** — 그 사실이 데이터에 드러나야 한다.
    text = data.get(RESPONSE_KEY[vendor]) or ""
    # 🔴 260910·260924·260926 — **grok 이 `stopReason: "cancelled"` 로 멈췄는데 성공으로 셌다**
    # (보고 셋: tfm-arch-wide · multivendor-audit · tfm-frontier). 산출은 「…열어 보겠습니다」 한 줄,
    # 1턴. `stopReason` 은 **벤더가 준 구조화된 값**이다 — 모델 문구를 추측할 필요가 없다.
    if vendor == "grok" and str(data.get("stopReason", "")).lower() == "cancelled":
        prior_error = f"{err} · " if err else ""
        err = (f"{prior_error}벤더가 턴을 취소했다(stopReason: cancelled · {data.get('num_turns', '?')}턴) — "
               f"미완주다. 산출 {len(text.strip())}자는 중간 보고일 수 있다")
    # 🔴 261009 — **agy 1.3.2 plan 모드는 「계획을 저장했으니 승인해 달라」로 멈춘다** — 일을 안 했는데 성공으로 셌다.
    if not err and vendor == "agy" and len(text) < 800 and re.search(r"plan\.md|계획", text) \
            and re.search(r"승인|approve|Proceed", text, re.I):
        err = "agy 가 계획만 쓰고 승인을 기다리며 멈췄다(일을 안 했다) — 커널 샌드박스 경로면 생기지 않는다"
    # 🔴 261008 — **CLI 가 단가를 모르는 모델은 `total_cost_usd` 가 틀린다.**
    # CLI 2.1.280 은 `claude-sonnet-5-5`·`claude-haiku-5-5` 를 몰라 `modelUsage.*.costBasis` 를
    # `"unknown"` 으로 주고 **다른 모델 단가로 지은 금액**을 낸다(정가 대비 Sonnet 5.5 1.87배 ·
    # Haiku 5.5 약 30배). 정상 모델은 `"list"` 다. unknown 이면 벤더 금액을 버리고
    # 하네스가 `config/pricing.json` 정가로 환산하게 한다(출처 「추정」).
    cost = data.get(COST_KEY.get(vendor, ""))
    unknown_basis = sorted(k for k, v in (data.get("modelUsage") or {}).items()
                           if isinstance(v, dict) and v.get("costBasis") == "unknown")
    if unknown_basis:
        cost = None
    return {
        "text": text,
        "stopReason": data.get("stopReason"),
        "num_turns": data.get("num_turns"),
        "last_thought": data.get("thought"),
        "cost_basis_unknown": unknown_basis,
        "cost_usd": cost,
        "usage": data.get("usage", {}),
        "error": err or limit_message(text),
        # 🔴 261009 — **이름순으로 정렬해 첫 칸을 「돈 모델」로 썼다.** 웹 검색 등에 보조로 붙는
        # `claude-haiku-4-5-20251001` 이 이름순으로 opus·sonnet 보다 앞서 대장 970건($708)이 Haiku 로 적혔다.
        # 이제 **비용이 큰 순서**다 — 첫 칸이 주 모델이다.
        "models": [k for k, _ in sorted((data.get("modelUsage") or {}).items(),
                                        key=lambda kv: (-((kv[1] or {}).get("costUSD") or 0)
                                                        if isinstance(kv[1], dict) else 0, kv[0]))],
    }


def check_limit(text: str, max_chars: int | None) -> str:
    """정량 제약 판정. 모델의 자기보고가 아니라 여기서 직접 센다."""
    if max_chars is None:
        return "-"
    return "통과" if len(text.strip()) <= max_chars else "위반"


def _self_test() -> None:
    """의존성 없이 도는 자체 테스트. 실제 벤더 호출 없이 형식만 검증한다."""
    codex_raw = (
        "Reading additional input from stdin...\n"
        '{"type":"thread.started","thread_id":"x"}\n'
        '{"type":"item.completed","item":{"id":"i0","type":"agent_message","text":"안녕"}}\n'
        '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":2}}\n'
    )
    assert extract("codex", codex_raw)["text"] == "안녕"
    assert extract("codex", codex_raw)["usage"]["output_tokens"] == 2

    assert extract("claude", '{"result":"답","total_cost_usd":0.5}')["text"] == "답"
    assert extract("claude", '{"result":"답","total_cost_usd":0.5}')["cost_usd"] == 0.5
    assert extract("agy", '{"status":"SUCCESS","response":"답\\n"}')["text"] == "답\n"
    assert extract("grok", '{"text":"답","total_cost_usd":0.01}')["text"] == "답"
    assert extract("grok", '{"text":"열어 보겠습니다","stopReason":"cancelled","num_turns":1}')["error"], \
        "grok cancelled 를 성공으로 센다"
    assert extract("grok", '{"text":"답","stopReason":"end_turn"}')["error"] is None
    assert extract("codex", '{"type":"turn.started"}\n{"type":"item.completed","item":{"type":"agent_message","text":"하겠습니다"}}\n')["error"], \
        "끊긴 codex 스트림을 성공으로 센다"
    assert limit_message("You've hit your individual spend limit · run /usage-credits"), "claude 지출 한도를 못 잡는다"
    assert limit_message('API error (status 402 Payment Required): Grok Build usage balance exhausted'), "grok 402 를 못 잡는다"
    _ge = extract("grok", '{"type":"error","message":"--effort: unknown effort level \'xhigh\'; use one of: high, medium, low"}')
    assert _ge["error"] and "unknown effort level" in _ge["error"], "grok 거절 봉투를 못 읽는다"

    # 실제로 어느 모델이 응답했는지 기록되는가 (claude·grok 은 밝히고 agy 는 안 밝힌다)
    mu = '{"result":"답","total_cost_usd":0.5,"modelUsage":{"claude-sonnet-5":{"costUSD":0.5}}}'
    _mm = extract("claude", '{"result":"답","modelUsage":{"claude-haiku-4-5-20251001":{"costUSD":0.01},"claude-opus-5-5":{"costUSD":0.8}}}')
    assert _mm["models"][0] == "claude-opus-5-5", "보조 Haiku 가 주 모델 자리를 차지하면 안 된다"
    _pw = extract("agy", json.dumps({"response": "계획을 수립하여 [plan.md](file:///x/plan.md)에 저장했습니다. 확인 후 승인해주시면 실행하겠습니다."}))
    assert _pw["error"] and "승인" in _pw["error"], "계획만 쓰고 멈춘 agy 를 성공으로 센다"
    assert not extract("agy", json.dumps({"response": "Example Domain"}))["error"]
    ub = extract("claude", '{"result":"답","total_cost_usd":0.13,"modelUsage":{"claude-haiku-5-5":{"costBasis":"unknown"}}}')
    assert ub["cost_usd"] is None and ub["cost_basis_unknown"] == ["claude-haiku-5-5"], "단가 모르는 CLI 금액은 버린다"
    assert extract("claude", '{"result":"답","total_cost_usd":0.1,"modelUsage":{"claude-haiku-4-5":{"costBasis":"list"}}}')["cost_usd"] == 0.1
    assert extract("claude", mu)["models"] == ["claude-sonnet-5"]
    assert extract("agy", '{"status":"SUCCESS","response":"답"}')["models"] == []

    # 실패 경로: agy 충돌 에러가 error로 잡히는가
    bad = extract("agy", '{"status":"ERROR","response":"","error":"conflicts with --effort"}')
    assert bad["error"] and bad["text"] == ""

    # 깨진 JSON도 예외 없이 error로
    assert extract("grok", "not json")["error"]
    # 261114 스트림 접기 + web_trace
    _gs = "\n".join(json.dumps(x) for x in (
        {"type": "text", "data": "열어 보겠다"},
        {"type": "tool_call", "toolCallId": "a", "toolName": "web_fetch", "rawInput": {"url": "https://e.com"}},
        {"type": "tool_call_update", "toolCallId": "a", "status": "completed"},
        {"type": "text", "data": "Example "}, {"type": "text", "data": "Domain"},
        {"type": "end", "stopReason": "end_turn", "usage": {"output_tokens": 3}, "total_cost_usd": 0.01,
         "modelUsage": {"grok-4.6-build": {"costUSD": 0.01}}}))
    _g = extract("grok", _gs)
    assert _g["text"] == "Example Domain" and _g["error"] is None and _g["cost_usd"] == 0.01, _g
    assert _g["web_trace"] == [{"tool": "web_fetch", "arg": "https://e.com", "ok": True}], _g["web_trace"]
    assert extract("grok", "\n".join(json.dumps(x) for x in (
        {"type": "text", "data": "x"}, {"type": "end", "stopReason": "cancelled", "num_turns": 1})))["error"]
    _as = "\n".join(json.dumps(x) for x in (
        {"event": "init"},
        {"event": "step_update", "step_update": {"step_index": 2, "state": "DONE", "step_type": "tool",
                                                 "tool_name": "read_url", "tool_info": {"parameters": {"Url": "https://e.com"}}}},
        {"event": "result", "result": {"status": "SUCCESS", "response": "답"}}))
    _a = extract("agy", _as)
    assert _a["text"] == "답" and _a["web_trace"][0]["arg"] == "https://e.com" and _a["web_trace"][0]["ok"], _a
    _cs = _as.replace('"read_url"', '"run_command"').replace('"Url": "https://e.com"', '"CommandLine": "curl -s https://e.com"')
    assert extract("agy", _cs)["web_trace"], "셸 curl 웹 접속을 못 센다"
    _xs = "\n".join(json.dumps(x) for x in (
        {"type": "tool_call", "toolCallId": "x", "toolName": "x_keyword_search", "rawInput": {"query": "claude code"}},
        {"type": "tool_call_update", "toolCallId": "x", "status": "completed"},
        {"type": "text", "data": "답"},
        {"type": "end", "stopReason": "end_turn", "usage": {"output_tokens": 1}, "total_cost_usd": 0.01, "modelUsage": {"grok-4.7-build": {"costUSD": 0.01}}}))
    assert extract("grok", _xs)["web_trace"] and extract("grok", _xs)["web_trace"][0]["tool"] == "x_keyword_search", "X 검색 도구를 웹 도구로 못 센다"
    assert not extract("agy", _as.replace('"read_url"', '"run_command"').replace('"Url": "https://e.com"', '"CommandLine": "ls"'))["web_trace"]
    assert extract("agy", '{"event":"init"}\n{"event":"step_update","step_update":{}}')["error"], "끊긴 agy 스트림을 성공으로 센다"

    # 실패 경로: codex 한도 소진이 error로 잡히는가 (260819 실측 형태)
    limit_raw = (
        '{"type":"thread.started","thread_id":"x"}\n'
        '{"type":"turn.started"}\n'
        '{"type":"error","message":"You\'ve hit your usage limit."}\n'
        '{"type":"turn.failed","error":{"message":"You\'ve hit your usage limit."}}\n'
    )
    hit = extract("codex", limit_raw)
    assert hit["error"] and "usage limit" in hit["error"], hit
    assert hit["text"] == ""

    # 정상 스트림에는 error가 붙지 않는다 (오탐 방지)
    assert extract("codex", codex_raw)["error"] is None

    # 실패 경로: 한도 소진이 **본문으로** 와도 잡히는가 (260819 claude 실측 형태)
    lim = extract("claude", json.dumps(
        {"result": "You've hit your session limit · resets 2:30pm (Asia/Seoul)",
         "total_cost_usd": 0}))
    assert lim["error"] and "한도 소진" in lim["error"], lim

    # 긴 글이 그 문구를 인용해도 오탐하지 않는다
    long_ok = extract("claude", json.dumps(
        {"result": "이 문서는 hit your usage limit 이라는 메시지를 다룬다. " + "가" * 400}))
    assert long_ok["error"] is None

    # 제약 판정
    assert check_limit("12345", 5) == "통과"
    assert check_limit("123456", 5) == "위반"
    assert check_limit("아무거나", None) == "-"

    # ⚠️ 260930 — 개수를 손으로 적어 두었다(17). 단언을 늘려도 그대로였다 — 세어서 찍는다.
    import inspect as _i, re as _r
    _n = len(_r.findall(r"^\s*assert ", _i.getsource(_self_test), _r.M))
    print(f"자체 테스트 통과 ✅ ({_n}개 단언)")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="벤더 구조화 출력에서 답변·비용·토큰을 뽑는다.",
        epilog="예: extract_response.py --vendor grok --file out.json --max-chars 100",
    )
    parser.add_argument("--vendor", choices=VENDORS, help="어느 벤더의 출력인가")
    parser.add_argument("--file", type=pathlib.Path, help="출력 파일 (없으면 stdin)")
    parser.add_argument("--max-chars", type=int, default=None, help="글자수 상한 (제약 검증)")
    parser.add_argument("--self-test", action="store_true", help="자체 테스트만 돌리고 종료")
    args = parser.parse_args()

    if args.self_test:
        _self_test()
        return 0

    if not args.vendor:
        parser.error("--vendor 가 필요하다 (또는 --self-test)")

    raw = args.file.read_text() if args.file else sys.stdin.read()
    got = extract(args.vendor, raw)
    text = got["text"].strip()

    if got["error"]:
        print(f"[{args.vendor}] 실패: {got['error']}", file=sys.stderr)
        return 1

    cost = f"{got['cost_usd']:.5f}" if got["cost_usd"] is not None else "미제공"
    print(f"[{args.vendor}] 글자수={len(text)} 제약={check_limit(text, args.max_chars)} 비용USD={cost}")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
