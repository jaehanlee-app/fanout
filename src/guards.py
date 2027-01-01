#!/usr/bin/env python3
"""도구가 규칙을 지키게 한다 — 「문서를 읽어라」 대신 부를 때 확인한다(사용자 261220 · <주소> 지시).

사람이 README·사다리표·실패 사례를 안 읽어도 fanout 이 막거나 알려 준다. 여섯 가지:
  1 ladder_gate     사다리 자리(--level/--rank/--tier) 없으면 거부 — `--no-ladder "사유"` 면 통과. 시행일 전에는 경고만.
  2 write_conflict  파일을 쓰라는 호출이 readonly 모드면 시작 전에 멈춘다
  3 long_call       max/xhigh + 큰 프롬프트면 「나눠 부르라」, 잔량 30% 아래면 `--confirm-long` 요구
  4 account_line    시작 줄에 벤더 로그인 방식·잔량을 항상 찍는다(이메일·토큰은 안 찍는다)
  5 match_failure   실패하면 README 「뭔가 이상할 때」 표에서 같은 증상 줄을 찾아 대응을 바로 낸다
  6 stage_check     `--stage research|write|critic|defense` — 집필이 아닌 단계에 파일 쓰기를 얹지 못하게
외부 호출 없음(4 의 `codex login status` 만 로컬 명령). 판정은 전부 순수 함수라 시험이 쉽다.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import re
import types

HERE = pathlib.Path(__file__).resolve().parent
STAGES = ("research", "write", "critic", "defense")
DEFAULT_ENFORCE_FROM = "2026-12-22"      # 거부 시행일 — 이 날 0시부터. 그 전엔 경고(남은 일수 표시). limits.json `guards.ladder_enforce_from`
LONG_PROMPT_CHARS = 20000
LOW_REMAINING = 0.30


def _limits() -> dict:
    try:
        return json.loads((HERE.parent / "config" / "limits.json").read_text(encoding="utf-8")).get("guards", {}) or {}
    except Exception:
        return {}


# 1 ───────────────────────────────────────────────────────────────────────────
def ladder_gate(args, today: datetime.date | None = None, limits: dict | None = None):
    """(상태, 메시지). 상태: ok | warn | reject."""
    if getattr(args, "tier", None) or getattr(args, "level", None) is not None or getattr(args, "rank", None) is not None:
        return "ok", None
    if (getattr(args, "no_ladder", None) or "").strip():
        return "ok", None
    lim = _limits() if limits is None else limits
    start = datetime.date.fromisoformat(lim.get("ladder_enforce_from") or DEFAULT_ENFORCE_FROM)
    today = today or datetime.date.today()
    how = ("어느 칸으로 부른 것인지 `--level -1 --rank 2` 처럼 붙여라(사다리표 `Code/d260810_multivendor_audit_harness/generated/LADDER.md`). "
           "사다리 밖 호출이면 `--no-ladder \"사유 한 줄\"`.")
    if today >= start:
        return "reject", f"사다리 자리(--level/--rank/--tier)가 없다 — 대장에서 레벨을 가를 수 없어 거부한다. {how}"
    left = (start - today).days
    return "warn", f"사다리 자리(--level/--rank)를 안 줬다 — {left}일 뒤({start.isoformat()})부터 **거부**한다. {how}"


def log_reject(kind: str, caller: str | None) -> None:
    """거부된 호출은 대장에 안 남는다(시작 전에 멈춘다) — 따로 한 줄 남겨 「누가 아직 걸리나」를 센다."""
    try:
        path = pathlib.Path.home() / ".brain_runs" / "guard_rejects.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                                 "kind": kind, "caller": caller}, ensure_ascii=False) + "\n")
    except Exception:
        pass


# 2 ───────────────────────────────────────────────────────────────────────────
_NEG = re.compile(r"하지 ?마|말고|말라|금지|않는다|않도록|안 ?써|쓰지|저장하지|만들지|read-?only|읽기 ?전용")
_WRITE = re.compile(
    r"(저장하라|저장해라|저장해 ?줘|저장할 것|파일로 ?(써|저장|만들|작성)|파일을 ?(만들어|써서|써 ?줘|써라|작성해|작성하라|만드시)|\S+\.(md|json|txt|csv|py|html)\s*(로|에|을|를)\s*(써|저장|만들|작성)"
    r"|write (it |the \w+ )?(to|into) |save (it |the \w+ )?(to|as|into) |create (a )?file)", re.I)


def write_conflict(prompt: str, mode: str | None, expect_files=()) -> str | None:
    """쓰기를 시키는데 읽기 전용 모드면 사유 문장. 아니면 None."""
    if not (mode or "").startswith("readonly"):
        return None
    right = "isolated(쓰기 가능한 격리 폴더 — 결과는 `<out>/files/<벤더>/`) 또는 project(+`--project-dir`)"
    if expect_files:
        return f"`--expect-file` 로 파일을 만들라는데 모드가 {mode} 다 — 쓰지 못하고 끝난다. {right} 로 부르라."
    for line in (prompt or "").splitlines():
        m = _WRITE.search(line)
        if m and not _NEG.search(line):
            return (f"프롬프트가 파일을 쓰라고 한다(「{line.strip()[:60]}」) 그런데 모드가 {mode} 다 — 못 쓰고 성공(exit 0)처럼 끝난다. "
                    f"{right} 로 부르라(읽기만 시키는 문장이면 「하지 마라」를 붙여라).")
    return None


# 3 ───────────────────────────────────────────────────────────────────────────
def long_call(prompt: str, effort: str | None, quota_rows_by_vendor: dict, confirmed: bool = False):
    """(상태, 메시지, 잔량줄). 상태: ok | warn | reject."""
    lines = []
    low = None
    for v, rows in (quota_rows_by_vendor or {}).items():
        for r in rows or []:
            rem = r.get("remaining")
            if rem is None:
                continue
            lines.append(f"{v}·{r.get('window')} 남음 {rem*100:.0f}%")
            low = rem if low is None else min(low, rem)
    big = len(prompt or "") >= LONG_PROMPT_CHARS and (effort or "").lower() in ("xhigh", "max")
    if not big:
        return "ok", None, lines
    msg = (f"큰 프롬프트({len(prompt):,}자)를 {effort} 로 한 번에 부른다 — 한 호출이 한도를 크게 깎고 중간에 끊기기 쉽다. "
           "과업을 나눠 부르라(단계별·파일별).")
    if low is not None and low < LOW_REMAINING and not confirmed:
        return "reject", msg + f" 게다가 잔량 최저 {low*100:.0f}% (<30%) — 그래도 부르려면 `--confirm-long`.", lines
    return "warn", msg, lines


# 4 ───────────────────────────────────────────────────────────────────────────
def account_line(vendors, quota_rows_by_vendor: dict, login_kind: dict | None = None) -> str:
    """벤더별 로그인 방식(이메일·토큰 없음)과 가장 빠듯한 잔량 한 줄."""
    parts = []
    for v in vendors:
        rows = [r for r in (quota_rows_by_vendor or {}).get(v) or [] if r.get("remaining") is not None]
        rem = f"남음 {min(r['remaining'] for r in rows)*100:.0f}%" if rows else "잔량 모름"
        kind = (login_kind or {}).get(v)
        parts.append(f"{v}={kind + ' · ' if kind else ''}{rem}")
    return "🧾 이 기기 계정·잔량: " + " | ".join(parts)


def codex_login_kind(binary: str | None) -> str | None:
    """`codex login status` 의 첫 줄(예: 「Logged in using ChatGPT」). 이메일이 붙어 있으면 지운다."""
    if not binary:
        return None
    import subprocess
    try:
        import os, vendors
        env = dict(os.environ)
        _h = vendors._sandbox_codex_home("codex", env)       # 샌드박스면 쓸 수 있는 CODEX_HOME 그림자(없으면 None)
        if _h:
            env["CODEX_HOME"] = _h
        _r = subprocess.run([binary, "login", "status"], capture_output=True, text=True, timeout=8, env=env)
        out = [l for l in ((_r.stdout or "") + "\n" + (_r.stderr or "")).strip().splitlines() if "logged in" in l.lower() or "not logged" in l.lower()]
    except Exception:
        return None
    if not out:
        return None
    return re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<이메일 가림>", out[0])[:60]


# 5 ───────────────────────────────────────────────────────────────────────────
def load_trouble_table(readme: pathlib.Path | None = None) -> list:
    """README 「🚨 뭔가 이상할 때」 표 → [{symptom, cause, todo, dont, keys}]. keys = 증상 칸의 백틱 토큰(8자 이상)."""
    readme = readme or HERE.parent / "README.md"
    try:
        text = readme.read_text(encoding="utf-8")
    except Exception:
        return []
    i = text.find("## 🚨 뭔가 이상할 때")
    if i < 0:
        return []
    j = text.find("\n## ", i + 5)
    rows = []
    for ln in text[i:j if j > 0 else None].splitlines():
        if not ln.startswith("|") or ln.startswith("|---") or ln.startswith("| 증상"):
            continue
        c = [x.strip() for x in ln.strip().strip("|").split(" | ")]
        if len(c) < 3:
            continue
        if len(c) == 3:                      # 새 표(261220): 증상 | 할 일 | 하지 말 것
            c = [c[0], "", c[1], c[2]]
        keys = [k for k in re.findall(r"`([^`]{8,})`", c[0])]
        keys += re.findall(r"[\"“'「]([^\"”'」]{10,})[\"”'」]", c[0])
        rows.append({"symptom": c[0], "cause": c[1], "todo": c[2], "dont": c[3], "keys": keys})
    return rows


def match_failure(error_text: str, table: list, limit: int = 2) -> list:
    """오류 문장에 증상 칸의 열쇠 토큰이 들어 있으면 그 줄. 점수 = 맞은 토큰 수."""
    text = (error_text or "")
    scored = []
    for r in table:
        hit = sum(1 for k in r["keys"] if k in text)
        if hit:
            scored.append((hit, r))
    scored.sort(key=lambda x: -x[0])
    return [r for _, r in scored[:limit]]


def failure_help(results, table=None) -> list[str]:
    """실패한 결과마다 맞는 표 줄의 대응을 출력용 문장으로."""
    table = load_trouble_table() if table is None else table
    out, seen = [], set()
    for r in results:
        err = r.get("error")
        if not err:
            continue
        for m in match_failure(str(err), table):
            key = (r.get("vendor"), m["symptom"])
            if key in seen:
                continue
            seen.add(key)
            out.append(f"  🧭 {r.get('vendor')} 실패 — README 「뭔가 이상할 때」와 같은 증상이다:\n"
                       + (f"     원인: {m['cause'][:200]}\n" if m['cause'] else "")
                       + f"     ✅ 할 것: {m['todo'][:240]}\n     🔴 하지 마라: {m['dont'][:160]}")
    return out


# 6 ───────────────────────────────────────────────────────────────────────────
def stage_check(stage: str | None, expect_files=(), mode: str | None = None) -> str | None:
    if stage is None:
        return None
    if stage not in STAGES:
        return f"--stage 는 {'|'.join(STAGES)} 중 하나다: {stage!r}"
    if stage != "write" and expect_files:
        return (f"--stage {stage} 인데 `--expect-file` 로 파일을 만들라 한다 — 집필은 `--stage write` 로 따로 부르라"
                "(조사·비판·변호 호출에 집필을 얹으면 단계가 섞여 대장에서 못 가른다).")
    return None


# 7 ───────────────────────────────────────────────────────────────────────────
# (등급, 레벨 이름, 열쇠말) — 위에서부터 먼저 맞는 것. 사다리 레벨은 generated/LADDER.md, 등급은 desk_tiers.tsv 가 정본이고
# 여기는 「할 일 → 등급」 거친 번역일 뿐이다(애매하면 B3). 직원이 표를 안 읽게 하려는 것이라 맞추기보다 안전한 쪽(싼 쪽 아닌 B3)을 기본으로 둔다.
# 261229 — 일반 과업은 비용 등급(B?)이 아니라 **레벨**(generated/LADDER.md)로 고른다(월렛 사고: B5 로 걸었더니 Opus 가 잡혔다). 둘째 값 = 레벨.
_PLAN_KINDS = [
    (3,  "난제",       r"난제|설계 ?(검토|판단)|아키텍처|최종 ?판단|어려운"),
    (2,  "확정·검증",  r"확정|검증|적대|반박|비판|감사|발행 ?판정|판정|재현|오류 ?찾"),
    (-3, "조사·대조",  r"조사|수집|정독|대조|비교|찾아|검색|훑|읽고 ?정리"),
    (-5, "기계 변환",  r"변환|포맷|형식 ?맞|추출|분류|라벨|번역|치환|정리해 ?줘|목록화"),
]
# 270102 — Gemini 를 먼저 권할 일(종류별 정규식). 비판·변호 단계에는 쓰지 않는다. 그림·화면 읽기는 fanout 이 이미지를 못 넘겨 잴 수 없어 뺐다.
_GEMINI_KINDS = [("번역·다듬기", r"번역|다듬|윤문|교정|문장 ?(정리|손)"), ("분류·형식", r"분류|형식 ?맞|포맷|라벨|표로 ?바꿔|JSON ?(으로|변환)"),
                 ("초안", r"초안|여러 ?안|시안|제목 ?안"), ("정리", r"요약|긴 ?자료|읽고 ?(정리|요약)|정리해")]


def _plan_prefer():
    try:
        return json.loads((HERE.parent / "config" / "limits.json").read_text(encoding="utf-8")).get("plan_prefer") or {}
    except Exception:
        return {}


def gemini_first(task: str, lvl: int, stage: str):
    """(종류, 사다리 번호) 또는 None — 켜져 있고(plan_prefer.enabled), 그 종류가 허용됐고, 그 레벨 사다리에 Gemini 후보가 있을 때만."""
    pp = _plan_prefer()
    if not pp.get("enabled") or stage in ("critic", "defense"):
        return None
    kind = next((k for k, pat in _GEMINI_KINDS if re.search(pat, task or "")), None)
    if not kind or not (pp.get("gemini_kinds") or {}).get(kind) or lvl in ((pp.get("off_levels") or {}).get(kind) or []):
        return None
    try:
        import seats
        for r in seats.ladder_seats(lvl):
            if "gemini" in r["cell"].lower():
                return kind, r["seat"]
    except Exception:
        return None
    return None


def grok_reserve_note(vendors, x_or_web: bool, reason: str = "") -> str | None:
    """직접 grok 을 고른 호출에 한 줄 — 막지 않는다. X·최신 웹 검색이면 조용히 둔다."""
    if "grok" not in (vendors or []) or not _plan_prefer().get("grok_note", True):
        return None
    if x_or_web or re.search(r"X\(트위터\)|x_signal|X 검색|X 흐름|웹 ?검색|최신", reason or ""):
        return None
    return "ℹ️ grok 은 X 검색·최신 웹 검색용으로 아낀다(주간 한도를 거의 다 쓴 창이 있었다) — 요약·정리·분류는 다른 벤더가 낫다. 막지는 않는다."


_STAGES = [("critic", r"비판|반박|감사|검토|적대|오류"), ("defense", r"변호|반론|옹호"),
           ("write", r"쓰|작성|집필|저장|만들|초안|보고서|리포트"), ("research", r"조사|수집|찾|정독|대조|비교|검색")]


def in_staff_sandbox() -> bool:
    """직원(codex 샌드박스) 안인가 — 대장 폴더를 못 쓰면 그렇다고 본다."""
    import os, tempfile
    if os.environ.get("CODEX_SANDBOX") or os.environ.get("CODEX_SANDBOX_NETWORK_DISABLED"):
        return True            # 261222 — codex 가 샌드박스 안 명령에 박는 표지(대장 폴더를 쓸 수 있어도 샌드박스다)
    d = pathlib.Path(os.environ.get("BRAIN_RUN_BASE") or (pathlib.Path.home() / ".brain_runs"))
    try:
        d.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=str(d)):
            return False
    except Exception:
        return True


def codex_403_hint(results, count=None):
    """codex 웹소켓 403(`unexpected status 403 Forbidden … wss://chatgpt.com/backend-api/codex`)이면 원인 후보를 알려 준다 — 로그인·쿼터가 아니라
    벤더 쪽 간헐 거부다(261225 실측: 한 줄 호출 8회 중 4회 실패, 로그인·한도·상태 페이지는 정상, 기능 플래그·샌드박스·노력 옵션은 무관). 동시 호출이 많은 시각에 더 잦았으나 확증은 아니다."""
    hit = any(r.get("vendor") == "codex" and "403 Forbidden" in " ".join(str(r.get(k) or "") for k in ("error", "text", "stderr")) for r in results or [])
    if not hit:
        return None
    if count is None:
        try:
            import subprocess
            count = len(subprocess.run(["pgrep", "-f", "codex exec"], capture_output=True, text=True, timeout=10).stdout.split())
        except Exception:
            count = None
    n = f" 지금 이 기기에 `codex exec` 가 {count}개 떠 있다." if count is not None else ""
    return ("🧭 codex 403 Forbidden(웹소켓) — 로그인·쿼터 문제가 아니다(`codex login status` 정상 · 한도 남음)." + n +
            " 벤더 쪽 간헐 거부다 — 기다리면 풀리고 재시도가 일부를 살린다. 로그인을 다시 하지 않는다.")


def sandbox_failure(results) -> bool:
    """샌드박스가 막아 codex·claude 가 죽은 증상인가(감지가 빗나가도 대행 창구로 되돌리는 근거)."""
    for r in results or []:
        txt = " ".join(str(r.get(k) or "") for k in ("error", "text", "stderr"))
        if r.get("vendor") == "codex" and ("workspace routing discovery failed" in txt or "failed to refresh available models" in txt):
            return True
        if r.get("vendor") == "claude" and "Not logged in" in txt:
            return True
        if r.get("vendor") == "agy" and in_staff_sandbox() and any(k in txt.lower() for k in ("operation not permitted", "sandbox could not be applied", "could not create path aliases", "refusing to start with its protections")):
            return True        # 270102 직원 샌드박스 안 agy 는 샌드박스 중첩이 거절돼 0초에 죽는다 → 대행 창구로 되돌린다
    return False


def sandbox_codex_hint(results) -> str | None:
    """직원 안에서 codex 가 연결 오류로 죽으면 mimo 로 부르라고 알려 준다(원인: 직원 샌드박스가 codex 의 연결을 막는다)."""
    if not in_staff_sandbox():
        return None
    for r in results or []:
        txt = " ".join(str(r.get(k) or "") for k in ("error", "text", "stderr"))
        if r.get("vendor") == "codex" and ("workspace routing discovery failed" in txt or "failed to refresh available models" in txt):
            return ("🧭 직원 샌드박스 안에서는 codex 가 연결을 못 한다 — 되풀이하지 말고 mimo 로 부른다: "
                    "--vendor mimo --model mimo-v2.6-flash --no-ladder \"직원 샌드박스\"")
    return None


def load_routes() -> list:
    """config/routes.json 의 기능별 첫 후보(없거나 깨지면 빈 목록)."""
    try:
        import json
        d = json.loads((pathlib.Path(__file__).resolve().parents[1] / "config" / "routes.json").read_text(encoding="utf-8"))
        return [r for r in d.get("routes", []) if r.get("pattern") and r.get("vendor") and r.get("model")]
    except Exception:
        return []


def match_route(task: str):
    for r in load_routes():
        if re.search(r["pattern"], task or ""):
            return r
    return None


def route_cmd(r: dict, caller: str | None, fanout_path: str) -> str:
    c = [f"python3 {fanout_path} --vendor {r['vendor']} --model {r['model']}"]
    if r.get("effort"):
        c.append(f"--effort {r['effort']}")
    c.append(f"--stage {r['stage']} --write-mode {r['mode']}")
    if r.get("web"):
        c.append("--web --deadline 900")
    if r["stage"] == "write":
        c.append("--expect-file out.md")
    c.append(f'--no-ladder "기능 칸: {r["label"]}"')
    c.append(f"--caller {caller or '<내 주소>'} --prompt-file prompt.md")
    return " ".join(c)


def plan(task: str, caller: str | None = None, fanout_path: str = "src/fanout.py", ticket: str | None = None) -> str:
    """할 일 한 줄 → 복붙할 명령 + 왜 그렇게 골랐는지 한 줄씩(실행 안 함). 규칙 문서를 읽지 않아도 되게 한다."""
    t = task or ""
    lvl, kind = 0, "판단·집필(기본)"
    for lv_, nm, pat in _PLAN_KINDS:
        if re.search(pat, t):
            lvl, kind = lv_, nm
            break
    lvs = f"{lvl:+d}" if lvl else "0"
    stage = next((st for st, pat in _STAGES if re.search(pat, t)), "research")
    writes = stage == "write" or write_conflict(t, "readonly") is not None
    if writes:
        stage = "write"
    mode = "isolated" if writes else "readonly"
    _rt = match_route(t)
    if _rt and _rt.get("owners") and (caller or "") not in _rt["owners"]:
        # 270102 — Grok 주간 한도는 검색 전담 자리가 나눠 쓴다: X 검색은 명령 대신 맡는 자리를 먼저 알려 준다(직접 부르는 것은 막지 않는다)
        return (f"이 일은 직접 Grok 으로 부르지 말고 **맡는 자리에 부탁**하라 — {_rt['delegate']}.\n"
                f"  · 「{_rt['label']}」 는 Grok 주간 한도를 쓴다(한 창에 100% 를 쓴 적이 있다). 검색 전담 자리({', '.join(_rt['owners'])}) 가 나눠 쓴다.\n"
                "  · 그래도 직접 불러야 하면(막지 않는다) 이 명령을 쓰되 사유 문구를 바꾸지 마라:\n    "
                + route_cmd(_rt, caller, fanout_path).replace(" --", " \\\n    --"))
    if _rt:
        return ("복붙할 명령(실행 안 함):\n  " + route_cmd(_rt, caller, fanout_path).replace(" --", " \\\n    --") + "\n\n"
                f"  · 기능 칸 「{_rt['label']}」 — {_rt['vendor']} {_rt['model']}. 상태: {_rt['status']}.\n"
                f"  · {_rt.get('note') or ''}\n"
                "  · 사다리 칸이 아니라 기능으로 고른 칸이라 `--no-ladder` 를 붙였다. 일의 난이도가 크면 `--level L` 로 따로 부른다(`generated/LADDER.md`).\n"
                "  · 분량 — prompt.md 가 2만자를 넘으면 나눠 부른다.")
    _gf = gemini_first(t, lvl, stage)
    if _gf:
        cmd = [f"python3 {fanout_path} --vendor agy --level {lvs} --rank {_gf[1]} --stage {stage} --write-mode {mode}"]
    else:
        cmd = [f"python3 {fanout_path} --vendor codex --level {lvs} --stage {stage} --write-mode {mode}"]
    if writes:
        cmd.append("--expect-file out.md")
    cmd.append(f"--caller {caller or '<내 주소>'} --prompt-file prompt.md")
    why = [f"레벨 {lvs} — 할 일을 「{kind}」 로 읽었다(애매하면 0). 코덱스 위주로 그 레벨의 코덱스 첫 칸을 도구가 채운다(모델·노력). 다른 벤더나 번호는 `--vendor`·`--rank` 로 — `generated/LADDER.md` 가 정본이다. `--tier B?` 는 데스크 채점 전용이라 쓰지 않는다.",
           f"단계 {stage} — 대장에 남는다. 조사·비판·변호에 집필을 얹지 말고 집필은 따로 부른다.",
           f"모드 {mode} — " + ("파일을 쓰므로 격리 폴더에 쓰고 `--expect-file` 로 확인한다(결과는 `<out>/files/<벤더>/`)." if writes else "읽기만 하므로 readonly(파일을 만들라고 시키지 마라)."),
           "분량 — prompt.md 가 2만자를 넘으면 나눠 부른다(넘기면 도구가 경고한다)."]
    if _gf:
        why.append(f"Gemini 를 먼저 권한다 — 「{_gf[0]}」 종류이고 레벨 {lvs} 사다리 {_gf[1]}번 칸이 Gemini 다(team-infra 270102 · 종류별 합격률은 reports/gemini_eval_*.json). 비판·감사 자리에는 다른 벤더를 하나 이상 남겨라.")
    if in_staff_sandbox():
        why.append("직원 샌드박스 안이다 — codex 는 연결이 막혀 실패한다. 이 일은 mimo 로 부른다(--vendor mimo --model mimo-v2.6-flash --no-ladder \"직원 샌드박스\").")
    return "복붙할 명령(실행 안 함):\n  " + " \\\n    ".join(cmd) + "\n\n" + "\n".join("  · " + w for w in why)


# 10───────────────────────────────────────────────────────────────────────────
# 261221 team-infra — `--vendor codex,agy,grok --level=+2` 로 불렀더니 세 벤더 모두 설정 기본값(terra medium·hydrogen low·grok-4.6 low)으로 돌았다.
# 레벨은 라벨뿐인데 경고가 **끝에** 나와 돈·시간을 쓴 뒤였다 → 시작 전에 멈춘다.
def _level_cells(level) -> list:
    """일반 과업 사다리(`ladder.tsv` = LADDER.md 와 같은 회차)에서 그 레벨의 1~5번 칸. 못 읽으면 빈 목록."""
    try:
        import seats
        return [f"{r['seat']}번 {r['cell']}" for r in seats.ladder_seats(level)]
    except Exception:
        return []


def label_only(level, rank, model, tier, vendor_arg) -> str | None:
    """`--level`·`--rank` 만 주고 칸(`--tier`) 도 모델(`--model`)도 안 줬는데 벤더를 직접 지정했으면 사유 문장."""
    if level is None and rank is None:
        return None
    if model or tier or not (vendor_arg or "").strip() or (vendor_arg or "").strip() == "all":
        return None
    cells = _level_cells(level) if level is not None else []
    tail = f" 레벨 {level} 의 칸: {' · '.join(cells)}." if cells else ""
    return (f"`--level`·`--rank` 는 라벨뿐이다 — `--vendor {vendor_arg}` 만 주면 모델·노력이 설정 기본값으로 돌아 사다리 칸과 달라진다(돈·시간이 그 뒤에 든다). "
            f"벤더를 하나만 주고 `--level`(+`--rank`) 를 주면 칸의 모델·노력을 도구가 채운다 — 여러 벤더면 벤더마다 `--model`·`--effort` 를 칸 그대로 줘라. "
            f"(`--tier B?` 는 데스크 비용 등급 전용이다 — 일반 과업에 쓰지 마라.){tail}")


_READ_VERB = re.compile(r"read_file|읽어|읽고|읽은 ?뒤|열어|파일을 ?(읽|열|확인)|cat |open\(")
_PATH_TOK = re.compile(r"[\w./~-]+\.(md|py|json|jsonl|txt|csv|tsv|ya?ml|html|toml|sh)\b|(?:^|\s)(~|\.{1,2})?/[\w.-]+/[\w./-]+")


def grok_read_conflict(vendors, mode, prompt) -> str | None:
    """grok 읽기 전용(`readonly`)은 파일 접근이 없다 — 프롬프트가 파일을 읽으라 하면 `read_file` 승인 대기로 0자 취소된다(261221 team-infra 실측)."""
    if "grok" not in (vendors or []) or (mode or "") != "readonly":
        return None
    p = prompt or ""
    if _READ_VERB.search(p) and _PATH_TOK.search(p):
        return ("grok 읽기 전용(`--write-mode readonly`)은 파일을 못 읽는다 — 프롬프트가 파일을 읽으라 하면 `read_file` 승인을 기다리다 0자로 취소된다. "
                "파일을 읽히려면 `--write-mode readonly-project --project-dir <폴더>` 로 부르거나, 내용을 프롬프트에 직접 넣어라.")
    return None


# 8 ───────────────────────────────────────────────────────────────────────────
# 정상 호출은 「결과 + 한도 한 줄」만 보이게 — 늘 같은 안내는 접는다. 경고(⚠️)·오류·🧭·🪑·표는 그대로 나온다. `--verbose` 면 전부.
QUIET_PATTERNS = [
    r"^\s*▶ \S+ 시도 1/\d+ ·",                     # 첫 시도 시작 줄(재시도는 보인다)
    r"^\s*ℹ️ codex: 화면·앱 조작 도구",
    r"^\s*ℹ️ codex 페이스:",
    r"^\s*🔒 \S+: 비밀 환경변수 \d+개",
    r"^\s*⏱ 최악 소요",
    r"^\s*⚠️ '추정'은 토큰 x 단가 환산이다",
    r"^격리 폴더 잔여 파일 0개",
    r"^\s*📉 \S+ 할당 변화.*: \S+ 0%p\s*$",
]


class QuietOut:
    """줄 단위로 흔한 안내를 거르는 stdout/stderr 래퍼."""

    def __init__(self, inner, patterns=None):
        self._in, self._buf = inner, ""
        self._pats = [re.compile(p) for p in (patterns or QUIET_PATTERNS)]
        self.dropped = 0

    def write(self, s):
        self._buf += s
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            if any(p.search(line) for p in self._pats):
                self.dropped += 1
            else:
                self._in.write(line + "\n")
        return len(s)

    def flush(self):
        if self._buf:
            self._in.write(self._buf)
            self._buf = ""
        self._in.flush()

    def __getattr__(self, k):
        return getattr(self._in, k)


# 9 ───────────────────────────────────────────────────────────────────────────
# 261220 team-infra — 「읽기에 기대지 말고 강제」: ① --plan 통과표 ② 실패 사례 확인 플래그 ③ 알려진 실패 측정
DEFAULT_PLAN_FROM = "2026-12-22"
TICKET_TTL = 24 * 3600
_TRANSIENT = re.compile(r"429|rate ?limit|timeout|타임아웃|overload|503|502|속도 제한|403 Forbidden|Reconnecting|간헐|connection|접속", re.I)   # 잠깐 뒤 다시 하면 되는 증상 — 확인 플래그를 요구하지 않는다


def _brain_runs() -> pathlib.Path:
    import os
    return pathlib.Path(os.environ.get("BRAIN_RUNS_DIR") or (pathlib.Path.home() / ".brain_runs"))


def issue_ticket(caller, task, tier, stage, fixed=False, base=None) -> str:
    import hashlib, time
    base = base or _brain_runs()
    now = time.time()
    h = hashlib.sha1(f"{caller}|{task}|{tier}|{stage}|{now}".encode("utf-8")).hexdigest()[:8]
    d = base / "plan_tickets"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{h}.json").write_text(json.dumps({"hash": h, "caller": caller, "task": task, "tier": tier, "stage": stage,
                                             "issued": now, "expires": None if fixed else now + TICKET_TTL}, ensure_ascii=False), encoding="utf-8")
    return h


def check_ticket(h, caller, base=None, now=None):
    """(통과, 사유)."""
    import time
    base = base or _brain_runs()
    h = (h or "").strip()[:8]
    f = base / "plan_tickets" / f"{h}.json"
    if not h or not f.exists():
        return False, "통과표가 없거나 틀리다"
    try:
        t = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return False, "통과표를 읽지 못했다"
    if t.get("expires") is not None and (now or time.time()) > t["expires"]:
        return False, "통과표가 24시간이 지났다"
    if t.get("caller") and caller and t["caller"] != caller:
        return False, f"통과표는 {t['caller']} 것이다"
    return True, None


def plan_gate(args, today=None, limits=None, base=None):
    """(상태, 메시지). 상태: ok|warn|reject. 통과표 = --plan-ticket 해시 또는 --plan-file(해시가 든 파일)."""
    import os
    if os.environ.get("FANOUT_SELFTEST") == "1" and base is None:
        return "ok", None
    lim = _limits() if limits is None else limits
    if not lim.get("plan_required_from"):          # 261220 철회 — 기본 꺼짐
        return "ok", None
    h = getattr(args, "plan_ticket", None)
    pf = getattr(args, "plan_file", None)
    if not h and pf:
        try:
            h = pathlib.Path(pf).read_text(encoding="utf-8").strip().split()[0]
        except Exception:
            h = None
    ok, why = check_ticket(h, getattr(args, "caller", None), base)
    if ok:
        return "ok", None
    start = datetime.date.fromisoformat(lim.get("plan_required_from") or DEFAULT_PLAN_FROM)
    today = today or datetime.date.today()
    how = '먼저 `fanout --plan "할 일 한 줄" --caller <내 주소>` 를 돌려 나온 `--plan-ticket <해시>` 를 붙여라(자동 스크립트는 `--plan-fixed` 로 한 번 받아 `--plan-file` 에 고정).'
    if today >= start:
        return "reject", f"{why} — {how}"
    return "warn", f"{why} — {(start - today).days}일 뒤({start.isoformat()})부터 거부한다. {how}"


def _fail_path(base=None):
    return (base or _brain_runs()) / "fail_pending.json"


def record_failure(caller, vendor, error_text, table=None, base=None, today=None, phash=None) -> list:
    """실패 증상이 표의 사례와 맞으면 (그날·호출자) 확인 대기로 적고, 사례 번호를 돌려준다(일시적 증상은 제외)."""
    table = load_trouble_table() if table is None else table
    ids = []
    for i, r in enumerate(table, 1):
        if r["keys"] and any(k in (error_text or "") for k in r["keys"]) and not _TRANSIENT.search(r["symptom"] + " " + (error_text or "")[:200]):
            ids.append(i)
    if not ids or not caller:
        return ids
    path = _fail_path(base)
    day = (today or datetime.date.today()).isoformat()
    try:
        d = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except Exception:
        d = {}
    d = {k: v for k, v in d.items() if k.startswith(day)}
    key = f"{day}|{caller}" + (f"|{phash}" if phash else "")      # 261229 — 그 프롬프트의 재호출만 막는다(병렬 대량 회차의 다른 프롬프트는 안 막는다)
    d[key] = sorted(set(d.get(key, [])) | set(ids))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return ids


def fix_gate(caller, acked, today=None, limits=None, base=None, table=None, phash=None):
    """같은 날 같은 호출자가 알려진 증상으로 실패한 뒤 다시 부르면 `--ack-fix 번호` 를 요구한다. (상태, 메시지)."""
    import os
    if os.environ.get("FANOUT_SELFTEST") == "1" and base is None:
        return "ok", None
    lim = _limits() if limits is None else limits
    today = today or datetime.date.today()
    if today < datetime.date.fromisoformat(lim.get("fix_required_from") or DEFAULT_PLAN_FROM):
        return "ok", None
    path = _fail_path(base)
    try:
        d = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except Exception:
        return "ok", None
    pend = set(d.get(f"{today.isoformat()}|{caller}|{phash}" if phash else f"{today.isoformat()}|{caller}", []))
    left = sorted(pend - set(acked or []))
    if not left:
        return "ok", None
    table = load_trouble_table() if table is None else table
    lines = [f"사례 {i}: {table[i-1]['cause'][:80] or table[i-1]['symptom'][:60]} → ✅ {table[i-1]['todo'][:100]} · 🔴 {table[i-1]['dont'][:60]}" for i in left if 0 < i <= len(table)]
    return "reject", ("오늘 같은 증상으로 이미 실패했다 — 대응을 따랐다는 표시 `--ack-fix " + ",".join(map(str, left)) + "` 없이는 다시 부르지 않는다.\n  " + "\n  ".join(lines))


def known_failures(ledger_path, since: str, table=None):
    """대장에서 실패 호출 수(원문 증상은 대장에 없다 — err_kind 로 센다) + 호출자별 상위 5. 시작 단계 거부는 guard_rejects.jsonl."""
    import collections
    byc, byk, tot = collections.Counter(), collections.Counter(), 0
    with open(ledger_path, "rb") as f:
        f.seek(0, 2); f.seek(max(0, f.tell() - 200_000_000)); f.readline()
        for l in f:
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r["ts"][:10] < since:
                continue
            tot += 1
            if r.get("error"):
                byc[r.get("caller") or "(없음)"] += 1; byk[r.get("err_kind")] += 1
    rj = collections.Counter()
    rp = _brain_runs() / "guard_rejects.jsonl"
    if rp.exists():
        for l in rp.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r["ts"][:10] >= since:
                rj[r.get("caller") or "(없음)"] += 1
    return {"calls": tot, "failed": sum(byc.values()), "by_kind": dict(byk), "top_failed": byc.most_common(5), "start_rejects": sum(rj.values()), "top_rejects": rj.most_common(5)}


# 11 ──────────────────────────────────────────────────────────────────────────
# 🆕 261225 team-infra(사용자) — 「X 직접 검색」 기본 내장. 같은 날 세 팀이 grok 만 X 를 직접 검색한다는 걸 몰라 헤맸다.
X_HEADER = ("[X 직접 검색] 웹 검색 말고 X 검색 도구(x_keyword_search·x_semantic_search)를 써라. "
            "결과 맨 끝에 실제로 쓴 도구 이름을 적어라. 글마다 x.com/<계정>/status/<id> 링크를 달아라.\n\n")
_X_TASK = re.compile(r"(x\.com/|twitter\.com/|트위터|트윗|\bX\s*(를|에서|검색|게시|포스트)|x_keyword_search|\bX\s+post)", re.I)
_X_STATUS = re.compile(r"(?:x|twitter)\.com/([A-Za-z0-9_]{1,30})/status/(\d{5,25})", re.I)


def x_task(prompt: str) -> bool:
    return bool(_X_TASK.search(prompt or ""))


def x_apply(args, prompt: str):
    """`--x` — grok·grok-4.7·--web·기한 600 고정, 머리말 삽입. 사다리 칸을 안 줬으면 기능 칸(x_signal)으로 적는다. 새 프롬프트를 돌려준다."""
    args.vendor = "grok"
    if not getattr(args, "model", None):
        args.model = "grok-4.7"
    args.web = True
    if not getattr(args, "deadline", None):
        args.deadline = 600
    if not (getattr(args, "tier", None) or getattr(args, "level", None) is not None or getattr(args, "rank", None) is not None or (getattr(args, "no_ladder", None) or "").strip()):
        args.no_ladder = "기능 칸: x_signal"
    return prompt if prompt.startswith("[X 직접 검색]") else X_HEADER + prompt


def x_other_vendor_warning(vendors, prompt: str):
    bad = [v for v in vendors if v in ("codex", "claude", "agy")]
    if bad and x_task(prompt):
        return f"X 과제로 보이는데 {','.join(bad)} 는 X 를 직접 검색하지 못한다(로그인 벽·402로 간접 수집만 한다) — X 직접 검색은 grok 만 된다. `--x` 를 써라."
    return None


def x_verify(text: str, fetch=None, limit: int = 40) -> list:
    """결과의 x.com/…/status/<id> 를 fxtwitter 공개 API 로 대조 — 줄 목록(실존·날짜 / ⚠ 확인 실패)."""
    import urllib.request, urllib.error
    ids = list(dict.fromkeys(m.groups() for m in _X_STATUS.finditer(text or "")))[:limit]
    if not ids:
        return []
    def _fetch(user, sid):
        req = urllib.request.Request(f"https://api.fxtwitter.com/{user}/status/{sid}", headers={"User-Agent": "fanout-x-check"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return {"code": e.code}
        except Exception:
            return None
    fetch = fetch or _fetch
    out = []
    for user, sid in ids:
        j = fetch(user, sid)
        tw = (j or {}).get("tweet") if isinstance(j, dict) else None
        if tw:
            out.append(f"✅ x.com/{user}/status/{sid} — 실존 · {tw.get('created_at', '날짜 미상')} · @{(tw.get('author') or {}).get('screen_name', user)}")
        elif isinstance(j, dict) and j.get("code") == 404:
            out.append(f"⚠ 확인 실패 x.com/{user}/status/{sid} — 없는 글(404)이다. ID 를 잘못 적었을 수 있다")
        else:
            out.append(f"⚠ 확인 실패 x.com/{user}/status/{sid} — 대조를 못 했다(네트워크·API)")
    return out


# 10 ──────────────────────────────────────────────────────────────────────────
# 261220 사용자: 「+3 이상은 실패 비용이 어마어마하다 — 중간 기록을 디폴트로」. 레벨 +3 이상(또는 B5~B7 등급)이면 기본으로 켠다. 끄려면 `--no-checkpoint "사유"`.
CHECKPOINT_FILE = "CHECKPOINT.md"
CHECKPOINT_TEXT = (
    "\n\n---\n[진행 기록 규칙 — 반드시 지켜라]\n"
    "이 일은 중간에 끊기면 손실이 크다. 단계(조사·정리·검토 등)가 하나 끝날 때마다 **현재 작업 폴더의 `CHECKPOINT.md`** 에 "
    "한 줄씩 덧붙여라(덮어쓰지 마라): `<시각> · 끝낸 일 · 다음에 할 일 · 아직 모르는 것`. "
    "끝날 때도 마지막 줄에 `완료` 라고 적어라. 이 파일 하나는 쓰도록 허락되어 있다.\n")


def checkpoint_needed(args) -> bool:
    """레벨 +3 이상이거나 등급 B5~B7 이면 참. `--no-checkpoint` 가 있으면 거짓."""
    if (getattr(args, "no_checkpoint", None) or "").strip():
        return False
    try:
        lv = int(str(getattr(args, "level", None)).strip()) if getattr(args, "level", None) is not None else None
    except ValueError:
        lv = None
    if lv is not None and lv >= 3:
        return True
    t = (getattr(args, "tier", None) or "").upper()
    return t in ("B5", "B6", "B7")


def checkpoint_paths(out_dir, vendors, mode, work_dir=None):
    """호출이 끝난 뒤 기록 파일이 있을 만한 경로들(있는 것만)."""
    found = []
    for v in vendors:
        cands = [pathlib.Path(out_dir or "") / "files" / v / CHECKPOINT_FILE] if mode == "isolated" else []
        if work_dir:
            cands.append(pathlib.Path(work_dir) / CHECKPOINT_FILE)
        found += [str(c) for c in cands if c.is_file()]
    return found


def _self_test() -> int:
    from types import SimpleNamespace as NS
    n = 0
    d = datetime.date
    lim = {"ladder_enforce_from": "2026-12-22"}
    assert ladder_gate(NS(tier=None, level=None, rank=None, no_ladder=None), d(2026, 12, 21), lim)[0] == "warn"; n += 1
    assert "2일 뒤" in ladder_gate(NS(tier=None, level=None, rank=None, no_ladder=None), d(2026, 12, 20), lim)[1]; n += 1
    assert ladder_gate(NS(tier=None, level=None, rank=None, no_ladder=None), d(2026, 12, 22), lim)[0] == "reject"; n += 1
    assert ladder_gate(NS(tier=None, level="-1", rank=None, no_ladder=None), d(2027, 1, 1), lim)[0] == "ok"; n += 1
    assert ladder_gate(NS(tier=None, level=None, rank=3, no_ladder=None), d(2027, 1, 1), lim)[0] == "ok"; n += 1
    assert ladder_gate(NS(tier="B4", level=None, rank=None, no_ladder=None), d(2027, 1, 1), lim)[0] == "ok"; n += 1
    assert ladder_gate(NS(tier=None, level=None, rank=None, no_ladder="사다리 밖 일회성 시험"), d(2027, 1, 1), lim)[0] == "ok"; n += 1
    assert ladder_gate(NS(tier=None, level=None, rank=None, no_ladder="  "), d(2027, 1, 1), lim)[0] == "reject"; n += 1
    assert write_conflict("결과를 out.md 로 저장하라", "readonly") and write_conflict("x", "readonly-project", ["a.md"]); n += 1
    assert write_conflict("파일을 만들어라", "readonly") ; n += 1
    assert write_conflict("파일을 쓰게 하려면 isolated 를 쓴다", "readonly") is None; n += 1
    assert write_conflict("읽고 요약만 해라. 파일을 만들지 마라", "readonly") is None; n += 1
    assert write_conflict("결과를 out.md 로 저장하라", "isolated") is None and write_conflict("결과를 out.md 로 저장하라", "project") is None; n += 1
    assert write_conflict("그냥 질문", "readonly") is None; n += 1
    st, _, ln = long_call("x" * 30000, "max", {"codex": [{"window": "weekly", "remaining": 0.2}]})
    assert st == "reject" and ln == ["codex·weekly 남음 20%"]; n += 1
    assert long_call("x" * 30000, "max", {"codex": [{"window": "weekly", "remaining": 0.2}]}, confirmed=True)[0] == "warn"; n += 1
    assert long_call("x" * 30000, "low", {})[0] == "ok" and long_call("짧다", "max", {})[0] == "ok"; n += 1
    assert long_call("x" * 30000, "max", {"codex": [{"window": "weekly", "remaining": 0.7}]})[0] == "warn"; n += 1
    al = account_line(["codex", "grok"], {"codex": [{"remaining": 0.7}, {"remaining": 0.5}], "grok": []}, {"codex": "Logged in using ChatGPT"})
    assert "codex=Logged in using ChatGPT · 남음 50%" in al and "grok=잔량 모름" in al and "@" not in al; n += 1
    tbl = [{"symptom": "`Reading additional input from stdin` 3번 재시도", "cause": "빈 본문", "todo": "버전", "dont": "우회", "keys": ["Reading additional input from stdin"]},
           {"symptom": "x", "cause": "c", "todo": "t", "dont": "d", "keys": ["다른 증상 문구"]}]
    assert match_failure("본문 없음 · stderr: Reading additional input from stdin...", tbl)[0]["cause"] == "빈 본문"; n += 1
    assert not match_failure("전혀 다른 오류", tbl); n += 1
    assert failure_help([{"vendor": "codex", "error": "Reading additional input from stdin"}, {"vendor": "agy", "error": None}], tbl)[0].startswith("  🧭 codex"); n += 1
    real = load_trouble_table()
    assert len(real) >= 5, "README 표를 못 읽었다"; n += 1
    assert stage_check("write", ["a"]) is None and stage_check("critic", ["a"]) and stage_check("bad") and stage_check(None, ["a"]) is None; n += 1
    pl = plan("논문 5편을 조사해서 비교하라", "proj:x")
    assert label_only("2", None, None, None, "codex,agy") and label_only(None, 1, None, None, "codex")
    assert not label_only("2", None, "gpt-6.2-sol", None, "codex") and not label_only("2", None, None, "B2", "codex") and not label_only(None, None, None, None, "codex") and not label_only("2", None, None, None, None); n += 1
    assert grok_read_conflict(["grok"], "readonly", "README.md 파일을 읽고 요약하라") and grok_read_conflict(["grok"], "readonly", "src/x.py 를 read_file 로 열어라")
    assert not grok_read_conflict(["grok"], "readonly-project", "README.md 를 읽고 요약하라") and not grok_read_conflict(["codex"], "readonly", "README.md 를 읽고") and not grok_read_conflict(["grok"], "readonly", "한 줄 요약해 줘"); n += 1
    # 270102 X 검색 위임: 걸릴 말·안 걸릴 말, 맡는 자리 안내, 맡는 자리 호출자에겐 명령
    assert match_route("X에서 반도체 관련 최신 글을 찾는다") and match_route("X에서 반도체 관련 최신 글을 찾는다")["key"] == "x_signal"; n += 1
    for _neg in ("그래프의 X축 눈금을 고쳐 줘", "x값을 대입해 계산", "X에서 Y를 빼면 얼마인가", "NEXT 검색 기능"):
        assert not (match_route(_neg) or {}).get("key") == "x_signal", _neg; n += 1
    _pd = plan("X에서 반도체 관련 최신 글을 찾는다", "<주소>")
    assert "맡는 자리에 부탁" in _pd and "<주소>" in _pd and "<주소>" in _pd and "<주소>" in _pd; n += 1
    assert "맡는 자리" not in plan("X에서 반도체 관련 최신 글을 찾는다", "<주소>") and "--vendor grok" in plan("X에서 반도체 관련 최신 글을 찾는다", "<주소>"); n += 1
    # 270102 Gemini 먼저·grok 아낌
    _lim0 = globals()["_plan_prefer"]
    globals()["_plan_prefer"] = lambda: {"enabled": True, "gemini_kinds": {"번역·다듬기": True, "정리": True, "분류·형식": False, "초안": True}, "grok_note": True}
    try:
        _cmd = plan("이 번역문 문장을 다듬어 줘", "proj:x")
        try:
            import seats as _st
            _has = any("gemini" in r["cell"].lower() for r in _st.ladder_seats(-5))
        except Exception:
            _has = None                                                     # 사다리표를 못 읽는 자리(작업본) — 분기만 본다
        if _has:
            assert "--vendor agy" in _cmd and "Gemini 를 먼저 권한다" in _cmd; n += 1
        else:
            assert "--vendor codex" in _cmd; n += 1
        assert gemini_first("로그를 분류해 줘", -1, "research") is None; n += 1   # 종류 꺼짐
        assert gemini_first("번역해 줘", -1, "critic") is None; n += 1            # 비판 자리엔 안 권한다
        globals()["_plan_prefer"] = lambda: {"enabled": True, "gemini_kinds": {"초안": True}, "off_levels": {"초안": [0]}}
        assert gemini_first("초안을 써 줘", 0, "research") is None; n += 1       # 레벨 0 초안은 실측으로 끔
        assert grok_reserve_note(["grok"], False, "요약") and not grok_reserve_note(["grok"], True, "") and not grok_reserve_note(["grok"], False, "기능 칸: X(트위터) 원문") and not grok_reserve_note(["codex"], False, ""); n += 1
    finally:
        globals()["_plan_prefer"] = _lim0
    globals()["_plan_prefer"] = lambda: {"enabled": False}
    try:
        assert gemini_first("번역해 줘", -1, "research") is None; n += 1
    finally:
        globals()["_plan_prefer"] = _lim0
    _old_in = globals()["in_staff_sandbox"]
    globals()["in_staff_sandbox"] = lambda: True
    try:
        assert sandbox_failure([{"vendor": "agy", "error": "sandbox_apply: Operation not permitted"}]) and not sandbox_failure([{"vendor": "agy", "error": "timeout"}]); n += 1
    finally:
        globals()["in_staff_sandbox"] = _old_in
    assert sandbox_failure([{"vendor": "codex", "error": "failed to refresh available models: Connection failed"}]) and sandbox_failure([{"vendor": "claude", "text": "Not logged in"}]) and not sandbox_failure([{"vendor": "codex", "error": "timeout"}]); n += 1
    _xa = types.SimpleNamespace(vendor="claude", model=None, web=False, deadline=None, tier=None, level=None, rank=None, no_ladder=None)
    assert x_apply(_xa, "찾아라").startswith("[X 직접 검색]") and _xa.vendor == "grok" and _xa.model == "grok-4.7" and _xa.web and _xa.deadline == 600 and _xa.no_ladder == "기능 칸: x_signal"; n += 1
    assert x_task("x.com/foo/status/123456 를 보라") and x_task("트윗을 찾아라") and not x_task("벚꽃 개화 조건"); n += 1
    assert x_other_vendor_warning(["codex"], "X를 검색하라") and not x_other_vendor_warning(["grok"], "X를 검색하라") and not x_other_vendor_warning(["codex"], "요약"); n += 1
    _fx = lambda u, i: {"tweet": {"created_at": "d", "author": {"screen_name": u}}} if i == "1234567" else {"code": 404}
    _xv = x_verify("a x.com/foo/status/1234567 b https://x.com/bar/status/9999999", fetch=_fx)
    assert len(_xv) == 2 and _xv[0].startswith("✅") and _xv[1].startswith("⚠ 확인 실패") and x_verify("없음") == []; n += 1
    assert codex_403_hint([{"vendor": "codex", "error": "Reconnecting... 5/5 (unexpected status 403 Forbidden: Unknown error, url: wss://chatgpt.com/backend-api/codex/responses)"}], count=1646).count("1646") == 1 and codex_403_hint([{"vendor": "codex", "error": "timeout"}], count=1) is None; n += 1
    assert "--vendor agy" in plan("웹 시제품을 만들어 브라우저로 확인", "proj:x") and "--vendor grok" in plan("X 원문 최신 반응 발견", "proj:x"); n += 1
    assert "--level -3" in pl and "--vendor codex" in pl and "--tier" not in pl.split("\n\n")[0] and "--stage research" in pl and "--write-mode readonly" in pl and "--caller proj:x" in pl; n += 1
    pl = plan("결과를 report.md 로 저장하라", None)
    assert "--stage write" in pl and "--write-mode isolated" in pl and "--expect-file" in pl and "<내 주소>" in pl; n += 1
    assert "--level +2" in plan("이 초안을 적대적으로 검증하라") and "--stage critic" in plan("이 초안을 비판하라"); n += 1
    assert "--level 0 " in plan("그냥 알아서") and "--tier" not in plan("그냥 알아서").split("\n\n")[0]; n += 1
    import io
    raw = io.StringIO(); q = QuietOut(raw)
    q.write("  ▶ codex 시도 1/3 · 한 시도 상한 1200초\n  ▶ codex 시도 2/3 · 한 시도 상한 1200초\n  ℹ️ codex 페이스: 사용 1%\n  ⏱ 최악 소요 60분\n  ⚠️ 진짜 경고\ncodex  OK\n  📉 codex 할당 변화(호출 앞→뒤): codex·weekly 0%p\n  📉 codex 할당 변화(호출 앞→뒤): codex·weekly 3%p\n끝줄 개행 없음")
    q.flush()
    out = raw.getvalue()
    assert "시도 2/3" in out and "진짜 경고" in out and "codex  OK" in out and "3%p" in out and "끝줄 개행 없음" in out; n += 1
    assert "시도 1/3" not in out and "페이스" not in out and "최악 소요" not in out and "0%p" not in out and q.dropped == 4; n += 1
    import tempfile
    from types import SimpleNamespace as NS2
    tb = pathlib.Path(tempfile.mkdtemp())
    h = issue_ticket("proj:a", "조사", "B2", "research", base=tb)
    assert check_ticket(h, "proj:a", tb)[0] and not check_ticket(h, "proj:b", tb)[0] and not check_ticket("zzzz", "proj:a", tb)[0]; n += 1
    assert not check_ticket(h, "proj:a", tb, now=1e12)[0]; n += 1
    hf = issue_ticket("proj:a", "x", "B1", "write", fixed=True, base=tb)
    assert check_ticket(hf, "proj:a", tb, now=1e12)[0]; n += 1
    pl = {"plan_required_from": "2026-12-22", "fix_required_from": "2026-12-22"}
    a = NS2(plan_ticket=None, plan_file=None, caller="proj:a")
    assert plan_gate(a, datetime.date(2026, 12, 21), pl, tb)[0] == "warn" and plan_gate(a, datetime.date(2026, 12, 22), pl, tb)[0] == "reject"; n += 1
    assert plan_gate(NS2(plan_ticket=h, plan_file=None, caller="proj:a"), datetime.date(2027, 1, 1), pl, tb)[0] == "ok"; n += 1
    pf = tb / "t.txt"; pf.write_text(hf + "\n")
    assert plan_gate(NS2(plan_ticket=None, plan_file=str(pf), caller="proj:a"), datetime.date(2027, 1, 1), pl, tb)[0] == "ok"; n += 1
    tbl = [{"symptom": "`Reading additional input from stdin` 반복", "cause": "빈 본문", "todo": "버전 확인", "dont": "우회", "keys": ["Reading additional input from stdin"]},
           {"symptom": "`429 Too Many Requests`", "cause": "한도", "todo": "기다려라", "dont": "연타", "keys": ["429 Too Many Requests"]}]
    d0 = datetime.date(2026, 12, 23)
    assert record_failure("proj:a", "codex", "429 Too Many Requests", tbl, tb, d0) == [] ; n += 1
    assert record_failure("proj:a", "codex", "Reading additional input from stdin", tbl, tb, d0) == [1]; n += 1
    assert fix_gate("proj:a", [], d0, pl, tb, tbl)[0] == "reject" and fix_gate("proj:a", [1], d0, pl, tb, tbl)[0] == "ok"; n += 1
    assert record_failure("<주소>", "codex", "Reconnecting... 5/5 (unexpected status 403 Forbidden: Unknown error, url: wss://chatgpt.com/backend-api/codex/responses)", load_trouble_table(), tb, d0) == [], "403 이 일시적 증상이 아니다"; n += 1
    assert record_failure("<주소>", "codex", "Reading additional input from stdin", tbl, tb, d0, phash="aaa") == [1]; n += 1
    assert fix_gate("<주소>", [], d0, pl, tb, tbl, phash="aaa")[0] == "reject" and fix_gate("<주소>", [], d0, pl, tb, tbl, phash="bbb")[0] == "ok", "다른 프롬프트까지 막는다"; n += 1
    assert fix_gate("proj:b", [], d0, pl, tb, tbl)[0] == "ok" and fix_gate("proj:a", [], datetime.date(2026, 12, 21), pl, tb, tbl)[0] == "ok"; n += 1
    assert fix_gate("proj:a", [], datetime.date(2026, 12, 24), pl, tb, tbl)[0] == "ok"; n += 1
    assert plan_gate(NS2(plan_ticket=None, plan_file=None, caller="proj:a"), datetime.date(2027, 1, 1), {"plan_required_from": None}, tb) == ("ok", None); n += 1
    assert checkpoint_needed(NS(level="3", tier=None, no_checkpoint=None)) and checkpoint_needed(NS(level=4, tier=None, no_checkpoint=None)); n += 1
    assert checkpoint_needed(NS(level=None, tier="B5", no_checkpoint=None)) and checkpoint_needed(NS(level=None, tier="B7", no_checkpoint=None)); n += 1
    assert not checkpoint_needed(NS(level="2", tier=None, no_checkpoint=None)) and not checkpoint_needed(NS(level=None, tier="B4", no_checkpoint=None)) and not checkpoint_needed(NS(level=None, tier=None, no_checkpoint=None)); n += 1
    assert not checkpoint_needed(NS(level="3", tier=None, no_checkpoint="짧은 시험")) and checkpoint_needed(NS(level="3", tier=None, no_checkpoint="  ")); n += 1
    assert "CHECKPOINT.md" in CHECKPOINT_TEXT and "덮어쓰지" in CHECKPOINT_TEXT; n += 1
    return n


if __name__ == "__main__":
    print(f"guards 자체 시험 통과 ✅ ({_self_test()}개 단언)")
