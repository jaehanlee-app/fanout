#!/usr/bin/env python3
"""P3 팬아웃 하네스 — 고른 벤더에 같은 프롬프트를 걸고, 받은 답을 직접 검증한다.

설계 전제 넷(전부 P1·P2·진단 실측에서 나왔다):

1. **위임은 보통 한 곳이다.** 4종 동시는 규격 검증 시나리오일 뿐이라 기본값이 아니다.
   벤더를 골라 주면 그만큼만 부르고, 둘 이상일 때만 병렬로 간다.
2. **답변이 담기는 키가 벤더마다 다르다.** 정규화는 scripts/extract_response.py 가 맡는다.
3. **자기보고 글자수는 틀린다**(683자를 "599자"로). 그래서 제약은 프롬프트에 넣지 않고
   받은 뒤 여기서 센다. 안정화된 조합에서는 --no-verify 로 끌 수 있다.
4. **호출 상한을 코드에 박는다.** 약관 전제가 "ordinary, individual usage"라서
   사람이 안 보는 대량 반복은 그 전제를 벗어날 수 있다(NOTICES.md §3).

쓰기 정책: 하위 에이전트에 **볼트 경로를 주지 않는다.** readonly 가 기본이고,
isolated 는 빈 임시 폴더를 작업 디렉터리로 준다. 볼트 직접 쓰기 옵션은 만들지 않았다.

표준 라이브러리만 쓴다. 사용법은 --help 참조.
"""

from __future__ import annotations

import argparse
import hashlib
import builtins
import datetime
import fcntl
import concurrent.futures
import json
import re
import threading
import inspect
import os
import pathlib
import shutil
import platform
import subprocess
import sys
import tempfile
import time

# ⚠️ 260827 — 형제 폴더를 **위로 올라가며** 찾는다. 옛 코드는 한 칸 위만 봐서
# 보관본(`versions/vX/fanout.py`)에서 부르면 `scripts/` 를 못 찾고 죽었다.
def _find_up(name: str, marker: str) -> pathlib.Path:
    here = pathlib.Path(__file__).resolve()
    for parent in here.parents:
        if (parent / name / marker).exists():
            return parent / name
    return here.parent.parent / name


sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(_find_up("scripts", "extract_response.py")))

import vendors
import slots as _slots
from version import TOOL_VERSION  # noqa: E402
from extract_response import check_limit, extract  # noqa: E402

def _find_config_dir() -> pathlib.Path:
    """`config/` 를 **위로 올라가며** 찾는다.

    ⚠️ 260827 신설. 옛 코드는 `__file__.parent.parent / "config"` 로 **한 칸 위만** 봤다.
    그러면 `versions/v0.4.0/src/fanout.py` 처럼 보관본에서 부를 때 설정을 못 찾는다.

    **`config/` 는 버전을 안 나눈다** — 가격·한도는 **바깥 세상에 대한 사실**이지
    우리 코드에 대한 사실이 아니다. 버전마다 얼리면 만료된 단가로 금액을 찍게 된다.
    그래서 보관본도 **프로젝트 루트의 살아 있는 설정**을 본다.
    """
    here = pathlib.Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / "config" / "limits.json"
        if cand.exists():
            return parent / "config"
    return here.parent.parent / "config"   # 못 찾으면 옛 규칙 (오류는 읽을 때 난다)


_CONFIG_DIR = _find_config_dir()
CONFIG_PATH = _CONFIG_DIR / "limits.json"
PRICING_PATH = _CONFIG_DIR / "pricing.json"
MODELS_PATH = _CONFIG_DIR / "models.json"

# 벤더마다 usage 키 이름이 또 다르다. 답변 키가 다른 것과 같은 종류의 함정이라
# 여기서 한 번 흡수한다. 값이 없으면 0이 아니라 None 으로 남겨 "모름"과 "0"을 가른다.
USAGE_KEYS = {
    "codex":  {"input": "input_tokens", "output": "output_tokens",
               "cache_read": "cached_input_tokens", "cache_write": "cache_write_input_tokens"},
    "claude": {"input": "input_tokens", "output": "output_tokens",
               "cache_read": "cache_read_input_tokens", "cache_write": "cache_creation_input_tokens"},
    "mimo": {"input": "input_tokens", "output": "output_tokens",
               "cache_read": "cache_read_input_tokens", "cache_write": "cache_creation_input_tokens"},
    "agy":    {"input": "input_tokens", "output": "output_tokens",
               "cache_read": "cache_read_tokens"},          # ⚠️ 쓰기 필드를 안 준다
    "grok":   {"input": "input_tokens", "output": "output_tokens",
               "cache_read": "cache_read_input_tokens", "cache_write": "cache_creation_input_tokens"},
}

# 🔴 **260829 — 캐시가 `input_tokens` 에 포함되는지가 벤더마다 다르다.**
# 하나로 뭉개면 한쪽은 이중 계상, 다른 쪽은 금액이 통째로 사라진다. **원자료 실측**:
#
#   codex : in=30,838  cached=11,008          → cached < in, **부분집합**
#   claude: in=2       read=22,422 write=11,231 → 입력이 2 다. **별개 수량**
#   agy   : in=74,935  read=138,187            → read > in. **별개**
#   grok  : in=5,392   read=11,520             → read > in. **별개**
#
# ⚠️ 처음에 **벤더 무관하게 빼도록** 고쳤다가 `agy` 금액이 전부 '미제공' 이 됐다
# (`fresh = 74,935 - 138,187 < 0` → 계산 거부). **codex 하나를 보고 넷을 단정했다.**
CACHE_IN_INPUT = {"codex": True, "claude": False, "agy": False, "grok": False, "mimo": False}


class CallBudget:
    """회차당 호출 상한. 넘으면 예외가 아니라 정지 신호를 준다.

    예외로 던지지 않는 이유: 팬아웃 도중 한도에 닿았을 때 이미 받은 결과를 잃으면
    비용만 쓰고 산출이 없다. 남은 호출을 건너뛰고 사유를 보고하는 편이 낫다.
    """

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0

    def take(self) -> bool:
        if self.used >= self.limit:
            return False
        self.used += 1
        return True

    @property
    def left(self) -> int:
        return max(0, self.limit - self.used)


def load_config(path=None) -> dict:
    """상한·벤더 가용성 정본을 읽는다. 이 파일이 조정 지점이다(README §3에서 링크)."""
    return json.loads(pathlib.Path(path or CONFIG_PATH).read_text(encoding="utf-8"))


def load_pricing(path=None) -> dict:
    """단가표를 읽는다. 없으면 빈 표로 간주해 추정을 하지 않는다."""
    p = pathlib.Path(path or PRICING_PATH)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"vendors": {}}


def token_counts(vendor: str, usage: dict) -> dict:
    """벤더별 usage 를 input/output/cache_read 로 정규화한다."""
    keys = USAGE_KEYS.get(vendor, {})
    return {k: usage.get(src) for k, src in keys.items()}


def prompt_tokens(vendor: str, usage: dict):
    """구간 단가를 고를 **프롬프트 길이**. codex 는 입력에 캐시가 들어 있고,
    claude·mimo 는 입력·캐시 읽기·캐시 쓰기가 **따로** 온다 — 셋을 더해야 프롬프트 길이다
    (261008 `claude-haiku-5-5`: 「100,000 토큰 넘는 프롬프트」부터 5배 단가. 입력만 보면 늘 2토큰이라 못 넘는다)."""
    tok = token_counts(vendor, usage)
    if vendor in ("claude", "mimo") and tok.get("input") is not None:
        return sum(tok.get(k) or 0 for k in ("input", "cache_read", "cache_write"))
    return tok.get("input")


def _rates_for(vendor, model, pricing, input_tokens=None):
    """단가를 고른다. **모델별 값이 있으면 그것이 이긴다.**

    ⚠️ 벤더 하나로 뭉개면 codex 에서 20배 틀린다(Sol input $4 vs Luna $0.20).
    ⚠️ **한시 프로모는 만료되면 안 쓴다** — 낡은 값으로 그럴듯한 금액을 찍는 것이
       조용히 틀리는 가장 나쁜 형태다. 만료 후에는 None 을 돌려 '미제공' 이 나가게 한다.
    """
    v = (pricing.get("vendors") or {}).get(vendor) or {}
    rates = v
    if model:
        per_model = (v.get("models") or {})
        if model in per_model:
            rates = per_model[model]
        elif per_model:
            return None, f"{vendor}: 모델 '{model}' 의 단가가 표에 없다"
    elif v.get("models"):
        # 모델을 모르면 환산하지 않는다 — 가정 위에 금액을 찍지 않는다.
        return None, f"{vendor}: 모델별 단가인데 어느 모델인지 모른다"

    # 🔴 260828 — **프롬프트 길이로 단가가 갈리는 모델이 있다.**
    # codex 3종(short/long context)·agy `gemini-3.1-pro`(200K 경계) 전부 그렇다.
    # 구간을 무시하고 short 단가만 쓰면 **긴 호출에서 2배 과소 계상**된다.
    tiers = rates.get("tiers")
    if tiers:
        if input_tokens is None:
            # 입력 토큰을 모르면 어느 구간인지 못 정한다 — 가정 위에 금액을 찍지 않는다.
            return None, f"{vendor}/{model}: 구간별 단가인데 입력 토큰 수를 모른다"
        picked = None
        for t in tiers:
            cap = t.get("max_input_tokens")
            if cap is None or input_tokens <= cap:
                picked = t
                break
        if picked is None:
            return None, f"{vendor}/{model}: 입력 {input_tokens} 에 맞는 구간이 표에 없다"
        # 🔴 **260923 — 긴 구간에 닿으면 알린다.** `gpt-6` 계열은 맥락창이 1,050,000 토큰이라
        # 272K 경계를 **실제로 넘을 수 있다**(5.6 때는 사실상 안 닿아 이 경고가 필요 없었다).
        # 넘으면 입력이 2배·산출이 1.5배다 — **같은 일을 시켰는데 금액이 뛴다.**
        # 조용히 계산만 하면 부르는 쪽은 「왜 비싼지」를 못 본다.
        if picked is not tiers[0]:
            rates = {**rates, **picked}
            _b = tiers[0]
            _x = lambda k: (f"{picked[k] / _b[k]:g}배" if _b.get(k) and picked.get(k) is not None else "?")
            return rates, (f"{vendor}/{model}: 입력 {input_tokens:,} 토큰 — "
                           f"**긴 구간 단가**를 적용했다(입력 {_x('input_per_mtok')}·산출 {_x('output_per_mtok')}). "
                           f"쪼개면 짧은 구간 단가로 돌아온다")
        rates = {**rates, **picked}

    exp = rates.get("_만료일")
    if exp:
        import datetime
        if datetime.date.today().isoformat() > exp:
            return None, f"{vendor}/{model}: 단가가 {exp} 에 만료됐다 — 다시 조회해야 한다"
    return rates, None


def estimate_cost(vendor, usage, pricing, model=None):
    """토큰 x 단가로 비용을 환산한다. 단가가 하나라도 없으면 계산하지 않는다.

    ⚠️ 반환값은 **추정**이다. 벤더가 직접 준 total_cost_usd 와 같은 칸에 넣지 않는다.
    빠진 단가를 0으로 채우면 조용히 과소 계상되므로, 없으면 None 을 돌려준다.
    """
    # ⚠️ 구간별 단가를 고르려면 **입력 토큰을 먼저 세야 한다** — 순서가 뒤집히면
    #    구간을 못 정해 조용히 None 이 된다(260828 티어 도입).
    tok = token_counts(vendor, usage or {})
    rates, why = _rates_for(vendor, model, pricing, input_tokens=prompt_tokens(vendor, usage or {}))
    if rates is None:
        return None
    # 🔴 **260829 — 캐시 토큰을 두 번 청구하고 있었다.**
    # `cached_input_tokens` 는 **입력의 부분집합**이다 — 공식 문서:
    #   *"how many of **the prompt tokens** were a cache hit"*
    # 그런데 우리는 입력 전량을 정가로 매기고 **그 안에 든 캐시분을 또** 더했다.
    # 실측 1건(`gpt-5.6-luna`, 입력 4,035,931 중 캐시 3,764,992):
    #   전: $1.7921   후: $0.2861   → **6.3배 과대**
    # 넷 다 같은 형태다(`cache_read` 키만 이름이 다르다).
    # 고침: **정가는 캐시를 뺀 나머지에만** 매긴다.
    counts = dict(tok)
    if CACHE_IN_INPUT.get(vendor):
        # 캐시가 입력에 **포함된** 벤더(codex)만 뺀다. 안 빼면 그 몫을 두 번 매긴다.
        used = (counts.get("cache_read") or 0) + (counts.get("cache_write") or 0)
        if counts.get("input") is not None and used:
            fresh = counts["input"] - used
            if fresh < 0:
                # ⚠️ 전제가 깨졌다 — 금액을 지어내지 않는다.
                return None
            counts["input"] = fresh

    total = 0.0
    used_any = False
    # 🔴 261008 — **claude 캐시 쓰기는 5분·1시간 단가가 다르다**(1시간이 1.6배). CLI 는 거의 전부
    # 1시간으로 쓴다(`usage.cache_creation.ephemeral_1h_input_tokens`). 5분 단가만 쓰면 과소 계상된다.
    w1h = ((usage or {}).get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    if w1h and rates.get("cache_write_1h_per_mtok") is not None and counts.get("cache_write"):
        w1h = min(w1h, counts["cache_write"])
        counts["cache_write"] -= w1h
        total += (w1h / 1_000_000) * rates["cache_write_1h_per_mtok"]
        used_any = True
    for axis in ("input", "output", "cache_read", "cache_write"):
        rate = rates.get(f"{axis}_per_mtok")
        n = counts.get(axis)
        if rate is None:
            # input/output 단가가 없으면 환산 자체가 성립하지 않는다.
            if axis in ("input", "output"):
                return None
            continue  # 캐시 단가는 없으면 건너뛴다(0일 때가 많다)
        if n is None:
            continue
        total += (n / 1_000_000) * rate
        used_any = True
    return total if used_any else None


def enabled_vendors(cfg: dict):
    """지금 부를 수 있는 벤더. 꺼둔 것은 벤더의 속성이 아니라 그때의 상태다."""
    table = cfg.get("vendors", {})
    return [v for v in vendors.VENDORS if table.get(v, {}).get("enabled", False)]


def resolve_vendors(requested: str, cfg: dict):
    """--vendor 값을 실제 호출 대상으로 푼다.

    반환: (부를 벤더, 요청됐지만 꺼져 있어 건너뛴 벤더)
    """
    avail = enabled_vendors(cfg)
    if requested == "all":
        return avail, [v for v in vendors.VENDORS if v not in avail]

    asked = [v.strip() for v in requested.split(",") if v.strip()]
    unknown = [v for v in asked if v not in vendors.VENDORS]
    if unknown:
        raise ValueError(f"모르는 벤더: {', '.join(unknown)} (가능: {', '.join(vendors.VENDORS)}, all)")
    return [v for v in asked if v in avail], [v for v in asked if v not in avail]


def call_defaults(cfg, vendor):
    """설정에 적힌 모델·노력. 호출부가 값을 주지 않을 때 여기서 채운다.

    **벤더 기본값에 맡기지 않는 것이 요점이다.** 기본값은 예고 없이 바뀌고, agy 는
    무엇이 돌았는지 보고조차 하지 않아 비용 환산이 가정 위에 선다(260819 실측).
    """
    v = (cfg.get("call_defaults") or {}).get(vendor) or {}
    return v.get("model"), v.get("effort")


# `--effort none` 이 뜻하는 것: **플래그를 아예 주지 마라.**
# ⚠️ 260821 <주소> 신고 — config 의 `_null_의_뜻` 이 "null 이면 플래그를 주지
# 않는다"고 **약속해 놓고 CLI 에 그 상태로 갈 길이 없었다.** 그래서 `--effort` 를 받지
# 않는 모델(예: agy 의 일부)이 하네스로 **도달 불가**였다 — 안 줘도 기본값이 주입된다.
# 문서에 적힌 탈출구가 실제로 열려 있어야 한다.
EFFORT_NONE = "none"


def warn_prompt_size(vendor, prompt, cfg, tools_alive: bool = True) -> str | None:
    """보내기 전에 프롬프트 크기를 재고 경고 문구를 만든다(차단하지 않는다).

    ⚠️ **조용한 절단이 이 프로젝트의 주제다.** grok 은 큰 프롬프트를 파일로 오프로드하고
    모델이 되읽는데, 되읽기가 실패하면 **잘렸다는 문장이 산출 본문에 섞여 나와**
    정상 응답처럼 보인다. 그래서 **보내기 전에** 알린다.

    차단하지 않는 이유: 우리 실측(260825)은 74 KB 까지 성공했고 `<주소>` 는
    73 KB 에서 실패했다 — **재현하지 못한 차이**라 임계를 확신할 수 없다.
    확신 없는 값으로 정상 호출을 막지 않는다.
    """
    limits = (cfg.get("prompt_size") or {}).get("warn_kb") or {}
    cap = limits.get(vendor)
    if not cap:
        return None
    kb = len(prompt.encode("utf-8")) / 1024
    # 🔴 260828 — **경고선은 모드에 딸려 있다.** 70 KB 는 「도구가 살아 있을 때」의 값이고,
    # 도구가 묶이면 grok 은 오프로드 파일을 못 읽어 **25 KB 부근부터 샌다.**
    # 하나의 숫자로 적으면 절반은 겁주고 절반은 안심시켜 틀린다.
    if vendor == "grok" and not tools_alive:
        cap = vendors.GROK_OFFLOAD_KB
    if kb <= cap:
        return None
    hint = ("도구가 살아 있어 되읽기가 되지만 확인하라"
            if vendor != "grok" or tools_alive else
            "🔴 **도구가 묶여 있어 되읽기를 못 한다** — `--write-mode isolated` 로 부르거나 "
            "자료를 나눠 여러 번 걸어라(각 조각을 이 경고선 아래로)")
    return (f"⚠️ {vendor}: 프롬프트 {kb:.1f} KB > 경고선 {cap} KB — "
            f"조용히 잘릴 수 있다. {hint}. "
            f"⚠️ **답이 있다고 다 읽은 것이 아니다** — 산출이 유난히 짧거나 '잘렸다'는 "
            f"문장이 섞이면 의심하라(limits.json prompt_size · 📖 README.md §「뭔가 이상할 때」).")


def _kill_group(proc) -> None:
    """자식이 아니라 **프로세스 그룹 전체**를 끊는다. 손자가 남으면 파이프가 안 닫힌다.

    SIGTERM 으로 먼저 청하고, 2초 안에 안 죽으면 SIGKILL 한다.
    그룹이 이미 사라졌으면 조용히 지나간다(경쟁 조건이라 정상이다).
    """
    import os
    import signal
    try:
        pgid = os.getpgid(proc.pid)
    except (ProcessLookupError, PermissionError):
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
        except (ProcessLookupError, PermissionError):
            return
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            continue
        # 🔴 **260828 — 여기서 바로 돌아가면 안 된다.**
        # `proc.wait()` 가 성공하는 것은 **직접 자식**이 죽었다는 뜻뿐이다.
        # SIGTERM 에 셸이 죽어도 그 셸이 띄운 **손자는 살아남는다**(실측: `sleep 300 &`
        # 두 개 중 둘 다 생존). 그러면 우리는 「타임아웃으로 끊었다」고 보고하는데
        # **벤더 프로세스는 계속 돌며 토큰을 쓴다** — `<주소>` 가 260823 에
        # *"31분간 살아 있었다"* 고 신고한 증상과 같은 자리로 보인다.
        # **그룹이 실제로 비었는지 신호 0 으로 확인**하고, 남아 있으면 SIGKILL 로 넘어간다.
        try:
            os.killpg(pgid, 0)          # 살아 있으면 예외가 안 난다
        except (ProcessLookupError, PermissionError):
            return                       # 그룹이 비었다 — 진짜로 끝났다
        if sig is signal.SIGKILL:
            return                       # 더 쓸 수단이 없다. 호출부가 보고한다
        continue


def prepare_mcp(vendor, opts) -> dict:
    """벤더별로 MCP 를 붙일 준비를 한다. **셋의 방법이 전부 다르다.**

    | 벤더 | 준비할 것 |
    |---|---|
    | `claude` | 쪽지 파일을 써서 경로를 넘긴다 |
    | `codex` | 준비 불필요 — `-c` 로 직접 주입한다 |
    | `grok` | **작업 폴더에 `.mcp.json` 을 쓴다** — 파일이 거기 있어야 인식한다 |

    ⚠️ **쪽지는 작업 폴더(`proc_cwd`) 안에 쓴다.** 볼트나 홈에 흔적을 남기지 않는다 —
    작업 폴더는 임시 폴더라 호출이 끝나면 사라진다.
    """
    name = opts.get("mcp")
    if not name:
        return {}
    cwd = opts.get("proc_cwd")
    if not cwd:
        raise ValueError("MCP 를 쓰려면 작업 폴더가 있어야 한다 (proc_cwd 미설정)")
    cfg = vendors.mcp_config_obj(name, opts.get("mcp_env"))
    if vendor == "grok":
        # grok 은 플래그가 아니라 **파일 위치**로 찾는다. 이름이 고정이다.
        (pathlib.Path(cwd) / ".mcp.json").write_text(
            json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        return {}
    if vendor in ("claude", "mimo"):            # mimo 는 claude CLI 를 빌린다 — 같은 수단
        pth = pathlib.Path(cwd) / "_mcp_config.json"
        pth.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        return {"mcp_config_path": str(pth)}
    return {}                                   # codex 는 -c 로 직접 간다



# ── agy MCP: 전역 등록을 빌렸다가 반드시 돌려준다 ────────────────────────────
# 🔴 **`agy` 만 전역 상태를 바꾼다.** `--scope` 가 없어 호출별 주입이 안 된다.
# 그래서 **빌리고 돌려주는** 방식으로 감싼다 — 되돌릴 곳이 **둘**이다:
#   ① `agy mcp remove <이름>`
#   ② `~/.gemini/antigravity-cli/mcp/<이름>/` (도구 스키마 캐시 — remove 가 안 지운다)
# 260827 에 「되돌릴 곳이 하나가 아니다」로 관찰됐고 260828 에 위치를 특정했다.
class AgyMcpLease:
    """agy 전역 MCP 등록을 빌린다. **나갈 때 반드시 되돌린다**(예외·중단 포함)."""

    def __init__(self, cfg: dict):
        self.name = vendors.AGY_MCP_NAME
        e = cfg["mcpServers"]["brain"]
        self.cmd, self.args, self.env = e["command"], e["args"], e.get("env") or {}
        self.taken = False

    def _cache_dir(self) -> pathlib.Path:
        return pathlib.Path(vendors.AGY_MCP_CACHE.format(name=self.name)).expanduser()

    def __enter__(self):
        # ⚠️ 먼저 지운다 — 앞 호출이 중단돼 남아 있을 수 있다(멱등).
        self._release(quiet=True)
        argv = [vendors.binary("agy"), "mcp", "add"]
        for k, v in self.env.items():
            argv += ["-e", f"{k}={v}"]
        argv += [self.name, self.cmd, *self.args]
        r = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            raise RuntimeError(f"agy mcp add 실패: {(r.stdout + r.stderr).strip()[:300]}")
        self.taken = True
        return self

    def _release(self, quiet=False):
        subprocess.run([vendors.binary("agy"), "mcp", "remove", self.name],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
        d = self._cache_dir()
        # ⚠️ **이름을 확인하고 지운다.** `brain` 이었다면 볼트 대화 이력과 겹쳤다
        # (260828 에 169개 폴더를 지울 뻔했다). 경로가 `mcp/` 아래인지도 함께 본다.
        if d.is_dir() and d.name == self.name and d.parent.name == "mcp":
            shutil.rmtree(d, ignore_errors=True)

    def __exit__(self, *exc):
        self._release()
        self.taken = False
        return False



# ── 호출 누적 대장 ──────────────────────────────────────────────────────────
# **에이전트마다 따로 호출해도 전부 이 파일을 지난다.** 그래서 여기가 길목이다.
# 호출당 한 줄(JSONL)을 덧붙인다.
#
# ⚠️ **원자성**: `O_APPEND` 로 열고 **한 번의 write** 로 한 줄을 쓴다. POSIX 는 이 크기
#    (수백 바이트, PIPE_BUF 이하)의 append 를 원자적으로 처리한다 — 4벤더 병렬과
#    여러 세션 동시 실행에서 줄이 섞이지 않는다.
# ⚠️ **볼트에 두지 않는다.** 볼트는 iCloud 라 여러 기기가 동시에 덧붙이면 충돌 사본이
#    생긴다. 기기별로 두고 `host` 를 적는 편이 정직하다.
# ⚠️ **대장은 「쓴 양」이지 「남은 양」이 아니다.** 넷 다 잔량 조회 수단이 없다
#    (260828 서브커맨드 전수 확인). 한도를 모르면 잔량으로 바꿀 수 없다.
# ⚠️ **하네스를 지난 호출만 잡힌다.** CLI 를 직접 부르면 안 남는다 —
#    260828 에 우리가 탐침으로 5번 그랬다.
def ledger_path() -> pathlib.Path:
    env = os.environ.get("BRAIN_LEDGER")
    return pathlib.Path(env).expanduser() if env else run_base() / "ledger.jsonl"


ERR_KINDS = (
    # 🔴 261009 tfm-frontier — grok read-only 가 Docker 소켓 심볼릭 때문에 **시작을 거부**했는데 「실패」로만 찍혀 한도·장애로 오진됐다
    ("샌드박스", ("operation not permitted", "could not create path aliases", "could not apply the", "refusing to start with its protections", "sandbox could not be applied",
                 "커널 샌드박스를 못 세웠다")),
    ("마감초과", ("벽시계 상한",)),
    ("타임아웃", ("타임아웃",)),
    ("호출상한", ("호출 상한",)),
    # 🔴 261018 desk — **429 를 「한도」로 묶어 잔량 54~60% 인 codex 를 「소진」으로 오인**하게 했다(4개 데스크).
    #    「한도」 = 주간·월간 몫이 바닥(기다려도 리셋 전엔 안 풀림) · 「속도」 = 분당 처리 상한(잠깐 쉬면 풀림).
    #    ⚠️ 순서가 뜻이다 — `429 quota exhausted`(mimo) 는 **한도**다. 한도 문구를 먼저 본다.
    ("한도", ("한도", "quota", "usage limit", "402", "balance exhausted", "spend limit", "credits balance is too low")),
    ("속도", ("too many requests", "rate limit", "rate_limit", "ratelimit", "429", "overloaded", "529",
             "unexpected status 403 forbidden")),   # 261225 codex 웹소켓 403 — 한도·로그인이 아니라 간헐 거부, 쉬었다 다시 건다
    ("인증", ("인증", "login", "unauthorized", "401", "not authenticated")),
    ("노력", ("unknown effort level", "effort value", "is not supported with the")),
    ("모델", ("모르는 모델", "못 부른다", "model", "안 받는다")),
    ("권한", ("permission", "denied", "권한", "auto-denied")),
    ("실행불가", ("실행 파일 없음", "can't find", "not found in path")),
)


def err_kind(error) -> str | None:
    """실패 사유를 **짧은 갈래 이름**으로 접는다. 실패가 아니면 None.

    🔴 260910 — 대장이 `error` 를 **참/거짓으로만** 적고 있었다. 214건일 때는 원자료를
    열어 보면 됐지만 **1,376건에는 안 된다.** 「428건이 하루에 5~30초로 죽었다」까지만
    말할 수 있고 **「한도였다」는 추정**이었다. 갈래를 남기면 세어서 말할 수 있다.

    ⚠️ **원문을 대신하지 않는다** — 모르는 문구는 `기타` 로 접고, 원문은 `--out` 에 있다.
    """
    if not error:
        return None
    e = str(error).lower()
    for name, pats in ERR_KINDS:
        if any(p.lower() in e for p in pats):
            return name
    return "기타"


def prompt_hash(prompt: str) -> str:
    """대장에는 원문 대신 UTF-8 SHA1 앞 12자만 남긴다."""
    return hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:12]


def is_grok_cancelled(vendor, result):
    return vendor == "grok" and str(result.get("stopReason", "")).lower() == "cancelled"


def cancelled_diagnostics(result: dict, opts: dict) -> list[str]:
    if not is_grok_cancelled(result.get("vendor"), result):
        return []
    off = not opts.get("grok_subagents", False)
    turns = result.get("num_turns")
    lines = [f"조건: 모드={opts.get('write_mode', 'readonly')} · --web={bool(opts.get('web'))} · "
             f"{turns if turns is not None else '?'}턴 · 하위 에이전트 끔={off}"]
    thought = result.get("last_thought")
    if isinstance(thought, str) and thought.strip():
        first = re.split(r"(?<=[.!?。！？])\s*|\n", thought.strip(), maxsplit=1)[0]
        lines.append(f"마지막 thought 첫 문장: {first[:120]}")
    lines.append("README 처방: 2.41.0 부터 하위 에이전트 기본 끔 "
                 f"({'이미 적용' if off else '미적용: --grok-subagents 제거'}); "
                 "계속 취소되면 조건 변경·다른 칸 사용")
    lines.append("같은 조건 재시도는 무의미")
    return lines


def options_fingerprint(opts):
    """기본값·모델별 노력 정리가 끝난 실제 호출 옵션을 비교한다."""
    values = [opts.get("model"), opts.get("effort"), opts.get("write_mode", "readonly"),
              bool(opts.get("web")), bool(opts.get("grok_subagents", False))]
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()[:24]


def _cancel_key(caller, vendor, phash, fingerprint):
    return json.dumps([caller, vendor, phash, fingerprint], ensure_ascii=False)


def _cancel_tail(path, key, index_path):
    """잠금 안에서 오프셋 이후의 완결 행만 읽고 키별 최근 두 결과를 보존한다."""
    with index_path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with path.open("rb") as fh:
            stat = os.fstat(fh.fileno())
            identity = [str(path.resolve()), stat.st_dev, stat.st_ino]
            try:
                state = json.loads(index_path.read_text(encoding="utf-8"))
                if (state["source"] != identity or not 0 <= state["offset"] <= stat.st_size
                        or not isinstance(state["recent"], dict)):
                    raise ValueError("대장 교체·축소")
            except (OSError, ValueError, KeyError, TypeError):
                state = {"source": identity, "offset": 0, "recent": {}}
            fh.seek(state["offset"])
            while True:
                line = fh.readline()
                if not line or not line.endswith(b"\n"):
                    break  # 쓰는 중인 행은 다음 호출에서 다시 읽는다
                state["offset"] = fh.tell()
                try:
                    row = json.loads(line.decode("utf-8"))
                except (ValueError, UnicodeError):
                    continue
                if not isinstance(row, dict) or not row.get("prompt_hash") or not row.get("options_fingerprint"):
                    continue
                rk = _cancel_key(row.get("caller"), row.get("vendor"), row["prompt_hash"], row["options_fingerprint"])
                state["recent"][rk] = (state["recent"].get(rk, []) + [row.get("err_kind")])[-2:]
            tmp = index_path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
            try:
                tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, index_path)
            finally:
                tmp.unlink(missing_ok=True)
            return state["recent"].get(key, [])


def cancelled_repeat_warning(caller, vendor, prompt, opts, path=None, ladder_path=None, index_path=None):
    """보조 경고의 읽기·디코딩·상태·제안 실패가 호출을 막지 않게 한다."""
    if vendor != "grok":
        return None
    try:
        key = _cancel_key(caller, vendor, prompt_hash(prompt), options_fingerprint(opts))
        tail = _cancel_tail(pathlib.Path(path or ledger_path()), key,
                            pathlib.Path(index_path) if index_path else run_base() / "cancel_index.json")
        if tail != ["취소", "취소"]:
            return None
        import seats
        suggestion = seats.next_ladder_seat(opts.get("ladder"), ladder_path, opts.get("model"), opts.get("effort"))
        return f"🔁 같은 조건으로 2회 연속 취소 — 조건을 바꾸거나 다른 칸을 써라: {suggestion}"
    except Exception:
        return None


def ledger_append(rec: dict) -> None:
    """호출 한 건을 대장에 덧붙인다. **실패해도 호출을 막지 않는다.**"""
    try:
        line = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
        data = line.encode("utf-8")
        if len(data) > 3000:        # 원자성이 보장되는 크기를 벗어나면 줄인다
            rec = {k: v for k, v in rec.items() if k != "note"}
            data = (json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        fd = os.open(str(ledger_path()), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, data)      # ⚠️ 한 번의 write — 나눠 쓰면 줄이 섞인다
        finally:
            os.close(fd)
    except OSError:
        pass                        # 대장은 부수 기록이다. 이것 때문에 작업이 멈추지 않는다



# ── 읽기 전용 프로젝트 모드 ──────────────────────────────────────────────────
# 🔴 **260830 `<주소>` 요청**: 감사·변호 자리는 **원자료를 읽기만** 한다.
# 그런데 우리 모드가 셋뿐이라 갈 곳이 없었다 —
#   `readonly`  : 빈 폴더. **읽을 것이 없다**(도구도 묶인다)
#   `isolated`  : 빈 폴더 + 도구. 역시 **읽을 것이 없다**
#   `project`   : 읽고 **쓸 수 있다**. `agy` 는 봉쇄가 확률적이라 거절된다
# 그래서 그쪽은 감사 60여 자리를 `codex`·`claude` 로만 채웠고 **다벤더 규칙을 어겼다.**
#
# ⭐ **고침은 봉쇄가 아니라 사본이다.** 자료를 임시 폴더로 **복사**해 거기서 돌린다:
#   - 읽기: 전부 된다(도구도 살려 준다)
#   - 쓰기: **버려지는 사본**에 떨어진다 → 원본이 안 바뀐다
#   - **벤더 봉쇄 성능에 기대지 않는다** → `agy` 도 쓸 수 있다
# ⚠️ 하드링크를 쓰면 안 된다 — 같은 inode 라 **원본이 바뀐다.**
COPY_MAX_MB = 200
COPY_SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", ".DS_Store"}


def copy_for_reading(src: pathlib.Path, dest: pathlib.Path) -> tuple[int, int]:
    """읽기용 사본을 만든다. 큰 폴더는 **거절한다** — 조용히 오래 걸리지 않는다."""
    total = files = 0
    for p in src.rglob("*"):
        if any(part in COPY_SKIP for part in p.parts):
            continue
        if p.is_file():
            files += 1
            total += p.stat().st_size
            if total > COPY_MAX_MB * 1024 * 1024:
                # 🔴 260902 — 전에는 「크다」고만 했다. **어디가 큰지 모르면 좁힐 수가 없다.**
                # 콜드스타트에서 `agy` 가 이 거절에 막혀 **시작조차 못 했다**
                # (우리 프로젝트가 439 MB · 그중 `findings/` 가 432 MB).
                big = sorted(
                    ((sum(x.stat().st_size for x in d.rglob("*") if x.is_file()), d.name)
                     for d in src.iterdir() if d.is_dir() and d.name not in COPY_SKIP),
                    reverse=True)[:4]
                hint = " · ".join(f"{n} {b/1024/1024:.0f}MB" for b, n in big) or "(하위 폴더 없음)"
                raise ValueError(
                    f"복사 대상이 {COPY_MAX_MB} MB 를 넘는다 ({src} · 현재 {total/1024/1024:.0f}MB+).\n"
                    f"  큰 곳: {hint}\n"
                    f"  → **읽어야 하는 하위 폴더만** `--project-dir` 로 지정하라. "
                    f"통째로 복사하면 조용히 오래 걸린다.")
    shutil.copytree(src, dest, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(*COPY_SKIP))
    return files, total



# ── 모델 화이트리스트 ────────────────────────────────────────────────────────
# 🔴 **260902 — 없는 모델을 불렀는데 판정이 「성공」이었다.**
#   `claude --model claude-banana-9` → 본문에 *"It may not exist…"*, 종료코드 0, 오류 필드 null.
#   **오류 문구가 그대로 산출물이 되어 하위 에이전트에게 간다.**
# `extract_response` 에 「모델 오류」 패턴을 넣어 사후에도 잡지만, **호출을 쓰기 전에** 막는
# 편이 싸고 확실하다 — 오타 하나에 20분 타임아웃을 태울 이유가 없다.
#
# ⚠️ **거절은 영구가 아니다.** 새 모델이 나오면 이 목록이 그것을 막는다 —
# `claude-fable-5-1` 이 정확히 그런 경우였다. 그래서 **추가하는 법을 함께 알린다.**
def known_models(vendor: str) -> list:
    try:
        d = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []            # 표를 못 읽으면 **검사를 건너뛴다** — 막는 것이 목적이 아니다
    return ((d.get("vendors") or {}).get(vendor) or {}).get("models") or []


def blocked_reason(vendor: str, model: str | None) -> str | None:
    """등재는 됐는데 **이 기기에서는 못 부르는** 모델의 사유. 없으면 None.

    🔴 260910 — `gpt-6-astra` 가 나왔는데 **이 기기 codex CLI 가 낡아 서버가 거절**했다.
    화이트리스트에 안 넣으면 "모르는 모델" 이라 하고, 그냥 넣으면 **호출을 태우고 실패**한다.
    둘 다 부르는 쪽을 엉뚱한 길로 보낸다 — *"조용히 다른 모델로 대체"* 가 그 길이다.
    그래서 **등재하되 사유와 해제 방법을 들고 거절**한다.
    """
    if not model:
        return None
    try:
        d = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    ent = (((d.get("vendors") or {}).get(vendor) or {}).get("models") or {}).get(model)
    if isinstance(ent, dict) and ent.get("_차단"):
        return (f"{vendor}/{model} 은 **지금 이 기기에서 못 부른다.**\n"
                f"  {ent['_차단']}\n"
                f"  🔴 **다른 모델로 조용히 바꾸지 마라** — 기록에 남는 모델이 실제와 달라진다.\n"
                f"  📖 README.md §「뭔가 이상할 때」")
    return None


def no_coords_note(vendor: str, model: str | None) -> str | None:
    """사다리 좌표가 없는 모델이면 한 줄 알린다. **막지는 않는다.**

    🔴 260923 — GPT-6 계열이 하루 만에 셋 늘었다. 캐논은 **잰 모델만** 싣는데,
    이름이 비슷해서(`gpt-6-sol` ↔ `gpt-5.6-sol`) **옛 모델의 좌표를 물려받은 것처럼
    읽히기 쉽다.** `<주소>` 가 260910 에 못박았다 —
    *"새 모델이 옛 모델의 자리를 물려받지 않는다."*
    그런데 그 사실은 **캐논 문서에만** 있었다. 부르는 쪽 눈앞에 띄운다.
    """
    if not model:
        return None
    try:
        d = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    ent = (((d.get("vendors") or {}).get(vendor) or {}).get("models") or {}).get(model)
    if isinstance(ent, dict) and ent.get("_좌표없음"):
        return f"{vendor}/{model}: {ent['_좌표없음']}"
    return None


def check_model(vendor: str, model: str | None) -> str | None:
    """모르는 모델이면 사유를 돌려준다. 모르면(표가 비었으면) None."""
    if not model:
        return None
    _b = blocked_reason(vendor, model)
    if _b:
        return _b
    allowed = known_models(vendor)
    if not allowed or model in allowed:
        return None
    return (f"{vendor} 에 모르는 모델이다: {model!r}\n"
            f"  아는 것: {', '.join(allowed)}\n"
            f"  ⚠️ **새로 나온 모델일 수 있다** — 그러면 막는 게 아니라 등재해야 한다:\n"
            f"     1) `python3 scripts/models_check.py --probe {vendor} {model}` 로 실제 호출이 되는지 본다\n"
            f"     2) 되면 `config/models.json` 의 {vendor}.models 에 추가하고 `_확인일` 을 고친다\n"
            f"  (표를 못 읽으면 이 검사는 건너뛴다 — 막는 것이 목적이 아니라 모르고 부르는 것을 막는 것이다)\n"
            f"  📖 README.md §「뭔가 이상할 때」 — 증상별 대응과 신고 방법")



# ── 거절 기억 (261206) ───────────────────────────────────────────────────────
# 🔴 261205~06 `<주소>` — agy `gemini-3.8-flash` 가 `--effort is not supported` 로 **모델 선택을 거절**했는데
#   호출 한 건이 끝날 때마다 다음 호출이 **같은 구성으로** 또 걸려 228번 연속 실패했다(토큰 0). 호출은 서로 다른 프로세스라
#   한 호출 안의 재시도 제한으로는 못 막는다. ⇒ **결정적인 거절**(모델·노력 선택을 CLI 가 거절)은 첫 실패에서 파일에 적고,
#   같은 (벤더·모델·노력) 호출은 **시작 전에** 이유와 함께 막는다. 같은 구성이 한 번 성공하면 기억을 지운다.
WEB_LANE_VENDORS = ("agy", "grok")   # 2.46.0 — `--web` 웹 레인
WEB_LANE_CAP_SEC = 600
REJECT_TTL_SEC = 6 * 3600
REJECT_PATTERNS = ("invalid model selection", "is not supported for model", "is not supported with the",
                   "unknown effort level", "effort value", "has no \"", "model not found", "unknown model",
                   "모르는 모델", "사용 가능 모델", "사용 가능한 모델", "is not recognized as a known model")


def reject_memory_path() -> pathlib.Path:
    env = os.environ.get("FANOUT_REJECT_MEMORY")
    return pathlib.Path(env).expanduser() if env else run_base() / "reject_memory.json"


def _reject_key(vendor, model, effort) -> str:
    return f"{vendor}|{model or '-'}|{effort if effort not in (None, EFFORT_NONE) else '-'}"


def _reject_load() -> dict:
    try:
        d = json.loads(reject_memory_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}      # 261211 U4 — 손상돼 dict 가 아니면 비운 것으로 본다
    except (OSError, ValueError):
        return {}


def _reject_save(d: dict) -> None:
    try:
        tmp = reject_memory_path().with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, reject_memory_path())
    except OSError:
        pass                        # 부수 기록이다 — 실패해도 호출을 막지 않는다


# 261211 U1 — 일시적 오류(502·503·404 라우팅·속도 제한·「나중에 다시」)는 선택 거절이 아니다. 같은 문구가 섞여 와도 기억하지 않는다.
REJECT_TRANSIENT = ("429", "502", "503", "504", "temporar", "rate limit", "rate-limit", "limit reached", "retry later",
                    "try again", "overloaded", "unavailable", "stale", "timed out", "timeout", "connection", "quota", "sandbox")


def is_deterministic_rejection(error) -> bool:
    e = str(error or "").lower()
    if any(t in e for t in REJECT_TRANSIENT):
        return False
    return err_kind(error) in ("모델", "노력") and any(pt in e for pt in REJECT_PATTERNS)


class _reject_lock:
    """거절 기억 파일의 읽기-고치기-쓰기를 프로세스 사이에서 직렬화한다(리뷰 D6 · 261211). 잠금이 안 되면 그냥 진행한다."""
    def __enter__(self):
        self.fh = None
        try:
            self.fh = open(str(reject_memory_path()) + ".lock", "a")
            fcntl.flock(self.fh, fcntl.LOCK_EX)
        except OSError:
            pass
        return self

    def __exit__(self, *a):
        if self.fh:
            try:
                fcntl.flock(self.fh, fcntl.LOCK_UN)
                self.fh.close()
            except OSError:
                pass


def reject_remember(vendor, model, effort, error) -> None:
    with _reject_lock():
        _reject_remember_locked(vendor, model, effort, error)


def _reject_remember_locked(vendor, model, effort, error) -> None:
    d = _reject_load()
    k = _reject_key(vendor, model, effort)
    ent = d.get(k) or {}
    d[k] = {"ts": time.time(), "when": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "error": str(error)[:300],
            "count": int(ent.get("count") or 0) + 1}
    _reject_save(d)


def reject_forget(vendor, model, effort) -> None:
    with _reject_lock():
        d = _reject_load()
        if d.pop(_reject_key(vendor, model, effort), None) is not None:
            _reject_save(d)


def reject_recall(vendor, model, effort) -> str | None:
    """같은 구성이 최근 결정적으로 거절됐으면 사유 문장을, 아니면 None."""
    _d = _reject_load()
    # 리뷰 D3 — 노력 값을 떼는 모델은 기록 키가 `…|-` 인데 검사 키는 기본 노력이라 어긋났다 → 둘 다 본다
    ent = _d.get(_reject_key(vendor, model, effort)) or _d.get(_reject_key(vendor, model, None))
    if not ent or time.time() - float(ent.get("ts") or 0) > REJECT_TTL_SEC:
        return None
    mins = int((time.time() - float(ent["ts"])) / 60)
    return (f"{vendor}/{model or '(기본)'}·{effort or '-'} 는 **{mins}분 전 CLI 가 선택 자체를 거절했다**"
            f"({ent.get('count', 1)}회) — 같은 구성으로 다시 걸어도 같게 실패한다(토큰 0).\n"
            f"  원문: {ent.get('error')}\n"
            f"  → 모델·노력을 바꾸거나(`agy models`·`config/models.json`), CLI 가 고쳐졌다고 믿으면 `--retry-rejected` 로 한 번 시험한다.\n"
            f"  📖 README.md §「뭔가 이상할 때」")


# ── 누가 불렀나 ─────────────────────────────────────────────────────────────
# 🔴 **260902 — 대장이 「무엇을 불렀나」만 적고 「누가」를 안 적었다.**
# 에이전트가 저마다 부르는데 **호출자를 모르면 「누가 얼마나 썼나」를 못 낸다.**
#
# 세 경로로 정한다 — **앞의 것이 이긴다**:
#   ① `--caller <이름>`            호출자가 명시 (가장 정확)
#   ② `BRAIN_CALLER` 환경변수      세션 전체에 한 번 걸어 둔다
#   ③ **작업 디렉터리에서 추론**    아무것도 안 줘도 대충은 맞는다
#
# ⚠️ **③ 은 추론이라 틀릴 수 있다.** 그래서 대장에 `caller_source` 를 함께 적어
#    「명시」와 「추론」을 **집계에서 갈라 볼 수 있게** 한다 — 섞으면 둘 다 못 믿는다.
def caller_id(explicit: str | None = None) -> tuple[str, str]:
    """(호출자, 출처). 출처는 `명시`·`환경변수`·`추론`."""
    if explicit:
        return explicit.strip()[:60], "명시"
    env = os.environ.get("BRAIN_CALLER")
    if env:
        return env.strip()[:60], "환경변수"
    # 볼트 관례: `Code/d<YYMMDD>_<이름>/` 이 프로젝트 폴더다. 그 이름을 쓴다.
    cwd = pathlib.Path.cwd().resolve()
    for p in [cwd, *cwd.parents]:
        if p.name.startswith("d2") and p.parent.name == "Code":
            return p.name[:60], "추론"
        if p.name in ("_meta", "Report", "Pub", "Raw"):
            return p.name, "추론"
    return cwd.name[:60], "추론"


# 261019 — 기존 로그 문구는 보존하고 경고 줄 수만 센다. 병렬 자리도 한 묶음이다.
_LOG_COUNTS = None
_LOG_LOCK = threading.RLock()
_TIPS_ACTIVE = False
_TIP_SHOWN = False
_EXIT_WRITTEN = False
_OUT_DIR = None
_PARSED = False
_WARN_NOISE = ("'추정'은 토큰 x 단가 환산이다",)


def count_notices(message: str) -> dict:
    counts = {"⚠️": 0, "🔒": 0, "💡": 0, "_lines": 0}
    for line in message.splitlines():
        if any(symbol in line for symbol in ("⚠️", "🔒", "💡")):
            counts["_lines"] += 1
        for symbol in ("⚠️", "🔒", "💡"):
            if symbol in line:
                counts[symbol] += 1
    return counts


def notice_summary(counts: dict) -> str | None:
    warnings = counts.get("_warnings", [])
    if counts.get("_lines", 0) <= 3 and not warnings:
        return None
    line = f"요약: ⚠️{counts['⚠️']} · 🔒{counts['🔒']} · 💡{counts['💡']} — 자세히는 위"
    if warnings:
        line += "\n" + "\n".join(warnings[:8])
        if len(warnings) > 8:
            line += f"\n  외 {len(warnings) - 8}건"
    return line


def print(*args, **kwargs):
    """이 모듈의 출력만 센다. 기존 출력 내용·대상·순서를 유지한다."""
    with _LOG_LOCK:
        if _LOG_COUNTS is not None and kwargs.get("file", sys.stdout) is sys.stdout:
            message = kwargs.get("sep", " ").join(str(a) for a in args)
            for symbol, n in count_notices(message).items():
                _LOG_COUNTS[symbol] += n
            for line in message.splitlines():
                if "⚠️" in line and not any(n in line for n in _WARN_NOISE) and line.strip() not in _LOG_COUNTS.setdefault("_warnings", []):
                    _LOG_COUNTS["_warnings"].append(line.strip())
        builtins.print(*args, **kwargs)


def _limits_guards():
    import guards as _gg
    return _gg._limits()


def apply_ladder_fill(args, err):
    """🆕 261229 — `--level L [--rank N]` + 벤더 하나(또는 번호)면 사다리 칸의 모델·노력을 채운다(거부하지 않고).
    261230 — 「라벨뿐이다」 경고(ignored_argument_warnings)보다 **먼저** 불러야 한다(월렛 실측: 모델은 채워졌는데 경고가 낡은 값으로 떠 안 채운 줄 알았다).
    채웠으면 {vendor, model, effort, seat, cell}, 아니면 None. `err(msg)` 는 부를 수 없는 칸일 때 부른다."""
    if not (args.level is not None and not args.model and not args.tier and os.environ.get("FANOUT_SELFTEST") != "1"
            and "," not in (args.vendor or "") and (args.vendor or "").strip() not in ("", "all")):      # 벤더 하나를 줬을 때만 — 이미 정해진 벤더 목록(picked)과 어긋나지 않게
        return None
    import seats as _seats
    try:
        _pk = _seats.ladder_pick(args.level, args.rank, (args.vendor or "").strip(),
                                 {v: known_models(v) for v in vendors.VENDORS})
    except ValueError as _ve:
        err(str(_ve))
        return None
    except Exception as _ex:
        print(f"  ⚠️ 사다리 칸 자동 채움 실패: {_ex}", file=sys.stderr)
        return None
    args.vendor, args.model = _pk["vendor"], _pk["model"]
    if not args.effort:
        args.effort = _pk["effort"]
    print(f"  🪑 사다리 레벨 {args.level} · {_pk['seat']}번 {_pk['cell']} → {args.vendor} {args.model} {args.effort or ''}", file=sys.stderr)
    return _pk


def ignored_argument_warnings(args, given, picked, mode, cfg):
    """명시한 옵션만 검사한다. 혼합 벤더에서는 무시하는 벤더를 밝힌다."""
    def has(*names):
        return any(name.lstrip("-").replace("-", "_") in given for name in names)
    warnings = []
    if args.tier and has("--vendor"):
        warnings.append("--tier 에서 --vendor 는 무시된다 — 벤더를 직접 고르려면 --tier 를 빼라")
    if not args.tier:
        for option in ("--seats", "--seat-mode", "--prefer"):
            if has(option):
                warnings.append(f"{option} 는 --tier 없이 무시된다 — --tier 를 함께 주거나 이 옵션을 빼라")
    if has("--project-dir") and mode in ("readonly", "isolated"):
        warnings.append("--project-dir 은 이 모드에서 무시된다 — readonly-project 또는 project 를 써라")
    if has("-p", "--prompt") and has("--prompt-file"):
        warnings.append("-p/--prompt 는 --prompt-file 에 밀려 무시된다 — 하나만 써라")
    if has("--mcp-env") and not args.mcp:
        warnings.append("--mcp-env 는 MCP 없이 무시된다 — --mcp 또는 --browser 를 함께 주라")
    for option, allowed in (("--allow-bash", {"claude", "mimo"}), ("--allow-mcp", {"codex"}), ("--grok-subagents", {"grok"})):
        ignored = [v for v in picked if v not in allowed or
                   (option == "--allow-bash" and v in allowed and (mode == "readonly" or args.mcp))]
        if has(option) and ignored:
            warnings.append(f"{option} 는 {', '.join(ignored)} 에서 무시된다 — 지원 벤더({', '.join(sorted(allowed))})에만 주라")
    if (has("--level") or has("--rank")) and not args.model and not args.tier:
        for v in picked:
            model, effort = call_defaults(cfg, v)
            effort = None if args.effort == EFFORT_NONE else (args.effort if args.effort is not None else effort)
            warnings.append(f"--level/--rank 는 라벨뿐이다: {v} 실제 모델은 설정 기본값 {model or '(없음)'}(노력 {effort or '(없음)'}) — 칸의 --model 과 --effort 를 지정하라")
    return warnings


def worktree_gitdir_note(project_dir) -> str | None:
    """🔴 261113 <주소> — git 워크트리를 `--write-mode project` 로 주면 **커밋이 안 된다.**

    워크트리의 `.git` 은 파일이고 `gitdir: <본 저장소>/.git/worktrees/<이름>` 을 가리킨다. 그 경로가
    project-dir 밖이라 샌드박스가 `index.lock` 쓰기를 막는다 — 파일은 고치고 커밋만 실패한다.
    넓혀 주지는 않는다(본 저장소 `.git` 쓰기 권한은 설계 결정이다). 호출 전에 알리기만 한다.
    """
    try:
        pd = pathlib.Path(project_dir).resolve()
        g = pd / ".git"
        if not g.is_file():
            return None
        m = re.match(r"\s*gitdir:\s*(.+)", g.read_text(encoding="utf-8", errors="ignore"))
        if not m:
            return None
        gd = pathlib.Path(m.group(1).strip())
        if not gd.is_absolute():
            gd = (pd / gd).resolve()
        if pd in gd.parents or gd == pd:
            return None
        return (f"project-dir 이 git 워크트리다 — gitdir `{gd}` 가 작업 폴더 밖이라 하위 에이전트는 **파일은 고치지만 "
                f"커밋은 못 한다**(`index.lock` 쓰기 차단). 커밋은 호출 뒤 사람이/호출자가 한다.")
    except OSError:
        return None


def _git_head(d):
    try:
        r = subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def _missing_expected(work_dir, files):
    """`--expect-file` 중 실제로 없는 것. 상대경로는 작업 폴더 기준이다."""
    miss = []
    for f in files or []:
        q = pathlib.Path(f)
        if not q.is_absolute():
            q = pathlib.Path(work_dir or ".") / q
        if not q.is_file():
            miss.append(f)
    return miss


def atomic_json(path, value):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False) as f:
            tmp = pathlib.Path(f.name)
            json.dump(value, f, ensure_ascii=False, indent=2)
        os.chmod(tmp, 0o644)   # 임시 파일은 0600 으로 만들어진다 — 기존 summary.json 과 같은 권한을 지킨다
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


# 🆕 261114 audit 요청 ④ — 조합(벤더·모델·쓰기 모드·웹) 단위 안전장치.
#   · 첫 사용 경고: 이 기기에서 처음 도는 조합이면 시작에 알린다(`--smoke` 권장).
#   · 동시 상한: 같은 조합이 기기 전체에서 상한만큼 돌고 있으면 **자리가 날 때까지 기다린다**(실패시키지 않는다).
#     기본 40(261114 실측 최고 34 = tokendesk luna 일괄) · 웹 조합 6. `config/limits.json` `combo_limits` 로 바꾼다.
COMBO_DEFAULT_MAX, COMBO_WEB_MAX = 40, 6


def combo_key(vendor, model, mode, web) -> str:
    return f"{vendor}|{model or '(기본)'}|{mode or 'readonly'}|{'web' if web else '-'}"


def _combo_seen_path():
    return run_base() / "combos_seen.json"


def combo_is_new(key) -> bool:
    try:
        return key not in json.loads(_combo_seen_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True


def combo_mark_seen(key) -> None:
    pth = _combo_seen_path()
    try:
        with open(pth.with_suffix(".lock"), "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                seen = json.loads(pth.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                seen = {}
            if key not in seen:
                seen[key] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                atomic_json(pth, seen)
    except OSError:
        pass


def combo_max(cfg, web) -> int:
    lim = (cfg or {}).get("combo_limits") or {}
    return int(lim.get("web_max_parallel", COMBO_WEB_MAX) if web else lim.get("max_parallel", COMBO_DEFAULT_MAX))


class ComboSlot:
    """기기 전체에서 같은 조합의 동시 실행 수를 센다(pid 파일). 죽은 pid 는 치운다."""

    def __init__(self, key, cap, deadline=None):
        self.dir = run_base() / "combo_slots" / hashlib.sha1(key.encode()).hexdigest()[:16]
        self.key, self.cap, self.deadline, self.file, self.waited = key, cap, deadline, None, 0.0

    def _live(self):
        n = 0
        for f in self.dir.glob("*.slot"):
            try:
                os.kill(int(f.name.split("-")[0]), 0)
                n += 1
            except (ValueError, ProcessLookupError):
                f.unlink(missing_ok=True)
            except PermissionError:
                n += 1
        return n

    def __enter__(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        t0, told = time.time(), False
        while True:
            with open(self.dir / ".lock", "a") as lk:
                fcntl.flock(lk, fcntl.LOCK_EX)
                if self._live() < self.cap:
                    self.file = self.dir / f"{os.getpid()}-{threading.get_ident()}-{int(t0 * 1000)}.slot"
                    self.file.write_text(self.key)
                    break
            if not told:
                print(f"  ⏳ 같은 조합이 이미 {self.cap}개 돌고 있다 — 자리가 날 때까지 기다린다 ({self.key}). "
                      f"상한: config/limits.json combo_limits", file=sys.stderr, flush=True)
                told = True
            if self.deadline and time.time() - t0 > self.deadline:
                break
            time.sleep(2)
        self.waited = time.time() - t0
        return self

    def __exit__(self, *exc):
        if self.file:
            self.file.unlink(missing_ok=True)
        return False


def quota_delta_pp(before, after) -> dict:
    """🆕 261114 audit 요청 ③ — 호출 앞뒤 할당 차이(%p). 창마다 `{창: pp}` · 사이에 초기화되면 「초기화」.

    ⚠️ 다른 세션도 같은 통을 깎으므로 **이 호출만의 몫이 아니다**(상한값). agy 처럼 금액이 없는 벤더도 보인다."""
    out = {}
    if not before or not after:
        return out
    prev = {(b[0], b[1]): b for b in before if len(b) >= 3 and b[2] is not None}
    for a in after:
        if len(a) < 3 or a[2] is None or (a[0], a[1]) not in prev:
            continue
        b = prev[(a[0], a[1])]
        key = f"{a[0]}·{a[1]}"
        # 굴러가는 창(5h)은 리셋 시각이 호출마다 밀린다 — 시각이 바뀌고 **잔량이 늘었을 때만** 초기화로 본다.
        if len(a) > 3 and len(b) > 3 and a[3] and b[3] and a[3] != b[3] and float(a[2]) > float(b[2]):
            out[key] = "초기화"
        else:
            out[key] = round((float(b[2]) - float(a[2])) * 100, 1)
    return out


def finish_records(out_dir, results, warnings, exit_code):
    global _EXIT_WRITTEN
    out = pathlib.Path(out_dir)
    summary_path = out / "summary.json"
    rows = json.loads(summary_path.read_text(encoding="utf-8"))
    for row in rows:
        row["warnings"] = warnings
    atomic_json(summary_path, rows)
    record = {"exit_code": exit_code,
              "failed_vendors": [r["vendor"] for r in results if r.get("error")],
              "suspect": [r["vendor"] for r in results if r.get("suspect")],
              "warnings_count": len(warnings)}
    atomic_json(out / "exit.json", record)
    _EXIT_WRITTEN = True


def select_tip(context: dict, caller: str, state_path: pathlib.Path,
               today: str | None = None) -> str | None:
    """조건에 맞는 미표시 팁 하나. 상태에는 프롬프트를 저장하지 않는다."""
    if os.environ.get("BRAIN_NO_TIPS") == "1":
        return None
    candidates = []
    if context.get("rate_limited"):
        candidates.append(("rate", "💡 --rate-retry N: 429 대기 재시도 횟수를 조절한다(기본 2)"))
    if ("codex" in context.get("vendors", []) and context.get("mcp") != "browser"
            and re.search(r"브라우저|클릭|로그인|스크린샷|사이트에서|browser|click|login|screenshot",
                          context.get("prompt", ""), re.I)):
        candidates.append(("browser", "💡 --browser(격리 브라우저): 사용자 Chrome 대신 임시 프로필로 웹을 조작한다"))
    seats = context.get("vendors", [])
    if len(seats) > len(set(seats)) and not context.get("tier"):
        candidates.append(("tier", "💡 --tier B4 --seats N: 등급표로 여러 자리를 고르고 대체도 기록한다"))
    if context.get("web") and context.get("mode") == "readonly" and set(context.get("vendors", [])) & {"agy", "grok"}:
        candidates.append(("web_readonly", "💡 agy·grok 웹 조사에는 --web --write-mode isolated 를 쓴다"))
    if context.get("out_missing"):
        candidates.append(("out", "💡 --out <폴더>를 주면 원자료와 완료 기록을 보관한다"))
    if context.get("label_only"):
        candidates.append(("label", "💡 --level·--rank 는 라벨이다 — 사다리 칸의 --model·--effort 도 지정한다"))
    if not candidates:
        return None
    day = today or datetime.date.today().isoformat()
    # 잠금 중 읽고 원자 교체해 동시 호출에서도 caller/팁/날짜가 한 번만 기록된다.
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        with state_path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
                if not isinstance(state, dict) or not all(isinstance(v, dict) for v in state.values()):
                    state = {}
            except (OSError, ValueError):
                state = {}
            seen = state.setdefault(caller, {})
            for key, message in candidates:
                if seen.get(key) == day:
                    continue
                seen[key] = day
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                                 dir=state_path.parent, delete=False) as out:
                    tmp = pathlib.Path(out.name)
                    try:
                        json.dump(state, out, ensure_ascii=False)
                        out.flush()
                        os.replace(tmp, state_path)
                    finally:
                        tmp.unlink(missing_ok=True)
                return message
    except OSError:
        # 부가 안내가 실패해도 호출을 막거나 매번 같은 팁을 찍지 않는다.
        return None
    return None


def offer_tip(context: dict) -> None:
    global _TIP_SHOWN
    with _LOG_LOCK:
        if not _TIPS_ACTIVE or _TIP_SHOWN or os.environ.get("BRAIN_NO_TIPS") == "1":
            return
        tip = select_tip(context, _CALLER[0], run_base() / "tips_seen.json")
        if tip:
            print(f"  {tip}")
            _TIP_SHOWN = True


def _as_text(v) -> str:
    """`TimeoutExpired.stdout` 은 text=True 여도 바이트로 올 때가 있다."""
    if v is None:
        return ""
    if isinstance(v, bytes):
        return v.decode("utf-8", "replace")
    return str(v)


def timeout_result(vendor, timeout, partial, elapsed) -> dict:
    """타임아웃을 **결과 레코드**로 만든다 — 0자로 버리지 않는다.

    🔴 **원문을 산출로 위장하지 않는다.** 260903 실측에서 `agy` 의 조각은 289자였지만
    그 내용은 `{"response":"","error":"timeout…"}` 이었다 — **모델의 글이 아니라 봉투**다.
    그것을 `text` 에 담으면 하위 에이전트에게 JSON 이 산출로 간다. 그래서 여기서는
    `extract` 가 **구조를 읽어 낸 것만** `text` 로 삼고, 못 읽은 원문은 `partial_raw`
    로 따로 남긴다(사람이 보라고 남기는 것이지 산출이 아니다).

    ⭐ **조각에서 usage·비용을 건진다.** 같은 실측에서 agy 봉투에 토큰 수가 들어 있었다 —
    **벤더는 돈을 받았는데 우리 대장은 0** 이던 자리다.
    """
    partial = _as_text(partial)
    got = {}
    if partial.strip():
        try:
            got = extract(vendor, partial) or {}
        except Exception:
            got = {}
    text = (got.get("text") or "")
    if text.strip():
        note = f" · 부분 산출 {len(text)}자 회수"
    elif partial.strip():
        note = f" · 산출 없음 (조각 {len(partial)}자는 벤더 봉투다 — partial_raw 참조)"
    else:
        note = " · 산출 없음"
    out = {"vendor": vendor, "text": text,
           "error": f"타임아웃 ({timeout}초){note}",
           "partial": bool(text.strip()),
           "cost_usd": got.get("cost_usd"), "usage": got.get("usage") or {},
           "elapsed": elapsed}
    if not text.strip() and partial.strip():
        out["partial_raw"] = partial[:4000]
    return out


_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def stderr_digest(err: str, limit: int = 300) -> str:
    """stderr 를 **원인이 앞에 오게** 줄인다. 원문은 `--out` 의 `<벤더>.stderr.txt` 에 그대로 있다.

    🔴 260924 — 앞 300자를 자르고 있었는데, grok 은 stderr 앞머리에 **설정 경고(WARN)** 를
    먼저 찍고 진짜 사유(`Error: … unknown effort level 'xhigh'`)는 뒤에 둔다. 거기에 ANSI
    색 코드까지 섞여 **요약에는 경고만 남고 원인이 잘렸다**(`<주소>` r15, 23회).
    ⇒ 색 코드를 벗기고, **`error` 가 든 줄을 앞으로**, WARN/INFO 줄은 뒤로 보낸다.
    """
    lines = [_ANSI.sub("", ln).strip() for ln in (err or "").splitlines()]
    lines = [ln for ln in lines if ln]
    key = [ln for ln in lines if "error" in ln.lower()]
    rest = [ln for ln in lines if ln not in key and " WARN " not in f" {ln} " and "INFO" not in ln]
    warn = [ln for ln in lines if ln not in key and ln not in rest]
    return " | ".join(key + rest + warn)[:limit]


_KERNEL_OK = {}


def kernel_sandbox_check(profile: str, inside: str) -> str | None:
    """🔴 261009 — **매 호출 전 커널 봉쇄가 실제로 서는지** 확인한다(비판·변호 공통 요구). 10ms 대.
    안(허용 폴더)에는 써지고 밖(실행 기준 폴더)에는 안 써져야 통과. 실패 사유를 돌려준다(None=통과).
    ⚠️ 실패를 **조용히 약한 방식으로 넘기지 않는다** — 호출자가 그 사유를 결과에 싣는다."""
    if not os.path.exists(vendors.SANDBOX_EXEC):
        return "sandbox-exec 가 없다(macOS 아님?)"
    out = run_base() / f".agy_canary_{os.getpid()}_{threading.get_ident()}"
    ins = os.path.join(inside, f".agy_canary_{os.getpid()}")
    try:
        a = subprocess.run([vendors.SANDBOX_EXEC, "-p", profile, "/usr/bin/touch", ins], capture_output=True, timeout=10)
        b = subprocess.run([vendors.SANDBOX_EXEC, "-p", profile, "/usr/bin/touch", str(out)], capture_output=True, timeout=10)
    except Exception as e:
        return f"카나리 실행 실패: {type(e).__name__}"
    try:
        if out.exists():
            out.unlink()
            return "커널 샌드박스가 밖 쓰기를 막지 못했다"
        if a.returncode != 0 or not os.path.exists(ins):
            return f"허용 폴더에도 못 쓴다(rc={a.returncode})"
        return None
    finally:
        try:
            os.unlink(ins)
        except OSError:
            pass


def call_once(vendor, prompt, opts, timeout):
    """벤더 하나를 한 번 부른다. 실패해도 예외를 올리지 않고 결과에 담는다.

    ⚠️ `agy` + MCP 는 **전역 등록을 빌린다.** 여기서 감싸는 이유는 실패·예외·타임아웃
    어느 경로로 나가든 되돌리기 위해서다 — `finally` 가 아니라 `with` 로 묶는다.
    """
    if vendor == "agy" and opts.get("mcp"):
        cfg = vendors.mcp_config_obj(opts["mcp"], opts.get("mcp_env"))
        with AgyMcpLease(cfg):
            return _call_once_inner(vendor, prompt, opts, timeout)
    return _call_once_inner(vendor, prompt, opts, timeout)


def _call_once_inner(vendor, prompt, opts, timeout):
    opts = {**opts, **prepare_mcp(vendor, opts)}
    vendors.check_prompt_fits_argv(vendor, prompt)
    cmd = vendors.build_command(
        vendor, prompt,
        model=opts.get("model"), effort=opts.get("effort"),
        cwd=opts.get("cwd"),
        allow_bash=opts.get("allow_bash"),
        plan_only=opts.get("plan_only", False),
        # 순수 텍스트 위임이면 grok 도구를 끈다 — 실측 5배. 격리 실행에서는 켜 둔다.
        # ⚠️ 260827 — **`--web` 이 이긴다.** `no_tools` 는 grok 의 도구를 `TodoWrite` 하나로
        # 묶는데, 그러면 **웹 검색이 함께 죽는다**(260827 실측: 같은 질문에 제한 있으면
        # "못열었다", 없으면 정상 응답). 웹을 켜 달라고 했는데 조용히 꺼 두는 것은
        # 이 프로젝트가 계속 잡아 온 결함 그 자체다.
        # **거절하지 않고 풀어 주는 이유**: 거절하면 사용자를 `isolated` 로 밀게 되는데
        # 그 모드는 **쓰기까지 허용**한다 — 더 많은 권한을 주는 셈이라 나쁜 교환이다.
        # readonly 는 빈 임시 폴더에서 돌므로 도구를 풀어도 볼트에 닿지 않는다.
        no_tools=(vendor == "grok" and opts.get("no_tools", True)
                  and not opts.get("web")),
        allow_tools=opts.get("allow_tools", False),
        sandbox=opts.get("sandbox", False),
        read_only=opts.get("read_only", False),
        net=opts.get("net", False),
        timeout_hint=(timeout if vendor == "agy" else None),
        grok_subagents=opts.get("grok_subagents", False),
        web=opts.get("web", False),
        max_turns=opts.get("max_turns"),
        mcp=opts.get("mcp"), mcp_config_path=opts.get("mcp_config_path"),
        allow_mcp=tuple(opts.get("allow_mcp") or ()),
        mcp_env=opts.get("mcp_env"),
        kernel_profile=(opts.get("kernel_profile") if vendor in ("agy", "grok") else None),
        tmpdir=opts.get("kernel_tmpdir"),
        # 🔴 261118 mbp 반동기(fanout.py 새 판 · vendors.py 옛 판)로 TypeError 즉사 — 켰을 때만 넘긴다.
        **({"outer_sandbox": True} if (vendor == "codex" and opts.get("outer_sandbox")) else {}),
    )
    started = time.time()
    try:
        # ⚠️ 260825 — **자식만 죽이면 손자가 남는다.**
        # `subprocess.run(timeout=)` 은 직접 자식만 kill 한다. 벤더 CLI 는 하위 프로세스를
        # 띄우므로, 손자가 stdout 파이프의 쓰기 끝을 쥔 채 살아 있으면 kill 뒤의
        # `communicate()` 가 EOF 를 못 봐서 **무기한 막힐 수 있다** — 타임아웃을 걸어 놓고도
        # 안 끊기는 고전적 경로다.
        #
        # `<주소>` 가 900초 설정에서 **31분 생존**을 봤다(260823). 우리는 이 기기
        # (mba · 파이썬 3.14)에서 **재현하지 못했다** — 원인을 확정하지 못했다.
        # 그래도 넣는다: **31분 침묵의 비용이 이 세 줄보다 훨씬 크다.**
        #
        # `start_new_session=True` 로 자식을 **새 프로세스 그룹의 리더**로 만들고,
        # 타임아웃에 그룹 전체를 끊는다. 손자까지 함께 죽어 파이프가 닫힌다.
        _venv = vendors.vendor_env(vendor)        # mimo: 이 호출 하나에만 끝점·키 (전역 설정은 안 건드린다)
        if _venv is None:
            # 🔴 261004 macrodesk — 비밀 이름의 환경변수는 **기본으로 빼고** 넘긴다(하위 에이전트 셸이 본다).
            _venv, _dropped = vendors.scrubbed_env(vendor, tuple(opts.get("pass_env") or ()))
            if _dropped and not opts.get("_env_note_done"):
                print(f"  🔒 {vendor}: 비밀 환경변수 {len(_dropped)}개를 하위 에이전트에 안 넘겼다"
                      f"({', '.join(_dropped[:6])}{' …' if len(_dropped) > 6 else ''}) — 줘야 하면 `--pass-env 이름`")
        _stdin_prompt = vendors.prompt_via_stdin(vendor, prompt)        # 270101 긴 프롬프트(한글 약 7만 자 초과)는 표준입력으로 — 명령줄 1MiB 한계
        proc = subprocess.Popen(
            vendors.native_cmd(cmd),
            env=_venv,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            stdin=subprocess.PIPE if _stdin_prompt else subprocess.DEVNULL,  # 평소엔 codex가 stdin을 기다리는 함정을 막는다
            # ⚠️ 하위 에이전트는 작업 디렉터리의 파일을 스스로 읽는다(260819 실측:
            # 파일명만 줬는데 claude 가 그 파일을 찾아 열었다). 순수 텍스트 판단을
            # 맡길 때는 빈 디렉터리를 줘서 **줄 생각이 없던 것이 나가지 않게** 한다.
            cwd=opts.get("proc_cwd"),
            start_new_session=True,
        )
        try:
            raw, err = proc.communicate(input=prompt if _stdin_prompt else None, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            _kill_group(proc)
            # ⚠️ 그룹을 끊은 뒤의 수거에도 **상한을 건다.** 여기서 무기한 기다리면
            # 방어를 넣고도 같은 자리에서 막힌다.
            # 🔴 260903 — **여기서 나온 글을 버리고 있었다.** 벤더는 20분을 일하고 돈도
            # 썼는데 우리는 `text: ""` 를 돌려줬다(<주소> 실측, 4/13 손실).
            # 끊은 뒤의 `communicate()` 는 그때까지 쌓인 버퍼를 **통째로** 준다.
            partial = ""
            try:
                got_out, _ = proc.communicate(timeout=10)
                partial = got_out or ""
            except subprocess.TimeoutExpired:
                # 수거조차 막히면 예외가 들고 있는 조각을 쓴다(바이트일 수 있다)
                partial = _as_text(exc.stdout)
            if vendor == "agy":
                vendors.agy_cleanup(partial)
            return timeout_result(vendor, timeout, partial, time.time() - started)
        err = (err or "").strip()
    except FileNotFoundError:
        return {"vendor": vendor, "text": "", "error": f"실행 파일 없음: {cmd[0]}",
                "cost_usd": None, "usage": {}, "elapsed": time.time() - started}

    got = extract(vendor, raw)
    if vendor == "agy":
        vendors.agy_cleanup(raw)          # 261221 — 일회용 대화를 남기지 않는다(team-infra)
    # 🔴 260921 investment-research — **종료 코드를 버리고 있었다.** 본문 없이 끝난 codex 3건을
    # 정상 종료·신호 종료·CLI 오류 중 무엇인지 가를 수 없었다. 음수면 신호다(-9 = SIGKILL).
    got["returncode"] = proc.returncode
    got.update({"vendor": vendor, "elapsed": time.time() - started,
                "effort": opts.get("effort"),
                "requested_model": opts.get("model")})   # 요청한 값 — 원장·환산용
    # 🔴 **260905 <주소> 요청 ①** — *"`--out` 에 벤더 원응답을 그대로 떨어뜨려 달라.
    # 이미 벤더가 주고 있는데 요약 단계에서 버려지는 것이라면 **버리는 자리를 알려만 줘도** 된다."*
    # **버리는 자리가 여기였다.** `extract` 가 텍스트만 뽑고 원문은 이 줄에서 사라졌다.
    # 그래서 도구 이벤트(codex 의 `item.completed` · claude 의 `tool_use`)가 호출자에게 안 갔고,
    # 260829 에 우리가 준 판정 기준(*"원자료를 열어 도구 이벤트를 세라"*)이 **도달 불가**였다.
    # ⚠️ 이 값은 `summary.json` 에 안 들어간다 — 크고, 요약이 아니다. 별도 파일로 떨어진다.
    got["_raw"] = raw
    got["_stderr"] = err
    # ⭐ **이 호출에서 네트워크가 열려 있었나** — 산출에 박는다(260905 stockdesk 요청 ④).
    #    「도구를 못 썼다」와 「안 썼다」를 가르는 첫째 축이다.
    got["network"] = bool(vendors.NETWORK_DEFAULT.get(vendor)) or bool(opts.get("net"))
    got["outer_sandbox"] = True if (vendor == "codex" and opts.get("outer_sandbox")) else None
    # ⚠️ stderr 를 항상 붙인다. 260819 사고: claude 가 인자 오류로 죽었는데 우리 보고는
    # "JSON 파싱 실패"였다 — 진짜 사유(`Input must be provided…`)가 stderr 에 있었는데
    # error 가 이미 채워졌다는 이유로 버렸다. **증상이 원인을 가린 것**이라, 오늘 codex·agy 에서
    # 두 번 겪은 "실패 경로를 안 읽는다"의 세 번째 사례다.
    if err:
        _e = stderr_digest(err)
        got["error"] = (f"{got['error']} · stderr: {_e}" if got["error"]
                        else (f"본문 없음 · stderr: {_e}" if not got["text"].strip() else None))
    return got


# 다시 걸어도 결과가 바뀔 수 없는 오류들. **프롬프트를 보내기도 전에 확정된다.**
#
# ⚠️ 260821 <주소> 실측: 모델 선택 오류에 3회를 시도해 **12회 예산에서 6회**가
# 사라졌다(5.7초 · usage 전부 0 — 요청 자체가 안 나갔다는 뜻이다). 우리 재시도 규칙은
# "일시적 오류에만 다시 건다"인데, 그 규칙이 **일시적과 확정적을 못 가르고 있었다.**
DEFINITIVE_ERROR_PATTERNS = (
    "refusing to start with its protections",   # 🔴 261009 grok 샌드박스 시작 거부 — 다시 걸어도 같다(기기 환경)
    "invalid model",           # 모델명·조합이 벤더 검증에서 거부됨
    "is not supported for",    # 예: --effort is not supported for model X
    "unknown model",
    "unknown effort level",
    "can't find codex",        # 🔴 260930 앱 업데이트로 실행 파일이 옮겨졌다 — 다시 걸어도 같다
    "balance exhausted",       # 🔴 260918 grok 402 — 잔액이 없으면 다시 걸어도 같다    # 🔴 260924 grok — 노력 칸이 모델에 없다. 다시 걸어도 같다
    "실행 파일 없음",           # 경로 문제 — 다시 해도 같다
    "unrecognized",            # 없는 플래그
    "unknown option",
    "no such file",
    "지원하지 않는다",          # 우리 build_command 가 낸 거절(grok + sandbox 등)
    # ⚠️ **한도 소진** — 260821 콜드스타트에서 배경 없는 작업자가 찾아냈다.
    # `extract_response.LIMIT_PATTERNS` 가 이 문구로 error 를 채우는데 여기 없어서
    # **재시도를 태우고 있었다.** 한도는 다시 걸어도 안 풀리고 예산만 쓴다.
    # 문구는 `limit_message()` 가 붙이는 접두라 그것과 묶여 있다 — 한쪽만 고치면 갈린다.
    "한도 소진",
    # 🔴 **인증 실패**(260831 `<주소>`). OAuth 세션 만료는 **다시 걸어도 안 풀린다** —
    # 사람이 로그인해야 한다. 그런데 11자리를 병렬로 걸었으니 재시도까지 붙으면
    # **실패에 3배를 태우고** 끝난다. 접두는 `limit_message()` 와 묶여 있다.
    "인증 실패",
    # 🔴 **모델 오류**(260902). 없는 모델·CLI 미지원은 **다시 걸어도 안 풀린다** —
    # 사람이 모델명을 고치거나 CLI 를 올려야 한다.
    "모델 오류",
    "usage limit",
    "rate limit",
    "quota exceeded",
)


def is_definitive(err: str) -> bool:
    """다시 걸어도 같은 결과인가. **맞으면 재시도하지 않는다.**

    ⚠️ 판별을 넓게 잡으면 **일시적 오류를 확정으로 오인해 한 번만 시도**하게 되고,
    좁게 잡으면 예산이 샌다. 그래서 **벤더가 검증 단계에서 내는 문구**만 넣는다 —
    타임아웃·네트워크 계열은 일부러 제외했다(그건 다시 걸 값어치가 있다).
    """
    e = (err or "").lower()
    return any(pat.lower() in e for pat in DEFINITIVE_ERROR_PATTERNS)


def worst_case_note(timeout_sec, retries) -> str:
    """최악 소요를 착수 전에 알린다. **동작은 안 바꾸고 놀람만 없앤다.**

    타임아웃은 「한 번 시도」의 상한이라 재시도가 곱한다. 이 사실을 모르면
    "900초로 걸어 놨는데 31분을 돌았다" 로 읽힌다(<주소> 260823).
    """
    worst = timeout_sec * (retries + 1)
    return (f"⏱ 최악 소요 {worst // 60}분 = 타임아웃 {timeout_sec}초 x 시도 {retries + 1}회"
            f" — 타임아웃은 **한 번 시도**의 상한이다. 줄이려면 --deadline 을 준다."
            f" 📖 README.md §「뭔가 이상할 때」")


# ── 조용한 실패를 시끄럽게 만든다 (260910 사용자 지시) ──────────────────────
# 🔴 **원인은 벤더가 아니라 배선이었다.** `readonly` 는 grok 도구를 `TodoWrite` 하나로
# 묶는데, 그 상태로 파일을 읽으라고 하면 grok 은 `Bash`·`Read` 를 열몇 번 찾아 헤매다
# 포기한다(260910 카나리 재현). **종료코드 0 · error 없음 · 짧은 산출** — 밖에서는
# 「벤더가 죽었다」로 보이고, 실제로 **멀쩡한 벤더를 교체할 뻔한 팀이 둘** 있었다.
#
# 그래서 두 자리에서 잡는다:
#   ① **부르기 전** — 도구가 묶였는데 프롬프트가 파일을 읽으라고 하면 경고한다
#   ② **받은 뒤**   — 산출이 「도구를 찾다 만 모양」이면 판정을 `미완주 의심` 으로 찍는다
#
# ⚠️ **거절이 아니라 표시다.** 우리는 「미완주」를 증명할 수 없다 — 판정 불가를
# 「안 그랬다」로 적지 않는 것이 이 프로젝트의 원칙이다. 사람이 걸러 볼 수 있게만 한다.

FILE_TASK_PAT = (
    "읽어", "읽고", "읽은", "읽어라", "파일", "폴더", "디렉터리", "디렉토리", "경로",
    "첨부", "열어", "참조하여", "본문을 보고",
    "read the file", "read file", "open the file", "in this folder", "in the directory",
)
FILE_EXT_PAT = (".md", ".py", ".json", ".txt", ".csv", ".yaml", ".yml", ".jsonl", ".mjs")

# 산출이 「도구를 찾다 만 모양」인지 — 실측에서 실제로 나온 문구들이다
STARVED_PAT = (
    "tools aren't available", "tools are not available", "no file reader",
    "don't include a file reader", "still isn't readable",
    "도구가 없", "도구는 없", "도구뿐", "도구는 mcp", "파일 읽기나", "읽지 못했습니다",
    "읽을 수 없", "읽을 방법이 없", "접근할 수 없", "도구가 연결된", "찾을 수 없습니다",
)
PHRASE_NET_MAX_CHARS = 1200   # 문구 그물의 길이 상한 — 배선 판정과 같은 선(260921 오탐 셋)
DECLARE_ONLY_PAT = ("하겠습니다", "확인합니다", "확인하겠습니다", "진행하겠습니다", "시작하겠습니다")
BACKGROUND_PAT = ("background", "wait for", "notify", "완료 알림", "백그라운드")
TRUNCATED_PAT = ("잘려 있어", "문서가 잘려", "truncated", "일부만 읽")


def looks_like_file_task(prompt: str) -> bool:
    """프롬프트가 **자료를 읽으라고** 하는가. 넉넉하게 잡되 근거는 문자열이다."""
    low = (prompt or "").lower()
    if any(e in low for e in FILE_EXT_PAT):
        return True
    return any(k in low for k in FILE_TASK_PAT)


def tools_locked(vendor: str, opts: dict, prompt: str) -> bool:
    """이 호출에서 grok 도구가 **실제로 묶이는가**. `--web` 과 큰 프롬프트는 푼다."""
    if vendor != "grok":
        return False
    if not opts.get("no_tools", True):
        return False
    if opts.get("web") or vendors.grok_needs_tools(prompt or ""):
        return False
    return True


def starvation_warning(vendor: str, opts: dict, prompt: str) -> str | None:
    """부르기 **전에** 배선 실수를 알린다. 막지는 않는다 — 의도일 수도 있다."""
    # 🔴 **260910 — agy 는 같은 배선에서 「헤매다 짧게」가 아니라 「8초 만에 0자」로 죽는다.**
    # `agy` 는 `allow_tools` 일 때만 `--dangerously-skip-permissions` 를 받는데, 기본 모드
    # `readonly` 는 그것을 안 준다. 그러면 도구를 하나라도 집는 순간 헤드리스가
    # **물어볼 수 없어 자동 거부**한다:
    #   *"a tool required the \"read_url\" permission that headless mode cannot prompt for,
    #     so it was auto-denied."*
    # `<주소>` 가 이 모양으로 **세 번** 죽었고(260902·260903), 260910 에 재현했다
    # (readonly 8.7초 0자 / isolated 정상). **기본 모드가 원인이라 부르는 쪽은 못 본다.**
    if vendor == "agy" and not opts.get("allow_tools") and (
            opts.get("web") or looks_like_file_task(prompt)):
        return ("🔴 agy: **권한 없이 도구를 쓰게 했다** — 헤드리스는 물어볼 수 없어 "
                "**자동 거부**하고 8초 만에 0자로 끝난다(실측 4회). "
                "✅ `--write-mode isolated`(쓰기 필요) 또는 "
                "`--write-mode readonly-project --project-dir <폴더>`(읽기만) 로 걸어라. "
                "📖 README.md §「뭔가 이상할 때」")
    if not tools_locked(vendor, opts, prompt) or not looks_like_file_task(prompt):
        return None
    return ("🔴 grok: **도구가 묶인 채 자료를 읽으라고 했다** — 이 조합은 "
            "`Bash`·`Read` 를 찾아 헤매다 짧은 산출로 끝난다(실측). "
            "✅ `--write-mode readonly-project --project-dir <폴더>` 로 걸어라. "
            "📖 README.md §「뭔가 이상할 때」")


def suspect_incomplete(vendor: str, text: str, opts: dict, prompt: str = "") -> str | None:
    """받은 뒤 **미완주로 의심되는 모양**이면 사유를 돌려준다. 아니면 None.

    ⚠️ **짧다는 것만으로는 안 찍는다.** 「파일이 없습니다」는 정상적으로 짧다
    (260910 실측: isolated 모드에서 grok 이 241자로 옳게 답했다). **모양**을 함께 본다.
    """
    t = (text or "").strip()
    low = t.lower()
    if not t:
        return None                      # 빈 산출은 error 쪽이 이미 잡는다
    # 🔴 **문구를 쫓지 않는다.** 260910 실측에서 grok 은 같은 상황을 회차마다 다르게 적었다
    #    ("도구가 없습니다" / "읽을 방법이 없습니다" / "도구가 연결된 세션에서"). 문구 목록은
    #    영원히 뒤쫓게 된다. **배선은 부르기 전에 이미 안다** — 도구가 묶였는데 자료를
    #    읽으라고 했으면 그 사실만으로 의심한다. 다만 산출이 충분히 길면 뭔가는 한 것이므로
    #    빼 준다(문구가 함께 있으면 길이와 무관하게 잡는다).
    if tools_locked(vendor, opts, prompt) and looks_like_file_task(prompt):
        if len(t) < 1200 or any(k in low for k in STARVED_PAT):
            return "도구 굶주림 의심 — 도구가 묶인 채 자료를 읽으라고 했다"
    # 🔴 260921·260922 — **문구 그물이 정상 산출을 잡았다**(보고 셋: progcodec 18,596자 한국어 초안 ·
    # investment-research 금융 부정문 「…로 **읽을 수 없다**」 · 과거 잘림 실패를 **인용한** 감사).
    # 진짜 「못 읽었다」 선언은 **짧다** — 일을 못 했으니 쓸 게 없다. 긴 완주 산출 안의 같은 낱말은
    # 문맥상 다른 뜻이다. ⇒ 문구 그물은 **짧은 산출에만** 던진다. 배선 판정(위)은 길이와 무관하다.
    _short = len(t) < PHRASE_NET_MAX_CHARS
    if _short and any(k in low for k in STARVED_PAT):
        return "자료를 못 읽었다고 말한다 — 경로·모드를 확인하라"
    if len(t) < 400 and any(k in low for k in BACKGROUND_PAT):
        return "백그라운드로 던지고 턴을 끝낸 모양 — 검증 산출이 안 남는다"
    if _short and any(k in low for k in TRUNCATED_PAT):
        return "입력이 잘렸다고 말한다 — 프롬프트 크기·오프로드를 확인하라"
    if len(t) < 300 and t.endswith(tuple(p + "." for p in DECLARE_ONLY_PAT) + DECLARE_ONLY_PAT):
        return "선언만 하고 끝났다 — 일을 시작한 문장으로 산출이 끝난다"
    return None


def resolve_timeout(limits, model) -> tuple:
    """모델별 타임아웃을 고른다. **없으면 기본값이다 — 조용한 대체가 아니다.**

    상향은 벤더별 최상위 모델에만 건다(260903 사용자 결정). 일괄 상향이 위험한 이유는
    「느리지만 수렴」과 「비수렴 루프」가 밖에서 똑같이 보이기 때문이다 — `config/limits.json`
    의 `_timeout_by_model_근거` 참조. 돌려주는 둘째 값은 **왜 그 값인지**이며,
    말없이 늘어난 것처럼 보이지 않도록 호출 전에 출력한다.
    """
    base = limits["timeout_sec"]
    table = limits.get("timeout_by_model") or {}
    if model and model in table and table[model] != base:
        return table[model], f"{model} 은 상위 모델이라 타임아웃 {table[model]}초 (기본 {base}초)"
    return base, None


RATE_BACKOFF_BASE = 15      # 초 — 속도 제한 첫 대기(Retry-After 가 없을 때)
RATE_BACKOFF_MAX = 120


def retry_after_sec(text: str) -> float | None:
    """오류·stderr 에서 벤더가 권한 대기 시간을 읽는다. 못 읽으면 None."""
    t = str(text or "")
    m = re.search(r"retry[- ]after[\"':=\s]*(\d+(?:\.\d+)?)", t, re.I)
    if m:
        return float(m.group(1))
    m = re.search(r"(?:try again|retry) in\s*(\d+(?:\.\d+)?)\s*(ms|s|sec|seconds?|m|min|minutes?)\b", t, re.I)
    if m:
        v, u = float(m.group(1)), m.group(2).lower()
        return v / 1000 if u == "ms" else v * 60 if u.startswith("m") and u != "ms" else v
    return None


def call_with_retry(vendor, prompt, opts, budget, limits, verify, retries):
    """🆕 261018 — 속도 제한(429)은 **별도 몫**으로 기다렸다 다시 건다(`--rate-retry`, 기본 2).
    `--no-retry` 와 무관하다 — 속도 제한은 잠깐 쉬면 풀리는 것이라 「같은 실패의 반복」이 아니다.
    대기 시간·횟수는 결과와 대장(`rate_wait_sec`·`rate_retries`)에 남는다."""
    rl = {"left": int(opts.get("rate_retry", 2)), "wait": 0.0, "n": 0, "after": []}
    deadline = opts.get("deadline_sec")
    t0 = time.time()
    while True:
        got = _call_with_retry_inner(vendor, prompt, opts, budget, limits, verify, retries)
        if is_grok_cancelled(vendor, got):
            break
        if err_kind(got.get("error")) == "속도":
            offer_tip({"rate_limited": True})
        if err_kind(got.get("error")) != "속도" or rl["left"] <= 0:
            break
        ra = retry_after_sec(f"{got.get('error')} {got.get('_stderr') or ''}")
        w = min(RATE_BACKOFF_MAX, ra if ra is not None else RATE_BACKOFF_BASE * (2 ** rl["n"]))
        if deadline and time.time() - t0 + w >= deadline:
            break
        rl["left"] -= 1
        rl["n"] += 1
        rl["after"].append(ra)
        print(f"  🐢 {vendor}: 속도 제한(429·rate limit) — **한도 소진이 아니다.** "
              f"{'벤더 권고' if ra is not None else '지수 백오프'} {w:.0f}초 쉬고 다시 건다 ({rl['n']}회째)")
        time.sleep(w)
        rl["wait"] += w
    if rl["n"]:
        got["rate_wait_sec"] = round(rl["wait"], 1)
        got["rate_retries"] = rl["n"]
        got["rate_retry_after"] = rl["after"]
    return got


def _call_with_retry_inner(vendor, prompt, opts, budget, limits, verify, retries):
    """오류가 나면 다시 건다. 재시도 횟수 자체가 관측이라 결과에 남긴다.

    ⚠️ **분량 위반에는 재시도하지 않는다.** 제약은 프롬프트에 넣지 않으므로 같은 요청을
    되풀이해 봐야 모델은 무엇이 어긋났는지 모른 채 비슷한 길이를 또 쓴다 — 260819 실측에서
    2회 재시도가 둘 다 위반이었다. 반복이 의미 있는 것은 **일시적 오류**(타임아웃·실행 실패)
    뿐이다. 분량은 세어서 보고만 하고, 그다음 판단은 오케스트레이터가 한다.
    """
    max_chars = opts.get("max_chars")
    warn = opts.get("_size_warn")
    if warn:
        print(f"  {warn}")
    # ⚠️ 260825 — **타임아웃은 「한 번 시도」의 상한이지 「한 호출」의 상한이 아니다.**
    # 타임아웃은 일시적 오류라 재시도 대상이고(is_definitive 가 False), 그래서 실제
    # 최악 소요는 `timeout × (retries+1)` 이다. 900×3 = **45분**.
    # `<주소>` 가 본 31분(≈900×2+오버헤드)이 이 곱셈으로 설명될 수 있다 —
    # 밖에서는 "900초로 걸어 놨는데 31분 동안 안 끝났다" 로 보인다.
    # **라벨이 뜻하는 것과 관측자가 읽는 것이 다른 것** — 이 프로젝트가 반복해 잡은 부류다.
    _sw = starvation_warning(vendor, opts, prompt)
    if _sw:
        print(f"  {_sw}")
    _nc = no_coords_note(vendor, opts.get("model"))
    if _nc:
        print(f"  ℹ️ {_nc}")
    if vendor == "grok" and opts.get("web") and opts.get("no_tools", True):
        # ⚠️ 조용히 바꾸지 않는다 — 무엇을 풀었는지 부른 쪽이 알아야 한다.
        print("  ℹ️ grok: --web 이 있어 도구 제한을 풀었다 — 제한을 두면 웹 검색이 함께 죽는다")
    deadline = opts.get("deadline_sec")
    t_start = time.time()
    attempts = []
    _slot_acc = [0.0, False]       # 자리 대기 누적 초 · 상한 넘겨 통과했나
    for _ in range(retries + 1):
        if deadline and attempts and time.time() - t_start >= deadline:
            # 🔴 260903 — **여기에 문자열을 넣어 아래 `last[...]` 가 터졌다.**
            # `attempts` 는 dict 목록이다. 이 갈래만 str 을 넣어 `TypeError` 로 죽었고,
            # 그 바람에 **앞 시도가 낸 답까지 함께 버려졌다**(260901 <주소>,
            # 260903 <주소> — 두 팀이 같은 자리에서 호출을 잃었다).
            attempts.append({"vendor": vendor, "text": "",
                             "error": f"벽시계 상한 {deadline}초 도달 — 재시도 중단",
                             "cost_usd": None, "usage": {},
                             "elapsed": time.time() - t_start, "verdict": "마감초과"})
            break
        if not budget.take():
            return {"vendor": vendor, "text": "", "error": "호출 상한 도달 — 건너뜀",
                    "cost_usd": None, "usage": {}, "elapsed": 0.0,
                    "attempts": len(attempts), "verdict": "-"}
        _to, _why = resolve_timeout(limits, opts.get("model"))
        if opts.get("web_cap_sec") and vendor in WEB_LANE_VENDORS and _to > opts["web_cap_sec"]:
            _to, _why = opts["web_cap_sec"], f"웹 레인({vendor}) 시도당 상한 {opts['web_cap_sec']}초 (풀려면 --no-web-guard)"
        if deadline:
            # 🔴 260904 `<주소>` — `--deadline 900` 인데 **1200초** 걸렸다.
            # 마감은 「다음 시도를 안 건다」로만 작동했고, **진행 중인 시도는 자기 타임아웃까지 돌았다.**
            # 도움말은 「벽시계 상한」이라 적었다 — 적힌 것과 실제가 달랐다. 이제 시도마다 **남은 시간**으로 자른다.
            _left = int(deadline - (time.time() - t_start))
            if _left < _to:
                _to = max(_left, 1)
        if _why and not attempts:
            print(f"  ⏱ {_why}")
        if deadline and not attempts and deadline > _to:
            # 🔴 261113 <주소> — `--deadline 14400` 을 줬는데 한 시도는 2400초에서 끊기고 **처음부터** 다시 걸렸다.
            #    deadline 은 재시도 포함 **총** 상한이지 한 시도 상한을 늘리지 않는다. 시작 때 알린다.
            print(f"  ⚠️ {vendor}: --deadline {deadline}초는 **총** 상한이다 — 한 시도는 {_to}초에서 끊기고 "
                  f"**다시 걸지 않는다**(시간 초과는 기본 무재시도 · --retry-timeouts 면 최대 {retries + 1}회). 한 시도 상한은 모델별 표(config/limits.json timeout_by_model)가 정하고 --timeout 도 못 넘긴다 — 오래 걸리는 과업은 쪼개서 건다.",
                  file=sys.stderr, flush=True)
        # 🔴 261113 — 「진행 중」과 「한 번 죽고 재시작」을 밖에서 못 가렸다. 시도마다 한 줄(stderr).
        _left_txt = f"{int(deadline - (time.time() - t_start))}초" if deadline else "상한 없음"
        print(f"  ▶ {vendor} 시도 {len(attempts) + 1}/{retries + 1} · 한 시도 상한 {_to}초 · 벽시계 남은 {_left_txt}",
              file=sys.stderr, flush=True)
        # 261231 — 자리 대기: 기다림 상한은 호출이 정한다(--slot-wait · FANOUT_SLOT_WAIT · limits.json slot_wait_sec · 기본 900초).
        #   기다린 시간은 --deadline 에서 **깎인다**(t_start 가 대기 전부터 흐른다) — 대기 뒤 남은 시간으로 한 시도 상한을 다시 자르고,
        #   대기 중에 마감이 지났으면 부르지 않고 마감초과로 돌려준다. 오래 기다린 호출이 일할 시간을 잃는 것이 사실이라 그대로 적어 둔다.
        _sw = opts.get("slot_wait_sec") or float(os.environ.get("FANOUT_SLOT_WAIT") or 0) or limits.get("slot_wait_sec") or 900
        with _slots.hold(vendor, (limits.get("max_concurrent") or {}).get(vendor), wait_max=_sw,
                         log=lambda m: print(m, file=sys.stderr, flush=True)) as _slot:
            _slot_acc[0] += _slot.waited
            _slot_acc[1] = _slot_acc[1] or _slot.passed
            if opts.get("slot_wait_sec") and deadline:
                t_start += _slot.waited          # 261231 — `--slot-wait` 를 **직접 준** 호출은 기다릴 각오를 한 것이다: 마감 시계는 자리를 잡은 뒤부터(기다린 시간을 마감에서 빼지 않는다). 안 준 호출은 대기도 마감에 든다.
            if deadline and deadline - (time.time() - t_start) <= 0:
                got = {"vendor": vendor, "text": "", "error": f"벽시계 상한 {deadline}초 도달 — 동시 호출 자리를 기다리다 마감이 지났다(대기 {int(_slot_acc[0])}초)",
                       "cost_usd": None, "usage": {}, "elapsed": time.time() - t_start, "verdict": "마감초과"}
            else:
                if deadline:
                    _to = max(min(_to, int(deadline - (time.time() - t_start))), 1)
                got = call_once(vendor, prompt, opts, _to)
        if _slot_acc[0] >= 1 or _slot_acc[1]:
            got["slot_wait_sec"] = round(_slot_acc[0], 1)
            got["slot_passed"] = True if _slot_acc[1] else None
        if got.get("error"):
            print(f"  ✖ {vendor} 시도 {len(attempts) + 1}/{retries + 1} 실패 · 경과 {int(got.get('elapsed') or 0)}초 · "
                  f"{str(got['error'])[:100]}", file=sys.stderr, flush=True)
        # 수집 경계에서 한 번 가려 화면·파일·대장에 같은 결과를 넘긴다.
        for key in ("text", "_raw", "_stderr", "error", "partial_raw", "last_thought"):
            if isinstance(got.get(key), str):
                got[key] = vendors.redact_secrets(got[key])
        attempts.append(got)
        # 🔴 261212 — `--expect-file` 이 있고 그 파일이 이미 만들어졌는데 **답변 본문이 비면**(「다른 말은 하지 마라」 프롬프트)
        #    「본문 없음」으로 실패 처리해 3회를 다시 걸었다(audit 실측: 6건 전부 3회·공짜 재실행 12회분).
        #    산출은 파일이다 — 기대 파일이 다 있으면 성공이다(본문은 안내 한 줄로 채운다).
        if (got.get("error") and str(got["error"]).startswith("본문 없음") and opts.get("expect_files")
                and not _missing_expected(opts.get("proc_cwd") or opts.get("cwd"), opts["expect_files"])):
            print(f"  ℹ️ {vendor}: 답변 본문은 비었지만 기대 파일 {len(opts['expect_files'])}개가 만들어졌다 — 성공으로 본다(재시도 안 함)",
                  file=sys.stderr, flush=True)
            got["error"] = None
            got["empty_body_ok"] = True
            got["text"] = "(답변 본문 없음 — 기대 파일이 만들어져 성공으로 처리)"
        if got["error"]:
            if is_grok_cancelled(vendor, got) or is_definitive(got["error"]):
                # 확정 오류 — 다시 걸어도 같다. 예산을 태우지 않고 즉시 돌려준다.
                got["attempts"] = len(attempts)
                got["verdict"] = "-"
                got["retry_skipped"] = "확정 오류라 재시도하지 않았다"
                return got
            if str(got["error"]).startswith("타임아웃") and not opts.get("retry_timeouts"):
                # 🔴 261113 audit·맹검 — 시간 초과 뒤 재시도는 **처음부터** 다시 건다. 같은 과업은 같은 자리에서
                #    다시 끊길 공산이 크고, 그사이 한도만 탄다(agy 주간 99%→70%). 기본은 다시 걸지 않는다.
                got["attempts"] = len(attempts)
                got["verdict"] = "-"
                got["retry_skipped"] = "시간 초과는 기본으로 다시 걸지 않는다(--retry-timeouts 로 켠다)"
                print(f"  ⏹ {vendor}: 시간 초과 — 처음부터 다시 걸지 않는다(한도 보호). 쪼개서 걸거나 --retry-timeouts",
                      file=sys.stderr, flush=True)
                return got
            if deadline and (deadline - (time.time() - t_start)) < max(60, 0.25 * _to):
                # 🔴 261113 맹검 — 남은 1초로 재시도를 걸었다(쓸모없다). 남은 시간이 너무 짧으면 멈춘다.
                attempts.append({"vendor": vendor, "text": "",
                                 "error": f"벽시계 상한 {deadline}초 임박 — 남은 시간이 짧아 재시도 중단",
                                 "cost_usd": None, "usage": {},
                                 "elapsed": time.time() - t_start, "verdict": "마감초과"})
                break
            continue  # 일시적 오류만 다시 건다
        got["verdict"] = check_limit(got["text"], max_chars) if verify else "-"
        _sus = suspect_incomplete(vendor, got.get("text", ""), opts, prompt)
        if _sus:
            # ⚠️ 판정을 덮어쓰지 않는다 — 분량 위반과 미완주 의심은 다른 사실이다.
            got["suspect"] = _sus
            if got["verdict"] in ("-", "통과"):
                got["verdict"] = "미완주 의심"
            print(f"  🔴 {vendor}: {_sus}")
        got["attempts"] = len(attempts)
        return got
    # ⚠️ **답이 하나라도 있으면 그것을 돌려준다.** 마지막 시도가 마감·오류였다고 해서
    # 앞에서 받아 둔 산출을 버리지 않는다 — 버리는 것이 260901·260903 손실의 절반이었다.
    last = next((a for a in reversed(attempts)
                 if isinstance(a, dict) and (a.get("text") or "").strip()), None)
    if last is None:
        last = attempts[-1]
    if not isinstance(last, dict):      # 방어 — 다시 str 이 섞여도 죽지 않는다
        last = {"vendor": vendor, "text": "", "error": str(last),
                "cost_usd": None, "usage": {}, "elapsed": time.time() - t_start}
    last["attempts"] = len(attempts)
    last.setdefault("verdict", "-")
    return last


def run(prompt, vendor_list, opts, cfg, verify=True, retries=None):
    """고른 벤더에 프롬프트를 건다. 둘 이상일 때만 병렬로 간다."""
    # ⚠️ 착수 시 최악 소요를 알린다 — 동작은 그대로다. **놀람만 없앤다.**
    _lim = cfg.get("run_limits") or {}
    _to = _lim.get("timeout_sec")
    _rt = retries if retries is not None else _lim.get("max_retries_per_vendor", 0)
    if _to:
        if opts.get("deadline_sec"):
            print(f"  ⏱ 벽시계 상한 {opts['deadline_sec']}초 (재시도 포함)")
        else:
            print(f"  {worst_case_note(_to, _rt)}")
    limits = cfg["run_limits"]
    retries = limits["max_retries_per_vendor"] if retries is None else retries
    budget = CallBudget(limits["max_calls_per_run"])
    if not opts.get("model"):
        # 🔴 261113 <주소> — `--model` 없이 부르면 설정 기본값(최상위·고단가일 수 있다)으로 간다.
        #    경고가 끝난 뒤 요약에만 떴다. 호출 **시작**에 한 줄 띄운다(동작은 안 바꾼다).
        for _v in vendor_list:
            if isinstance(_v, dict):
                continue
            _m, _e = call_defaults(cfg, _v)
            if opts.get("effort") is not None:      # 261113 맹검 — --effort 를 줬는데 알림이 설정 기본 노력을 찍었다
                _e = None if opts["effort"] == EFFORT_NONE else opts["effort"]
            print(f"  ℹ️ {_v}: --model 없음 → 설정 기본 모델 {_m or '(벤더 기본)'}(노력 {_e or '(없음)'})로 돈다. "
                  f"칸을 정하려면 --model·--effort 를 준다.", file=sys.stderr, flush=True)

    def one(v):
        # 🆕 261012 — `--tier` 자리 지정이면 v 는 자리 사양(dict)이다(seats.select).
        spec = v if isinstance(v, dict) else None
        if spec:
            v = spec["vendor"]
        # 호출부가 명시하지 않았으면 설정의 call_defaults 를 채운다.
        o = dict(opts)
        if o.get("isolated_root"):
            # 🔴 261113 맹검 2차 — 여러 벤더가 임시 폴더 **하나**를 같이 써서 grok 이 codex 의 answer.txt 를 덮어썼다.
            #    벤더마다 제 폴더를 준다.
            _sub = pathlib.Path(o["isolated_root"]) / v
            _sub.mkdir(parents=True, exist_ok=True)
            o["cwd"] = o["proc_cwd"] = str(_sub)
        if spec:
            o["model"] = spec["model"]
            o["effort"] = spec["effort"] if spec["effort"] else EFFORT_NONE
        dm, de = call_defaults(cfg, v)
        if o.get("model") is None:
            o["model"] = dm
        if o.get("effort") == EFFORT_NONE:
            # 호출자가 "플래그를 주지 마라"를 명시했다 — 기본값을 주입하지 않는다.
            o["effort"] = None
        elif o.get("effort") is None:
            o["effort"] = de

        # 🔴 260902 — **모델이 받지 않는 노력을 보내고 있었다.**
        # `_LADDER_BY_MODEL` 이 표시에만 쓰이고 명령 조립은 안 봤다. 콜드 자기보고 시험에서
        # `agy` 3종이 전부 벤더에게 거절당했다(`has no "medium" effort` 등).
        _rungs = vendors.effort_rungs(v, o.get("model"))
        if o.get("effort") and _rungs is not None:
            if not _rungs:
                # 이 모델은 플래그 자체를 안 받는다 — **떼는 것이 옳은 호출**이다(대체가 아니다)
                print(f"  ℹ️ {v}/{o['model']} 은 --effort 를 안 받는다 — 플래그를 빼고 부른다")
                o["effort"] = None
            elif o["effort"] not in _rungs:
                # ⚠️ **가까운 칸으로 바꿔치지 않는다.** 조용한 대체는 우리가 남에게 하지
                #    말라고 적어 둔 것이다(README §「뭔가 이상할 때」).
                o["_skip"] = (f"{v}/{o['model']} 은 --effort {o['effort']!r} 를 안 받는다 "
                              f"(가능: {', '.join(_rungs)}). "
                              f"📖 README.md §「뭔가 이상할 때」")
        # ⚠️ 도구가 살아 있는지가 경고선을 정한다 — no_tools 이면서 크기가 임계 아래면
        #    grok 은 되읽기를 못 한다. `grok_needs_tools` 가 이미 그 크기를 풀어 주므로
        #    **실제로 묶이는 경우**만 낮은 경고선을 쓴다.
        _alive = (not o.get("no_tools")) or bool(o.get("web")) or vendors.grok_needs_tools(prompt)
        if o.get("_skip"):
            # 호출을 쓰지 않고 실패로 돌린다 — 벤더가 거절할 것을 우리가 먼저 안다
            return {"vendor": v, "text": "", "error": o["_skip"], "cost_usd": None,
                    "usage": {}, "elapsed": 0.0, "attempts": 0, "verdict": "-",
                    "requested_model": o.get("model"), "effort": o.get("effort")}
        o["_size_warn"] = warn_prompt_size(v, prompt, cfg, tools_alive=_alive)
        # 🔴 261004 사용자 지시 — **부르기 전에 남은 사용량을 본다.** 막지는 않는다.
        #    한도가 바닥나면 호출은 실패하는데, 부르는 쪽은 **실패를 보고서야** 알았다
        #    (260906 grok 428건이 5~30초 즉시 실패, 사유 불명). 10분 캐시라 호출마다 CLI 를 띄우지 않는다.
        # 🔁 261006 (사용자 결정 A) — **agy 는 읽기 전용과 웹을 함께 못 가진다.** 웹(`read_url`)을 열려면 권한 우회가
        #    필요한데 그 우회가 쓰기 차단까지 푼다(260911·260928 실측: 프로젝트에 파일을 썼다). 전엔 호출 전에 거절했다.
        #    이제 **이 벤더만** 빈 격리 폴더 + 웹으로 바꿔 부르고, **바꿨다는 사실을 로그에 남긴다**(다른 에이전트가 헷갈리지 않게).
        # 🔴 261009 — **agy 는 커널 샌드박스로 감싼다**(`vendors.agy_kernel_profile`). 전에는:
        #    · isolated → skip-permissions 만 → **절대경로로 볼트 어디든 썼다**(261009 카나리, codex 는 막힘)
        #    · 읽기 전용 → `--mode plan` → URL·셸 자동 거부로 0자 · 1.3.2 부터 「계획만 쓰고 승인 대기」
        #    · 읽기 전용+웹 → 빈 폴더로 전환 → 없는 파일을 「0바이트」라고 지어내도 성공으로 셌다
        #    커널은 셋을 함께 푼다: 읽기 전용이면 **쓰기 허용 = 호출별 임시 폴더뿐**, isolated 면 + 작업 폴더.
        #    매 호출 전 카나리(안 써짐/밖 막힘)를 돌리고, 실패하면 **약하게 넘어가지 않는다**:
        #    isolated 는 거절, 읽기 전용은 예전 plan 모드(쓰기는 막힌다 · URL·셸은 안 된다)로 돌고 그 사실을 결과에 싣는다.
        if v == "agy":
            _tmp = make_run_dir("agy_tmp_")
            _writable = [_tmp] + ([] if o.get("read_only") or o.get("plan_only") else [o.get("proc_cwd") or o.get("cwd")])
            _why = None
            try:
                _prof = vendors.agy_kernel_profile([p for p in _writable if p])
                _why = kernel_sandbox_check(_prof, _tmp)
            except ValueError as _ve:
                _why = str(_ve)
            if _why is None:
                o.update({"kernel_profile": _prof, "kernel_tmpdir": _tmp, "agy_containment": "커널"})
                print(f"  🛡 agy: 커널 샌드박스로 감쌌다 — 쓰기 허용 {'임시 폴더뿐(읽기 전용)' if len(_writable) == 1 else '작업 폴더 + 임시 폴더'} · "
                      f"URL·셸 사용 가능 · 볼트·/tmp 쓰기는 커널이 막는다(호출 전 카나리 통과)")
            elif o.get("read_only") or o.get("plan_only"):
                o["agy_containment"] = f"plan(커널 불가: {_why})"
                print(f"  ⚠️ agy: 커널 샌드박스를 못 세웠다({_why}) → **plan 모드**로 돈다 — 쓰기는 막히지만 "
                      f"**URL 열기·셸 명령은 자동 거부**된다(검색만 된다)")
            else:
                return {"vendor": v, "text": "", "cost_usd": None, "usage": {}, "elapsed": 0.0,
                        "requested_model": o.get("model"), "effort": o.get("effort"),
                        "error": f"agy 격리 모드 거절 — 커널 샌드박스를 못 세웠다({_why}). "
                                 f"agy 자체 수단으로는 폴더 밖 쓰기를 못 막는다(261009 실측). 읽기 전용으로 부르거나 다른 벤더를 쓰라"}
        if v == "codex":
            # ℹ️ 261006 — 화면·앱 조작 도구를 끈 사실과 codex 웹의 한계를 **매 호출 로그에** 남긴다(사용자 지시).
            _msg = ("  ℹ️ codex: 화면·앱 조작 도구(Computer Use·Chrome·Browser)는 이 호출에서 꺼 두었다 — "
                    "샌드박스 밖에서 돌아 읽기 전용 약속이 안 닿는다(ChatGPT.app 업데이트로 물려받은 것).")
            if o.get("web"):
                _msg += " 웹은 **검색만** 된다 — 특정 URL 을 열려면 `--write-mode project --allow-net`."
            print(_msg)
        _qb = None
        if not os.environ.get("BRAIN_NO_QUOTA"):
            try:
                import quota as _q
                _rows = _q.cached(v, run_base() / "quota_cache.json")
                if v == "grok":
                    _q.refresh_in_background("grok", run_base() / "quota_cache.json")
                if v == "codex":
                    for _ln in _q.fmt_codex_signal(_q.codex_reset_signal(run_base() / "quota_cache.json",
                                                                         _q.codex_window_start(_rows))):
                        print(f"  {_ln}")
                if v == "codex":
                    for _ln in _q.fmt_codex_pace(_rows):
                        print(f"  {_ln}")
                for _w in _q.warnings(v, o.get("model"), _rows):
                    print(f"  {_w}")
                _qb = _q.snapshot(v, o.get("model"), _rows)
                # 🔴 261009 — **MiMo 크레딧이 바닥나면 호출마다 3분씩 헛돌았다**(<주소> 73회 × ~180초).
                #    claude CLI 가 `429 quota exhausted` 를 재시도하기 때문이다. 캐시가 「0」이면 API 로 0.7초 재확인하고
                #    여전히 소진이면 **부르지 않고 바로 실패**한다. 갱신일을 함께 알린다.
                if v == "mimo" and any(r.get("remaining") == 0 for r in _rows):
                    _probe = _q.mimo_api_probe()
                    if _probe and _probe[0].get("remaining") == 0:
                        _rs = next((r.get("reset") for r in _rows if r.get("reset")), None)
                        return {"vendor": v, "text": "", "cost_usd": None, "usage": {}, "elapsed": 0.0,
                                "err_kind": "한도", "requested_model": o.get("model"), "effort": o.get("effort"),
                                "error": (f"MiMo 크레딧 소진(429 quota exhausted) — 부르지 않았다"
                                          f"{f' · 갱신 {_rs}' if _rs else ''} · 다른 벤더로 조용히 바꾸지 말고 사용자에게 알려라")}
            except Exception as _qe:
                print(f"  ℹ️ {v}: 사용량 조회 실패({type(_qe).__name__}) — 경고 없이 부른다")
        repeat = cancelled_repeat_warning(_CALLER[0], v, prompt, o)
        if repeat:
            print(repeat)
        got = call_with_retry(v, prompt, o, budget, limits, verify, retries)
        # 🔴 261009 tfm-frontier — **grok `read-only` 가 Docker 소켓 심볼릭 때문에 시작을 거부하는 기기**(mbp)가 있다.
        #    workspace 로 되돌리면 프로젝트 안 쓰기가 다시 뚫린다(261006). 대신 **우리 커널 샌드박스로 감싸 한 번 다시 부른다.**
        if v == "grok" and not is_grok_cancelled(v, got) and not o.get("kernel_profile") and err_kind(got.get("error")) == "샌드박스":
            _gt = make_run_dir("grok_tmp_")
            try:
                _gp = vendors.agy_kernel_profile([_gt], state_dirs=vendors.GROK_STATE_DIRS,
                                                 deny_write=vendors.GROK_WRITE_DENY)
                _gw = kernel_sandbox_check(_gp, _gt)
            except ValueError as _ve:
                _gw = str(_ve)
            if _gw is None:
                print("  🛡 grok: 자체 read-only 샌드박스가 시작을 거부했다(Docker 소켓 심볼릭 등 기기 환경) → "
                      "**우리 커널 샌드박스로 감싸 다시 불렀다** — 쓰기 = 임시 폴더 + ~/.grok(훅·설정·신뢰 목록 제외)뿐(호출 전 카나리 통과)")
                got = call_with_retry(v, prompt, {**o, "kernel_profile": _gp, "kernel_tmpdir": _gt}, budget, limits, verify, retries)
                got["agy_containment"] = "커널(grok read-only 시작 거부 → 대체)"
            else:
                got["error"] = f"{got.get('error')} · 커널 샌드박스 대체도 못 세웠다({_gw})"
        # 🆕 261012 — 자리 지정이면 **한도·샌드박스 실패 때 등급표 다음 칸으로 한 번 넘어간다**(기록된 대체).
        if spec:
            _first = {"cell": spec["cell"], "err": err_kind(got.get("error"))}
            if _first["err"] in ("한도", "샌드박스") and spec.get("alternates"):
                _alt = spec["alternates"][0]
                print(f"  🪑 자리 {spec['seat']}: {spec['cell']} 이 {_first['err']} 실패 → 등급표 다음 칸 {_alt['cell']} 로 넘어간다(기록)")
                return one({**_alt, "seat": spec["seat"], "tier": spec["tier"], "alternates": spec["alternates"][1:],
                            "ladder_round": spec.get("ladder_round"),
                            "fallback_from": spec.get("fallback_from") or spec["cell"],
                            "fallback_why": f"{spec['cell']} 실행 중 {_first['err']} 실패"})
            got.update({"seat": spec["seat"], "tier": spec["tier"], "seat_cell": spec["cell"],
                        "fallback_from": spec.get("fallback_from"), "fallback_why": spec.get("fallback_why"),
                        "file_stem": f"seat{spec['seat']}_{v}", "ladder_round": spec.get("ladder_round")})
        # 🔴 261009 — 시간초과 경로는 요청 모델을 안 실어 **시간초과 61건 전부 모델이 비었다**. 여기서 채운다.
        got.setdefault("requested_model", o.get("model"))
        got["parallel"] = len(vendor_list)
        if v == "codex" and o.get("allow_mcp"):
            got["allow_mcp"] = list(o["allow_mcp"])          # 🆕 261018 이 실행 안의 동시 호출 수(429 상한 추정용)
        if o.get("agy_containment"):
            got["agy_containment"] = o["agy_containment"]
        got.setdefault("effort", o.get("effort"))
        got["options_fingerprint"] = options_fingerprint(o)
        got["prompt_hash"] = prompt_hash(prompt)
        got["cancelled_diagnostics"] = cancelled_diagnostics(got, o)
        if o.get("ladder"):
            got["ladder_level"] = o["ladder"].get("level")
            got["ladder_rank"] = o["ladder"].get("rank")
        got["stage"] = o.get("stage")
        got["no_ladder"] = o.get("no_ladder")
        # 📊 261004 — **호출 전후 할당을 비용과 함께 남긴다**(사용자 지시). 구독 100% 가 실제 몇 달러인지
        #    사후에 계산하려는 것이다(`scripts/ledger.py --quota-rate`). 뒤 스냅숏은 **새로 묻는다**(캐시 아님).
        #    ⚠️ 한 호출의 전후 차이로는 못 가른다 — 다른 세션도 같은 통을 깎는다. 분석은 **창 단위 합계**로 한다.
        if not os.environ.get("BRAIN_NO_QUOTA") and os.environ.get("BRAIN_QUOTA_TRACK", "1") != "0":
            try:
                import quota as _q
                got["quota_before"] = _qb
                # ⚠️ grok 은 조회가 **브라우저 기동**이라 호출마다 새로 묻지 않는다(캐시를 쓴다).
                got["quota_after"] = _q.snapshot(v, o.get("model"),
                                                 _q.cached(v, run_base() / "quota_cache.json", fresh=(v not in ("grok", "mimo"))))
            except Exception:
                pass
        return got

    def guarded(v):
        _vv = v["vendor"] if isinstance(v, dict) else v
        _m = (v.get("model") if isinstance(v, dict) else None) or opts.get("model") or call_defaults(cfg, _vv)[0]
        _key = combo_key(_vv, _m, opts.get("write_mode"), opts.get("web"))
        if not opts.get("_smoke") and combo_is_new(_key):
            print(f"  🆕 이 기기에서 처음 쓰는 조합이다: {_key} — 큰 일을 걸기 전에 `--smoke` 로 1건 시험하라.",
                  file=sys.stderr, flush=True)
        with ComboSlot(_key, combo_max(cfg, opts.get("web")), deadline=opts.get("deadline_sec")) as _slot:
            got = one(v)
        got["combo"] = _key
        _dq0 = quota_delta_pp(got.get("quota_before"), got.get("quota_after"))
        if _dq0:
            got["quota_delta_pp"] = _dq0
        if _slot.waited >= 2:
            got["combo_wait_sec"] = round(_slot.waited, 1)
        if not got.get("error"):
            combo_mark_seen(_key)
        return got

    if len(vendor_list) == 1:
        results = [guarded(vendor_list[0])]
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(vendor_list)) as pool:
            results = list(pool.map(guarded, vendor_list))
    return results, budget


_CALLER = caller_id()   # 기본값. main 이 --caller 를 보면 덮어쓴다


def annotate_cost(results, pricing):
    """벤더가 준 값이 없을 때만 환산치를 채우고, 출처를 반드시 표시한다."""
    for r in results:
        if r.get("cost_usd") is not None:
            r["cost_source"] = "벤더보고"
            continue
        # ⚠️ 벤더가 모델을 안 알려주면(codex·agy) **우리가 요청한 모델**로 환산한다.
        mdl = (r.get("models") or [None])[0] or r.get("requested_model")
        if r.get("cost_basis_unknown"):
            mdl = r["cost_basis_unknown"][0]
        est = estimate_cost(r["vendor"], r.get("usage") or {}, pricing, mdl)
        if est is None:
            r["cost_source"] = "미제공"
            _, why = _rates_for(r["vendor"], mdl, pricing)
            if why:
                r["cost_note"] = why
        else:
            r["estimated_cost_usd"] = est
            r["cost_source"] = "추정"
            if r.get("cost_basis_unknown"):
                r["cost_note"] = (f"CLI 가 {', '.join(r['cost_basis_unknown'])} 단가를 몰라(costBasis: unknown) "
                                  f"벤더 금액을 버리고 정가표로 환산했다")
            # 🔴 260923 — 긴 구간 단가가 적용됐으면 **금액만 조용히 올리지 않고 알린다.**
            _, _why2 = _rates_for(r["vendor"], mdl, pricing,
                                  input_tokens=prompt_tokens(r["vendor"], r.get("usage") or {}))
            if _why2:
                r["cost_note"] = " · ".join(x for x in (r.get("cost_note"), _why2) if x)

    # ⭐ 대장에 남긴다 — **여기가 길목이다.** 에이전트마다 따로 불러도 전부 이 줄을 지난다.
    #    비용 판정이 끝난 **뒤**에 적어야 출처(벤더보고/추정/미제공)까지 남는다.
    for r in results:
        src = r.get("cost_source", "미제공")
        try:
            _rk = (r.get("vendor"), r.get("requested_model"), r.get("effort"))
            if r.get("error") and is_deterministic_rejection(r.get("error")):
                reject_remember(*_rk, r.get("error"))
            elif not r.get("error") and not r.get("smoke_skip"):
                reject_forget(*_rk)
        except Exception:
            pass
        ledger_append({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "host": platform.node(),
            "prompt_hash": r.get("prompt_hash"),
            "options_fingerprint": r.get("options_fingerprint"),
            "caller": _CALLER[0],
            "caller_source": _CALLER[1],
            "tool": TOOL_VERSION,
            "vendor": r.get("vendor"),
            "model": (r.get("models") or [None])[0] or r.get("requested_model"),
            "model_source": "보고" if r.get("models") else "요청",
            "requested_model": r.get("requested_model"),     # 261009 — 보고와 요청이 다를 때 가르려고
            "containment": r.get("agy_containment"),
            "rate_wait_sec": r.get("rate_wait_sec"), "rate_retries": r.get("rate_retries"),   # 🆕 261018
            "slot_wait_sec": r.get("slot_wait_sec"), "slot_passed": r.get("slot_passed"),     # 🆕 261231 — 동시 호출 자리를 기다린 초 · 상한 넘겨 통과

            "parallel": r.get("parallel"),
            "allow_mcp": r.get("allow_mcp"),
            "seat": r.get("seat"), "tier": r.get("tier"),                       # 🆕 261012 자리 지정
            "fallback_from": r.get("fallback_from"), "fallback_why": r.get("fallback_why"),
            "stage": r.get("stage"), "no_ladder": r.get("no_ladder"),     # 🆕 261220
            "ladder_round": r.get("ladder_round"),         # 261009 — agy: 「커널」 또는 「plan(커널 불가: 사유)」
            "effort": r.get("effort"),
            "usd": (r.get("cost_usd") if src == "벤더보고" else r.get("estimated_cost_usd")),
            "usd_source": src,
            "tokens": token_counts(r.get("vendor"), r.get("usage") or {}),
            "elapsed": round(r.get("elapsed") or 0, 1),
            "error": bool(r.get("error")),
            # 🔴 260910 — 참/거짓만으로는 1,376건을 못 가른다. 갈래와 의심 표지를 함께 남긴다.
            "err_kind": "취소" if is_grok_cancelled(r.get("vendor"), r) else err_kind(r.get("error")),
            "network": r.get("network"),
            "outer_sandbox": r.get("outer_sandbox"),   # 🧱 261118 — 참이면 「바깥 샌드박스 의존」
            # 📊 261004 — 구독 할당 ↔ 비용 대응을 사후 계산하려고 남긴다(`ledger.py --quota-rate`)
            # 🪜 261006 — 어느 사다리 자리로 불렀나(호출자가 `--level`·`--rank` 로 밝힐 때만)
            "level": r.get("ladder_level"),
            "rank": r.get("ladder_rank"),
            "quota_before": r.get("quota_before"),
            "quota_after": r.get("quota_after"),
            "quota_delta_pp": quota_delta_pp(r.get("quota_before"), r.get("quota_after")) or None,
            "suspect": r.get("suspect"),
            "verdict": r.get("verdict"),
            "smoke": True if r.get("smoke") else None,   # 🆕 261206 — `--smoke` 시험 호출 표지
        })
    return results


def report(results, budget, skipped, out_dir=None):
    """사람이 읽을 요약 + 원자료 보존. 원자료가 없으면 재검증을 못 한다."""
    # ⚠️ 260825 — `_meta/MODEL_CHOICE` 표기 규격은 `<벤더> · <모델> · <노력>(n/N)` 이다.
    # 자릿수가 없으면 원장에 규격대로 적을 수가 없다(<주소> 260825 요청).
    print(f"\n{'벤더':<8} {'판정':<6} {'글자':>6} {'시도':>4} {'초':>7} {'비용USD':>11}  "
          f"{'출처':<6} {'노력':<12} 모델")
    print("-" * 92)
    for r in results:
        src = r.get("cost_source", "미제공")
        val = r.get("cost_usd") if src == "벤더보고" else r.get("estimated_cost_usd")
        cost = f"{val:.5f}" if val is not None else "미제공"
        state = "실패" if r.get("error") else r.get("verdict", "-")
        # ⚠️ **보고된 모델과 요청한 모델을 섞지 않는다.** codex·agy 는 보고를 안 한다.
        mdl = ",".join(r.get("models") or [])
        if not mdl:
            mdl = f"{r['requested_model']}(요청)" if r.get("requested_model") else "미보고"
        # 노력 자릿수는 **요청한 값**으로 만든다 — 벤더가 안 알려줘도 우리가 준 값은 안다.
        # ⚠️ 260827 결함 — 모델을 **보고된 첫 항목**으로 잡고 있었다. `claude` 는 보조 모델이
        #    섞이고 **순서가 회차마다 다르다**:
        #      fable → ['claude-fable-5', 'claude-haiku-4-5']  → 3/5 ✅
        #      opus  → ['claude-haiku-4-5', 'claude-opus-5']   → haiku 라 None ❌
        #    같은 `high` 인데 한쪽만 자릿수가 찍혔다. **라벨이 우연에 달려 있었다.**
        #    ⇒ **요청한 모델을 우선**한다. 그것이 우리가 통제한 값이다.
        mdl_for_slot = r.get("requested_model") or (r.get("models") or [None])[0]
        eff = vendors.effort_slot(r["vendor"], r.get("effort"),
                                  mdl_for_slot) or (r.get("effort") or "-")
        print(f"{r['vendor']:<8} {state:<6} {len(r['text'].strip()):>6} "
              f"{r.get('attempts', 1):>4} {r.get('elapsed', 0):>7.1f} {cost:>11}  {src:<6} "
              f"{eff:<12} {mdl}")
    if any(r.get("cost_source") == "추정" for r in results):
        print("  ⚠️ '추정'은 토큰 x 단가 환산이다. 벤더가 준 값이 아니며 구독 청구액과도 다르다.")
    if any(r.get("cost_source") == "미제공" for r in results):
        print("  ℹ️ '미제공'은 벤더도 안 주고 단가도 비어 있다는 뜻이다 — config/pricing.json 을 채우면 추정된다.")
    for r in results:
        if r.get("cost_note"):
            print(f"  ℹ️ {r['cost_note']}")
    for r in results:
        if r.get("error"):
            print(f"  ⚠️ {r['vendor']}: {r['error']}")
            for line in r.get("cancelled_diagnostics", []):
                print(f"    {line}")
    if skipped:
        print(f"  ⏭️  꺼져 있어 건너뜀: {', '.join(skipped)} (config/limits.json 에서 켠다)")
    print(f"\n호출 {budget.used}/{budget.limit}회 사용 · 남은 {budget.left}회")
    if budget.left == 0:
        print("  ⛔ 회차 상한에 닿았다. 값은 config/limits.json 의 max_calls_per_run 이다.")

    if out_dir:
        out = pathlib.Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        for r in results:
            _stem = r.get("file_stem") or r["vendor"]     # 🆕 261012 자리 지정이면 같은 벤더가 여럿일 수 있다
            (out / f"{_stem}.txt").write_text(r["text"], encoding="utf-8")
            # ⭐ 벤더 원응답 — **도구 이벤트가 여기 있다.** 산출 텍스트로는 「도구를 썼나」를
            #    판정할 수 없다(260829 우리 문면 · 260905 stockdesk 가 도달 불가를 실측).
            if r.get("_raw") is not None:
                (out / f"{_stem}.raw.txt").write_text(r["_raw"] or "", encoding="utf-8")
            if r.get("_stderr"):
                (out / f"{_stem}.stderr.txt").write_text(r["_stderr"], encoding="utf-8")
        # ⚠️ 260825 신설 — 원자료가 **스스로 두 축을 밝히게** 한다.
        #   · tool_version : 기기와 무관한 **계약** 식별자 (TOOL_CONTRACT.md)
        #   · host         : 기기 종속 사실(경로·설치·인증)이 어느 기기 것인지
        # 두 축을 안 찍으면 나중에 "그 기록이 지금도 맞나"를 못 가린다 —
        # 260817 인벤토리가 정확히 그래서 **다른 기기 측정으로 밝혀졌다**
        # (<주소> 260825: 기록된 claude 2.1.233 은 mba 값이었다).
        stamp = {"tool_version": TOOL_VERSION, "host": platform.node()}
        atomic_json(out / "summary.json",
            # ⚠️ `_` 로 시작하는 키는 요약이 아니다(원응답·stderr) — 별도 파일로 나간다.
            [{**{k: v for k, v in r.items()
                            if k != "text" and not k.startswith("_")},
                         **stamp,
                         "raw_file": f"{r.get('file_stem') or r['vendor']}.raw.txt" if r.get("_raw") is not None else None,
                         # ⭐ 260905 stockdesk 요청 ④ — 「도구를 못 썼다」와 「안 썼다」를 가른다.
                         "network": r.get("network")}
                        for r in results])
        print(f"  💾 원자료 저장: {out}  (fanout {TOOL_VERSION} · {platform.node()})")


def _ledger_spam(path: str, i: int) -> None:
    """자체 시험용 — 대장에 여러 줄을 동시에 덧붙인다."""
    os.environ["BRAIN_LEDGER"] = path
    for j in range(5):
        ledger_append({"ts": "t", "host": "h", "vendor": f"v{i}", "seq": j,
                       "note": "x" * 200})


def _is_test_row(row: dict) -> bool:
    """대장의 이 줄이 **자체 시험 픽스처**인가. 남의 실호출과 절대 겹치지 않는 표식만 본다.

    (`ledger_append` 격리 시험이 쓰는 모양: `ts == "t"` · `vendor == "v0"…`)
    """
    v = str(row.get("vendor", ""))
    return row.get("ts") == "t" or (v.startswith("v") and v[1:].isdigit())


def _self_test() -> None:
    """자체 시험. **대장을 임시 파일로 돌린 뒤** 본문을 돌린다.

    🔴 **260829 — 게이트가 지켜야 할 데이터를 게이트가 더럽히고 있었다.**
    `annotate_cost` 픽스처(`cost_usd: 0.5`)가 대장 기록 지점을 지나, `--self-test` 를
    돌릴 때마다 **가짜 grok 행**이 실제 대장에 쌓였다. 실제로 4건 발견했다 —
    `elapsed 0` · 토큰 전부 `None` · 정확히 `$0.5`. 합계에 $2 가 얹혀 있었다.

    **일부만 감싸면 또 샌다.** 본문 전체를 격리하고, 끝나고 **실제 대장이 안 커졌는지**
    바이트로 확인한다.
    """
    real = ledger_path()
    before = real.stat().st_size if real.exists() else 0
    prev = os.environ.get("BRAIN_LEDGER")
    os.environ["BRAIN_LEDGER"] = str(pathlib.Path(tempfile.mkdtemp()) / "selftest.jsonl")
    _prev_rm = os.environ.get("FANOUT_REJECT_MEMORY")        # 🆕 261206 — 거절 기억도 격리(가짜 실패가 진짜 기억을 더럽히지 않게)
    os.environ["FANOUT_REJECT_MEMORY"] = str(pathlib.Path(tempfile.mkdtemp()) / "reject_selftest.json")
    _prev_gs = (os.environ.get("FANOUT_SELFTEST"), os.environ.get("BRAIN_RUNS_DIR"))      # 🆕 261220 — 통과표·거부 기록도 격리, 통과표 검사는 건너뜀
    os.environ["FANOUT_SELFTEST"] = "1"
    os.environ["BRAIN_RUNS_DIR"] = tempfile.mkdtemp()
    from unittest import mock
    try:
        with mock.patch.dict(vendors._CODEX_MCP_CACHE, {vendors.binary("codex"): []}):
            _self_test_body()
    finally:
        if prev is None:
            os.environ.pop("BRAIN_LEDGER", None)
        else:
            os.environ["BRAIN_LEDGER"] = prev
        for _k, _v in zip(("FANOUT_SELFTEST", "BRAIN_RUNS_DIR"), _prev_gs):
            if _v is None:
                os.environ.pop(_k, None)
            else:
                os.environ[_k] = _v
        if _prev_rm is None:
            os.environ.pop("FANOUT_REJECT_MEMORY", None)
        else:
            os.environ["FANOUT_REJECT_MEMORY"] = _prev_rm
    # 🔴 **260910 — 이 검사가 오늘 거짓 실패를 냈다.** 바이트가 늘었다는 것을 「우리가 썼다」로
    # 읽었는데, 실제로는 **`<주소>` 가 같은 순간에 초당 여러 건을 부르고 있었다.**
    # 대장은 **공용**이다 — 파일이 가만히 있기를 기대할 수 없다(오늘 하루 3천 건이 지났다).
    # ⇒ **늘어난 줄을 읽어서 「우리 시험이 쓴 줄인지」로 판정한다.** 시험 픽스처는
    #    `ts == "t"` · `vendor == "v0"…` 라 남의 실호출과 절대 겹치지 않는다.
    after = real.stat().st_size if real.exists() else 0
    mine = []
    if after > before and real.exists():
        with open(real, "rb") as fh:
            fh.seek(before)
            for raw in fh.read().decode("utf-8", "replace").splitlines():
                raw = raw.strip()
                if not raw.startswith("{"):
                    continue
                try:
                    row = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if _is_test_row(row):
                    mine.append(row)
    assert not mine, \
        f"자체 시험이 실제 대장에 썼다({len(mine)}줄) — 게이트가 데이터를 더럽힌다: {mine[:1]}"


def _tips_self_test() -> None:
    """외부 호출 없이 조건·일일 억제·출력 요약·CLI 배선을 검증한다."""
    import contextlib
    import io
    from unittest import mock
    with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, {"BRAIN_NO_TIPS": "0"}):
        state = pathlib.Path(directory) / "tips_seen.json"
        browser = {"vendors": ["codex"], "prompt": "사이트에서 로그인하고 스크린샷"}
        assert select_tip(browser, "a", state, "2026-10-19").startswith("💡 --browser")
        assert select_tip(browser, "a", state, "2026-10-19") is None
        assert select_tip(browser, "b", state, "2026-10-19").startswith("💡 --browser")
        assert select_tip(browser, "a", state, "2026-10-20").startswith("💡 --browser")
        assert select_tip({**browser, "mcp": "browser"}, "c", state) is None
        assert select_tip({**browser, "vendors": ["claude"]}, "c", state) is None
        assert select_tip({"vendors": ["codex"], "prompt": "시를 써라"}, "c", state) is None
        assert select_tip({"rate_limited": True}, "a", state).startswith("💡 --rate-retry")
        assert select_tip({"rate_limited": True}, "a", state) is None
        tier = {"vendors": ["claude", "claude"]}
        assert select_tip(tier, "a", state).startswith("💡 --tier")
        assert select_tip({**tier, "tier": "B4"}, "b", state) is None
        assert select_tip({"vendors": ["claude", "codex"]}, "c", state) is None
        assert select_tip({"codex_reset_imminent": True}, "c", state) is None
        before = state.read_bytes()
        with mock.patch.dict(os.environ, {"BRAIN_NO_TIPS": "1"}):
            assert select_tip(browser, "disabled", state) is None
        assert state.read_bytes() == before
        assert "사이트에서" not in state.read_text(), "프롬프트가 상태 파일에 샜다"
        # 독립 스레드도 caller/팁/날짜에 한 번만 기록한다.
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            tips = list(pool.map(lambda _: select_tip(browser, "parallel", state), range(8)))
        assert sum(tip is not None for tip in tips) == 1
        counts = count_notices("⚠️ 하나\n🔒 둘\n💡 셋")
        assert notice_summary(counts) is None
        assert notice_summary(count_notices("⚠️ 🔒\n⚠️\n💡")) is None
        counts = count_notices("⚠️ 하나\n⚠️ 둘\n🔒 셋\n💡 넷")
        assert notice_summary(counts) == "요약: ⚠️2 · 🔒1 · 💡1 — 자세히는 위"
        # 실제 main 을 사용하되 벤더 실행·대장만 가짜로 바꾼다.
        module = sys.modules[__name__]
        captured = []
        def fake_run(prompt, picked, opts, cfg, **kwargs):
            captured.append((picked, dict(opts)))
            return [{"vendor": "codex", "text": "ok", "error": None}], CallBudget(1)
        argv = ["fanout", "--vendor", "codex", "-p", "q"]
        env = {"BRAIN_NO_TIPS": "1", "BRAIN_RUN_BASE": directory}
        saved = (_CALLER, _LOG_COUNTS, _TIPS_ACTIVE, _TIP_SHOWN)
        try:
            with mock.patch.dict(os.environ, env), mock.patch.object(module, "run", fake_run), \
                    mock.patch.object(module, "annotate_cost"), mock.patch.object(module, "report"), \
                    mock.patch.object(module, "make_run_dir", return_value=directory), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                for flags in (["--browser"], ["--mcp", "browser"]):
                    with mock.patch.object(sys, "argv", argv + flags):
                        assert main() == 0
                assert [row[1]["mcp"] for row in captured] == ["browser", "browser"]
                assert captured[0][1] == captured[1][1], "별칭이 기존 --mcp 경로와 다르다"
                for invalid in (argv + ["--browser", "--mcp", "brain"],
                                ["fanout", "--vendor", "agy", "-p", "q", "--browser"]):
                    with mock.patch.object(sys, "argv", invalid):
                        try:
                            main()
                        except SystemExit as exc:
                            assert exc.code == 2
                        else:
                            raise AssertionError("상충 옵션 또는 agy 가 거절되지 않았다")
                assert len(captured) == 2, "거절할 호출이 run 에 도달했다"
                with mock.patch.object(sys, "argv", ["fanout", "--vendor", "agy", "-p", "q", "--mcp", "browser"]):
                    try:
                        main()
                    except SystemExit as exc:
                        assert exc.code == 2
                    else:
                        raise AssertionError("agy --mcp 가 거절되지 않았다")
                # 처음 안내 이후 429 가 와도 같은 호출에 두 번째 팁을 내지 않는다.
                output = io.StringIO()
                def noisy_run(*args, **kwargs):
                    offer_tip({"rate_limited": True})
                    print("⚠️ 기존 경고 1")
                    print("⚠️ 기존 경고 2")
                    print("🔒 기존 차단")
                    return fake_run(*args, **kwargs)
                with mock.patch.dict(os.environ, {"BRAIN_NO_TIPS": "0"}), \
                        mock.patch.object(module, "run", noisy_run), \
                        mock.patch.object(sys, "argv", argv + ["--caller", "tip-test", "--no-ladder", "자체 시험", "--prompt", "브라우저 클릭"]), \
                        contextlib.redirect_stdout(output):
                    assert main() == 0
                lines = output.getvalue().splitlines()
                assert sum(line.lstrip().startswith("💡") for line in lines) == 1
                assert any("💡 --browser" in line for line in lines)
                assert "요약: ⚠️2 · 🔒1 · 💡1 — 자세히는 위" in lines
                assert lines[-2:] == ["⚠️ 기존 경고 1", "⚠️ 기존 경고 2"]
        finally:
            globals().update(zip(("_CALLER", "_LOG_COUNTS", "_TIPS_ACTIVE", "_TIP_SHOWN"), saved))
    print("팁·로그 요약·--browser 자체 시험 통과 ✅")


def _cancelled_self_test():
    """취소 재시도·진단·해시·연속 감지·대장 통합 회귀(외부 호출 없음)."""
    from unittest import mock
    import io
    import contextlib
    import seats
    cancelled = extract("grok", json.dumps({"text": "중간 보고", "stopReason": "cancelled",
                                            "num_turns": 4, "thought": "첫 문장.두 번째 문장"}))
    cancelled["vendor"] = "grok"
    assert is_grok_cancelled("grok", cancelled)
    assert not is_definitive(cancelled["error"])
    # 261230 — 사다리 칸 자동 채움: 모델까지 채우고, 「라벨뿐이다」 경고보다 먼저 부른다
    import types as _ty
    _src = pathlib.Path(__file__).read_text(encoding="utf-8")
    assert _src.index("    apply_ladder_fill(args, p.error)") < _src.index("    for warning in ignored_argument_warnings(args, given"), "채움이 경고보다 늦다"
    _a = _ty.SimpleNamespace(level="-1", rank=1, model=None, tier=None, vendor="codex", effort=None)
    os.environ["FANOUT_SELFTEST"] = "0"
    try:
        _pk = apply_ladder_fill(_a, lambda m: (_ for _ in ()).throw(AssertionError(m)))
    finally:
        os.environ["FANOUT_SELFTEST"] = "1"
    assert _pk and _a.model and _a.effort and _a.vendor == "codex", "모델·노력을 안 채운다"
    _b = _ty.SimpleNamespace(level="-1", rank=1, model=None, tier=None, vendor="", effort=None)
    assert apply_ladder_fill(_b, print) is None and _b.model is None, "벤더 없이는 채우지 않는다"
    assert err_kind("429 quota exhausted") == "한도"
    assert err_kind("429 too many requests") == "속도"
    assert err_kind("Reconnecting... 5/5 (unexpected status 403 Forbidden: Unknown error, url: wss://chatgpt.com/backend-api/codex/responses)") == "속도", "codex 403 이 속도 갈래가 아니다"
    assert prompt_hash("abc") == "a9993e364706"
    opts = {"write_mode": "isolated", "web": True, "max_chars": None}
    with mock.patch(__name__ + ".call_once", return_value={**cancelled, "vendor": "grok", "elapsed": 0}) as call:
        budget = CallBudget(10)
        got = call_with_retry("grok", "abc", opts, budget, load_config()["run_limits"], False, 2)
        assert call.call_count == 1 and budget.used == 1 and got["attempts"] == 1
    # 인용문만 든 타 벤더 오류와 grok 비취소는 일시 오류로 재시도한다.
    for vendor in ("codex", "claude", "agy", "mimo", "grok"):
        quoted = {"vendor": vendor, "error": "connection lost: quoted stopReason: cancelled", "text": "", "elapsed": 0}
        with mock.patch(__name__ + ".call_once", return_value=quoted) as call:
            got = call_with_retry(vendor, "abc", opts, CallBudget(10), load_config()["run_limits"], False, 1)
            assert call.call_count == 2 and got["attempts"] == 2
            assert cancelled_diagnostics(quoted, opts) == []
    for error in ("connection lost", "429 too many requests"):
        mixed = extract("grok", json.dumps({"text": "중간", "stopReason": "cancelled", "error": error}))
        mixed["vendor"] = "grok"
        assert error in mixed["error"] and "취소" in mixed["error"]
        with mock.patch(__name__ + ".call_once", return_value=mixed) as call, mock.patch("time.sleep") as sleep:
            got = call_with_retry("grok", "abc", opts, CallBudget(10), load_config()["run_limits"], False, 2)
            assert call.call_count == 1 and got["attempts"] == 1 and not sleep.called
            assert cancelled_diagnostics(got, opts)
    lines = cancelled_diagnostics(cancelled, opts)
    assert len(lines) == 4 and "isolated" in lines[0] and "4턴" in lines[0] and "끔=True" in lines[0]
    assert lines[1] == "마지막 thought 첫 문장: 첫 문장." and "이미 적용" in lines[2]
    assert "무의미" in lines[3]
    assert "미적용" in cancelled_diagnostics(cancelled, {**opts, "grok_subagents": True})[2]
    assert "0턴" in cancelled_diagnostics({**cancelled, "num_turns": 0}, opts)[0]
    assert len(cancelled_diagnostics({**cancelled, "last_thought": None}, opts)) == 3
    assert len(cancelled_diagnostics({**cancelled, "last_thought": "가" * 200}, opts)[1].split(": ")[1]) == 120
    assert cancelled_diagnostics({"error": None}, opts) == []
    with tempfile.TemporaryDirectory() as td:
        path = pathlib.Path(td) / "ledger.jsonl"
        ladder = pathlib.Path(td) / "LADDER.md"
        ladder.write_text('| **-4** | 조사 | 비용 | `first` | `second` | `third` | — | — |\n')
        assert "first" in seats.next_ladder_seat(None, ladder)
        assert "second" in seats.next_ladder_seat({"level": "-4", "rank": 1}, ladder)
        assert "second" in seats.next_ladder_seat(None, ladder, "first", None)
        assert "다음 순위 없음" in seats.next_ladder_seat({"level": "-4", "rank": 5}, ladder)
        assert "조회 불가" in seats.next_ladder_seat(None, ladder.with_name("missing"))
        row = {"caller": "c", "vendor": "grok", "prompt_hash": "a9993e364706", "options_fingerprint": options_fingerprint({}), "err_kind": "취소"}
        def warn(c="c", v="grok", p="abc"):
            return cancelled_repeat_warning(c, v, p, {}, path, ladder, pathlib.Path(td) / "cancel_index.json")
        assert warn() is None
        path.write_text(json.dumps(row) + '\n')
        assert warn() is None
        with path.open('a') as fh:
            fh.write('broken\n[]\n' + json.dumps({**row, "caller": "other"}) + '\n' + json.dumps(row) + '\n')
        assert "2회 연속 취소" in warn() and "first" in warn()
        index = pathlib.Path(td) / "cancel_index.json"
        with mock.patch("json.loads", wraps=json.loads) as loads:
            assert warn()
            assert loads.call_count == 1, "증분이 없는데 대장 행을 다시 파싱했다"
        state = json.loads(index.read_text())
        assert state["offset"] == path.stat().st_size
        assert all(len(tail) <= 2 for tail in state["recent"].values())
        for changed in ({"model": "other"}, {"effort": "high"}, {"write_mode": "isolated"},
                        {"web": True}, {"grok_subagents": True}):
            assert cancelled_repeat_warning("c", "grok", "abc", changed, path, ladder, index) is None
        with path.open("ab") as fh:
            fh.write(b"\xff\xfe\n")
        assert warn(), "깨진 UTF-8 행 때문에 경고가 죽었다"
        with mock.patch(__name__ + "._cancel_tail", side_effect=UnicodeDecodeError("utf8", b"x", 0, 1, "bad")):
            assert warn() is None
        assert warn(c="other") is None and warn(v="claude") is None and warn(p="abcd") is None
        with path.open('a') as fh:
            fh.write(json.dumps({**row, "err_kind": None}) + '\n')
        assert warn() is None  # 성공·다른 오류가 같은 키 연속을 끊는다
        # 미완성 행은 오프셋을 넘기지 않고 완결된 뒤 한 번 반영한다.
        before = json.loads(index.read_text())["offset"]
        with path.open("ab") as fh:
            fh.write(json.dumps(row).encode())
        assert warn() is None and json.loads(index.read_text())["offset"] == before
        with path.open("ab") as fh:
            fh.write(b"\n" + json.dumps(row).encode() + b"\n")
        assert warn()
        path.write_text(json.dumps(row) + "\n")
        assert warn() is None, "대장 축소 후 옛 결과를 사용한다"
        replacement = path.with_suffix(".new")
        replacement.write_text((json.dumps(row) + "\n") * 2)
        replacement.replace(path)
        assert warn(), "대장 교체 뒤 재색인이 안 된다"
        with mock.patch.dict(os.environ, {"BRAIN_NO_QUOTA": "1", "BRAIN_LEDGER": str(path)}), \
             mock.patch(__name__ + ".call_with_retry", return_value={**cancelled, "vendor": "grok", "elapsed": 0}):
            results, _budget = run("abc", ["grok"], {**opts, "model": "grok-4.6", "effort": "low"}, load_config(), False, 0)
            annotate_cost(results, load_pricing())
        assert json.loads(path.read_text().splitlines()[-1])["prompt_hash"] == "a9993e364706"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            report(results, CallBudget(1), [])
        assert "같은 조건 재시도는 무의미" in output.getvalue()
    print("cancelled 자체 시험 통과 ✅ (기본 차단 배선·재시도·진단·연속 감지·대장)")


def _self_test_body() -> None:
    """벤더 호출 없이 상한·해석·판정 논리만 검증한다."""
    # 명시 옵션·결과 기록·팁을 외부 벤더 없이 검증한다.
    from types import SimpleNamespace
    from unittest import mock
    import tempfile as _tempfile
    a = SimpleNamespace(tier=None, mcp=None, model=None, effort=None)
    cfg0 = load_config()
    def ws(argv, picked=("codex",), mode="readonly", args=a):
        given = {("prompt" if x == "-p" else x[2:].split("=", 1)[0].replace("-", "_")) for x in argv if x.startswith("-")}
        return ignored_argument_warnings(args, given, picked, mode, cfg0)
    assert not ws([])
    assert any("--vendor" in w for w in ws(["--vendor=codex"], args=SimpleNamespace(tier="B4", mcp=None, model=None, effort=None)))
    assert any("--seats" in w for w in ws(["--seats=1"]))
    assert any("--seat-mode" in w for w in ws(["--seat-mode", "deep"]))
    assert any("--project-dir" in w for w in ws(["--project-dir=x"]))
    assert not ws(["--project-dir=x"], mode="readonly-project")
    assert any("--prompt-file" in w for w in ws(["-p", "q", "--prompt-file=x"]))
    assert any("--mcp-env" in w for w in ws(["--mcp-env=A=B"]))
    assert not ws(["--mcp-env=A=B"], args=SimpleNamespace(tier=None, mcp="browser", model=None, effort=None))
    assert any("codex" in w for w in ws(["--allow-bash=x"]))
    assert not ws(["--allow-bash=x"], picked=("claude", "mimo"), mode="isolated")
    assert all(v in ws(["--allow-bash=x"], picked=("claude", "mimo"))[0] for v in ("claude", "mimo"))
    assert "claude" in ws(["--allow-bash=x"], picked=("claude",), mode="project", args=SimpleNamespace(tier=None, mcp="browser", model=None, effort=None))[0]
    assert any("claude" in w for w in ws(["--allow-mcp=x"], picked=("claude",)))
    assert not ws(["--allow-mcp=x"], picked=("codex",))
    assert any("codex" in w for w in ws(["--grok-subagents"]))
    assert not ws(["--grok-subagents"], picked=("grok",))
    assert any("라벨뿐" in w and (call_defaults(cfg0, "codex")[0] or "(없음)") in w for w in ws(["--rank=1"]))
    assert not ws(["--tier", "B2", "--level=-4"], args=SimpleNamespace(tier="B2", mcp=None, model=None, effort=None))
    assert not ws(["--level=-2"], args=SimpleNamespace(tier=None, mcp=None, model="x", effort=None))
    assert "low" in ws(["--level=-2", "--effort=low"], args=SimpleNamespace(tier=None, mcp=None, model=None, effort="low"))[0]
    import io as _io, contextlib as _contextlib
    saved_counts = globals()["_LOG_COUNTS"]
    try:
        globals()["_LOG_COUNTS"] = {"⚠️": 0, "🔒": 0, "💡": 0, "_lines": 0}
        with _contextlib.redirect_stdout(_io.StringIO()):
            print("  ⚠️ 반복")
            print("  ⚠️ 반복")
            print("  ⚠️ '추정'은 토큰 x 단가 환산이다. 벤더가 준 값이 아니다.")
        assert globals()["_LOG_COUNTS"]["_warnings"] == ["⚠️ 반복"]
        assert globals()["_LOG_COUNTS"]["⚠️"] == 3
        assert "추정" not in (notice_summary(globals()["_LOG_COUNTS"]) or "")
    finally:
        globals()["_LOG_COUNTS"] = saved_counts
    counts = {"⚠️": 10, "🔒": 0, "💡": 0, "_lines": 10, "_warnings": [f"⚠️ {i}" for i in range(10)]}
    assert "외 2건" in notice_summary(counts) and "⚠️ 7" in notice_summary(counts) and "⚠️ 8" not in notice_summary(counts)
    with _tempfile.TemporaryDirectory() as d:
        out = pathlib.Path(d)
        (out / "summary.json").write_text('[{"vendor":"codex","old":1}]')
        with mock.patch.object(os, "replace", wraps=os.replace) as replace:
            finish_records(out, [{"vendor": "codex", "error": "bad", "suspect": "why"}], ["⚠️ bad"], 1)
        assert [c.args[1].name for c in replace.call_args_list] == ["summary.json", "exit.json"]
        row = json.loads((out / "summary.json").read_text())[0]
        record = json.loads((out / "exit.json").read_text())
        assert list(row) == ["vendor", "old", "warnings"] and row["warnings"] == ["⚠️ bad"]
        assert record == {"exit_code": 1, "failed_vendors": ["codex"], "suspect": ["codex"], "warnings_count": 1}
        with mock.patch.dict(os.environ, {"BRAIN_NO_TIPS": "0"}):
            for i, (context, expected) in enumerate((({"vendors": ["agy"], "web": True, "mode": "readonly"}, "💡 agy·grok"), ({"vendors": ["grok"], "web": True, "mode": "readonly"}, "💡 agy·grok"), ({"out_missing": True}, "💡 --out"), ({"label_only": True}, "💡 --level"))):
                state = out / f"tip{i}.json"
                assert select_tip(context, "caller", state, "2026-01-01").startswith(expected)
                assert select_tip(context, "caller", state, "2026-01-01") is None
            assert select_tip({"vendors": ["grok"], "web": True, "mode": "isolated"}, "caller", out / "negative.json") is None
    with _tempfile.TemporaryDirectory() as d:
        module = sys.modules[__name__]
        out = pathlib.Path(d) / "out"
        out.mkdir()
        (out / "exit.json").write_text("stale")
        output = _io.StringIO()
        check_stale = [True]
        def fake_run(*args, **kwargs):
            if check_stale[0]:
                assert not (out / "exit.json").exists()
                check_stale[0] = False
            print("⚠️ 실행 경고")
            print("⚠️ 실행 경고")
            print("⚠️ '추정'은 토큰 x 단가 환산이다.")
            return [{"vendor": "codex", "text": "ok", "error": None, "suspect": "확인"}], CallBudget(1)
        with mock.patch.dict(os.environ, {"BRAIN_NO_TIPS": "1"}), \
                mock.patch.object(module, "run", fake_run), mock.patch.object(module, "annotate_cost"), \
                mock.patch.object(module, "load_pricing", return_value={}), \
                mock.patch.object(module, "make_run_dir", return_value=d), \
                mock.patch.object(sys, "argv", ["fanout", "--vendor=codex", "-p", "q", "--rank=1", "--out", str(out)]), \
                _contextlib.redirect_stdout(output):
            assert main() == 0
        row = json.loads((out / "summary.json").read_text())[0]
        record = json.loads((out / "exit.json").read_text())
        assert row["warnings"].count("⚠️ 실행 경고") == 1 and any("라벨뿐" in w for w in row["warnings"])
        assert record["exit_code"] == 0 and record["suspect"] == ["codex"] and record["warnings_count"] == 2 and len(row["warnings"]) == 2 and all("추정" not in w for w in row["warnings"])
        assert output.getvalue().splitlines()[-1] == "⚠️ 실행 경고"
        output = _io.StringIO()
        with mock.patch.dict(os.environ, {"BRAIN_NO_TIPS": "1"}), \
                mock.patch.object(module, "run", fake_run), mock.patch.object(module, "annotate_cost"), \
                mock.patch.object(module, "load_pricing", return_value={}), \
                mock.patch.object(module, "make_run_dir", return_value=d), \
                mock.patch.object(sys, "argv", ["fanout", "--vendor=claude", "-p", "q", "--allow-mcp=x"]), \
                _contextlib.redirect_stdout(output):
            assert main() == 0
        assert "--allow-mcp 는 claude 에서 무시된다" in output.getvalue()
        assert "🔓 codex MCP" not in output.getvalue()
        output = _io.StringIO()
        with mock.patch.dict(os.environ, {"BRAIN_NO_TIPS": "1"}), \
                mock.patch.object(module, "run", fake_run), mock.patch.object(module, "annotate_cost"), \
                mock.patch.object(module, "load_pricing", return_value={}), \
                mock.patch.object(module, "make_run_dir", return_value=d), \
                mock.patch.object(module, "finish_records", side_effect=OSError("test")), \
                mock.patch.object(sys, "argv", ["fanout", "--vend=codex", "-pq", "--proj=x", "--lev=-4", "--out", str(out)]), \
                _contextlib.redirect_stdout(output), _contextlib.redirect_stderr(_io.StringIO()) as errors:
            assert main() == 0
        assert "--project-dir" in output.getvalue() and "라벨뿐" in output.getvalue()
        assert "완료 기록 실패(OSError)" in errors.getvalue()
        prompt_file = pathlib.Path(d) / "prompt.txt"
        prompt_file.write_text("file prompt")
        output = _io.StringIO()
        with mock.patch.dict(os.environ, {"BRAIN_NO_TIPS": "1"}), \
                mock.patch.object(module, "run", fake_run), mock.patch.object(module, "annotate_cost"), \
                mock.patch.object(module, "load_pricing", return_value={}), \
                mock.patch.object(module, "make_run_dir", return_value=d), \
                mock.patch.object(sys, "argv", ["fanout", "--vend=codex", "-pq", "--prompt-file", str(prompt_file)]), \
                _contextlib.redirect_stdout(output):
            assert main() == 0
        assert "-p/--prompt 는 --prompt-file" in output.getvalue()
    with _tempfile.TemporaryDirectory() as d:
        module = sys.modules[__name__]
        def fail_parse():
            raise SystemExit(2)
        with mock.patch.object(module, "main", fail_parse), mock.patch.object(sys, "argv", ["fanout", "--ou=" + d]):
            try:
                cli_main()
            except SystemExit as exc:
                assert exc.code == 2
            else:
                raise AssertionError("SystemExit 누락")
        assert (pathlib.Path(d) / "exit.json").exists()
        assert json.loads((pathlib.Path(d) / "exit.json").read_text())["exit_code"] == 2
        (pathlib.Path(d) / "exit.json").unlink()
        with mock.patch.object(module, "main", return_value=0), mock.patch.object(sys, "argv", ["fanout", "--quota", "--out", d]):
            assert cli_main() == 0 and not (pathlib.Path(d) / "exit.json").exists()
        with mock.patch.object(module, "_self_test"), mock.patch.object(sys, "argv", ["fanout", "--self-t", "--ou", d]):
            assert cli_main() == 0 and not (pathlib.Path(d) / "exit.json").exists()
    _cancelled_self_test()
    vendors._security_self_test()
    _tips_self_test()
    os.environ["BRAIN_NO_QUOTA"] = "1"     # 시험 중에는 벤더 CLI 를 띄우지 않는다
    import quota as _qt
    _qt._self_test()
    _ins0 = __import__("inspect")
    assert "BRAIN_NO_QUOTA" in _ins0.getsource(run), "부르기 전 사용량 경고가 빠졌다"
    assert '"--quota"' in _ins0.getsource(main), "--quota 조회가 빠졌다"
    assert "quota_log.jsonl" in _ins0.getsource(main), "--quota 가 스냅숏을 안 남긴다"
    assert '"quota_after": r.get("quota_after")' in _ins0.getsource(annotate_cost), "할당 스냅숏이 대장에 안 남는다"
    assert quota_delta_pp([["c", "weekly", 0.78, "R", "t"]], [["c", "weekly", 0.75, "R", "t2"]]) == {"c·weekly": 3.0}
    assert quota_delta_pp([["c", "weekly", 0.10, "R", "t"]], [["c", "weekly", 1.0, "R2", "t2"]]) == {"c·weekly": "초기화"}
    assert quota_delta_pp(None, [["c", "w", 0.5]]) == {}
    assert quota_delta_pp([["g", "5h", 0.9, "R1"]], [["g", "5h", 0.88, "R2"]]) == {"g·5h": 2.0}, "굴러가는 창을 초기화로 오판"
    # 261114 ④ 조합 안전장치 — 첫 사용 · 동시 상한(자리 대기)
    import tempfile as _tf_c
    _old_rb = os.environ.get("BRAIN_RUN_BASE")
    with _tf_c.TemporaryDirectory() as _td_c:
        os.environ["BRAIN_RUN_BASE"] = _td_c
        try:
            _k = combo_key("codex", "m", "isolated", True)
            assert combo_is_new(_k)
            combo_mark_seen(_k)
            assert not combo_is_new(_k) and combo_is_new(combo_key("codex", "m", "isolated", False))
            assert combo_max({}, True) == COMBO_WEB_MAX and combo_max({"combo_limits": {"max_parallel": 3}}, False) == 3
            _s1 = ComboSlot(_k, 1, deadline=1).__enter__()
            _t0 = time.time()
            _s2 = ComboSlot(_k, 1, deadline=1)
            import io as _io_c, contextlib as _cl_c
            with _cl_c.redirect_stderr(_io_c.StringIO()) as _err_c:
                _s2.__enter__()
            assert time.time() - _t0 >= 1 and "기다린다" in _err_c.getvalue(), "상한에서 안 기다린다"
            _s2.__exit__(None, None, None); _s1.__exit__(None, None, None)
            assert ComboSlot(_k, 1)._live() == 0 if (ComboSlot(_k, 1).dir.mkdir(parents=True, exist_ok=True) or True) else 0
        finally:
            if _old_rb is None:
                os.environ.pop("BRAIN_RUN_BASE", None)
            else:
                os.environ["BRAIN_RUN_BASE"] = _old_rb
    assert '"quota_delta_pp"' in _ins0.getsource(annotate_cost), "할당 차이가 대장에 안 남는다"
    import importlib.util as _iu
    _ls = _iu.spec_from_file_location("_ledger", str(pathlib.Path(__file__).resolve().parent.parent / "scripts" / "ledger.py"))
    _lm = _iu.module_from_spec(_ls); _ls.loader.exec_module(_lm)
    _qr = _lm.quota_rate([
        {"vendor": "claude", "usd": 1.0, "quota_before": [["구독", "session", 0.90, "R", "t1"]],
         "quota_after": [["구독", "session", 0.88, "R", "t2"]]},
        {"vendor": "claude", "usd": 3.0, "quota_before": [["구독", "session", 0.88, "R", "t2"]],
         "quota_after": [["구독", "session", 0.82, "R", "t3"]]}])[0]
    assert abs(_qr["per100"] - 50.0) < 1e-6, f"할당 100% 환산이 틀렸다: {_qr}"
    _ss = _iu.spec_from_file_location("_subrate", str(pathlib.Path(__file__).resolve().parent.parent / "scripts" / "subscription_rate.py"))
    _sm = _iu.module_from_spec(_ss); _ss.loader.exec_module(_sm)
    _sm._self_test()                       # 이 기기 전체 사용 기준 환산(261005) — 창 단위·흔들림·1시간 캐시
    # 🔴 리셋 드리프트 — 중간에 100% 로 되돌아가도 「처음 − 끝」처럼 쓴 몫이 사라지면 안 된다
    _qr2 = _lm.quota_rate([
        {"vendor": "agy", "usd": 2.0, "quota_before": [["G", "5h", 0.50, "R1", "t1"]], "quota_after": [["G", "5h", 0.40, "R1", "t2"]]},
        {"vendor": "agy", "usd": 2.0, "quota_before": [["G", "5h", 1.00, "R2", "t3"]], "quota_after": [["G", "5h", 0.90, "R2", "t4"]]}])[0]
    assert abs(_qr2["used"] - 0.20) < 1e-9 and _qr2["resets_seen"] == 1, f"리셋을 건너 쓴 몫을 잃는다: {_qr2}"
    assert abs(_qr2["per100"] - 20.0) < 1e-6
    cfg = load_config()

    # 상한이 실제로 멈추는가
    b = CallBudget(2)
    assert b.take() and b.take() and not b.take()
    assert b.left == 0 and b.used == 2

    # 꺼둔 벤더가 대상에서 빠지는가
    # ⚠️ 예전엔 "codex 는 꺼져 있다"를 단언했는데 **상태를 단언한 것이라 낡았다** —
    # 260821 에 한도가 재개돼 켜지자 자체 테스트가 깨졌다. 이제 **구조**를 검사한다:
    # 임의의 벤더를 꺼 보고 그것이 실제로 빠지는가.
    import copy
    probe = copy.deepcopy(cfg)
    probe["vendors"]["codex"]["enabled"] = False
    assert "codex" not in enabled_vendors(probe)
    picked, skipped = resolve_vendors("claude,codex", probe)
    assert picked == ["claude"] and skipped == ["codex"], (picked, skipped)
    probe["vendors"]["codex"]["enabled"] = True
    assert "codex" in enabled_vendors(probe)

    # all 이 꺼진 것을 자동으로 제외하는가 (상태가 아니라 구조를 본다 — 위와 같은 이유)
    probe["vendors"]["codex"]["enabled"] = False
    picked, skipped = resolve_vendors("all", probe)
    assert "codex" not in picked and "codex" in skipped
    probe["vendors"]["codex"]["enabled"] = True
    assert "codex" in resolve_vendors("all", probe)[0]

    # 모르는 벤더는 조용히 넘어가지 않는가
    try:
        resolve_vendors("gemini", cfg)
        raise AssertionError("모르는 벤더가 통과했다")
    except ValueError:
        pass

    # 검증을 끄면 판정이 나오지 않는가
    assert check_limit("x" * 999, None) == "-"
    assert check_limit("12345", 5) == "통과"

    # **모든 벤더에 모델이 지정돼 있는가** — null 이면 벤더 기본값에 끌려간다
    for v in vendors.VENDORS:
        m, e = call_defaults(cfg, v)
        assert m, f"{v} 에 모델이 지정되지 않았다 (기본값에 맡기면 안 된다)"
        # mimo 처럼 노력 칸이 **없는** 벤더는 기본 노력도 없어야 맞다(261005)
        assert e in vendors.COMMON_EFFORTS or (e is None and vendors._LADDER.get(v) == []), \
            f"{v} 노력이 공통분모 밖이다: {e}"

    # 설정 정본에 조정 지점이 다 있는가
    for key in ("max_calls_per_run", "max_retries_per_vendor", "timeout_sec"):
        assert isinstance(cfg["run_limits"][key], int), key
    # 근거 없는 숫자를 두지 않는다는 규약이 지켜지는가
    for key in ("max_calls_per_run", "max_retries_per_vendor", "timeout_sec"):
        assert cfg["run_limits"].get(f"_{key}_근거"), f"{key} 에 근거가 없다"

    # 쓰기 정책: 볼트 직접 쓰기는 허용 목록에 없어야 한다
    assert cfg["write_mode"]["_허용"] == ["readonly", "isolated"]

    # 단가가 비어 있으면 추정하지 않는다 (0으로 조용히 채우지 않는다)
    empty = {"vendors": {"agy": {"input_per_mtok": None, "output_per_mtok": None}}}
    assert estimate_cost("agy", {"input_tokens": 1000, "output_tokens": 100}, empty) is None

    # 단가가 있으면 정확히 곱한다
    filled = {"vendors": {"agy": {"input_per_mtok": 2.0, "output_per_mtok": 10.0}}}
    got = estimate_cost("agy", {"input_tokens": 1_000_000, "output_tokens": 100_000}, filled)
    assert abs(got - (2.0 + 1.0)) < 1e-9, got

    # output 단가만 빠져도 환산을 포기한다 (과소 계상 방지)
    half = {"vendors": {"agy": {"input_per_mtok": 2.0, "output_per_mtok": None}}}
    assert estimate_cost("agy", {"input_tokens": 1_000_000}, half) is None

    # 벤더가 준 값이 있으면 추정으로 덮지 않는다
    # 🔴 260829 회귀 방지 — **캐시는 입력의 부분집합이다.** 정가를 전량에 매기고
    # 캐시분을 또 더하면 이중 계상이다(실측 1건에서 6.3배 과대였다).
    _pr = json.loads(PRICING_PATH.read_text(encoding="utf-8"))
    # (가) **포함형(codex)**: 캐시가 전량이면 값이 내려가야 한다(이중 계상 방지)
    _no_cache = estimate_cost("codex", {"input_tokens": 1000, "output_tokens": 0},
                              _pr, "gpt-5.6-luna")
    _all_cache = estimate_cost(
        "codex", {"input_tokens": 1000, "output_tokens": 0, "cached_input_tokens": 1000},
        _pr, "gpt-5.6-luna")
    assert _no_cache and _all_cache, "환산이 끊긴다"
    assert _all_cache < _no_cache, \
        "캐시가 전량인데 값이 안 내려간다 — 입력에서 캐시를 안 빼고 있다(이중 계상)"
    assert estimate_cost("codex", {"input_tokens": 100, "output_tokens": 1,
                                   "cached_input_tokens": 500}, _pr, "gpt-5.6-luna") is None, \
        "캐시 > 입력인데 금액을 냈다 — 전제가 깨졌으면 안 낸다"

    # (나) 🔴 **별개형(agy·claude·grok)**: 빼면 안 된다.
    # 260829 에 벤더 무관하게 빼도록 고쳤다가 **agy 금액이 전부 사라졌다**
    # (원자료: in=74,935 · read=138,187 — read 가 input 보다 크다).
    # 261231 — 실제 단가표의 한시 프로모(gemini flash, 12/31 만료)를 쓰면 날짜가 지나 시험이 저절로 깨진다 → 고정 단가로 시험한다.
    _pr_sep = {"vendors": {"agy": {"models": {"m-fixed": {"input_per_mtok": 0.75, "output_per_mtok": 3.75}}}}}
    _sep = estimate_cost("agy", {"input_tokens": 74_935, "output_tokens": 5_000,
                                 "cache_read_tokens": 138_187}, _pr_sep, "m-fixed")
    assert _sep, "별개형 벤더에서 캐시를 빼고 있다 — 금액이 통째로 사라진다"
    assert CACHE_IN_INPUT["codex"] and not any(
        CACHE_IN_INPUT[v] for v in ("claude", "agy", "grok")), \
        "캐시 포함관계 표가 실측과 다르다 — codex 만 부분집합이다"

    # (다) **캐시 쓰기는 정가보다 비싸다**(1.25배). 안 매기면 과소 계상된다.
    _w = estimate_cost("codex", {"input_tokens": 1000, "output_tokens": 0,
                                 "cache_write_input_tokens": 1000}, _pr, "gpt-5.6-luna")
    assert _w and _w > _no_cache, \
        "캐시 쓰기가 정가보다 싸거나 같다 — 쓰기 단가(1.25배)를 안 매기고 있다"
    for _m, _e in ((_pr["vendors"]["codex"].get("models") or {}).items()):
        for _t in (_e.get("tiers") or []):
            assert _t.get("cache_write_per_mtok"), f"codex/{_m}: 캐시 쓰기 단가가 없다"

    rs = annotate_cost([{"vendor": "grok", "cost_usd": 0.5, "usage": {}}], filled)
    assert rs[0]["cost_source"] == "벤더보고" and "estimated_cost_usd" not in rs[0]

    # usage 키 이름 차이를 흡수하는가 (agy 는 cache_read_tokens, claude 는 cache_read_input_tokens)
    assert token_counts("agy", {"cache_read_tokens": 7})["cache_read"] == 7
    assert token_counts("claude", {"cache_read_input_tokens": 9})["cache_read"] == 9

    # 실제 단가표는 비어 있어야 한다 — 확인 안 한 숫자를 넣지 않는다는 규약
    real = load_pricing()
    for v, rates in (real.get("vendors") or {}).items():
        if rates.get("input_per_mtok") is not None:
            assert rates.get("_출처"), f"{v} 단가에 출처가 없다"

    # ⚠️ isolated 는 "파일을 쓰라"는 모드다 — cwd 와 권한이 **함께** 서야 성립한다.
    # 한쪽만 세우면 agy 가 쓸 위치도 권한도 없이 불려 조용히 빈 답을 낸다(260820).
    import inspect
    src = inspect.getsource(main)
    assert '"allow_tools": False' in src, "opts 에 allow_tools 기본값이 없다"
    assert 'opts["allow_tools"] = True' in src, "isolated 가 allow_tools 를 세우지 않는다"
    assert 'opts["cwd"] = tmp' in src, "isolated 가 cwd 를 세우지 않는다"

    # ⚠️ 쓰기 봉쇄 — 260821 사고(하위 에이전트가 남의 폴더에 파일을 씀)의 회귀 방지.
    # 핵심은 **`proc_cwd` 가 어느 모드에서도 None 이면 안 된다**는 것이다.
    # None 이면 하위 프로세스가 호출자의 폴더를 물려받고, 거기에 쓴다.
    src_main = inspect.getsource(main)
    assert '"proc_cwd": None' in src_main, "opts 에 proc_cwd 기본값이 없다"
    assert 'make_run_dir("fanout_ro_")' in src_main, "readonly 가 빈 폴더를 안 만든다 — 쓰기가 새어 나간다"
    # 🔴 260828 회귀 방지 — 작업 폴더가 $TMPDIR 로 돌아가면 안 된다.
    # grok·agy 샌드박스가 못 막는 유일한 자리이고, 넷을 동시에 돌리면
    # 한 하위 에이전트가 다른 하위 에이전트의 작업 폴더에 쓸 수 있다.
    assert 'tempfile.mkdtemp(prefix="fanout_' not in src_main, \
        "작업 폴더가 $TMPDIR 로 돌아갔다 — 샌드박스가 못 막는 자리다"
    # 🔴 260828 대장 원자성 — **여러 에이전트가 동시에 덧붙여도 줄이 섞이면 안 된다.**
    # 문자열 검사로는 못 잡는다. **진짜로 동시에 써 본다**(프로세스 20개, 0.3초).
    import multiprocessing as _mp
    _lt = pathlib.Path(tempfile.mkdtemp()) / "l.jsonl"
    _prev = os.environ.get("BRAIN_LEDGER")
    os.environ["BRAIN_LEDGER"] = str(_lt)
    try:
        _ps = [_mp.Process(target=_ledger_spam, args=(str(_lt), i)) for i in range(20)]
        for _p in _ps:
            _p.start()
        for _p in _ps:
            _p.join(20)
        _lines = [x for x in _lt.read_text(encoding="utf-8").splitlines() if x.strip()]
        assert len(_lines) == 100, f"대장 줄이 유실됐다: {len(_lines)}/100"
        for _x in _lines:
            json.loads(_x)          # 한 줄이라도 섞였으면 여기서 깨진다
    finally:
        if _prev is None:
            os.environ.pop("BRAIN_LEDGER", None)
        else:
            os.environ["BRAIN_LEDGER"] = _prev

    # 🔴 260831 — 읽기 전용 프로젝트 모드는 **원본을 안 건드려야** 한다.
    # 하드링크를 쓰면 같은 inode 라 원본이 바뀐다 — 실물로 확인한다.
    _srcd = pathlib.Path(tempfile.mkdtemp()) / "proj"
    (_srcd / "sub").mkdir(parents=True)
    _orig = _srcd / "sub" / "a.txt"
    _orig.write_text("원본", encoding="utf-8")
    _dst = pathlib.Path(tempfile.mkdtemp()) / "copy"
    copy_for_reading(_srcd, _dst)
    (_dst / "sub" / "a.txt").write_text("사본을 고쳤다", encoding="utf-8")
    assert _orig.read_text(encoding="utf-8") == "원본", \
        "사본을 고쳤는데 원본이 바뀐다 — 하드링크를 쓰고 있다"
    # 큰 폴더는 조용히 오래 끌지 않고 거절한다
    _big = pathlib.Path(tempfile.mkdtemp()) / "big"
    _big.mkdir()
    (_big / "x.bin").write_bytes(b"0" * 1024)
    _save = globals()["COPY_MAX_MB"]
    try:
        globals()["COPY_MAX_MB"] = 0
        try:
            copy_for_reading(_big, pathlib.Path(tempfile.mkdtemp()) / "c")
            raise AssertionError("크기 상한을 넘겼는데 거절하지 않는다")
        except ValueError:
            pass
    finally:
        globals()["COPY_MAX_MB"] = _save
    assert "readonly-project" in inspect.getsource(main), "모드가 CLI 에 안 붙었다"

    # 🔴 260902 — 모델 화이트리스트. **없는 모델을 「성공」으로 세던 것**을 앞에서 막는다.
    assert check_model("claude", "claude-banana-9"), "모르는 모델을 통과시킨다"
    assert check_model("claude", "claude-fable-5") is None, "아는 모델을 막는다"
    assert check_model("claude", None) is None, "모델 미지정을 막는다 — 벤더 기본값을 쓸 수 있어야 한다"
    _why = check_model("claude", "claude-banana-9")
    # ⚠️ **거절은 영구가 아니다** — 새 모델이 나오면 이 목록이 그것을 막는다
    # (`claude-fable-5-1` 이 그런 경우였다). 거절 문구가 **추가하는 법**을 반드시 알려야 한다.
    assert "models_check.py" in _why and "추가" in _why, \
        "거절만 하고 등재하는 법을 안 알린다 — 새 모델이 영구히 막힌다"
    # 표를 못 읽으면 검사를 건너뛴다(막는 것이 목적이 아니다)
    assert known_models("없는벤더") == [], "모르는 벤더에 목록을 지어낸다"
    _md = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    for _v in vendors.VENDORS:
        _e = (_md.get("vendors") or {}).get(_v) or {}
        assert _e.get("models"), f"{_v}: 화이트리스트가 비었다"
        assert _e.get("_확인일"), f"{_v}: 언제 확인한 목록인지 안 적혀 있다"

    _rb = run_base()
    assert _rb.is_dir() and str(_rb) not in (tempfile.gettempdir(), "/tmp"), \
        f"run_base 가 구멍 안에 있다: {_rb}"
    _d = make_run_dir("fanout_selftest_")
    assert pathlib.Path(_d).parent == _rb, "작업 폴더가 run_base 밖에 생겼다"
    pathlib.Path(_d).rmdir()
    assert 'opts["proc_cwd"] = tmp' in src_main, "임시 폴더를 proc_cwd 로 안 넘긴다"
    assert 'mode == "project"' in src_main, "project 모드가 없다"
    assert 'opts["sandbox"] = True' in src_main, "project 모드가 샌드박스를 안 켠다"

    # ⚠️ 260821 — 옵션을 만들고 **호출부에 안 넘기는** 실수의 회귀 방지.
    # web 을 CLI 에 넣어도 call_once 가 안 넘기면 조용히 무시된다(플래그는 받는데 효과가 없다).
    # ⚠️ 260825 — 타임아웃 방어. **자식만 죽이면 손자가 파이프를 물고 남는다.**
    # ⚠️ 260828: call_once 는 agy MCP 임대를 감싸는 얇은 껍데기가 됐다.
    # 실제 실행은 _call_once_inner 에 있다 — 껍데기를 검사하면 **통과가 무의미해진다.**
    # 🔴 260828 회귀 방지 — 타임아웃이 **손자까지** 끊는지 실제로 띄워서 확인한다.
    # `proc.wait()` 성공을 「그룹이 죽었다」로 착각하던 버그가 있었다: SIGTERM 에 셸이
    # 죽으면 그 셸이 띄운 손자가 살아남아 **우리는 끊었다고 보고하고 벤더는 계속 돌았다.**
    # 문자열 검사로는 못 잡는다 — **진짜로 띄워 본다**(0.2초, 벤더 호출 아님).
    import os as _os
    _p = subprocess.Popen(["/bin/sh", "-c", "sleep 30 & sleep 30"],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, start_new_session=True)
    _pgid = _os.getpgid(_p.pid)
    _kill_group(_p)
    try:
        _os.killpg(_pgid, 0)
        _alive = True
    except (ProcessLookupError, PermissionError):
        _alive = False
    assert not _alive, "_kill_group 이 손자를 남긴다 — 끊었다고 보고하고 벤더가 계속 돈다"

    src_call = inspect.getsource(_call_once_inner)
    # agy 전역 등록은 반드시 되돌아와야 한다 — 임대 클래스가 빠지면 잡는다
    _lease = inspect.getsource(AgyMcpLease)
    assert "shutil.rmtree" in _lease and "mcp\", \"remove\"" in _lease.replace("'", '"'), \
        "agy 임대가 두 곳(등록·스키마 캐시)을 다 되돌리지 않는다"
    assert 'd.name == self.name and d.parent.name == "mcp"' in _lease, \
        "캐시 삭제가 이름·부모 확인 없이 돈다 — 260828 에 대화 이력을 지울 뻔했다"
    assert vendors.AGY_MCP_NAME != "brain", "이름이 볼트 대화 이력 폴더와 겹친다"
    assert "with AgyMcpLease" in inspect.getsource(call_once), \
        "agy MCP 가 임대 없이 전역을 건드린다"
    assert "start_new_session=True" in src_call, \
        "자식을 새 프로세스 그룹으로 안 띄운다 — 손자를 못 끊는다"
    assert "_kill_group(proc)" in src_call, "타임아웃에 그룹을 안 끊는다"
    assert "proc.communicate(timeout=10)" in src_call, \
        "그룹을 끊은 뒤 수거에 상한이 없다 — 같은 자리에서 다시 막힌다"
    assert "killpg" in inspect.getsource(_kill_group), "_kill_group 이 그룹을 안 끊는다"

    # ⚠️ 260827 — 설정은 **위로 올라가며** 찾는다. 보관본(versions/)도 살아 있는 config 를 본다.
    assert "_find_config_dir" in inspect.getsource(load_config) or _CONFIG_DIR.exists(), \
        "설정 폴더를 못 찾는다"
    assert (_CONFIG_DIR / "limits.json").exists(), f"설정이 없다: {_CONFIG_DIR}"
    assert (_find_up("scripts", "extract_response.py") / "extract_response.py").exists(), \
        "scripts/ 를 못 찾는다 — 보관본에서 부르면 죽는다"

    # ⚠️ 260827 — **--web 과 도구 제한이 모순이면 web 이 이긴다.**
    # 조용히 웹을 꺼 두면 부른 쪽은 조사한 줄 안다(실측: 제한 있으면 "못열었다").
    src_c1 = inspect.getsource(_call_once_inner)
    assert 'and not opts.get("web")' in src_c1, \
        "--web 인데 grok 도구 제한이 살아 있다 — 웹 검색이 조용히 죽는다"
    assert "도구 제한을 풀었다" in inspect.getsource(_call_with_retry_inner), \
        "제한을 푼 사실을 안 알린다 — 조용히 바꾸면 안 된다"
    _c = vendors.build_command("grok", "q", no_tools=True, web=True)
    assert "--tools" in _c, "vendors 층은 그대로여야 한다(판단은 fanout 이 한다)"

    # ⚠️ 260825 — 모델별 단가·만료. **뭉개면 codex 에서 20배 틀린다.**
    _pr = {"vendors": {"codex": {"models": {
        "a": {"input_per_mtok": 4.0, "output_per_mtok": 20.0},
        "b": {"input_per_mtok": 0.2, "output_per_mtok": 1.2, "_만료일": "2000-01-01"}}}}}
    _u = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    assert estimate_cost("codex", _u, _pr, "a") == 24.0, "모델별 단가를 못 고른다"
    assert estimate_cost("codex", _u, _pr, "b") is None, "만료된 단가를 그대로 썼다"
    assert estimate_cost("codex", _u, _pr, None) is None, "모델을 모르는데 금액을 지어냈다"
    assert estimate_cost("codex", _u, _pr, "없는모델") is None, "표에 없는 모델로 환산했다"

    # 🔴 260828 구조 가드 — **벤더 층에 단가를 두면 모든 모델에 같은 값이 붙는다.**
    # `agy` 가 실제로 그랬다: `gemini-3.1-pro` 호출에 flash 단가가 찍혔다.
    # 표가 이미 codex 에 대해 경고한 함정(*"벤더 하나로 뭉개면 20배 틀린다"*)인데
    # **벤더 층 값이 있으면 `_rates_for` 의 모델 검사를 통째로 비껴간다.**
    # 그래서 규칙을 코드로 못박는다 — **단가는 모델별로만 적는다.**
    _real = json.loads(PRICING_PATH.read_text(encoding="utf-8"))
    for _v, _tbl in (_real.get("vendors") or {}).items():
        if not isinstance(_tbl, dict):
            continue
        _flat = [k for k in ("input_per_mtok", "output_per_mtok") if _tbl.get(k) is not None]
        assert not _flat, (
            f"{_v}: 단가가 벤더 층에 있다({_flat}) — 그 벤더의 **모든 모델**에 같은 값이 붙는다. "
            f"`models` 아래로 옮겨라. 표에 없는 모델은 '미제공'이 나가야 한다")

    # 🔴 260828 티어 가드 — **구간별 단가를 넣어 놓고 안 읽으면 2배 과소 계상된다.**
    # 넣은 표가 실제로 갈리는지 실물로 확인한다(문자열 검사로는 못 잡는다).
    for _v, _tbl in (_real.get("vendors") or {}).items():
        for _m, _e in ((_tbl or {}).get("models") or {}).items():
            _t = _e.get("tiers") if isinstance(_e, dict) else None
            if not _t:
                continue
            # 261204 — 만료된 단가(_만료일 지남)는 일부러 None 을 낸다(만료 가드). 경계 시험에서 뺀다.
            if str(_e.get("_만료일") or "9999") < __import__("datetime").date.today().isoformat():
                continue
            _b = _t[0].get("max_input_tokens")
            assert _b, f"{_v}/{_m}: 첫 구간에 max_input_tokens 가 없다"
            _lo = estimate_cost(_v, {"input_tokens": _b - 1, "output_tokens": 0}, _real, _m)
            _hi = estimate_cost(_v, {"input_tokens": _b + 1, "output_tokens": 0}, _real, _m)
            assert _lo is not None and _hi is not None, f"{_v}/{_m}: 구간 경계에서 환산이 끊긴다"
            assert _hi > _lo, (
                f"{_v}/{_m}: 경계를 넘었는데 단가가 그대로다 — tiers 를 안 읽고 있다")
            # 구간을 못 정하면 금액을 지어내지 않아야 한다
            assert estimate_cost(_v, {"output_tokens": 5}, _real, _m) is None, \
                f"{_v}/{_m}: 입력 토큰을 모르는데 구간을 골라 금액을 찍었다"

    # ⚠️ 260825 — 보내는 쪽 크기 경고. **조용한 절단을 시끄럽게 만드는 장치다.**
    _cfg = {"prompt_size": {"warn_kb": {"grok": 25}}}
    assert warn_prompt_size("grok", "x" * (30 * 1024), _cfg), "경고선을 넘었는데 조용하다"
    # 🔴 260828 회귀 방지 — 도구가 묶이면 경고선이 내려가야 한다.
    # 70 KB 하나로 적으면 25~70 구간에서 **조용히 뒷부분을 잃는다.**
    # ⚠️ 위 _cfg 는 픽스처(25)다. 모드 의존은 **실제 설정값(70)** 으로 봐야 뜻이 있다.
    _cfg70 = {"prompt_size": {"warn_kb": {"grok": 70}}}
    _w = warn_prompt_size("grok", "x" * (30 * 1024), _cfg70, tools_alive=False)
    assert _w and "되읽기를 못 한다" in _w, \
        "도구가 묶였는데 경고선이 안 내려간다 — 25~70 구간에서 조용히 뒷부분을 잃는다"
    assert warn_prompt_size("grok", "x" * (30 * 1024), _cfg70, tools_alive=True) is None, \
        "도구가 살아 있는데 30 KB 에 경고가 뜬다 — 겁주면 에이전트가 스스로 자른다"
    # 큰 프롬프트는 도구 제한이 풀려야 한다 (①)
    assert "--tools" not in vendors.build_command("grok", "x" * (40 * 1024), no_tools=True), \
        "큰 프롬프트인데 도구를 묶는다 — grok 이 오프로드 파일을 못 읽는다"
    assert "--tools" in vendors.build_command("grok", "x" * 100, no_tools=True), \
        "작은 프롬프트까지 도구를 풀면 토큰 절감이 사라진다"
    assert warn_prompt_size("grok", "x" * 100, _cfg) is None, "경고선 아래인데 시끄럽다"
    assert warn_prompt_size("claude", "x" * (99 * 1024), _cfg) is None, \
        "임계를 모르는 벤더(null)에 경고를 지어냈다"

    # ⚠️ 260825 — 원자료가 두 축(계약 버전·기기)을 스스로 밝히는지.
    # 안 찍으면 나중에 "이 기록이 어느 기기, 어느 버전 것인가"를 못 가린다.
    assert "effort_slot" in inspect.getsource(report), "요약표에 노력 자릿수가 안 찍힌다"
    # ⚠️ 260827 — 자릿수를 **보고된 모델**로 잡으면 보조 모델 순서에 따라 라벨이 흔들린다.
    assert "requested_model" in inspect.getsource(report).split("effort_slot")[0][-400:], \
        "노력 자릿수를 요청 모델이 아니라 보고 모델로 잡는다 — 라벨이 우연에 달린다"
    src_save = inspect.getsource(report)
    assert '"tool_version": TOOL_VERSION' in src_save, "summary 에 툴 버전이 안 찍힌다"
    assert '"host": platform.node()' in src_save, "summary 에 기기 ID 가 안 찍힌다"
    assert TOOL_VERSION.count(".") == 2, "버전은 MAJOR.MINOR.PATCH 셋이다"

    # MCP — 벤더별 준비가 실제로 갈리는지
    _src_prep = inspect.getsource(prepare_mcp)
    assert '".mcp.json"' in _src_prep, "grok 은 파일 위치로 찾는다 — 안 쓰면 조용히 안 붙는다"
    assert "_mcp_config.json" in _src_prep, "claude 쪽지를 안 만든다"
    assert 'opts.get("proc_cwd")' in _src_prep, "쪽지를 작업 폴더 밖에 쓰면 흔적이 남는다"
    assert "mcp=opts.get" in inspect.getsource(_call_once_inner), "call_once 가 mcp 를 안 넘긴다"

    assert "max_turns=opts.get" in inspect.getsource(_call_once_inner), \
        "call_once 가 max_turns 를 안 넘긴다 — 플래그가 조용히 무시된다"
    assert "web=opts.get" in inspect.getsource(_call_once_inner), \
        "call_once 가 web 을 build_command 에 안 넘긴다 — 플래그가 조용히 무시된다"
    # 봉쇄 수단 없는 벤더는 거절돼야 한다
    # ⚠️ 260828: agy 가 grok 과 같은 /tmp 구멍임이 드러나 함께 거절로 내려갔다.
    # 목록을 손으로 적지 않고 **지도에서 파생**한다 — 다음 정정 때 또 어긋나지 않도록.
    for v, means in vendors.SANDBOX_SUPPORT.items():
        if means is None:
            try:
                vendors.build_command(v, "q", cwd="/tmp/x", sandbox=True)
                raise AssertionError(f"{v} 가 sandbox 로 통과했다 — 요건 미달인데 막지 않았다")
            except ValueError:
                pass
            assert v in vendors.SANDBOX_FLAG_BUT_LEAKY, f"{v} 거절 사유가 지도에 없다"
        else:
            assert vendors.build_command(v, "q", cwd="/tmp/x", sandbox=True), f"{v} 봉쇄가 안 선다"

    # ⚠️ `--effort none` 이 실제로 기본값 주입을 끄는가 — 260821 신고의 회귀 방지.
    # config 가 "null 이면 플래그를 주지 않는다"고 약속했는데 CLI 에 그 길이 없었다.
    src_run = inspect.getsource(run)
    assert 'o.get("effort") == EFFORT_NONE' in src_run, "none 탈출구가 run() 에 없다"
    assert EFFORT_NONE not in vendors.COMMON_EFFORTS, "none 이 실제 등급과 겹치면 안 된다"
    # none 을 주면 명령에 --effort 계열 플래그가 안 붙어야 한다
    for v in vendors.VENDORS:
        c = vendors.build_command(v, "q", model="m", effort=None)
        assert not any(str(x).startswith("--effort") or str(x).startswith("--reasoning-effort")
                       for x in c), f"{v}: effort=None 인데 플래그가 붙었다"

    # ⚠️ 확정 오류에 재시도를 태우지 않는가 — 260821 신고의 회귀 방지.
    assert is_definitive('error: invalid model selection (--model "x")')
    assert is_definitive("--effort is not supported for model \"gemini-3.7-pro\"")
    assert is_definitive("실행 파일 없음: /nope/codex")
    # 일시적 오류는 **확정으로 오인하면 안 된다** — 그러면 한 번만 시도하고 포기한다
    assert not is_definitive("타임아웃 (900초)")
    # ⚠️ 위 한 줄이 뜻하는 것: **타임아웃은 재시도된다.** 그래서 최악 소요가 곱해진다.
    # 그 사실을 착수 시 알리고(worst_case_note) 상한으로 끊을 수 있어야 한다(deadline_sec).
    assert "deadline_sec" in inspect.getsource(_call_with_retry_inner), \
        "재시도 루프에 벽시계 상한이 없다 — 타임아웃이 곱해진다"
    assert worst_case_note(900, 2) and "45" in worst_case_note(900, 2), \
        "최악 소요를 착수 시 알리지 않는다"
    # ⚠️ 한도 소진은 확정이다 — 다시 걸어도 안 풀린다(260821 콜드스타트가 찾은 빈칸).
    # `limit_message()` 가 만드는 실제 문구로 검사한다 — 접두가 바뀌면 여기서 깨진다.
    import extract_response as _ex
    _msg = _ex.limit_message("You have hit your usage limit.")
    assert _msg and is_definitive(_msg), f"한도 소진에 재시도를 태운다: {_msg!r}"
    # 🔴 260831 회귀 방지 — **인증 실패가 본문으로 온다**(`<주소>` 신고).
    # `claude` 11자리가 전부 죽었는데 하네스가 11개 다 성공으로 셌다.
    # 신고된 그 문자열을 **그대로** 넣는다 — 요약하면 다음에 또 놓친다.
    _auth = _ex.limit_message(
        "Failed to authenticate: OAuth session expired and could not be refreshed")
    assert _auth and "인증" in _auth, "인증 실패를 본문에서 못 잡는다 — 죽은 호출이 성공으로 센다"
    assert is_definitive(_auth), "인증 실패에 재시도를 태운다 — 다시 걸어도 안 풀린다"
    # 종단으로도 확인한다 — 패턴만 맞고 배선이 끊기면 소용없다
    _g = _ex.extract("claude", json.dumps(
        {"result": "Failed to authenticate: OAuth session expired and could not be refreshed",
         "usage": {}}))
    assert _g["error"], "extract 가 인증 실패를 error 로 안 올린다"
    # ⚠️ 긴 글이 우연히 문구를 인용해도 잡으면 안 된다(오탐 방지)
    assert _ex.limit_message("이 글은 unauthorized 접근을 다룬다. " * 40) is None, \
        "긴 본문을 실패로 오판한다"
    # 🔴 260902 회귀 방지 — **없는 모델을 불러도 「성공」이었다.**
    # `claude-fable-5` → `5.1` 확인 중에 나왔다. 실제로 받은 두 문자열 그대로 넣는다.
    for _t in ("API Error: 400 Claude Code 2.1.233 does not support this model; "
               "version 2.1.251 or newer is required.",
               "There's an issue with the selected model (claude-banana-9). "
               "It may not exist or you may not have access to it."):
        _m = _ex.limit_message(_t)
        assert _m and "모델" in _m, f"모델 오류를 본문에서 못 잡는다: {_t[:40]}"
        assert is_definitive(_m), "모델 오류에 재시도를 태운다 — 이름을 고쳐야 풀린다"
    # 🔴 260902 — **문서는 찾아가야 읽히고, 오류는 눈앞에 뜬다.**
    # 대응 지침을 README 에 넣어 놓고 오류 문구가 그것을 안 가리키면 아무도 안 본다.
    # 오늘만 세 팀이 같은 자리에서 헤맸다 — 실패하는 순간에 길을 알려 준다.
    # 🔴 260902 — 대장이 「누가」를 안 적으면 「누가 얼마나 썼나」를 못 낸다.
    assert caller_id("proj:x") == ("proj:x", "명시"), "--caller 가 안 먹는다"
    _c, _src = caller_id()
    assert _c and _src in ("환경변수", "추론"), "호출자를 못 정한다"
    assert '"caller"' in inspect.getsource(annotate_cost), "대장에 호출자를 안 적는다"
    assert '"caller_source"' in inspect.getsource(annotate_cost), \
        "호출자 출처를 안 적는다 — 명시와 추론이 섞이면 둘 다 못 믿는다"

    # 🔴 260902 콜드스타트 — **하위 에이전트가 작업 폴더에 못 써서 도구가 통째로 안 돌았다.**
    # `codex`·`grok` 둘 다 `~/.brain_runs` 권한에서 막혔다(샌드박스 밖이다).
    # 못 쓰면 **물러나되 시끄럽게** 알려야 한다 — 조용히 물러나면 260828 구멍이 돌아온다.
    _src_rb = inspect.getsource(run_base)
    assert "except OSError" in _src_rb and "물러난다" in _src_rb, \
        "작업 폴더에 못 쓸 때 물러나지 않는다 — 하위 에이전트가 도구를 못 쓴다"
    assert "못 막는" in _src_rb, "물러난 자리가 샌드박스 구멍이라는 경고가 없다"
    # 큰 폴더 거절은 **어디가 큰지** 알려야 한다 — 모르면 좁힐 수가 없다
    assert "큰 곳" in inspect.getsource(copy_for_reading), \
        "복사 거절이 어디가 큰지 안 알린다"

    _PTR = "뭔가 이상할 때"
    assert _PTR in (check_model("claude", "claude-banana-9") or ""), \
        "모델 거절이 대응 지침을 안 가리킨다"
    assert _PTR in (_ex.limit_message("Failed to authenticate: oauth session expired") or ""), \
        "본문 실패 검출이 대응 지침을 안 가리킨다"
    assert _PTR in worst_case_note(1200, 2), "최악 소요 안내가 대응 지침을 안 가리킨다"
    _sw = warn_prompt_size("grok", "x" * (80 * 1024), {"prompt_size": {"warn_kb": {"grok": 70}}})
    assert _sw and _PTR in _sw, "크기 경고가 대응 지침을 안 가리킨다"
    _readme = pathlib.Path(__file__).resolve().parent.parent / "README.md"
    assert _readme.exists() and _PTR in _readme.read_text(encoding="utf-8"), \
        "README 에 그 절이 없다 — 오류가 가리키는 곳이 비었다"

    assert not is_definitive("connection reset by peer")
    assert not is_definitive("")
    assert 'if is_grok_cancelled(vendor, got) or is_definitive(got["error"])' in inspect.getsource(_call_with_retry_inner)

    # ⚠️ --model 이 여러 벤더에 공통 적용되는 함정을 막는가 (260821 codex 가 발견)
    assert 'args.model and len(picked) > 1' in inspect.getsource(main), \
        "--model 다중 벤더 가드가 없다 — 한 모델명이 다른 벤더로 넘어간다"

    # ── 🔴 260903 마감·타임아웃 갈래 (260901·260903 두 팀이 여기서 호출을 잃었다) ──
    # ⚠️ **이 갈래는 단언 125개가 전부 통과하는 동안 두 번 터졌다** — 밟지 않는 길이었다.
    #    `--deadline` 을 주고 **실제로 상한에 닿아야만** 지나므로 짧은 호출로는 안 보인다.
    class _FakeBudget:
        used = 0
        def take(self):
            self.used += 1
            return True
    _lim = {"timeout_sec": 1, "max_retries_per_vendor": 2}
    _orig_call_once = globals()["call_once"]
    try:
        from unittest import mock
        _secret = "synthetic-secret-123456"
        _fields = ("text", "_raw", "_stderr", "error", "partial_raw", "last_thought")
        with mock.patch.object(vendors, "_REDACT_PAIRS", [(_secret, "FAKE_KEY")]):
            def _secret_result(*args):
                return {"vendor": "claude", "cost_usd": None, "usage": {}, "elapsed": 0,
                        **{key: _secret for key in _fields}}
            globals()["call_once"] = _secret_result
            masked = call_with_retry("claude", "p", {}, _FakeBudget(), _lim, False, 0)
            assert all(masked[key] == "***FAKE_KEY***" for key in _fields)
            import contextlib, io
            screen = io.StringIO()
            with tempfile.TemporaryDirectory() as out, contextlib.redirect_stdout(screen):
                budget = CallBudget(1)
                report([masked], budget, [])
                report([masked], budget, [], out)
                assert all(_secret not in file.read_text() for file in pathlib.Path(out).iterdir())
            assert _secret not in screen.getvalue()

        # 261231 — 자리 대기: ⓐ 기다린 초·상한 초과 통과가 결과에 남고 ⓑ 기다린 시간이 --deadline 에서 깎여 마감이 지났으면 부르지 않는다
        import contextlib as _cl, types as _ty
        @_cl.contextmanager
        def _fake_hold(vendor, n=None, wait_max=900.0, base=None, poll=0.5, log=None):
            _fake_hold.wait_max = wait_max
            time.sleep(0.12)
            yield _ty.SimpleNamespace(waited=0.12 * 10, passed=True)          # 기다린 초는 표시만 크게(시험용)
        _called = []
        globals()["call_once"] = lambda v, p_, o, t: (_called.append(t), {"vendor": v, "text": "ok", "error": None, "cost_usd": None, "usage": {}, "elapsed": 0.0})[1]
        with mock.patch.object(_slots, "hold", _fake_hold):
            _rs = call_with_retry("claude", "p", {"slot_wait_sec": 3600}, _FakeBudget(), _lim, False, 0)
            assert _fake_hold.wait_max == 3600 and _rs.get("slot_passed") is True and _rs.get("slot_wait_sec") >= 1, _rs        # 호출이 정한 상한이 전달되고 통과가 기록된다
            _called.clear()
            _rs2 = call_with_retry("claude", "p", {"deadline_sec": 0.05}, _FakeBudget(), _lim, False, 0)
            assert not _called and _rs2["verdict"] == "마감초과", (_called, _rs2)          # --slot-wait 를 안 준 호출: 대기로 마감이 지나면 부르지 않는다
            _rs3 = call_with_retry("claude", "p", {"deadline_sec": 0.05, "slot_wait_sec": 5}, _FakeBudget(), _lim, False, 0)
            assert _called and _rs3.get("error") is None, _rs3                               # --slot-wait 를 준 호출: 마감은 자리를 잡은 뒤부터라 기다렸다고 죽지 않는다
        # ① 마감 초과가 **예외 없이 dict** 로 돌아오는가 (예전엔 TypeError 로 죽었다)
        def _slow_fail(v, p_, o, t):
            time.sleep(0.02)     # 마감에 실제로 닿게 한다 — 이 갈래는 닿아야만 지난다
            return {"vendor": v, "text": "", "error": "타임아웃 (1초)", "cost_usd": None,
                    "usage": {}, "elapsed": 0.02}
        globals()["call_once"] = _slow_fail
        _r = call_with_retry("claude", "p", {"deadline_sec": 0.001, "retry_timeouts": True}, _FakeBudget(), _lim, False, 2)
        assert isinstance(_r, dict), "마감 초과가 dict 가 아니다 — 260901 의 TypeError 가 돌아왔다"
        assert _r["attempts"] >= 2, _r
        assert _r["verdict"] == "마감초과", _r
        assert "벽시계 상한" in _r["error"], _r["error"]

        # ② **앞 시도가 낸 답을 버리지 않는가** — 손실의 절반이 이것이었다
        # 1회차가 **부분 산출**을 냈고(오류이지만 글이 있다) 이후 마감에 닿는 경우.
        _box = [{"vendor": "claude", "text": "부분이라도 살아있는 답",
                 "error": "타임아웃 (1초) · 부분 산출 12자 회수", "partial": True,
                 "cost_usd": None, "usage": {}, "elapsed": 0.0}]
        def _partial_then_fail(v, p_, o, t):
            time.sleep(0.02)
            return _box.pop(0) if _box else {
                "vendor": "claude", "text": "", "error": "타임아웃 (1초)",
                "cost_usd": None, "usage": {}, "elapsed": 0.02}
        globals()["call_once"] = _partial_then_fail
        _r2 = call_with_retry("claude", "p", {"deadline_sec": 0.001, "max_chars": None},
                              _FakeBudget(), _lim, False, 2)
        assert _r2["text"] == "부분이라도 살아있는 답", f"산출이 있는 시도를 버렸다: {_r2!r}"

        # ③ 그래도 dict 가 아닌 것이 섞이면 감싸는가 (구조 방어 — 같은 실수를 다시 막는다)
        assert "if not isinstance(last, dict):" in inspect.getsource(_call_with_retry_inner), \
            "attempts 에 str 이 섞였을 때의 방어가 사라졌다"
    finally:
        globals()["call_once"] = _orig_call_once

    # ④ 타임아웃이 **부분 산출을 회수**하는가 — 260903 이전엔 0자로 버렸다
    _frag = ('{"type":"thread.started","thread_id":"x"}\n'
             '{"type":"item.completed","item":{"id":"i0","type":"agent_message",'
             '"text":"끊기기 전까지 쓴 글"}}\n')      # 끝맺음 이벤트가 없는 **조각**이다
    _tr = timeout_result("codex", 1200, _frag, 1200.0)
    assert _tr["text"] == "끊기기 전까지 쓴 글" and _tr["partial"], "부분 산출을 버렸다"
    assert "부분 산출" in _tr["error"] and "타임아웃" in _tr["error"], _tr["error"]
    _tr0 = timeout_result("grok", 1200, "", 1200.0)
    assert _tr0["text"] == "" and not _tr0["partial"] and "산출 없음" in _tr0["error"]
    # 🔴 벤더 봉투를 산출로 위장하지 않는가 (260903 agy 실측: 289자가 전부 봉투였다)
    _env = timeout_result("agy", 20, '{"response":"","error":"timeout waiting for response",'
                          '"usage":{"input_tokens":13794,"output_tokens":3143}}', 20.0)
    assert _env["text"] == "" and not _env["partial"], "봉투를 산출로 담았다"
    assert "partial_raw" in _env and "벤더 봉투" in _env["error"], _env["error"]
    assert _env["usage"], "조각에서 usage 를 못 건졌다 — 비용이 대장에서 사라진다"
    assert "return timeout_result(" in inspect.getsource(_call_once_inner),         "타임아웃 경로가 부분 회수를 안 쓴다"

    # ⑥ 차단 모델 — 등재는 됐는데 이 기기에서 못 부르는 것 (260910 gpt-6-astra)
    #    🔴 화이트리스트에 **없으면** "모르는 모델", **그냥 넣으면** 호출을 태우고 실패한다.
    #       둘 다 부르는 쪽을 「조용히 다른 모델로 대체」로 민다. 그래서 사유를 들고 거절한다.
    #    ⚠️ 260910 — 처음엔 `gpt-6-astra` 를 그대로 단언했는데 **사용자가 CLI 를 올려 풀리자
    #       시험이 깨졌다.** 상태가 아니라 **구조**를 검사한다(2.x 에서 이미 배운 것이다).
    import tempfile as _tf
    _fake = pathlib.Path(_tf.mkdtemp()) / "models.json"
    _fake.write_text(json.dumps({"vendors": {"codex": {"models": {
        "gpt-blocked-9": {"efforts": [], "_차단": "시험용 — 앱을 올려라"},
        "gpt-ok-9": {"efforts": ["low"]}}}}}, ensure_ascii=False), encoding="utf-8")
    _orig_mp = globals()["MODELS_PATH"]
    try:
        globals()["MODELS_PATH"] = _fake
        _bm = check_model("codex", "gpt-blocked-9")
        assert _bm and "못 부른다" in _bm, "차단 모델이 그냥 통과한다"
        assert "앱을 올려라" in _bm, "해제 방법(사유 원문)이 안 실린다"
        assert "조용히 바꾸지 마라" in _bm, "대체 금지 경고가 빠졌다"
        assert check_model("codex", "gpt-ok-9") is None, "멀쩡한 모델을 막는다"
    finally:
        globals()["MODELS_PATH"] = _orig_mp
    assert check_model("codex", "gpt-6-astra") is None, "열린 모델을 막는다"

    # ⑨ 🔴 260910 — **확인 도구가 우리 문턱에 막혀 있었다.** 그 문턱을 넘는 길이 있는가.
    assert "--allow-unlisted-model" in inspect.getsource(main), \
        "화이트리스트를 넘어 확인할 길이 없다 — 새 모델을 전부 「안 된다」로 답하게 된다"
    assert "not args.allow_unlisted_model" in inspect.getsource(main), \
        "플래그가 실제로 대조를 건너뛰지 않는다"
    assert "화이트리스트 대조를 껐다" in inspect.getsource(main), \
        "조용히 풀고 있다 — 무엇을 껐는지 알려야 한다"
    _mc = (pathlib.Path(__file__).resolve().parent.parent / "scripts" / "models_check.py")
    _mcs = _mc.read_text(encoding="utf-8")
    assert "--allow-unlisted-model" in _mcs, "--probe 가 여전히 우리 문턱에 막힌다"
    assert "우리 하네스가 막았다" in _mcs and "벤더가 거절했다" in _mcs, \
        "우리 거절과 벤더 거절을 안 가른다 — 이 혼동이 260910 오판의 정체였다"
    assert "r.stderr" in _mcs, "거절이 stderr 로 가는데 stdout 만 본다"

    # ⑫ 🔴🔴 260910 — **`readonly-project` 가 codex 쓰기를 막지 않고 있었다.**
    #    `fanout` 이 `read_only` 를 세워 두고 **build_command 로 안 넘겼다.** 문서는
    #    *"codex `-s read-only` 진짜 샌드박스"* 라고 적었는데 실물은 `workspace-write` 였다.
    #    카나리로 확인: 파일을 만들고 원본을 덮어썼다. **감사·변호 자리의 기본 모드다.**
    _roc = vendors.build_command("codex", "q", cwd="/tmp", sandbox=True,
                                 allow_tools=True, read_only=True)
    assert "read-only" in _roc, "readonly-project 에서 codex 가 읽기 전용으로 안 돈다"
    assert "workspace-write" not in _roc, "쓰기 샌드박스가 함께 붙는다"
    assert "workspace-write" in vendors.build_command("codex", "q", cwd="/tmp", sandbox=True,
                                                      allow_tools=True), \
        "project 모드까지 읽기 전용이 됐다"
    assert 'read_only=opts.get("read_only", False)' in inspect.getsource(_call_once_inner), \
        "read_only 를 세워만 두고 안 넘긴다 — 260910 결함의 정체다"

    # ⑭ GPT-6 계열 (260923 출시 · 사용자 지시 「5.6 과 비슷하다고 보고 작업」)
    _cx = known_models("codex")
    for _m in ("gpt-6-sol", "gpt-6-luna"):
        assert _cx.get(_m, {}).get("efforts") == ["low", "medium", "high", "xhigh", "max"], \
            f"{_m} 의 칸이 5.6 계열과 다르다 — 실측으로 확인했는가"
    assert check_model("codex", "gpt-6-terra"), "gpt-6-terra 가 그냥 통과한다(이 계정으로는 못 부른다)"
    # 좌표 없는 새 모델 — **막지 않고 알린다**(캐논 문서에만 있던 사실을 눈앞에 띄운다)
    # (261029 — gpt-6-sol 은 r15 사다리에 좌표가 생겨 표지를 뗐다. 아직 좌표 없는 grok-4.7 로 시험한다)
    assert no_coords_note("grok", "grok-4.7"), "좌표 없는 새 모델을 안 알린다"
    assert "배정 근거로 인용하지 마라" in no_coords_note("grok", "grok-4.7")
    assert no_coords_note("codex", "gpt-5.6-sol") is None, "좌표 있는 모델까지 알린다"
    assert no_coords_note("codex", "gpt-6-sol") is None, "r15 에 좌표가 있는 모델을 아직도 알린다(낡은 표지)"
    assert check_model("codex", "gpt-6-sol") is None, "좌표가 없다고 막아 버린다"
    assert "ChatGPT account" in check_model("codex", "gpt-6-terra"), "서버 원문이 안 실린다"
    # 🔴 **맥락창이 1,050,000 이라 272K 긴 구간에 실제로 닿는다** — 조용히 2배로 계산하지 않는가
    _pr6 = load_pricing()
    _short, _n1 = _rates_for("codex", "gpt-6-sol", _pr6, input_tokens=10_000)
    _long, _n2 = _rates_for("codex", "gpt-6-sol", _pr6, input_tokens=300_000)
    assert _n1 is None, "짧은 구간인데 경고한다"
    assert _n2 and "긴 구간" in _n2, "긴 구간 단가를 조용히 적용한다"
    assert _long["input_per_mtok"] == _short["input_per_mtok"] * 2, "긴 구간 입력이 2배가 아니다"
    assert _long["output_per_mtok"] == _short["output_per_mtok"] * 1.5, "긴 구간 산출이 1.5배가 아니다"
    # ⭐ 승급이 곧 증액이 아니다 — 6-sol 은 5.6-sol 의 **절반**이다(사실 고정)
    _s56, _ = _rates_for("codex", "gpt-5.6-sol", _pr6, input_tokens=10_000)
    # 261204 — 5.6-sol 단가는 2026-11-21 만료(_rates_for 가 None) — 만료 뒤엔 비교를 건너뛴다
    assert _s56 is None or _short["input_per_mtok"] < _s56["input_per_mtok"], \
        "gpt-6-sol 이 gpt-5.6-sol 보다 비싸게 적혀 있다 — 실측 단가는 절반이다"

    # ⑮ 🔴 260924 grok-4.5 `xhigh` — 표가 틀렸고, 오류 요약이 원인을 가렸다 (desk-core r15, 23회)
    assert known_models("grok")["grok-4.5"]["efforts"] == ["low", "medium", "high"], \
        "grok-4.5 에 xhigh 가 다시 들어갔다 — CLI 가 거절한다"
    assert "xhigh" in known_models("grok")["grok-4.6"]["efforts"], "grok-4.6 xhigh 까지 지웠다(별개다)"
    _st = ("\x1b[2m2026-09-23T19:25Z\x1b[0m \x1b[33m WARN\x1b[0m config: ignored unrecognized entry " * 3
           + "\nError: --effort/--reasoning-effort: unknown effort level 'xhigh'; use one of: high, medium, low")
    _dg = stderr_digest(_st)
    assert _dg.startswith("Error:"), f"원인이 앞에 안 온다: {_dg[:80]!r}"
    assert "\x1b" not in _dg, "색 코드가 남는다"
    assert is_definitive("unknown effort level 'xhigh'"), "없는 노력 칸을 재시도한다"
    assert err_kind("unknown effort level 'xhigh'") == "노력", "노력 거절이 다른 갈래로 접힌다"

    # ⑯ 260924 — grok-4.7 · gemini-3.8-flash 등재 + **대조기가 기본 실행에서 안 돌던 것**
    assert known_models("grok")["grok-4.7"]["efforts"] == ["low", "medium", "high", "xhigh"]
    assert known_models("agy")["gemini-3.8-flash"]["efforts"] == ["low", "medium", "high"], \
        "gemini-3.8-flash 에 xhigh 가 들어갔다 — agy 가 거절한다"
    assert no_coords_note("grok", "grok-4.7") and no_coords_note("agy", "gemini-3.8-flash")
    _mcs2 = (pathlib.Path(__file__).resolve().parent.parent / "scripts" / "models_check.py").read_text(encoding="utf-8")
    _main = _mcs2[_mcs2.index("def main"):]
    assert "bad += cross_check_agy(d)" in _main and "if a.list:\n        bad += cross_check_agy" not in _main, \
        "agy 목록 대조가 다시 `--list` 뒤로 숨었다 — gemini-3.8-flash 를 22일 놓친 자리다"

    # ⑰ 260930 claude-sonnet-5-5 — CLI 가 이름을 몰라 stderr 경고를 찍어도 호출은 정상이다
    assert known_models("claude")["claude-sonnet-5-5"]["efforts"] == ["low", "medium", "high", "xhigh", "max"]
    assert no_coords_note("claude", "claude-sonnet-5-5") is None  # 261029 r15 에 좌표가 있어 표지를 뗐다
    # ⑱ 261008 claude-haiku-5-5 — CLI 금액(costBasis unknown)을 버리고 정가표로 환산한다
    _pr = load_pricing()
    _u = {"input_tokens": 2, "output_tokens": 4, "cache_read_input_tokens": 29498,
          "cache_creation_input_tokens": 15684, "cache_creation": {"ephemeral_1h_input_tokens": 15684}}
    assert abs(estimate_cost("claude", _u, _pr, "claude-haiku-5-5") - 0.00343398) < 1e-8, "1시간 캐시 단가·짧은 구간"
    _ul = dict(_u, cache_read_input_tokens=200000)
    assert abs(estimate_cost("claude", _ul, _pr, "claude-haiku-5-5")
               - (2*0.5 + 4*2.5 + 200000*0.05 + 15684*1) / 1e6) < 1e-8, "프롬프트 100K 넘으면 긴 구간"
    _rs = annotate_cost([{"vendor": "claude", "cost_usd": None, "usage": _u,
                          "models": ["claude-haiku-5-5"], "cost_basis_unknown": ["claude-haiku-5-5"]}], _pr)
    assert _rs[0]["cost_source"] == "추정" and "costBasis" in _rs[0]["cost_note"]
    assert known_models("claude")["claude-haiku-5-5"]["efforts"] == ["low", "medium", "high", "xhigh", "max"]

    # ⑱ 260930 인박스 정리 — 받은 결함 보고를 회귀 시험으로 박는다
    _agro = vendors.build_command("agy", "q", cwd="/tmp", allow_tools=True, plan_only=True,
                                  sandbox=True, read_only=True)
    assert "--dangerously-skip-permissions" not in _agro, \
        "agy 읽기 전용에 권한 우회를 준다 — 그것이 plan 모드를 이겨 파일을 썼다(260911·260928)"
    assert "--mode" in _agro and "plan" in _agro
    assert "--dangerously-skip-permissions" in vendors.build_command("agy", "q", cwd="/tmp", allow_tools=True), \
        "isolated 까지 권한을 뺐다 — 그러면 도구가 전부 자동 거부된다"
    assert "--print-timeout" in vendors.build_command("agy", "q", timeout_hint=1200), \
        "agy 자체 5분 벽을 안 넘긴다(260911 lecture-lab)"
    # 261009 — 빈 폴더 전환은 폐지(없는 파일을 지어냈다). 커널 샌드박스 + 호출 전 카나리 + 실패 시 약하게 안 넘어감
    assert '"_mode_switched"' not in inspect.getsource(run), "빈 폴더 전환이 되살아났다"
    assert "kernel_sandbox_check(" in inspect.getsource(run) and "격리 모드 거절" in inspect.getsource(run)
    _gerr = ("본문 없음 · stderr: warning: sandbox could not be applied: socket deny resolution failed: could not resolve "
             "runtime-socket deny path /var/run/docker.sock: endpoint is a symlink | error: could not apply the 'read-only' "
             "sandbox profile; see the warning above for the cause. Refusing to start with its protections missing.")
    # 261018 — 속도 제한과 한도 소진을 가른다(desk)
    assert err_kind("본문 없음 · stderr: 429 Too Many Requests") == "속도"
    assert err_kind("Rate limit reached for gpt-6 in organization; please try again in 20s") == "속도"
    assert err_kind("429 quota exhausted") == "한도", "mimo 소진(429 + quota)은 한도다"
    assert err_kind("API error (status 402 Payment Required): Grok Build usage balance exhausted") == "한도"
    assert retry_after_sec("Retry-After: 30") == 30 and retry_after_sec("try again in 1.5s") == 1.5
    assert retry_after_sec("please try again in 2 minutes") == 120 and retry_after_sec("nothing") is None
    _seq = [{"vendor": "codex", "text": "", "error": "429 Too Many Requests · Retry-After: 3"},
            {"vendor": "codex", "text": "답", "error": None}]
    _orig_inner, _orig_sleep, _slept = _call_with_retry_inner, time.sleep, []
    try:
        globals()["_call_with_retry_inner"] = lambda *a, **k: dict(_seq.pop(0))
        time.sleep = lambda s: _slept.append(s)
        _r = call_with_retry("codex", "q", {"rate_retry": 2}, None, {}, False, 0)
    finally:
        globals()["_call_with_retry_inner"], time.sleep = _orig_inner, _orig_sleep
    assert _r["text"] == "답" and _r["rate_retries"] == 1 and _slept == [3.0] and _r["rate_wait_sec"] == 3.0, _r
    assert err_kind(_gerr) == "샌드박스" and is_definitive(_gerr), "grok 샌드박스 시작 거부를 재시도·오분류한다"
    _gc = vendors.build_command("grok", "q", cwd="/tmp/p", sandbox=True, read_only=True,
                                kernel_profile=vendors.agy_kernel_profile(["/tmp/t"], state_dirs=("~/.grok/sessions",)), tmpdir="/tmp/t")
    assert _gc[2] == vendors.SANDBOX_EXEC and _gc[_gc.index("--sandbox") + 1] == "off", _gc
    # 261212 — expect-file 이 만들어졌으면 본문 없음은 성공이다(재시도 안 함)
    _ed = make_run_dir("ef_"); open(os.path.join(_ed, "a.md"), "w").write("x")
    _eseq = [{"vendor": "codex", "text": "", "error": "본문 없음 · stderr: Reading additional input from stdin...", "elapsed": 1}]
    _o2, _e2 = _call_with_retry_inner, None
    try:
        _orig_cs = call_once
        globals()["call_once"] = lambda *a, **k: dict(_eseq.pop(0))
        _er = _call_with_retry_inner("codex", "q", {"expect_files": ["a.md"], "proc_cwd": _ed}, CallBudget(9), {"timeout_sec": 60, "max_retries_per_vendor": 2}, False, 2)
        assert _er["error"] is None and _er.get("empty_body_ok") and not _eseq, _er
        _eseq.append({"vendor": "codex", "text": "", "error": "본문 없음 · stderr: x", "elapsed": 1})
        _er2 = _call_with_retry_inner("codex", "q", {"expect_files": ["없음.md"], "proc_cwd": _ed}, CallBudget(9), {"timeout_sec": 60, "max_retries_per_vendor": 2}, False, 0)
        assert _er2["error"], "파일이 없는데 본문 없음을 성공 처리한다"
    finally:
        globals()["call_once"] = _orig_cs
    _ok_prof = vendors.agy_kernel_profile([make_run_dir("kc_")])
    # 261212 — 바깥이 이미 샌드박스(codex 브리지 등)면 sandbox_apply 가 거부(rc=71)돼 카나리가 못 선다.
    # 이는 호출 환경 문제지 프로필 결함이 아니다 — 그 경우 이 두 단언은 건너뛴다(실호출에선 사유가 결과에 실린다).
    _nested = False
    if os.path.exists(vendors.SANDBOX_EXEC):
        _pr = subprocess.run([vendors.SANDBOX_EXEC, "-p", "(version 1)(allow default)", "/usr/bin/true"], capture_output=True)
        _nested = _pr.returncode == 71 and b"sandbox_apply" in _pr.stderr
    if _nested:
        print("  ⚠️ 바깥이 이미 샌드박스 — 커널 카나리 단언 건너뜀 (sandbox_apply 거부)")
    if os.path.exists(vendors.SANDBOX_EXEC) and not _nested:
        _kd = make_run_dir("kc_")
        _kp2 = vendors.agy_kernel_profile([_kd])
        assert kernel_sandbox_check(_kp2, _kd) is None, "커널 카나리가 정상 프로필을 떨어뜨린다"
        assert kernel_sandbox_check("(version 1)(allow default)", _kd) is not None, "열린 프로필을 통과시킨다"
    assert "화면·앱 조작 도구" in inspect.getsource(run), "codex 조작 도구 차단 안내가 로그에 안 뜬다"
    assert 'got["returncode"] = proc.returncode' in inspect.getsource(_call_once_inner), "종료 코드를 버린다"
    assert "_pricing = {\"vendors\": {}}" in inspect.getsource(main), "단가표가 죽으면 원자료가 사라진다"
    assert "os.getpid()" in inspect.getsource(run_base), "병렬 호출이 같은 탐침 파일을 다툰다"
    assert "_left = int(deadline - (time.time() - t_start))" in inspect.getsource(_call_with_retry_inner), \
        "--deadline 이 진행 중인 시도를 안 자른다(260904: 900 인데 1200초)"
    _long_ko = "가" * 3000 + " 이 지표는 현금 지급액으로 읽을 수 없다. 과거 실행은 입력이 잘려 있어 실패했다."
    assert suspect_incomplete("codex", _long_ko, {}, "초안을 써라") is None, \
        "긴 완주 산출의 정상 문장을 미완주로 찍는다(260921·260922 오탐 셋)"
    assert suspect_incomplete("codex", "파일을 읽을 수 없습니다.", {}, "") , "짧은 실패 선언은 여전히 잡아야 한다"
    assert is_definitive("Grok Build usage balance exhausted"), "잔액 소진을 재시도한다"
    assert err_kind("API error (status 402 Payment Required): balance exhausted") == "한도"

    # ⑲ 260930 — ChatGPT.app 업데이트가 codex 실행 파일을 옮겼다(전 프로젝트 codex 가 0.0초에 죽었다)
    assert "codex-cli/bin/codex" in inspect.getsource(vendors.binary), "새 codex 자리를 모른다"
    assert is_definitive("arch: Can't find codex in PATH"), "실행 파일 없음을 재시도한다"
    assert err_kind("arch: Can't find codex in PATH") == "실행불가"

    # ⑳ 261005 mimo — claude CLI 를 빌리되 **그 호출 하나에만** 끝점·키를 넣는다
    _mc = vendors.build_command("mimo", "q", model="mimo-v2.6-flash")
    assert _mc[1] == "--bare", "mimo 가 --bare 없이 돈다 — 구독 OAuth 가 먼저 나가 401 이 난다(실측)"
    _old = os.environ.get("MIMO_API_KEY")
    os.environ["MIMO_API_KEY"] = "tp-test"
    try:
        _me = vendors.vendor_env("mimo")
        assert _me["ANTHROPIC_API_KEY"] == "tp-test" and "xiaomimimo" in _me["ANTHROPIC_BASE_URL"]
        assert "ANTHROPIC_AUTH_TOKEN" not in _me, "구독 토큰이 MiMo 호출에 섞인다"
        assert vendors.vendor_env("claude") is None, "claude 호출의 환경을 건드린다"
    finally:
        if _old is None:
            os.environ.pop("MIMO_API_KEY", None)
        else:
            os.environ["MIMO_API_KEY"] = _old
    assert "mimo" not in __import__("extract_response").COST_KEY, "claude CLI 가 지은 금액을 MiMo 벤더보고로 적는다"

    # ㉑ 261006 시급 셋
    _o = os.environ.get("ZZ_TEST_API_KEY")
    os.environ["ZZ_TEST_API_KEY"] = "x"; os.environ["ZZ_PLAIN"] = "y"
    try:
        _e, _d = vendors.scrubbed_env("codex")
        assert "ZZ_TEST_API_KEY" not in _e and "ZZ_TEST_API_KEY" in _d, "비밀 키가 하위 에이전트로 샌다(261004)"
        assert _e.get("ZZ_PLAIN") == "y", "평범한 변수까지 뺀다"
        _e2, _ = vendors.scrubbed_env("codex", ("ZZ_TEST_API_KEY",))
        assert _e2.get("ZZ_TEST_API_KEY") == "x", "--pass-env 가 안 먹는다"
    finally:
        os.environ.pop("ZZ_PLAIN", None)
        if _o is None: os.environ.pop("ZZ_TEST_API_KEY", None)
        else: os.environ["ZZ_TEST_API_KEY"] = _o
    assert "blocked_hosts" in (cfg["vendors"].get("mimo") or {}), "mimo mbp 차단 설정이 없다"
    assert "fnmatch" in inspect.getsource(main), "mimo 기기 차단이 main 에 없다"
    assert vendors._ver_tuple("grok 1.0.46 (x)") > vendors._ver_tuple("grok 1.0.5 (y)"), "grok 판 비교가 문자열 순이다"

    # ㉒ 261006 사다리 자리 기록 — 겹친 칸의 호출을 레벨별로 가르려고
    assert '"level": r.get("ladder_level")' in inspect.getsource(annotate_cost), "대장에 레벨이 안 남는다"
    assert '"--level"' in inspect.getsource(main) and '"--rank"' in inspect.getsource(main)
    # 261012 --tier 자리 선택기 — 대체는 기록된다 · 같은 벤더 여러 자리는 파일이 안 겹친다
    assert '"--tier"' in inspect.getsource(main) and "seat_list or picked" in inspect.getsource(main)
    assert '"fallback_from": r.get("fallback_from")' in inspect.getsource(report) or "fallback_from" in inspect.getsource(run)
    import seats as _st
    assert _st._self_test() == 0

    # ⑬ 샌드박스 네트워크 (260905 stockdesk 요청 ③④ · 260910 실측)
    assert vendors.NETWORK_DEFAULT["codex"] is False, "codex 무네트워크 실측이 사라졌다"
    assert all(vendors.NETWORK_DEFAULT[v] for v in ("claude", "grok", "agy"))
    _netc = vendors.build_command("codex", "q", cwd="/tmp", sandbox=True, allow_tools=True, net=True)
    assert "sandbox_workspace_write.network_access=true" in _netc, "--allow-net 이 codex 를 안 연다"
    # 🪜 261113 사다리 경고 — 기본값은 사다리 칸이어야 하고, 밖이면 정독 링크와 함께 경고한다
    import seats as _sl
    for _v in ("codex", "claude", "agy", "grok"):
        _dm, _de = call_defaults(cfg0, _v)
        # grok 은 r17 에서 모든 칸이 4번 자리다 — 「경고 없음」이 아니라 「사다리 상위 자리에 있다」를 요구한다
        assert (_sl.ladder_position(_dm, _de) or {}).get("seats"), f"{_v} 기본값 {_dm}·{_de} 가 사다리 자리가 아니다(옛 모델이 기본으로 박혔다)"
    _w = _sl.ladder_warning("codex", "gpt-5.6-sol", "medium")
    assert _w and ("상위 5자리 밖" in _w or "측정 기록이 없다" in _w) and "LADDER.md" in _w and "MODEL_CHOICE.md" in _w, "사다리 밖 모델 경고·정독 링크가 없다"
    assert _sl.ladder_warning("codex", "gpt-6.1-sol", "low"), "하위 순위(4번 이하) 칸을 경고하지 않는다"
    # 261113 audit 정정 — 「상위 5자리 밖」 ≠ 「측정 안 됨」. 문구가 갈리고, 모르는 변형 이름이 다른 모델 칸과 안 맞아야 한다
    _m47 = _sl.ladder_warning("grok", "grok-4.7", "medium")
    assert _m47 and "측정은 됐지만" in _m47 and "측정 기록이 없다" not in _m47, "측정된 칸을 「측정 안 됨」으로 읽는다"
    _h = _sl.ladder_warning("agy", "gemini-4-xenonzz", "high")   # 존재하지 않는 변형 — 사다리가 갱신돼도 안 바뀐다
    assert _h and "측정 기록이 없다" in _h, "모르는 변형(hydrogen)이 다른 모델 칸과 우연히 맞았다"
    # 🔴 261113 맹검 실험 회귀 — 기대 산출 검증 · 시간 초과 무재시도 · 세션 ID 비가림
    with tempfile.TemporaryDirectory() as _d:
        (pathlib.Path(_d) / "ok.txt").write_text("x")
        assert _missing_expected(_d, ["ok.txt", "no.txt"]) == ["no.txt"], "기대 파일 검사가 틀린다"
    _src_main = inspect.getsource(main)
    assert "--expect-file 거절" in _src_main and "--expect-commit 거절" in _src_main, "쓰기 불가 모드·워크트리 거절이 사라졌다"
    assert 'not opts.get("retry_timeouts")' in inspect.getsource(_call_with_retry_inner), "시간 초과를 다시 처음부터 건다"
    assert 'o["isolated_root"]' in inspect.getsource(run) and '"files" / r["vendor"]' in _src_main, \
        "isolated 벤더별 폴더·--out 복사가 사라졌다(여러 벤더가 파일을 덮어쓴다)"
    assert "CLAUDE_CODE_SESSION_ID" in vendors.REDACT_EXEMPT, "세션 ID 를 비밀처럼 가린다(경로가 깨진다)"
    # 🔴 261113 kbo-sim 사고 — 시작 시 알림 3종이 사라지지 않았는가
    _inner = inspect.getsource(_call_with_retry_inner)
    assert "시도 {len(attempts) + 1}/{retries + 1}" in _inner and "총** 상한" in _inner, \
        "시도 줄·deadline>timeout 경고가 사라졌다"
    assert "--model 없음" in inspect.getsource(run), "--model 생략 시작 알림이 사라졌다"
    assert worktree_gitdir_note("/tmp") is None, "일반 폴더에 워크트리 경고가 뜬다"
    assert "worktree_gitdir_note(pd)" in inspect.getsource(main), "project 모드가 워크트리를 안 알린다"
    # 🔴 261112 회귀 방지 — isolated(sandbox=False)에서 --allow-net 이 조용히 무시되던 결함
    _isoc = vendors.build_command("codex", "q", cwd="/tmp", allow_tools=True, net=True)
    assert "sandbox_workspace_write.network_access=true" in _isoc and "workspace-write" in _isoc, \
        "isolated + --allow-net 이 codex 명령줄에 안 붙는다(가짜 network:true)"
    assert "network_access" not in " ".join(vendors.build_command("codex", "q", cwd="/tmp", allow_tools=True)), \
        "net 을 안 줬는데 네트워크가 열린다"
    try:
        vendors.build_command("codex", "q", cwd="/tmp", sandbox=True, allow_tools=True,
                              read_only=True, net=True)
        raise AssertionError("읽기 전용 + 네트워크를 조용히 통과시킨다")
    except ValueError as _e:
        assert "workspace-write" in str(_e), "거절 사유가 길을 안 알려준다"
    assert '"network": r.get("network")' in inspect.getsource(annotate_cost), \
        "대장에 네트워크 가부가 안 남는다"

    # ⑪ 🔴 260910 — **대장 오염 검사가 남의 호출을 우리 것으로 읽었다**(거짓 실패).
    #    대장은 공용이고 오늘 하루 3천 건이 지났다. **바이트가 아니라 줄의 정체**로 판정한다.
    assert _is_test_row({"ts": "t", "vendor": "v0"}), "픽스처를 못 알아본다"
    assert _is_test_row({"ts": "2026-09-10T09:00:00+0900", "vendor": "v12"}), "픽스처를 못 알아본다"
    assert not _is_test_row({"ts": "2026-09-10T09:00:00+0900", "vendor": "grok",
                             "caller": "proj:x"}), \
        "남의 실호출을 우리 시험 줄로 읽는다 — 260910 거짓 실패의 정체다"
    assert not _is_test_row({"ts": "2026-09-10T09:00:00+0900", "vendor": "claude"})
    assert "_is_test_row(row)" in inspect.getsource(_self_test), "검사가 그 판정을 안 쓴다"

    # ⑩ `ultra` 정정이 표에 반영됐나 (260910 — 같은 날 오전 판단을 철회했다)
    for _m in ("gpt-5.6-sol", "gpt-6-astra"):
        assert "ultra" not in known_models("codex").get(_m, {}).get("efforts", []), \
            f"{_m} 에 ultra 가 남아 있다 — CLI 가 서버로 보내지 않는 값이다"
    assert "max" not in known_models("codex").get("gpt-5.5", {}).get("efforts", []), \
        "gpt-5.5 에 max 가 있다 — 서버가 거절한다"
    assert known_models("claude").get("claude-opus-4-8"), "Opus 4.8 이 표에 없다"

    # ⑦ 조용한 실패를 시끄럽게 만드는가 (260910 사용자 지시)
    _ro = {"no_tools": True}
    assert looks_like_file_task("이 폴더의 a.md 를 읽어라")
    assert looks_like_file_task("read the file in this folder")
    assert not looks_like_file_task("삼행시를 지어라"), "아무 프롬프트나 파일 과업으로 본다"
    assert starvation_warning("grok", _ro, "이 폴더의 a.md 를 읽어라"), "배선 실수를 안 알린다"
    assert "readonly-project" in starvation_warning("grok", _ro, "a.md 를 읽어라"), \
        "경고가 처방을 안 알려준다"
    assert starvation_warning("grok", _ro, "삼행시를 지어라") is None
    assert starvation_warning("grok", {"no_tools": True, "web": True}, "a.md 를 읽어라") is None, \
        "--web 이면 도구가 풀리는데 경고한다"
    assert starvation_warning("claude", _ro, "a.md 를 읽어라") is None, "grok 전용 경고가 아니다"
    # 🔴 agy — 권한 없이 도구를 쓰게 한 배선(260902·260903 tokendesk 3회 · 260910 재현)
    assert starvation_warning("agy", {"web": True}, "조사하라"), "agy 권한 배선을 안 잡는다"
    assert "isolated" in starvation_warning("agy", {"web": True}, "조사하라"), "처방이 없다"
    assert starvation_warning("agy", {"web": True, "allow_tools": True}, "조사하라") is None, \
        "권한이 있는 모드까지 경고한다"
    assert starvation_warning("agy", {}, "삼행시를 지어라") is None, "도구가 필요 없는데 경고한다"
    assert err_kind("jetski: no output produced — a tool required the \"read_url\" permission "
                    "that headless mode cannot prompt for, so it was auto-denied.") == "권한", \
        "agy 권한 거부가 대장에서 「기타」로 접힌다"
    # 받은 뒤 — 실측에서 실제로 나온 문장들
    assert suspect_incomplete("grok", "이 세션에는 파일 읽기나 셸 실행 도구가 없습니다.", _ro,
                              "a.md 를 읽어라"), "도구 굶주림 산출을 못 잡는다"
    assert suspect_incomplete("claude", "검사기를 background 로 돌리고 완료 알림을 기다리겠습니다.",
                              {}, "돌려라"), "백그라운드 이탈을 못 잡는다"
    assert suspect_incomplete("grok", "문서가 잘려 있어 앞부분만 읽습니다.", {}, ""), \
        "입력 잘림 신고를 못 잡는다"
    assert suspect_incomplete("grok", "지금부터 분석을 시작하겠습니다.", {}, ""), \
        "선언만 하고 끝난 것을 못 잡는다"
    # 🔴 정상적으로 짧은 답을 실패로 찍지 않는가 (260910 실측: isolated 에서 241자로 옳게 답했다)
    assert suspect_incomplete("grok", "답은 42다.", {}, "") is None, "짧다고 다 의심한다"
    # 🔴 문구가 아니라 **배선**으로 잡는가 (문구는 회차마다 달랐다 — 260910 실측 3종)
    assert suspect_incomplete("grok", "읽을 방법이 없습니다.", _ro, "note.txt 를 읽어라")
    assert suspect_incomplete("grok", "짧게 답한다.", _ro, "note.txt 를 읽어라"), \
        "배선이 틀렸는데 문구가 없다고 넘어간다"
    assert suspect_incomplete("grok", "가" * 2000, _ro, "note.txt 를 읽어라") is None, \
        "길게 답했는데도 의심한다"
    assert suspect_incomplete("grok", "", {}, "") is None, "빈 산출은 error 쪽 소관이다"
    assert 'got["suspect"] = _sus' in inspect.getsource(_call_with_retry_inner), \
        "의심 사유가 결과에 안 실린다"
    # ⑧ 실패 사유가 **갈래로** 남는가 (260910 — 참/거짓만으로는 1,376건을 못 가른다)
    assert err_kind(None) is None and err_kind("") is None
    assert err_kind("타임아웃 (1200초) · 산출 없음") == "타임아웃"
    assert err_kind("벽시계 상한 1500초 도달 — 재시도 중단") == "마감초과"
    assert err_kind("usage limit reached") == "한도"
    assert err_kind("자다가 봉창") == "기타", "모르는 문구를 억지로 분류한다"
    # 소스 모양 대신 실제 기록을 검사한다. 구조화 취소는 동반 오류보다 우선한다.
    _kind_cases = [
        ({"vendor": "claude", "error": None}, None),
        ({"vendor": "claude", "error": "타임아웃 (1200초) · 산출 없음"}, "타임아웃"),
        ({"vendor": "claude", "error": "벽시계 상한 1500초 도달 — 재시도 중단"}, "마감초과"),
        ({"vendor": "grok", "error": "usage limit reached"}, "한도"),
        ({"vendor": "grok", "error": "429 too many requests"}, "속도"),
        ({"vendor": "claude", "error": "자다가 봉창"}, "기타"),
        ({"vendor": "grok", "error": "429 too many requests", "stopReason": "cancelled"}, "취소"),
        ({"vendor": "claude", "error": "429 too many requests", "stopReason": "cancelled"}, "속도"),
    ]
    from unittest import mock
    with mock.patch(__name__ + ".ledger_append") as _kind_append:
        annotate_cost([{**r, "cost_usd": 0.0} for r, _ in _kind_cases], {})
    assert [c.args[0].get("err_kind") for c in _kind_append.call_args_list] == [
        expected for _, expected in _kind_cases
    ], "대장에 갈래가 틀리게 실린다"
    assert '"suspect": r.get("suspect")' in inspect.getsource(annotate_cost), "대장에 의심 표지가 안 실린다"

    # ⑤ 모델별 타임아웃 — 상향은 **표에 적힌 모델만**, 나머지는 기본값
    _tl = {"timeout_sec": 1200, "timeout_by_model": {"grok-4.6": 2400}}
    assert resolve_timeout(_tl, "grok-4.6")[0] == 2400
    assert resolve_timeout(_tl, "grok-4.6")[1], "상향을 말없이 하고 있다 — 사유가 없다"
    assert resolve_timeout(_tl, "gemini-3.7-flash") == (1200, None)
    assert resolve_timeout(_tl, None) == (1200, None)
    # 🔴 표의 이름이 화이트리스트에 실재하는가 — 오타는 조용히 기본값으로 되돌아간다
    _known = {m for _v in cfg.get("vendors", {}) for m in known_models(_v)}
    for _m in (cfg.get("run_limits", {}).get("timeout_by_model") or {}):
        assert _m in _known, f"timeout_by_model 의 {_m} 이 models.json 에 없다 — 오타면 조용히 무시된다"

    # 🆕 261206 거절 기억 — 결정적 거절은 첫 실패에서 적고, 같은 구성을 시작 전에 막고, 성공하면 지운다.
    _bad_msg = 'error: invalid model selection (--model "gemini-3.8-flash" --effort "low"): --effort is not supported for model "gemini-3.8-flash"'
    assert is_deterministic_rejection(_bad_msg), "agy 모델 선택 거절을 결정적 거절로 못 읽는다"
    assert is_deterministic_rejection('error: invalid model selection (--model "x" --effort ""): model x is not recognized as a known model or custom model in settings | Available models:'), "「모르는 모델」 거절을 못 읽는다"
    assert not is_deterministic_rejection("429 too many requests model overloaded"), "일시 오류를 결정적 거절로 읽는다 — 정상 호출이 막힌다"
    assert not is_deterministic_rejection("타임아웃 (1500초)"), "타임아웃을 거절로 읽는다"
    assert reject_recall("agy", "gemini-3.8-flash", "low") is None, "기억이 없는데 막는다"
    annotate_cost([{"vendor": "agy", "requested_model": "gemini-3.8-flash", "effort": "low", "error": _bad_msg,
                    "text": "", "usage": {}}], {"vendors": {}})
    _rc = reject_recall("agy", "gemini-3.8-flash", "low")
    assert not is_deterministic_rejection("HTTP 503: model not found in cache, retry later"), "U1: 일시적 오류를 선택 거절로 기억한다"
    assert not is_deterministic_rejection("The tool is not supported with the current sandbox mode"), "U1/U2: 모드 때문의 거절을 모델 거절로 기억한다"
    assert is_deterministic_rejection("Invalid model selection"), "U1: 진짜 선택 거절을 놓친다"
    _msrc = inspect.getsource(main)
    assert 'not getattr(args, "tier", None)' in _msrc and "or getattr(args, \"tier\", None)" in _msrc, "리뷰 D1·D2(--tier 거절 기억·웹 레인) 수정이 빠졌다"
    assert "_reject_lock" in inspect.getsource(reject_remember) and "_reject_lock" in inspect.getsource(reject_forget), "리뷰 D6 잠금이 빠졌다"
    os.environ["FANOUT_REJECT_MEMORY"] = os.environ.get("FANOUT_REJECT_MEMORY") or ""
    _t = {"claude|m1|-": {"ts": time.time(), "error": "x", "count": 1}}
    _p = pathlib.Path(tempfile.mkdtemp()) / "rm.json"; _old = os.environ.get("FANOUT_REJECT_MEMORY"); os.environ["FANOUT_REJECT_MEMORY"] = str(_p)
    _p.write_text(json.dumps(_t)); assert reject_recall("claude", "m1", "high"), "리뷰 D3: 노력을 떼는 모델의 기록 키로도 막혀야 한다"
    os.environ["FANOUT_REJECT_MEMORY"] = _old or ""
    assert "WEB_LANE_VENDORS" in _msrc and "--no-web-guard" in _msrc and "web_cap_sec" in _msrc, "웹 레인 안전선이 main 에 없다"
    assert WEB_LANE_CAP_SEC == 600 and set(WEB_LANE_VENDORS) == {"agy", "grok"}, "웹 레인 상수가 어긋났다"
    assert "web_cap_sec" in inspect.getsource(_call_with_retry_inner), "시도당 상한이 시도 루프에 없다"
    assert _rc and "선택 자체를 거절" in _rc and "--retry-rejected" in _rc, "첫 실패를 기억하지 않는다"
    assert reject_recall("agy", "gemini-3.8-flash", "high") is None, "다른 노력까지 막는다"
    assert reject_recall("agy", "gemini-4-hydrogen", "low") is None, "다른 모델까지 막는다"
    annotate_cost([{"vendor": "agy", "requested_model": "gemini-3.8-flash", "effort": "low", "error": None,
                    "text": "OK", "usage": {}}], {"vendors": {}})
    assert reject_recall("agy", "gemini-3.8-flash", "low") is None, "성공했는데 기억이 안 지워진다"
    reject_remember("agy", "m", "low", _bad_msg)
    _d = _reject_load(); _d[_reject_key("agy", "m", "low")]["ts"] -= REJECT_TTL_SEC + 5; _reject_save(_d)
    assert reject_recall("agy", "m", "low") is None, "기억이 만료되지 않는다"
    assert "--retry-rejected" in inspect.getsource(main) and "reject_recall(" in inspect.getsource(main), \
        "시작 전 차단이 main 에 없다"

    assert '"--prefer"' in inspect.getsource(main) and "prefer=args.prefer" in inspect.getsource(main) \
        and "same" in inspect.getsource(main), "--prefer·--seat-mode same 이 select 에 안 이어진다"

    vendors._self_test()
    # 🔴 261220 `--help` 가 `%` 뒤 한글 때문에 ValueError 로 죽었다(homepage-design 신고) — 도움말이 그려져야 한다
    import contextlib as _cl, io as _io
    from unittest import mock as _mk
    _buf = _io.StringIO()
    with _mk.patch.object(sys, "argv", ["fanout", "--help"]), _cl.redirect_stdout(_buf):
        try:
            main()
        except SystemExit as _ex:
            assert _ex.code in (0, None), _ex.code
    assert "--confirm-long" in _buf.getvalue() and "--no-ladder" in _buf.getvalue(), "--help 가 새 옵션을 못 그렸다"
    import guards as _gd
    print(f"guards 자체 시험 통과 ✅ ({_gd._self_test()}개 단언)")
    # ⚠️ 260825 — **개수를 손으로 적지 않는다.** 하드코딩이 이미 어긋나 있었다
    #    (21 이라 적힌 곳에 실제 28개). 라벨과 실제가 다른 것이 이 프로젝트의 주제다.
    import inspect as _ins, re as _re
    # ⚠️ 260829 — **본문**을 센다. 래퍼(`_self_test`)를 세면 1 이 나온다.
    _n = len(_re.findall(r"^\s*assert ", _ins.getsource(_self_test_body) + _ins.getsource(_tips_self_test) + _ins.getsource(_cancelled_self_test), _re.M))
    # 270101 — 긴 프롬프트: codex 는 표준입력(`-`), 그 밖 벤더는 명령줄 한계를 넘으면 까닭 있는 오류
    _big = "가" * 600_000
    _cc = vendors.build_command("codex", _big)
    assert _cc[-1] == "-" and _big not in _cc and vendors.prompt_via_stdin("codex", _big) and not vendors.prompt_via_stdin("codex", "짧다"), "긴 프롬프트는 표준입력"
    assert vendors.build_command("codex", "짧다")[-1] == "짧다"
    try:
        vendors.check_prompt_fits_argv("grok", _big); assert False, "명령줄 한계 검사 없음"
    except ValueError as _eb:
        assert "명령줄 한계" in str(_eb)
    vendors.check_prompt_fits_argv("codex", _big)
    print(f"fanout 자체 테스트 통과 ✅ ({_n}개 단언)")



# ── 작업 폴더를 어디에 만드나 ────────────────────────────────────────────────
# 🔴 **260828: `tempfile.mkdtemp()` 를 쓰면 안 된다.** 그 기본값이 `$TMPDIR`
# (`/var/folders/…`)인데, **`grok`·`agy` 샌드박스가 `$TMPDIR` 와 `/tmp` 만 못 막는다.**
# 나머지(형제 폴더·부모·볼트)는 전부 막는다 — 실측 표는 `vendors.SANDBOX_SUPPORT` 주석.
#
# 즉 우리는 **벤더가 못 막는 유일한 자리에 격리 폴더를 두고 있었다.** 그래서 넷을
# 동시에 돌리면 한 하위 에이전트가 **다른 하위 에이전트의 작업 폴더**에 쓸 수 있었다.
#
# ⭐ 고침은 구멍을 막는 게 아니라 **구멍 밖으로 나가는 것**이다. `read_only` 로 grok
# 프로필에 `/tmp` 를 막아 보려던 시도는 260824·260828 두 번 실패했다.
#
# 자리는 `$HOME/.brain_runs/` 다 — **기기 무관**(경로를 박지 않는다)이고, 볼트 밖이라
# 그래프에 쓰레기 파일이 안 생기며, 샌드박스가 형제 폴더를 막는 영역이다.
# `BRAIN_RUN_BASE` 로 덮어쓸 수 있다(기기마다 디스크 사정이 다를 때).
_RUN_BASE_CACHE = None


def run_base() -> pathlib.Path:
    """격리 폴더의 부모. ⚠️ 기기 종속 경로를 박지 않는다 — 조회한다.

    🔴 **260902 — 하위 에이전트가 여기를 못 써서 도구가 통째로 안 돌았다.**
    콜드스타트 시험에서 `codex`·`grok` 둘 다 같은 데서 막혔다:
      *"`fanout --self-test` 가 `~/.brain_runs` 권한에 막혔습니다"*
    당연하다 — **하위 에이전트는 샌드박스 안에 있고 `$HOME` 은 그 밖이다.**
    우리가 260828 에 `$TMPDIR` 구멍을 피하려고 옮긴 자리가, **정작 하위 에이전트에게는
    닿지 않는 자리**였다. 사람이 부를 때만 확인하고 끝냈던 것이다.

    **고침: 못 쓰면 쓸 수 있는 곳으로 물러나되 시끄럽게 알린다.**
    ⚠️ 물러난 자리(`$TMPDIR`)는 `grok`·`agy` 샌드박스가 못 막는 곳이다 —
    그래서 **경고를 찍는다.** 조용히 물러나면 260828 문제가 되돌아온다.
    """
    global _RUN_BASE_CACHE
    env = os.environ.get("BRAIN_RUN_BASE")
    prefer = pathlib.Path(env).expanduser() if env else pathlib.Path.home() / ".brain_runs"
    if _RUN_BASE_CACHE and _RUN_BASE_CACHE[0] == str(prefer):
        return _RUN_BASE_CACHE[1]
    try:
        prefer.mkdir(parents=True, exist_ok=True)
        # 🔴 260923 `<주소>` — **병렬 호출 230건 중 1건이 임시 대장으로 샜다.**
        # 모두가 같은 `.w` 를 쓰고 지워서, 한 프로세스가 먼저 지우면 다른 쪽 `unlink` 가
        # `FileNotFoundError`(= OSError) → 「쓰기 권한 없음」으로 오인 → `$TMPDIR` 로 물러났다.
        # ⇒ 프로세스마다 이름을 달리하고, 지울 때 사라진 것은 문제 삼지 않는다.
        probe = prefer / f".w.{os.getpid()}.{threading.get_ident()}"
        probe.write_text("", encoding="utf-8")   # 실제로 써 본다 — mkdir 만으로는 모른다
        try:
            probe.unlink()
        except FileNotFoundError:
            pass
        _RUN_BASE_CACHE = (str(prefer), prefer)
        return prefer
    except OSError:
        pass
    fallback = pathlib.Path(tempfile.gettempdir()) / "brain_runs"
    fallback.mkdir(parents=True, exist_ok=True)
    _RUN_BASE_CACHE = (str(prefer), fallback)
    print(f"  🧱 샌드박스 안이다 — 작업 폴더·대장을 {fallback} 로 물러난다(기본 자리 {prefer} 는 못 쓴다). "
          f"대장은 나중에 `python3 scripts/ledger_merge.py {fallback}/ledger.jsonl` 로 본 대장에 합친다. "
          f"다른 자리를 쓰려면 `BRAIN_RUN_BASE`.", file=sys.stderr)
    return fallback


def make_run_dir(prefix: str) -> str:
    """샌드박스가 보호하는 자리에 작업 폴더를 만든다."""
    return tempfile.mkdtemp(prefix=prefix, dir=str(run_base()))


def main() -> int:
    global _TIPS_ACTIVE, _TIP_SHOWN, _LOG_COUNTS, _OUT_DIR, _PARSED
    _OUT_DIR, _PARSED = None, False
    _TIPS_ACTIVE, _TIP_SHOWN, _LOG_COUNTS = False, False, None
    p = argparse.ArgumentParser(
        description="고른 벤더에 같은 프롬프트를 걸고 받은 답을 직접 검증한다.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""예:
  fanout.py --vendor grok -p "3문단으로 설명하라"
  fanout.py --vendor claude,grok -p "$P" --effort medium --out findings/raw/r1
  fanout.py --vendor all -p "$P" --max-chars 100
  fanout.py --self-test

⚠️ --prompt-file 은 **읽을 자료가 아니라 프롬프트 자체**다. 요약시킬 문서 경로를
   그대로 주면 하위 에이전트는 자료만 받고 지시를 못 받는다(260819 콜드스타트 시험에서
   피험자 3중 1이 여기서 걸렸다). 지시문 + 자료를 한 파일에 담아 넘겨라.

⚠️ 분량은 문단 수·항목 수로 지시하라. 글자 수를 프롬프트에 넣으면 grok 이 수렴하지
   않는 검산 루프에 빠진다(findings §7.1). --max-chars 는 프롬프트에 들어가지 않고
   받은 뒤 여기서 세는 값이다.

처음 쓰는 에이전트용 5가지:
  --quota: 남은 사용량 확인 · --tier B4 --seats N: 등급표로 자리 선택
  --browser: 격리 브라우저(--mcp browser 와 같음)
  --allow-mcp 서버: codex 기존 MCP 를 호출별 허용(기본 openaiDeveloperDocs)
  🚨 초기화 임박 · 🐢 429 속도 제한 · 🔒 비밀 환경변수 전달 차단""")
    p.add_argument("--vendor", default="claude",
                   help="쉼표로 여럿 또는 all. 기본 claude. 둘 이상이면 병렬로 간다")
    p.add_argument("-p", "--prompt", help="프롬프트 본문 (또는 --prompt-file)")
    p.add_argument("--prompt-file", type=pathlib.Path,
                   help="⚠️ 이 파일의 **내용 전체가 프롬프트가 된다** — 작업 대상 문서를 "
                        "그대로 주면 지시 없이 나간다. 지시문과 자료를 한 파일에 함께 담아라")
    p.add_argument("--model", help="모델명 (없으면 벤더 기본값)")
    p.add_argument("--effort",
                   help=f"노력 등급. 넷 비교는 {'/'.join(vendors.COMMON_EFFORTS)} 안에서. "
                        f"`{EFFORT_NONE}` 을 주면 **플래그를 아예 안 준다**(벤더 기본값에 맡긴다) — "
                        f"`--effort` 를 받지 않는 모델은 이 값으로만 부를 수 있다")
    p.add_argument("--max-chars", type=int, help="받은 본문의 글자수 상한 — 프롬프트에 넣지 않는다")
    p.add_argument("--no-verify", action="store_true", help="정량 검증을 끈다 (안정화된 조합용)")
    p.add_argument("--no-retry", action="store_true", help="재시도를 끈다")
    p.add_argument("--smoke", action="store_true",
                   help="본 호출 전에 같은 조합으로 아주 작은 호출 1건을 먼저 건다. 실패하면 본 호출을 안 건다(261114)")
    p.add_argument("--retry-timeouts", action="store_true",
                   help="시간 초과도 다시 건다(기본은 안 건다 — 재시도는 처음부터라 한도만 탄다, 261113)")
    p.add_argument("--allow-bash", action="append", metavar="패턴",
                   help="claude 에 **범위 지정 셸**을 준다(반복 가능). 예: 'Bash(python3:*)'. "
                        "🔴 맨 'Bash' 는 거절한다 — claude 는 셸을 디렉터리로 못 좁힌다. "
                        "실측: 범위 지정은 실제로 막힌다(허용 안 한 rm 이 차단됐다)")
    p.add_argument("--caller", help="호출자 이름 — 대장에 남는다(누가 얼마나 썼나). "
                                    "안 주면 BRAIN_CALLER 환경변수, 그것도 없으면 작업 폴더에서 추론한다")
    p.add_argument("--retries", type=int, help="재시도 횟수 직접 지정 (기본은 config)")
    p.add_argument("--write-mode", choices=["readonly", "isolated", "readonly-project", "project"], default=None,
                   help="🔴 **파일을 읽히려면 readonly 를 쓰지 마라.** "
                        "readonly=기본. 글만 주고받는다(빈 폴더 · **도구가 묶인다**) · "
                        "isolated=빈 임시 폴더 + 도구 · "
                        "**readonly-project=--project-dir 를 원본 그대로 읽힌다(쓰기는 벤더별로 막는다) "
                        "— 자료를 읽어야 하는 과업은 이것이다** · "
                        "project=--project-dir 안에서만 쓰게 한다(그 밖은 읽기). "
                        "보이는 곳·쓰는 곳: readonly=빈 폴더·도구 제한 / isolated=빈 임시 폴더·그 폴더 / readonly-project=원본·쓰기 차단 / project=프로젝트와 밖·프로젝트 안")
    p.add_argument("--project-dir", help="project 모드에서 쓰기를 허용할 디렉터리")
    p.add_argument("--out", help="원자료를 저장할 디렉터리")
    p.add_argument("--web", action="store_true",
                   help="웹 검색·페치를 켠다. ⚠️ 벤더마다 수단이 달라 켜 주지 않으면 claude 는 "
                        "조사를 거부한다. codex 웹 검색은 기본으로 켜져 있어 이 옵션은 아무것도 바꾸지 않는다(src/vendors.py 의 codex web 분기). agy·grok 은 기본으로 "
                        "갖고 있으나 **쓰라고 시키지 않으면 기억으로 답한다**")
    p.add_argument("--no-web-guard", action="store_true",
                   help="🆕 2.46.0 — `--web` 로 agy·grok 을 부를 때의 기본 안전선을 푼다: 시도당 600초 상한과 "
                        "`--deadline` 필수. 풀면 모델별 표의 상한(기본 1200초)·무마감으로 돈다.")
    p.add_argument("--allow-mcp", action="append", metavar="서버", default=None,
                   help="🆕 codex 에서 **기본으로 꺼 둔** MCP 서버를 이 호출에만 연다(여러 번 줄 수 있다). "
                        "예: cua_repl(화면·Chrome 조작 — ⚠️ 사용자 탭·메일에 닿는다). 연 사실은 로그·대장에 남는다. "
                        "openaiDeveloperDocs 는 공식 URL 검증 후 기본 허용한다. 브라우저가 필요하면 먼저 --browser(격리)를 써라")
    mcp_group = p.add_mutually_exclusive_group()
    mcp_group.add_argument("--browser", action="store_true",
                           help="격리 브라우저 MCP — --mcp browser 와 같다(agy 거절)")
    mcp_group.add_argument("--mcp", metavar="서버",
                   help="붙일 MCP 서버 (browser=격리 브라우저 · brain=우리 실측값 조회 · canary=붙었는지만 판별). "
                        "⚠️ **벤더마다 수단이 다르고 하네스가 흡수한다** — claude 는 쪽지, "
                        "codex 는 -c + --approve-for-me, grok 은 .mcp.json + --trust. "
                        "**agy 는 전역 설치가 필요해 거절한다**")
    p.add_argument("--mcp-env", action="append", default=[], metavar="K=V",
                   help="MCP 서버에 넘길 환경변수 (여러 번). 실험에서 고장 종류를 고를 때 쓴다")
    p.add_argument("--expect-file", action="append", default=[], metavar="PATH",
                   help="🔴 호출 뒤 이 파일이 **실제로 있어야** 성공이다(작업 폴더 기준 상대경로 또는 절대경로, 여러 번 줄 수 있다). "
                        "없으면 실패로 끝난다(exit 1). 파일을 쓰라고 시킬 때는 항상 준다 — 안 주면 「못 썼다」가 성공으로 보인다.")
    p.add_argument("--expect-commit", action="store_true",
                   help="🔴 호출 뒤 --project-dir 의 git HEAD 가 **바뀌어야** 성공이다. 없으면 실패(exit 1). "
                        "git 워크트리는 샌드박스가 커밋을 막으므로 이 플래그와 함께 부르면 호출 전에 거절한다.")
    p.add_argument("--deadline", type=int, metavar="SEC",
                   help="한 벤더 호출 전체(재시도 포함)의 벽시계 상한. ⚠️ --timeout 은 "
                        "**한 번 시도**의 상한이라 재시도가 곱해진다(900x3=45분). "
                        "이 값을 주면 상한 도달 시 재시도를 멈춘다")
    p.add_argument("--slot-wait", type=int, metavar="SEC", default=None,
                   help="동시 호출 자리(기기 상한)를 기다리는 최대 초. 넘기면 자리 없이 통과하고 대장 slot_passed 에 남는다. 기본 900 "
                        "(limits.json slot_wait_sec · 환경변수 FANOUT_SLOT_WAIT). --slot-wait 를 직접 주면 --deadline 은 자리를 잡은 뒤부터 잰다(안 주면 기다린 시간도 마감에 든다). 데스크 정기 호는 3600 권장")
    p.add_argument("--level", metavar="LV", default=None,
                   help="이 자리의 **사다리 레벨**(+4~−5, 예: -2). 대장에 남는 **라벨**이다(모델·노력을 고르지 않는다 — 고르려면 --model/--effort 또는 --tier) — 같은 모델·노력 칸이 여러 레벨에 "
                        "겹쳐 있어 기록만으로는 어느 레벨 호출인지 못 가르기 때문이다(261006)")
    p.add_argument("--tier", metavar="Bk", default=None,
                   help="🆕 비용 등급(예: B4)으로 부른다 — audit `desk_tiers.tsv` 의 1→5번 중 **지금 부를 수 있는 칸**을 고른다. "
                        "--vendor·--model·--effort 는 무시된다. 대체는 대장에 `fallback_from`·`fallback_why` 로 남는다")
    p.add_argument("--prefer", metavar='"모델|노력"', default=None,
                   help="🆕 261206 desk 요청 — `--tier` 와 함께: 등급 안의 **선호 칸**(예: \"sol 6.1|medium\")을 먼저 쓴다. "
                        "차단·소멸·한도 소진·거절 기억일 때만 같은 등급 다음 칸으로 넘어가고 `fallback_from` 에 선호 칸을 남긴다. "
                        "선호 칸이 **실행 시점의 등급표**에 없으면 호출 전에 거절한다")
    p.add_argument("--seats", type=int, default=1, metavar="N", help="--tier 로 채울 자리 수(기본 1)")
    p.add_argument("--seat-mode", choices=["deep", "light", "same"], default="deep",
                   help="deep(기본)=자리마다 다른 벤더 먼저(교차 확인) · light=same=부를 수 있는 최상위(또는 --prefer) 칸을 **같은 칸 N번**")
    p.add_argument("--rate-retry", type=int, default=2, metavar="N",
                   help="🆕 속도 제한(429)이면 기다렸다 다시 거는 횟수(기본 2). --no-retry 와 별개다 — "
                        "속도 제한은 잠깐 쉬면 풀린다. 0 이면 바로 실패로 돌려준다")
    p.add_argument("--plan", metavar="할 일 한 줄", default=None,
                   help="할 일을 넣으면 등급·단계·모드·분량을 골라 **복붙할 명령을 출력**한다(실행 안 함) — 표를 읽지 말고 이것만 쓴다")
    p.add_argument("--verbose", action="store_true",
                   help="늘 같은 안내(첫 시도 줄·codex 페이스·비밀 환경변수 차단·최악 소요 등)까지 전부 보인다. 기본은 접는다")
    p.add_argument("--plan-ticket", metavar="해시", default=None, help="`--plan` 이 낸 통과표(24시간 유효). 없으면 12/22부터 거부")
    p.add_argument("--plan-file", metavar="파일", default=None, help="통과표 해시가 든 파일 — 자동 스크립트용(`--plan-fixed` 로 받은 해시를 한 번 적어 둔다)")
    p.add_argument("--plan-fixed", action="store_true", help="`--plan` 과 함께: 만료 없는 통과표를 낸다(자동 스크립트가 한 번 받아 `--plan-file` 에 고정)")
    p.add_argument("--ack-fix", metavar="사례번호", default=None, help="오늘 같은 증상으로 실패했을 때, 그 사례의 대응을 따랐다는 표시(예: 3 또는 3,5)")
    p.add_argument("--no-checkpoint", metavar="사유", default=None,
                   help="레벨 +3 이상(또는 등급 B5~B7) 호출은 기본으로 중간 기록(CHECKPOINT.md)을 켠다 — 끄려면 사유 한 줄")
    p.add_argument("--no-ladder", metavar="사유", default=None,
                   help="🔒 261220 — 사다리 자리(--level/--rank/--tier) 없이 부르는 사유 한 줄. **이게 없으면 시행일(2026-12-22) 뒤 거부한다**(그 전엔 경고).")
    p.add_argument("--confirm-long", action="store_true",
                   help="🔒 큰 프롬프트(2만자↑)를 xhigh/max 로 부르는데 잔량이 30%% 아래일 때 그래도 부른다는 확인")
    p.add_argument("--stage", choices=["research", "write", "critic", "defense"], default=None,
                   help="🔒 이 호출의 단계(조사·집필·비판·변호) — 대장에 남는다. write 가 아닌 단계에서 --expect-file 로 파일을 만들라 하면 거절한다")
    p.add_argument("--rank", type=int, metavar="N", default=None,
                   help="그 레벨 5자리 중 **몇 번째**(1~5) — 사다리표의 전체 「N순위」(예: 13)가 아니다. 대장에 남는 라벨일 뿐 모델을 고르지 않는다")
    p.add_argument("--pass-env", action="append", metavar="이름", default=None,
                   help="하위 에이전트에 **일부러 넘길** 비밀 환경변수 이름(여러 번 줄 수 있다). "
                        "기본은 `*_API_KEY`·`*_TOKEN`·`*_SECRET` 등을 **빼고** 넘긴다(261004 macrodesk 실측: "
                        "codex 셸이 사용자 키를 봤다)")
    p.add_argument("--quota", action="store_true",
                   help="네 벤더의 **남은 사용량**을 조회해 칸별로 보이고 끝낸다(호출 0회 · 토큰 0). "
                        "agy 4칸(묶음 2×창 2) · claude 3칸(세션·주간·주간 Fable) · codex 마지막 호출 기록 · "
                        "grok 은 grok.com 사용량 화면(브라우저, 수 초)")
    p.add_argument("--sandbox-outer", metavar="금지경로", default=None,
                   help="🧱 261118 옵트인 — 바깥 `sandbox-exec` 안에서 돌 때만. codex 자체 샌드박스를 끄고"
                        "(`--sandbox danger-full-access`) 제한을 바깥 프로필에 맡긴다. 값 = 바깥 프로필이 막는 "
                        "**실재 경로** 하나 — 호출 전에 읽어 보고 EPERM 으로 막히지 않으면 거부한다. "
                        "--allow-net 카나리는 건너뛴다. 대장·요약에 outer_sandbox 로 남는다")
    p.add_argument("--x", action="store_true", dest="x_search",
                   help="X(트위터) 직접 검색 — grok·grok-4.7·--web·기한 600 고정, X 검색 도구를 쓰라는 머리말 자동, 결과의 x.com 링크를 fxtwitter 로 대조")
    p.add_argument("--via-spool", action="store_true",
                   help="샌드박스 안 직원용 — 샌드박스 밖 데몬이 fanout 을 대신 부른다(대행 창구). 샌드박스 안이면서 codex·claude 를 부르면 자동")
    p.add_argument("--allow-net", action="store_true",
                   help="샌드박스 안에서 **네트워크를 연다**. ⚠️ **codex 만 잠겨 있다** — "
                        "나머지 셋은 이미 열려 있어 이 플래그가 무의미하다(그 사실을 알린다). "
                        "🔴 260905 — 이걸 모르고 codex 에 실물 API 검증을 맡긴 자리가 "
                        "**블로그 예시를 픽스처로 삼아 조용히 통과**했다. "
                        "codex 는 쓰기 샌드박스에서만 열린다(읽기 전용에서는 거절한다)")
    p.add_argument("--retry-rejected", action="store_true",
                   help="🆕 261206 최근 CLI 가 모델·노력 선택을 거절한 구성도 다시 걸어 본다(기본은 시작 전에 막는다).")
    p.add_argument("--allow-unlisted-model", action="store_true",
                   help="화이트리스트에 없는 모델 이름을 **확인용으로** 한 번 불러 본다. "
                        "🔴 260910 — 이것이 없어서 `models_check.py --probe` 가 **자기가 갱신하려는 "
                        "화이트리스트에 막혀** 새 모델을 전부 「안 된다」로 보고했다. "
                        "⚠️ 상시 사용 금지 — 확인했으면 등재하고 이 플래그를 버려라")
    p.add_argument("--timeout", type=int, metavar="SEC",
                   help="**한 번 시도**의 상한(초). 안 주면 config/limits.json 의 "
                        "timeout_sec, 상위 모델이면 timeout_by_model 을 쓴다. ⚠️ 재시도가 "
                        "곱하므로 전체 상한은 --deadline 으로 건다")
    p.add_argument("--grok-subagents", action="store_true",
                   help="grok 하위 에이전트를 이 호출에만 켠다(기본 끔)")
    p.add_argument("--max-turns", type=int,
                   help="에이전트 턴 상한. ⚠️ **grok 만 받는다** — 다른 벤더에 주면 무시되고 "
                        "그 사실을 알린다. 부족하면 grok 이 산출 없이 잘린다(실측: 80 에서 "
                        "도구 이벤트 130건 쓰고 빈손, 400 에서 완주)")
    p.add_argument("--version", action="version", version=f"fanout {TOOL_VERSION}",
                   help="이 하네스의 계약 버전. 벤더 CLI 버전이 아니다 — TOOL_CONTRACT.md 참조")
    p.add_argument("--self-test", action="store_true", help="벤더 호출 없이 자체 테스트만")
    args = p.parse_args()
    _PARSED = True
    if args.plan is not None:
        import guards as _gp
        print(_gp.plan(args.plan, args.caller, "Code/d260817_multivendor_cli_wiring/src/fanout.py"))
        return 0
    _OUT_DIR = None if args.quota or args.self_test else args.out
    _unset = object()
    ns = argparse.Namespace(**{a.dest: (None if isinstance(a, argparse._AppendAction) else _unset)
                               for a in p._actions if a.dest != "help"})
    given = {k for k, v in vars(p.parse_args(namespace=ns)).items() if v is not _unset and v is not None}
    if args.browser:
        args.mcp = "browser"
    if getattr(args, "quota", False):
        import quota as _q
        _cache = run_base() / "quota_cache.json"
        _log = run_base() / "quota_log.jsonl"
        _all = []
        for _v in ("agy", "claude", "codex", "grok", "mimo"):   # 261009 mimo 화면 조회 연결
            _rows = _q.cached(_v, _cache, fresh=True)
            _all += _rows
            for _r in _rows:
                print(_q.fmt(_r) + (f" — {_r['note']}" if _r.get("remaining") is not None and _r.get("note")
                                    and _r.get("vendor") == "grok" and "마지막" in (_r.get("source") or "") else ""))
            # 📊 261005 — 조회할 때마다 **할당 스냅숏을 남긴다**. fanout 호출이 없는 시간대(대화형 세션만 쓴 때)에도
            #    구간이 촘촘해져 `scripts/subscription_rate.py` 의 환산이 정확해진다.
            _snap = [[r.get("group"), r.get("window"), r.get("remaining"), r.get("reset"), r.get("as_of")]
                     for r in _rows if r.get("remaining") is not None]
            if _snap:
                try:
                    with open(_log, "a", encoding="utf-8") as _fh:
                        _fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "vendor": _v,
                                              "quota_after": _snap}, ensure_ascii=False) + "\n")
                except OSError:
                    pass
        # 🚨 261018 — codex 비정기 초기화 **공지**(예고)가 있으면 정기 일정과 무관하게 맨 먼저 띄운다.
        for _ln in _q.fmt_codex_signal(_q.codex_reset_signal(_cache, _q.codex_window_start(_all), fresh=True)):
            print(_ln)
        for _ln in _q.fmt_codex_pace(_all):
            print(_ln)
        for _ln in _q.fmt_codex_verdict(_all):     # 261108 — 읽는 쪽이 해석하지 않게 한 줄
            print(_ln)
        # 🚨 261009 — 초기화 긴급만 띄운다. 평소엔 「평소대로」 한 줄(사용자: 4일 남은 걸 우위로 삼지 마라).
        print()
        for _ln in _q.fmt_urgency(_q.urgency(_all, [_log, ledger_path()])):
            print(_ln)
        return 0

    if args.self_test:
        _self_test()
        _OUT_DIR, _PARSED = None, True
        return 0

    if args.out:
        try:
            (pathlib.Path(args.out) / "exit.json").unlink(missing_ok=True)
        except OSError:
            pass

    prompt = args.prompt_file.read_text(encoding="utf-8") if args.prompt_file else args.prompt
    if not prompt:
        p.error("-p 또는 --prompt-file 이 필요하다 (또는 --self-test)")

    if args.x_search:                                    # 🆕 261225 X 직접 검색 기본 내장
        import guards as _gx
        prompt = _gx.x_apply(args, prompt)
        print("  🐦 --x: grok · grok-4.7 · --web · 기한 600 으로 고정하고 X 검색 도구를 쓰라는 머리말을 붙였다")
    # 🆕 261221 team-infra — 샌드박스 안 상주 직원은 codex·claude 를 못 부른다 → 대행 창구(src/spool.py)로 맡긴다
    import spool as _spool
    _prompt0 = prompt
    if _spool.wanted((["codex"] if args.tier else []) + (args.vendor.split(",") if args.vendor else []), force=bool(args.via_spool)):
        return _spool.client_run(args, prompt, given=given)
    _LOG_COUNTS = {"⚠️": 0, "🔒": 0, "💡": 0, "_lines": 0}
    cfg = load_config()
    try:
        picked, skipped = resolve_vendors(args.vendor, cfg)
    except ValueError as exc:
        p.error(str(exc))
    try:
        import guards as _gk
        _gn = _gk.grok_reserve_note(picked, bool(args.web or args.x_search), args.no_ladder or "")
        if _gn:
            print("  " + _gn)
    except Exception:
        pass
    seat_list = None
    if args.tier:
        # 🆕 261012 desk 요청 — 「등급 + 자리 수」. 벤더·모델·노력은 등급표와 잔량이 정한다.
        import seats as _seats
        import quota as _sq
        if args.model or args.effort:
            print("  ⚠️ --tier 를 주면 --model·--effort 는 무시된다(등급표가 정한다)")
        _en = set(enabled_vendors(cfg))
        _known = {v: known_models(v) for v in vendors.VENDORS}
        _qc = run_base() / "quota_cache.json"
        try:
            if args.tier == "B0" and args.seats != 1:
                print("  ℹ️ B0 은 desk 정의상 1자리다(B1 행 1회) — --seats 를 1 로 둔다")
                args.seats = 1
            seat_list, _sk = _seats.select(args.tier, max(1, args.seats), "light" if args.seat_mode == "same" else args.seat_mode,
                                           _known, _en,
                                           lambda v: ([] if os.environ.get("BRAIN_NO_QUOTA") else _sq.cached(v, _qc)),
                                           prefer=args.prefer,
                                           rejected=(None if args.retry_rejected else
                                                     (lambda _v, _m, _e: reject_recall(_v, _m, _e))))
        except (ValueError, OSError) as _se:
            p.error(f"--tier: {_se}")
        if not seat_list:
            p.error(f"등급 {args.tier} 에서 지금 부를 수 있는 칸이 없다: " +
                    "; ".join(f"{s['cell']}({s['why']})" for s in _sk))
        _rnd = _seats.ladder_round()
        for s in seat_list:
            s["ladder_round"] = _rnd
        print(f"  🪑 등급 {args.tier} · 자리 {len(seat_list)} · {args.seat_mode} · 사다리 {_rnd}")
        for s in seat_list:
            print(f"     자리 {s['seat']}: {s['cell']} → {s['vendor']} {s['model']} {s['effort'] or '(노력 없음)'}"
                  + (f"  ⤷ 원래 {s['fallback_from']} — {s['fallback_why']}" if s.get("fallback_from") else ""))
        for s in _sk:
            print(f"     건너뜀: {s['cell']} — {s['why']}")
        picked = list(dict.fromkeys(s["vendor"] for s in seat_list))
    if not picked:
        print(f"부를 수 있는 벤더가 없다. 건너뜀: {', '.join(skipped)}", file=sys.stderr)
        print("config/limits.json 의 vendors 에서 켠다.", file=sys.stderr)
        return 1

    # 🔒 261220 해지된 벤더(구독 없음) — 재시도로 시간 쓰지 말고 한 줄로 바로 멈춘다(team-infra)
    _canc = (_limits_guards() or {}).get("cancelled_vendors", {})
    _hit = [v for v in picked if v in _canc]
    if _hit:
        for v in _hit:
            print(f"🛑 {v}: {_canc[v]}", file=sys.stderr)
        picked = [v for v in picked if v not in _canc]
        if not picked:
            return 2
    mode = args.write_mode or cfg["write_mode"]["default"]
    apply_ladder_fill(args, p.error)          # 261230 — 경고보다 먼저(채운 모델을 경고가 보게)
    for warning in ignored_argument_warnings(args, given, picked, mode, cfg):
        print(f"  ⚠️ {warning}")
    import guards as _gxw
    _xw = None if args.x_search else _gxw.x_other_vendor_warning(picked, prompt)
    if _xw:
        print(f"  ⚠️ {_xw}")
    # 🔒 261220 「문서를 읽어라」 대신 도구가 규칙을 지킨다 — guards.py (사용자 지시 · team-infra)
    import guards as _g
    def _gerr(kind, msg):
        _g.log_reject(kind, getattr(args, "caller", None))
        p.error(msg)
    _e = _g.stage_check(args.stage, args.expect_file, mode)
    if _e:
        _gerr("stage", _e)
    _e = None if os.environ.get("FANOUT_SELFTEST") == "1" else _g.label_only(args.level, args.rank, args.model, args.tier, args.vendor)   # 자체 시험은 라벨뿐 경고 경로를 쓴다
    if _e:
        _gerr("label", _e)
    _e = _g.grok_read_conflict(picked, mode, prompt)
    if _e:
        _gerr("grok_read", _e)
    if not args.smoke:
        _ps, _pm = _g.plan_gate(args)
        if _ps == "reject":
            _gerr("plan", _pm)
        elif _ps == "warn":
            _g.log_reject("plan_warn", getattr(args, "caller", None))      # 12/29 전날 「표 없는 호출자 수」를 세려고 경고도 남긴다
            print(f"  ⚠️ {_pm}")
        _fs, _fm = _g.fix_gate(args.caller, [int(x) for x in (args.ack_fix or "").replace(" ", "").split(",") if x.isdigit()], phash=prompt_hash(prompt))
        if _fs == "reject":
            _gerr("fix", _fm)
    _gs, _gm = ("ok", None) if os.environ.get("FANOUT_SELFTEST") == "1" else _g.ladder_gate(args)   # 자체 시험은 사다리 자리 없이 main 을 부른다
    if _gs == "reject":
        _g.log_reject("ladder", getattr(args, "caller", None))
        p.error(_gm)
    elif _gs == "warn":
        print(f"  ⚠️ {_gm}")
    _e = _g.write_conflict(prompt, mode, args.expect_file)
    if _e:
        _gerr("write_conflict", _e)
    _ckpt = _g.checkpoint_needed(args)
    if _ckpt:
        if mode == "readonly":
            mode = "isolated"
            print("  📝 +3 이상 호출은 중간 기록이 기본이다 — 기록 파일 하나를 쓰게 하려고 모드를 readonly → isolated 로 바꿨다"
                  "(빈 임시 폴더에만 쓴다 · 프로젝트는 못 건드린다). 끄려면 --no-checkpoint \"사유\".")
        elif mode == "readonly-project":
            print("  ⚠️ +3 이상 호출은 중간 기록이 기본인데 readonly-project 는 기록 파일을 열 수 없다 — 기록 없이 부른다. "
                  "끊기면 손실이 크면 isolated 로 부르거나 --no-checkpoint \"사유\" 로 알고 끈다.")
            _ckpt = False
        if _ckpt:
            prompt = prompt + _g.CHECKPOINT_TEXT
            print("  📝 진행 기록: 단계마다 CHECKPOINT.md 에 덧붙이게 했다(끝나면 경로를 알려 준다).")
    _qrows = {}
    if not os.environ.get("BRAIN_NO_QUOTA"):
        try:
            import quota as _qq
            for _v in picked:
                _qrows[_v] = _qq.cached(_v, run_base() / "quota_cache.json")
        except Exception:
            _qrows = {}
    _ls, _lm, _ql = _g.long_call(prompt, args.effort, _qrows, args.confirm_long)
    if _ls == "reject":
        _gerr("long_call", _lm)
    elif _ls == "warn":
        print(f"  ⚠️ {_lm}" + (f" · 5시간·주간 창 잔량: {', '.join(_ql)}" if _ql else ""))
    _kinds = {}
    if "codex" in picked:
        try:
            _kinds["codex"] = _g.codex_login_kind(vendors.binary("codex"))
        except Exception:
            pass
    print("  " + _g.account_line(picked, _qrows, _kinds))
    # ⚠️ `allow_tools` 를 여기 안 넣으면 `call_vendor` 의 `opts.get("allow_tools", False)`
    # 가 늘 False 로 떨어져 **agy 에 권한 플래그가 어떤 모드에서도 안 붙는다**
    # (260820 <주소> 지적 → 재확인). agy 는 헤드리스에서 도구 승인을 자동
    # 거부하므로, 그 조합이면 오류 없이 **답이 통째로 빈다**(findings §5).
    # `no_tools`(grok 도구 끄기)와 `allow_tools`(agy 권한 우회)는 이름이 반대처럼
    # 보이지만 서로의 반대가 아니다 — 그 비대칭 때문에 한쪽만 뒤집는 실수가 났다.
    opts = {"model": args.model, "effort": args.effort, "max_chars": args.max_chars,
            "no_tools": True, "cwd": None, "allow_tools": False, "sandbox": False,
            "proc_cwd": None, "web": False, "max_turns": None, "deadline_sec": None, "slot_wait_sec": None,
        "mcp": None, "mcp_config_path": None}

    tmp = None
    opts["rate_retry"] = max(0, args.rate_retry)
    opts["allow_mcp"] = list(args.allow_mcp or [])
    if opts["allow_mcp"] and "codex" in picked:
        print(f"  🔓 codex MCP 를 이 호출에만 연다: {', '.join(opts['allow_mcp'])}"
              + (" — ⚠️ 화면·브라우저 조작은 **사용자 Chrome·메일에 닿는다**(261019 키 유출 경로)"
                 if any(x in ("cua_repl", "node_repl", "computer-use") for x in opts["allow_mcp"]) else ""))
    opts["web"] = bool(args.web)
    opts["expect_files"] = list(args.expect_file or [])
    # 🔴 2.46.0(261211 team-infra 승인) — 웹 레인(`--web` 의 agy·grok): 시도당 600초 · 총 `--deadline` 필수.
    #   웹 조사는 「느리지만 수렴」과 「비수렴 루프」를 밖에서 못 가른다 — 마감 없이 걸면 한도만 태운다(261114 audit 제안 2).
    if args.web and not getattr(args, "no_web_guard", False):
        _wv = [v for v in picked if v in WEB_LANE_VENDORS]
        if _wv or getattr(args, "tier", None):   # --tier 는 실행 중 대체로 grok·agy 가 될 수 있다(리뷰 D2)
            if not getattr(args, "deadline", None):
                p.error(f"--web 으로 {'·'.join(_wv) or '--tier 대체 후보(grok·agy 포함)'} 을 부르려면 --deadline 초를 줘야 한다(웹 레인 기본 안전선, 2.46.0). "
                        f"예: --deadline 900. 마감 없이 걸어야 하면 --no-web-guard.")
            opts["web_cap_sec"] = WEB_LANE_CAP_SEC
    opts["write_mode"] = mode
    opts["grok_subagents"] = args.grok_subagents
    if getattr(args, "mcp", None):
        opts["mcp"] = args.mcp
        env = {}
        for it in getattr(args, "mcp_env", []) or []:
            if "=" not in it:
                p.error(f"--mcp-env 는 K=V 형식이다: {it}")
            k, val = it.split("=", 1)
            env[k] = val
        if env:
            opts["mcp_env"] = env
        if mode == "readonly":
            # ⚠️ readonly 는 빈 폴더에서 돌지만 쪽지를 쓸 수는 있다(그 폴더는 임시다).
            #    다만 도구를 쓰려면 권한이 필요하므로 알린다.
            print("  ℹ️ MCP 는 도구 사용이므로 --write-mode isolated 를 권한다")
        blocked = [v for v in picked if v == "agy" or v in vendors.MCP_NEEDS_INSTALL]
        if blocked:
            p.error(f"--mcp 를 {', '.join(blocked)} 에 줄 수 없다 — 전역 MCP 설치·등록이 필요한 벤더는 fanout 에서 거절한다. "
                    f"src/mcp/README.md 참조")
        if "agy" in picked:
            # ⚠️ 조용히 전역을 건드리지 않는다 — 무엇을 빌리고 언제 돌려주는지 알린다.
            print(f"  ⚠️ agy 는 MCP 를 전역으로 등록한다 — `{vendors.AGY_MCP_NAME}` 을 "
                  f"빌렸다가 호출이 끝나면 되돌린다(스키마 캐시 포함)")
    if getattr(args, "caller", None) or True:
        global _CALLER
        _CALLER = caller_id(getattr(args, "caller", None))

    if getattr(args, "allow_bash", None):
        opts["allow_bash"] = args.allow_bash

    if getattr(args, "deadline", None):
        opts["deadline_sec"] = args.deadline
    if getattr(args, "slot_wait", None):
        opts["slot_wait_sec"] = args.slot_wait
    if getattr(args, "retry_timeouts", False):
        opts["retry_timeouts"] = True
    if getattr(args, "level", None) is not None or getattr(args, "rank", None) is not None:
        _lv = str(args.level).strip() if args.level is not None else None
        if _lv is not None:
            try:
                _n = int(_lv)
            except ValueError:
                p.error(f"--level 은 정수다(+4~−5): {args.level!r}")
            if not -5 <= _n <= 4:
                p.error(f"--level 은 +4~−5 사이다: {args.level}")
            _lv = f"{_n:+d}" if _n else "0"
        if args.rank is not None and not 1 <= args.rank <= 5:
            p.error(f"--rank 는 1~5 다: {args.rank}")
        opts["ladder"] = {"level": _lv, "rank": args.rank}
    if getattr(args, "stage", None):
        opts["stage"] = args.stage
    if getattr(args, "no_ladder", None):
        opts["no_ladder"] = args.no_ladder.strip()[:200]
    if getattr(args, "pass_env", None):
        opts["pass_env"] = list(args.pass_env)
        print(f"  🔑 --pass-env: {', '.join(args.pass_env)} 는 하위 에이전트에 넘긴다(값은 기록하지 않는다)")
    if "mimo" in picked:
        # 🔴 261005 사용자 결정 — mbp 에서는 mimo 를 쓰지 않는다(<주소> 261005_002). 기기 이름으로 막는다.
        import fnmatch as _fn
        _host = platform.node()
        _blocked = (cfg["vendors"].get("mimo") or {}).get("blocked_hosts") or []
        if any(_fn.fnmatch(_host, b) for b in _blocked):
            p.error(f"mimo 는 이 기기({_host})에서 쓰지 않는다 — 사용자 결정(261005: mbp 금지 · mba 허용). "
                    f"사다리에서 뽑혔으면 **다음 번호**로 가라(캐논 MODEL_CHOICE §5-0). 근거: config/limits.json vendors.mimo")
    if getattr(args, "sandbox_outer", None):
        _ook, _owhy = vendors.outer_sandbox_probe(args.sandbox_outer)
        if not _ook:
            p.error(f"--sandbox-outer 거부 — {_owhy}. codex 샌드박스를 끄려면 바깥 봉쇄가 실측돼야 한다")
        opts["outer_sandbox"] = True
        print(f"  🧱 바깥 샌드박스 의존 — codex 자체 샌드박스 끔(danger-full-access) · 확인: {_owhy}")
        _not_codex = [v for v in picked if v != "codex"]
        if _not_codex:
            print(f"  ℹ️ --sandbox-outer 는 codex 만 바꾼다 — {', '.join(_not_codex)} 는 그대로")
    if getattr(args, "allow_net", False):
        opts["net"] = True
        if "codex" in picked and opts.get("outer_sandbox"):
            print("  🌐 codex 네트워크 카나리 건너뜀 — 바깥 샌드박스 의존(안쪽 샌드박스 없음)")
        elif "codex" in picked:
            # 🔴 261112 — 플래그를 줬다 ≠ 열렸다. 호출 전에 실제로 열리는지 한 번 본다(토큰 0).
            #    막혀 있으면 「성공」으로 끝나지 않고 여기서 멈춘다(이전: network:true 인데 DNS 실패).
            _nok, _nwhy = vendors.codex_net_probe()
            if not _nok:
                p.error(f"codex --allow-net 이 실제로는 안 열린다 — {_nwhy}. "
                        f"이 상태로 부르면 가짜 성공이 나온다. 📖 docs/REFERENCE.md §「샌드박스 네트워크」")
            print(f"  🌐 codex 네트워크 카나리 통과: {_nwhy}")
        _already = [v for v in picked if vendors.NETWORK_DEFAULT.get(v)]
        if _already:
            # ⚠️ 조용히 삼키지 않는다 — 켠 줄 아는 것과 원래 켜져 있던 것은 다르다.
            print(f"  ℹ️ --allow-net: {', '.join(_already)} 는 **원래 열려 있다** — 이 플래그가 켠 것이 아니다")
    if getattr(args, "timeout", None):
        # ⚠️ 조용히 바꾸지 않는다 — 설정 정본과 다른 값으로 돈다는 사실을 알린다.
        print(f"  ⏱ --timeout {args.timeout}초 (설정값 {cfg['run_limits']['timeout_sec']}초를 덮어쓴다)")
        cfg["run_limits"]["timeout_sec"] = args.timeout
        cfg["run_limits"]["timeout_by_model"] = {}   # 덮어쓸 땐 모델별 상향도 함께 끈다
    if args.max_turns:
        opts["max_turns"] = args.max_turns
        ignored = [v for v in picked if not vendors.TURN_SUPPORT.get(v)]
        if ignored:
            # ⚠️ 조용히 삼키지 않는다 — 호출자는 상한이 걸린 줄 안다.
            print(f"  ⚠️ --max-turns 는 grok 전용이다 — 무시된 벤더: {', '.join(ignored)}")

    if mode == "isolated":
        # 볼트 경로를 넘기지 않는다. 빈 폴더라 의도치 않은 지침 파일도 안 읽힌다.
        tmp = make_run_dir("fanout_ws_")
        opts["cwd"] = tmp
        opts["proc_cwd"] = tmp
        opts["no_tools"] = False    # 격리 폴더에서 도구를 쓰라고 준 모드다
        opts["allow_tools"] = True  # 파일을 쓰라고 준 모드이므로 권한 우회가 이 모드의 정의에 든다
        opts["isolated_root"] = tmp  # 벤더마다 tmp/<벤더> (261113)
        print(f"격리 작업 디렉터리: {tmp}/<벤더> (볼트 경로는 넘기지 않았다)")

    elif mode == "readonly-project":
        # 자료를 사본으로 주고 도구를 살린다. 원본은 안 바뀐다.
        if not args.project_dir:
            p.error("--write-mode readonly-project 에는 --project-dir 이 필요하다")
        pd = pathlib.Path(args.project_dir).resolve()
        if not pd.is_dir():
            p.error(f"--project-dir 이 디렉터리가 아니다: {pd}")
        # 🟢 **260902 — 사본을 안 뜬다.** 넷 다 「읽기만」을 강제할 수단이 생겼다:
        #   `agy`   : `--mode plan` (파일 도구까지 막는다 — 카나리로 볼트까지 확인)
        #   `claude`: 기본이 읽기다(`Bash` 는 `--allow-bash` 로만, 쓰기 도구는 이 모드에서 안 준다)
        #   `codex` : `-s read-only` 진짜 샌드박스
        #   `grok`  : `--sandbox workspace` (`--cwd` 밖 차단)
        # 사본 방식은 **439 MB 프로젝트에서 거절**로 막혔다(260902 콜드스타트에서 agy 가 시작도 못 함).
        # 원본을 그대로 읽히면 크기 제한이 사라진다.
        opts["cwd"] = str(pd)
        opts["proc_cwd"] = str(pd)
        opts["no_tools"] = False      # 읽으라고 준 모드다 — 도구를 묶으면 못 읽는다
        opts["allow_tools"] = True
        opts["plan_only"] = True      # agy: --mode plan
        opts["read_only"] = True      # codex: -s read-only
        opts["sandbox"] = True        # grok: --sandbox read-only
        print(f"읽기 전용 프로젝트: {pd} — **원본을 그대로 읽힌다**(사본 없음)"
              + "")
        print(f"  ℹ️ 쓰기는 벤더별 수단으로 막는다 — agy `--mode plan` · codex `-s read-only` · "
              f"grok `--sandbox read-only`(필요시 커널 격리와 `--sandbox off`) · claude 는 쓰기 도구를 안 준다")

    elif mode == "project":
        # ⚠️ 260821 신설. 사용자 지시: "하위 에이전트의 쓰기를 우리가 맡는 프로젝트
        # 디렉터리 안으로 한정하고 그 밖은 읽기만."
        if not args.project_dir:
            p.error("--write-mode project 에는 --project-dir 이 필요하다")
        pd = pathlib.Path(args.project_dir).resolve()
        if not pd.is_dir():
            p.error(f"--project-dir 이 디렉터리가 아니다: {pd}")
        opts["cwd"] = str(pd)
        opts["proc_cwd"] = str(pd)
        opts["no_tools"] = False
        opts["allow_tools"] = True
        opts["sandbox"] = True      # 벤더 샌드박스를 켠다. 수단 없는 벤더는 build_command 가 거절한다
        blocked = [v for v in picked if vendors.SANDBOX_SUPPORT.get(v) is None]
        if blocked:
            p.error(f"{', '.join(blocked)} 는 쓰기 봉쇄 수단이 없어 project 모드로 못 부른다 "
                    f"(벤더에 그런 플래그가 없다). 봉쇄가 필요하면 벤더를 바꾸고, "
                    f"꼭 필요하면 readonly 로 부른다.")
        print(f"프로젝트 모드: {pd} 안에서만 쓴다 (그 밖은 읽기)")
        _wn = worktree_gitdir_note(pd)
        if _wn:
            print(f"  ⚠️ {_wn}")

    else:
        # ⚠️ **readonly 가 쓰기를 막지 못하고 있었다**(260821 실측 — <주소> 신고).
        # `cwd` 를 안 넘겼을 뿐 하위 프로세스는 **호출자의 폴더를 그대로 물려받았고**,
        # 도구를 가진 에이전트가 거기에 파일을 썼다. 남의 프로젝트에 파일 3개가 생겨
        # 하루 넘게 아무도 몰랐다. 이름이 약속하는 것과 강제력이 달랐다 —
        # `--tools ""` 무효와 같은 부류다.
        # 고침: 빈 임시 폴더에서 돌린다. 쓸 곳이 없으니 쓸 것도 없다.
        tmp = make_run_dir("fanout_ro_")
        opts["proc_cwd"] = tmp

    # ⚠️ `--model` 은 **모든 벤더에 공통 적용된다.** 둘 이상을 부르면서 모델을 명시하면
    # 한 벤더의 모델명이 다른 벤더로 넘어간다 — 260821 실측에서 codex 가 오케스트레이터로
    # 이 함정을 밟았다(`--vendor agy,grok --model gemini-3.7-flash` → grok 에도 그 이름이
    # 갔다). 조용히 틀린 모델을 부르느니 여기서 막는다. 벤더마다 다른 모델이 필요하면
    # 벤더별로 따로 부르거나, config 의 call_defaults 를 쓴다.
    # 🔴 호출을 쓰기 전에 모델 이름을 대조한다 — 오타 하나에 타임아웃을 태우지 않는다.
    if args.model and not args.allow_unlisted_model:
        for _v in picked:
            _why = check_model(_v, args.model)
            if _why:
                p.error(_why)
    elif args.model and args.allow_unlisted_model:
        # ⚠️ **조용히 풀지 않는다.** 무엇을 껐는지 산출·로그에 남는다.
        print(f"  ⚠️ --allow-unlisted-model: 화이트리스트 대조를 껐다 ({args.model}) — "
              f"**확인용이다.** 되면 config/models.json 에 등재하라")

    # 🆕 261206 — 같은 구성이 방금 CLI 에게 **선택 자체를 거절**당했으면 호출을 쓰기 전에 막는다(228회 반복 사고).
    if not args.retry_rejected and not getattr(args, "tier", None):   # --tier 는 seats.select 가 칸마다 거른다(리뷰 D1)
        for _v in picked:
            if not isinstance(_v, str):
                continue
            _dm, _de = call_defaults(cfg, _v)
            _rm = args.model or _dm
            _re = None if args.effort == EFFORT_NONE else (args.effort if args.effort is not None else _de)
            _rj = reject_recall(_v, _rm, _re)
            if _rj:
                p.error(_rj)

    # 🪜 261113 사용자 지시 — 사다리 밖이거나 하위 순위(4번 이하) 칸을 부르면 **무조건** 시작에 경고하고 정독 링크를 준다.
    #    (막지는 않는다. `--tier` 자리 지정은 이미 사다리에서 뽑은 칸이라 대상이 아니다.)
    if not getattr(args, "tier", None):
        import seats as _seats
        for _v in picked:
            if not isinstance(_v, str):
                continue
            _dm, _de = call_defaults(cfg, _v)
            _m = args.model or _dm
            _e = None if args.effort == EFFORT_NONE else (args.effort if args.effort is not None else _de)
            _lw = _seats.ladder_warning(_v, _m, _e)
            if _lw:
                print(f"  {_lw}")

    if args.model and len(picked) > 1:
        p.error(f"--model 은 벤더 하나에만 쓴다 (지금 {len(picked)}개: {', '.join(picked)}). "
                f"모델이 벤더마다 다르므로 한 값을 여럿에 넘기면 틀린 모델을 부른다. "
                f"벤더별로 나눠 부르거나 --model 을 빼고 config/limits.json 의 "
                f"call_defaults 를 쓴다.")

    _TIPS_ACTIVE, _TIP_SHOWN = True, False
    offer_tip({"vendors": picked, "prompt": prompt, "mcp": args.mcp, "web": args.web,
               "mode": mode, "out_missing": not args.out,
               "label_only": (args.level is not None or args.rank is not None) and not args.model and not args.tier})
    # 🔴 261113 맹검 실험 — 「시킨 결과가 실제로 생겼나」를 도구가 확인한다(사람이 매번 열어 보던 것).
    _work_dir = opts.get("cwd") or opts.get("proc_cwd")
    _head_before = None
    if args.expect_commit:
        if mode != "project":
            p.error("--expect-commit 은 --write-mode project --project-dir <저장소> 에서만 뜻이 있다")
        if worktree_gitdir_note(_work_dir):
            p.error("--expect-commit 거절: project-dir 이 git 워크트리라 샌드박스가 커밋을 막는다(벤더 공통 · codex 는 "
                    "쓰기 폴더의 .git 을 잠근다). 호출 뒤 직접 `git -C <워크트리> commit` 하거나 본 저장소를 project-dir 로 준다.")
        _head_before = _git_head(_work_dir)
        if _head_before is None:
            p.error(f"--expect-commit: {_work_dir} 는 git 저장소가 아니다")
    if args.expect_file and mode in ("readonly", "readonly-project"):
        p.error(f"--expect-file 거절: --write-mode {mode} 는 파일을 못 쓴다. 쓰게 하려면 isolated(임시 폴더) 또는 "
                f"project(--project-dir 안)를 준다.")
    if mode in ("isolated", "project") and not args.expect_file and not args.expect_commit and not _ckpt:
        # 🆕 261114 audit 요청 ① — 막지는 않는다(질문만 하는 호출도 있다). 「못 썼다」도 성공으로 끝날 수 있음을 알린다.
        print(f"  ⚠️ 쓰기 모드({mode})인데 --expect-file 이 없다 — 파일을 못 써도 성공(exit 0)으로 끝난다. "
              f"파일을 시키면 --expect-file <이름> 을 준다.", file=sys.stderr, flush=True)
    if args.smoke:
        # 🆕 261114 audit 요청 ④ — 같은 조합으로 아주 작은 호출 1건을 먼저 건다. 실패하면 본 호출을 안 건다.
        print("  🧪 --smoke: 같은 조합으로 시험 호출 1건 먼저", file=sys.stderr, flush=True)
        _sm, _ = run("Reply with exactly: OK. Do not use tools or write files.", seat_list or picked,
                     {**opts, "_smoke": True, "deadline_sec": min(int(opts.get("deadline_sec") or 300), 300)},
                     cfg, verify=False, retries=0)
        # 🆕 261206 desk 통지 — 시험 호출도 토큰·금액을 쓴다(claude 는 CLI 시스템 프롬프트 ~45K 캐시 읽기).
        #    예전엔 `annotate_cost`(= 대장 길목)를 안 지나 「쓴 양」이 과소 집계됐다. 대장에 `smoke: true` 로 남긴다.
        try:
            _pr_sm = load_pricing()
        except Exception:
            _pr_sm = {"vendors": {}}
        for _r in _sm:
            _r["smoke"] = True
        annotate_cost(_sm, _pr_sm)
        _bad = [r for r in _sm if r.get("error") or "OK" not in (r.get("text") or "")]
        for r in _sm:
            print(f"  🧪 {r['vendor']}: " + ("실패 — " + str(r.get("error") or "OK 가 안 왔다")[:200] if r in _bad else "통과"),
                  file=sys.stderr, flush=True)
        if _bad:
            print("  ⛔ 시험 호출 실패 — 본 호출을 걸지 않는다.", file=sys.stderr, flush=True)
            return 1
    retries = 0 if args.no_retry else args.retries
    results, budget = run(prompt, seat_list or picked, opts, cfg,
                          verify=not args.no_verify, retries=retries)
    # 🔴 260922 `<주소>` — **원자료 저장이 비용 계산 뒤에 있었다.** 단가표 읽기가
    # `PermissionError`(iCloud 접근 끊김)로 죽자 벤더 응답·summary·대장이 **전부** 사라졌다 —
    # 벤더는 일을 끝냈고(파일 8개가 남았다) 요금도 나갔는데 우리 기록만 0건이었다.
    # ⇒ 단가표를 못 읽어도 **죽지 않는다**(빈 표로 간주 → 「미제공」으로 기록되고 사유를 남긴다).
    try:
        _pricing = load_pricing()
    except Exception as _pe:
        print(f"  ⚠️ 단가표를 못 읽었다({type(_pe).__name__}: {_pe}) — 금액 없이 기록한다. "
              f"**원자료와 대장은 그대로 남긴다.**")
        _pricing = {"vendors": {}}
    annotate_cost(results, _pricing)
    if args.x_search:                                    # 🆕 261225 결과의 X 링크를 공개 API 로 대조해 본문 끝에 붙인다
        import guards as _gx2
        for _r in results:
            _xl = _gx2.x_verify(_r.get("text") or "")
            if _xl:
                _r["text"] = (_r.get("text") or "") + "\n\n## X 링크 대조(fxtwitter)\n" + "\n".join(_xl) + "\n"
                for _l in _xl:
                    if _l.startswith("⚠"):
                        print("  " + _l)
    try:
        import guards as _g2
        for _ln in _g2.failure_help(results):
            print(_ln)
        if _g2.sandbox_failure(results) and not os.environ.get("FANOUT_IN_SPOOL") and not args.via_spool and _spool.daemon_alive():
            print("  🔁 샌드박스가 막아 죽었다 — 대행 창구로 다시 맡긴다")   # 261222 감지가 빗나가도 되돌린다
            return _spool.client_run(args, _prompt0, given=given)
        _h403 = _g2.codex_403_hint(results)
        if _h403:
            print("  " + _h403)
        _sh = _g2.sandbox_codex_hint(results)
        if _sh:
            print("  " + _sh)
        for _r in results:
            if _r.get("error"):
                _ids = _g2.record_failure(args.caller, _r.get("vendor"), str(_r["error"]), phash=prompt_hash(_prompt0))
                if _ids:
                    print(f"  🧭 사례 {','.join(map(str, _ids))} — 12/29부터 오늘 같은 증상으로 다시 부르려면 대응을 따른 뒤 `--ack-fix {','.join(map(str, _ids))}` 를 붙여라.")
    except Exception:
        pass
    report(results, budget, skipped, args.out)

    if tmp:
        left = list(pathlib.Path(tmp).iterdir())
        print(f"격리 폴더 잔여 파일 {len(left)}개 — 볼트 반영은 사람이 판단한다: {tmp}")

    offer_tip({"vendors": picked, "tier": args.tier})
    def _dir_of(r):
        return str(pathlib.Path(tmp) / r["vendor"]) if (mode == "isolated" and tmp) else _work_dir
    if mode == "isolated" and tmp and args.out:
        # 🔴 261113 맹검 2차 — isolated 산출이 임시 폴더에만 남아 --out 에서 못 찾았다. --out/files/<벤더>/ 로 복사한다.
        for r in results:
            _src = pathlib.Path(_dir_of(r))
            if _src.is_dir() and any(_src.iterdir()):
                _dst = pathlib.Path(args.out) / "files" / r["vendor"]
                shutil.copytree(_src, _dst, dirs_exist_ok=True)
                print(f"  📁 {r['vendor']} 가 쓴 파일 → {_dst}")
    if _ckpt:
        _cps = _g.checkpoint_paths(args.out, picked, mode, _work_dir if mode != "isolated" else None)
        if _cps:
            for _cp in _cps:
                print(f"  📝 중간 기록: {_cp}" + (" — 끊겼으면 이 기록을 다음 프롬프트에 붙여 이어서 하라" if any(r.get("error") for r in results) else ""))
        else:
            print("  📝 중간 기록 파일이 없다 — 벤더가 기록을 안 남겼다(일이 짧았거나 규칙을 안 따랐다).")
    _no_commit = args.expect_commit and _git_head(_work_dir) == _head_before
    _any_fail = False
    for r in results:
        _miss = _missing_expected(_dir_of(r), args.expect_file)
        if _miss or _no_commit:
            _why = "; ".join(([f"기대 파일 없음: {', '.join(_miss)}"] if _miss else []) +
                             (["기대 커밋 없음(HEAD 그대로)"] if _no_commit else []))
            print(f"  🔴 {r['vendor']}: 기대 산출 검증 실패 — {_why} (폴더 {_dir_of(r)}). 벤더 답이 「했다」여도 **실패로 끝낸다.**")
            if not r.get("error"):
                r["error"] = f"기대 산출 검증 실패 — {_why}"
            _any_fail = True
        elif args.expect_file or args.expect_commit:
            _where = (f" — 임시 폴더 {_dir_of(r)}" + (f" (복사본: {args.out}/files/{r['vendor']})" if args.out else
                      " — 🔴 --out 을 안 줘서 임시 폴더에만 있다") if mode == "isolated" else f" — {_dir_of(r)}")
            print(f"  ✅ {r['vendor']}: 기대 산출 확인 — " +
                  ", ".join((args.expect_file or []) + (["커밋"] if args.expect_commit else [])) + _where)
    if mode == "project" and worktree_gitdir_note(_work_dir) and not args.expect_commit:
        # 🔴 261113 맹검 2차 — 워크트리에서 「고치고 커밋」을 시키면 파일만 바뀌고 커밋은 안 되는데 끝 줄이 성공처럼 보였다.
        _dirty = subprocess.run(["git", "-C", str(_work_dir), "status", "--porcelain"],
                                capture_output=True, text=True).stdout.strip()
        if _dirty:
            print(f"  🔴 커밋 안 됨 — git 워크트리라 하위 에이전트는 커밋을 못 한다. 바뀐 파일 {len(_dirty.splitlines())}개가 "
                  f"커밋 없이 남아 있다. 직접: git -C {_work_dir} commit -am \"…\"")
            for r in results:
                if not r.get("error"):
                    r["verdict"] = "커밋 안 됨(워크트리)"
    for r in results:
        _dq = r.get("quota_delta_pp")
        if _dq:
            print(f"  📉 {r['vendor']} 할당 변화(호출 앞→뒤, 다른 세션 몫 포함): " +
                  " · ".join(f"{k} {v if isinstance(v, str) else f'-{v}%p' if v > 0 else f'+{-v}%p' if v < 0 else '0%p'}" for k, v in _dq.items()))
    if args.web:
        # 🟢 261114 — grok·agy 웹 조사가 **실제로 페이지를 열었는지** 스트림의 도구 호출로 보인다(summary.json `web_trace`).
        for r in results:
            if "web_trace" not in r or r.get("error"):
                continue
            _wt = r["web_trace"]
            if _wt:
                _ok = sum(1 for w in _wt if w.get("ok"))
                print(f"  🌐 {r['vendor']}: 웹 도구 {len(_wt)}건(성공 {_ok}) — " +
                      " · ".join(f"{w['tool']}:{w['arg'][:60]}" for w in _wt[:4]) + (" …" if len(_wt) > 4 else ""))
            else:
                print(f"  ⚠️ {r['vendor']}: 웹 도구 호출 0건 — 답이 웹이 아니라 모델 기억에서 나왔다")
                r["verdict"] = r.get("verdict") or "웹 조사 안 함"
    warnings = list(_LOG_COUNTS.get("_warnings", []))
    exit_code = 0 if any(not r.get("error") for r in results) else 1
    if args.out:
        try:
            finish_records(args.out, results, warnings, exit_code)
        except (OSError, ValueError, TypeError) as exc:
            builtins.print(f"  ⚠️ 완료 기록 실패({type(exc).__name__}) — 종료 코드는 그대로", file=sys.stderr)
    summary = notice_summary(_LOG_COUNTS)
    _TIPS_ACTIVE = False
    _LOG_COUNTS = None
    if summary:
        print(summary)
    return exit_code


def cli_main():
    """검증 실패도 완료 기록을 남긴다. 조회·자체시험 경로는 건드리지 않는다."""
    global _EXIT_WRITTEN, _OUT_DIR, _PARSED
    _EXIT_WRITTEN, _OUT_DIR, _PARSED = False, None, False
    argv = sys.argv[1:]
    code = 1
    try:
        code = main()
        return code
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        raise
    finally:
        out = _OUT_DIR
        if not _PARSED and code == 2:
            for i, arg in enumerate(argv):
                name, sep, value = arg.partition("=")
                if name.startswith("--") and len(name) > 2 and "--out".startswith(name):
                    if sep:
                        out = value
                    elif i + 1 < len(argv) and not argv[i + 1].startswith("-"):
                        out = argv[i + 1]
        if out and not _EXIT_WRITTEN:
            try:
                target = pathlib.Path(out)
                target.mkdir(parents=True, exist_ok=True)
                warnings = (_LOG_COUNTS or {}).get("_warnings", [])
                record = {"exit_code": code, "failed_vendors": [], "suspect": [], "warnings_count": len(warnings)}
                atomic_json(target / "exit.json", record)
            except (OSError, ValueError, TypeError):
                pass


if __name__ == "__main__":
    if not ({"--verbose", "--self-test", "--help", "-h"} & set(sys.argv[1:])) and os.environ.get("FANOUT_VERBOSE") != "1":
        import guards as _gq
        _qo, _qe = _gq.QuietOut(sys.stdout), _gq.QuietOut(sys.stderr)
        sys.stdout, sys.stderr = _qo, _qe
        try:
            _rc = cli_main()
        finally:
            sys.stdout.flush(); sys.stderr.flush()
            sys.stdout, sys.stderr = _qo._in, _qe._in
        if _qo.dropped + _qe.dropped:
            print(f"(늘 같은 안내 {_qo.dropped + _qe.dropped}줄은 접었다 — 전부 보려면 --verbose)")
        sys.exit(_rc)
    sys.exit(cli_main())
