#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fanout 대행 창구(spool) — 샌드박스 안 상주 직원이 codex·claude 를 못 부를 때(유닉스 소켓·키체인 차단) 샌드박스 밖 데몬이 대신 부른다. 261221 team-infra.

  직원(샌드박스)                              데몬(launchd · 샌드박스 밖)
  fanout --via-spool … (또는 자동)   ──req/<id>.json──▶  src/spool.py --daemon  ──▶  fanout.py (인자 화이트리스트로만)
  결과 읽어 화면·--out 에 복사        ◀──res/<id>.json──   out/<id>/ 에 산출

안전: 데몬은 `fanout.py` 말고는 아무것도 실행하지 않고(셸 없음), 요청은 **구조화 필드**(자유 인자 아님)이며 모두 검증한다.
쓰기 모드는 readonly·isolated 만, 출력은 spool 폴더 안에서만, 동시 수는 limits.json(run_limits.spool.max_concurrent, 한 caller 는 3까지). 프롬프트는 요청에 **글로 실어** 보내(경로를 믿지 않는다).
쓰는 법: python3 src/spool.py --daemon | --status | --self-test"""
from __future__ import annotations

import json, os, pathlib, re, secrets, shutil, subprocess, sys, threading, time

HERE = pathlib.Path(__file__).resolve().parent
FANOUT = pathlib.Path(os.environ.get("FANOUT_PATH") or HERE / "fanout.py")
MAX_PROMPT = 600_000          # 270101 거시 유로존 판단 입력 495,501자 — 한글 60만 자까지
CONCURRENCY = 2                     # 기본(설정을 못 읽을 때). 실제 값은 config/limits.json 의 spool.max_concurrent (261231: 8)
PER_CALLER = 3                      # 한 직원(caller)이 한꺼번에 차지할 수 있는 자리 수
STALE_SEC = 30                      # 이 안에 하트비트가 있으면 데몬이 산 것으로 본다


def limits() -> tuple[int, int]:
    """(동시 수, caller 당 수) — config/limits.json 의 run_limits.spool 절. 매 순회 다시 읽어 **재시작 없이** 바꿀 수 있다."""
    try:
        c = json.loads((HERE.parent / "config" / "limits.json").read_text(encoding="utf-8")).get("run_limits", {}).get("spool") or {}
        return max(1, int(c.get("max_concurrent", CONCURRENCY))), max(1, int(c.get("per_caller", PER_CALLER)))
    except Exception:
        return CONCURRENCY, PER_CALLER


def spool_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get("FANOUT_SPOOL_DIR") or (pathlib.Path.home() / ".brain_runs" / "fanout_spool"))


# ── 요청 검증 · 인자 만들기 ───────────────────────────────────────────────────
_RE = {
    "vendor": re.compile(r"^(all|(codex|claude|agy|grok|mimo)(,(codex|claude|agy|grok|mimo))*)$"),
    "model": re.compile(r"^[A-Za-z0-9._-]{1,60}$"),
    "effort": re.compile(r"^(low|medium|high|xhigh|max|none)$"),
    "tier": re.compile(r"^B[0-7]$"),
    "seat_mode": re.compile(r"^(deep|light|same)$"),
    "plan_ticket": re.compile(r"^[0-9a-f]{8}$"),          # 통과표 해시 모양만 본다 — 진짜인지는 창구의 fanout.py 가 확인
    "level": re.compile(r"^[+-]?[0-5]$"),
    "stage": re.compile(r"^(research|write|critic|defense)$"),
    "write_mode": re.compile(r"^(readonly|isolated)$"),
    "caller": re.compile(r"^[A-Za-z0-9][A-Za-z0-9:@._-]{0,59}$"),
    "prefer": re.compile(r"^[A-Za-z0-9._ |,-]{1,80}$"),
    "expect_file": re.compile(r"^[A-Za-z0-9._-]{1,80}$"),
}
_INT = {"rank": (1, 5), "deadline": (30, 3600), "seats": (1, 8), "max_chars": (1, 400000),
        "slot_wait": (1, 7200), "timeout": (30, 3600), "retries": (0, 3), "rate_retry": (0, 5), "max_turns": (1, 200)}
_BOOL = ("web", "smoke", "confirm_long", "no_retry", "no_verify", "retry_timeouts", "verbose", "allow_unlisted_model", "x_search")
_TEXT = {"no_ladder": 200, "no_checkpoint": 200}
_FLAG = {"vendor": "--vendor", "model": "--model", "effort": "--effort", "tier": "--tier", "seat_mode": "--seat-mode", "plan_ticket": "--plan-ticket", "level": "--level", "stage": "--stage",
         "write_mode": "--write-mode", "caller": "--caller", "expect_file": "--expect-file", "prefer": "--prefer", "seats": "--seats", "max_chars": "--max-chars", "rank": "--rank", "deadline": "--deadline",
         "no_ladder": "--no-ladder", "no_checkpoint": "--no-checkpoint", "web": "--web", "smoke": "--smoke", "confirm_long": "--confirm-long",
         "slot_wait": "--slot-wait", "timeout": "--timeout", "retries": "--retries", "rate_retry": "--rate-retry", "max_turns": "--max-turns", "no_retry": "--no-retry", "no_verify": "--no-verify", "retry_timeouts": "--retry-timeouts", "verbose": "--verbose",
         "allow_unlisted_model": "--allow-unlisted-model", "x_search": "--x"}

# 261231 — 창구가 **일부러** 받지 않는 옵션과 까닭(조용히 버리지 않고 오류로 알린다). fanout 의 모든 옵션은 _FLAG·_INT·_BOOL·아래 둘 중 하나에 있어야 한다(시험이 대조).
BLOCKED = {"allow_net": "인터넷을 여는 옵션 — 보안 검토 대상", "browser": "브라우저 도구를 여는 옵션", "mcp": "외부 도구(MCP)를 여는 옵션", "mcp_env": "도구에 환경변수를 넘기는 옵션",
           "allow_bash": "셸 실행을 여는 옵션", "allow_mcp": "외부 도구 허용", "project_dir": "볼트 폴더를 쓰기 경계로 여는 옵션", "sandbox_outer": "바깥 샌드박스 의존 표시",
           "pass_env": "비밀 환경변수를 하위 호출에 넘기는 옵션", "no_web_guard": "웹 호출 가드를 푸는 옵션", "grok_subagents": "grok 하위 에이전트 허용",
           "plan": "계획 조회는 창구가 아니라 직접 부른다", "plan_fixed": "계획 조회 전용",
           "expect_commit": "볼트 쓰기 검증용", "ack_fix": "사람이 사례를 읽고 확인해야 하는 옵션", "retry_rejected": "거부 재시도는 부른 쪽에서",
           "quota": "한도 조회는 창구 밖에서", "self_test": "시험은 직접", "version": "버전은 직접"}
CLIENT_LOCAL = ("out", "prompt", "prompt_file", "via_spool", "help", "plan_file")      # 부르는 쪽에서 처리(산출 복사·프롬프트 실어 보내기·통과표 파일→해시)


def validate(req: dict):
    """(오류문 또는 None). req = {"id","prompt","args":{...}}."""
    if not isinstance(req, dict) or not isinstance(req.get("args"), dict):
        return "요청 모양이 아니다(args 없음)"
    if not re.fullmatch(r"[A-Za-z0-9._-]{4,80}", str(req.get("id") or "")):
        return "id 모양이 아니다"
    pr = req.get("prompt")
    if not isinstance(pr, str) or not pr.strip() or len(pr) > MAX_PROMPT:
        return f"prompt 가 없거나 {MAX_PROMPT:,}자를 넘는다"
    a = req["args"]
    for k, v in a.items():
        if k == "expect_file":
            if not isinstance(v, list) or not 1 <= len(v) <= 8 or not all(isinstance(x, str) and _RE["expect_file"].fullmatch(x) for x in v):
                return "expect_file 은 파일 이름(경로 아님) 1~8개 목록이다"
        elif k in _RE:
            if not isinstance(v, str) or not _RE[k].fullmatch(v):
                return f"{k} 값이 허용 모양이 아니다"
        elif k in _INT:
            if not isinstance(v, int) or isinstance(v, bool) or not _INT[k][0] <= v <= _INT[k][1]:
                return f"{k} 는 {_INT[k][0]}~{_INT[k][1]} 정수다"
        elif k in _BOOL:
            if not isinstance(v, bool):
                return f"{k} 는 참·거짓이다"
        elif k in _TEXT:
            if not isinstance(v, str) or len(v) > _TEXT[k] or "\n" in v:
                return f"{k} 는 한 줄 {_TEXT[k]}자 이내다"
        else:
            return f"허용하지 않는 인자: {k}"
    if not (a.get("vendor") or a.get("tier")) or not a.get("caller"):
        return "vendor(또는 tier)·caller 가 필요하다"
    return None


def build_argv(req: dict, prompt_file: pathlib.Path, out: pathlib.Path) -> list:
    argv = [sys.executable, str(FANOUT)]
    for k, v in req["args"].items():
        if k in _BOOL:
            if v:
                argv.append(_FLAG[k])
        elif k == "expect_file":
            for x in v:
                argv += ["--expect-file", x]
        else:
            argv += [_FLAG[k], str(v)]
    argv += ["--prompt-file", str(prompt_file), "--out", str(out)]
    return argv


# ── 데몬 ─────────────────────────────────────────────────────────────────────
def _dirs(base: pathlib.Path):
    d = {n: base / n for n in ("req", "res", "work", "out")}
    for p in d.values():
        p.mkdir(parents=True, exist_ok=True)
    return d


def _write_res(res_dir: pathlib.Path, rid: str, obj: dict) -> None:
    tmp = res_dir / f".{rid}.tmp"
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    tmp.replace(res_dir / f"{rid}.json")


def run_one(base: pathlib.Path, rid: str, req_path: pathlib.Path) -> None:
    d = _dirs(base)
    t0 = time.time()
    try:
        req = json.loads(req_path.read_text(encoding="utf-8"))
    except Exception as e:
        _write_res(d["res"], rid, {"id": rid, "exit_code": 2, "error": f"요청을 못 읽었다: {type(e).__name__}"})
        return
    req.setdefault("id", rid)
    err = validate(req)
    if err or req["id"] != rid:
        _write_res(d["res"], rid, {"id": rid, "exit_code": 2, "error": "거부: " + (err or "id 가 파일 이름과 다르다")})
        return
    wd = d["work"] / rid
    wd.mkdir(parents=True, exist_ok=True)
    pf = wd / "prompt.md"
    pf.write_text(req["prompt"], encoding="utf-8")
    out = d["out"] / rid
    argv = build_argv(req, pf, out)
    timeout = int(req["args"].get("deadline") or 1200) + int(req["args"].get("slot_wait") or 0) + 300
    # 261231 — 자식 fanout 은 **새 세션(start_new_session)** 으로 띄우고 출력은 **파일**로 받는다. 창구(launchd)가 내려가도
    # 자식이 같이 죽지 않고(프로세스 묶음이 다르다), 창구가 죽어 읽는 쪽이 사라져도 파이프가 끊겨 자식이 죽지 않는다.
    # 새 창구는 pid 가 살아 있는 요청을 이어받고, 끝나면 이 파일에서 결과를 모아 쓴다.
    fo, fe = open(wd / "stdout.txt", "w", encoding="utf-8"), open(wd / "stderr.txt", "w", encoding="utf-8")
    proc = subprocess.Popen(argv, stdout=fo, stderr=fe, text=True, cwd=str(HERE.parent), stdin=subprocess.DEVNULL,
                            env={**os.environ, "FANOUT_IN_SPOOL": "1"}, start_new_session=True)
    (wd / "pid").write_text(str(proc.pid), encoding="utf-8")          # 창구가 다시 켜질 때 도는 호출인지 가린다
    fo.close(); fe.close()
    try:
        proc.wait(timeout=timeout)
        code = proc.returncode
        se_extra = ""
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        code, se_extra = 124, "대행 창구 시간 초과"
    so = (wd / "stdout.txt").read_text(encoding="utf-8", errors="replace")
    se = (wd / "stderr.txt").read_text(encoding="utf-8", errors="replace") + se_extra
    _write_res(d["res"], rid, {"id": rid, "exit_code": code, "out": str(out), "stdout": (so or "")[-6000:], "stderr": (se or "")[-3000:],
                               "seconds": round(time.time() - t0, 1), "caller": req["args"].get("caller")})
    try:
        req_path.unlink()
    except OSError:
        pass


def _pid_alive(pid_file: pathlib.Path) -> bool:
    try:
        os.kill(int(pid_file.read_text().strip()), 0)
        return True
    except (OSError, ValueError):
        return False


def recover(d: dict) -> tuple:
    """261231 — 창구를 다시 켤 때 **집어 간 채 끝나지 못한 요청**을 잃지 않는다. 결과(res)가 이미 있으면 치우고,
    하위 호출(pid)이 아직 살아 있으면 그대로 두며(새 창구는 그 자리를 세어 새 요청만 받는다), 죽었으면 req 로 되돌려 다시 돌린다.
    (되돌림 반환, 살아 있는 요청 id 집합)"""
    back, alive = 0, set()
    for c in sorted(d["work"].glob("*.req.json")):
        rid = c.name[: -len(".req.json")]
        if (d["res"] / f"{rid}.json").exists():
            c.unlink(missing_ok=True)
            continue
        if _pid_alive(d["work"] / rid / "pid"):
            alive.add(rid)
            continue
        try:
            c.rename(d["req"] / f"{rid}.json")
            back += 1
        except OSError:
            pass
    return back, alive


def daemon_loop(base: pathlib.Path | None = None, once: bool = False, poll: float = 1.0) -> None:
    base = base or spool_dir()
    d = _dirs(base)
    last_clean = [0.0]
    running = {}                       # rid -> caller
    lock = threading.Lock()
    back, adopted = recover(d)
    for rid in adopted:                # 옛 창구가 띄운 채 아직 도는 호출 — 끝나면 res 가 안 써지므로 여기서 기다렸다 결과를 모아 쓴다
        running[rid] = "(이어받음)"
    if back or adopted:
        print(f"창구 재시작: 되돌린 요청 {back}건 · 이어받은 도는 요청 {len(adopted)}건", flush=True)

    def adopt_watch(rid):
        wd = d["work"] / rid
        while _pid_alive(wd / "pid"):
            time.sleep(2)
        out = d["out"] / rid
        rd = lambda n: (wd / n).read_text(encoding="utf-8", errors="replace") if (wd / n).exists() else ""
        so, se = rd("stdout.txt"), rd("stderr.txt")
        ok = out.exists() and any(out.iterdir())
        _write_res(d["res"], rid, {"id": rid, "exit_code": 0 if ok else 125, "out": str(out), "stdout": so[-6000:],
                                   "stderr": se[-3000:] + ("" if ok else "\n창구가 다시 켜지는 사이 끝난 호출 — 산출이 없다. 다시 걸어라"),
                                   "seconds": None, "caller": None})
        (d["work"] / f"{rid}.req.json").unlink(missing_ok=True)
        with lock:
            running.pop(rid, None)
    for rid in adopted:
        threading.Thread(target=adopt_watch, args=(rid,), daemon=True).start()

    def work(rid, claimed):
        try:
            run_one(base, rid, claimed)
        finally:
            with lock:
                running.pop(rid, None)
    while True:
        (base / "alive").write_text(json.dumps({"pid": os.getpid(), "ts": time.time(), "running": len(running)}), encoding="utf-8")
        cap, per = limits()
        for p in sorted(d["req"].glob("*.json")):
            rid = p.stem
            with lock:
                if rid in running:
                    continue
                if len(running) >= cap:
                    break
            try:
                caller = str((json.loads(p.read_text(encoding="utf-8")).get("args") or {}).get("caller") or "?")
            except Exception:
                caller = "?"                          # 못 읽는 요청은 집어서 run_one 이 거부문을 쓰게 한다
            with lock:
                if sum(1 for c in running.values() if c == caller) >= per:
                    continue                          # 한 직원이 자리를 다 차지하지 않게 — 다음 직원 요청부터 본다
            claimed = d["work"] / f"{rid}.req.json"
            try:
                p.rename(claimed)                     # 원자적으로 집는다
            except OSError:
                continue
            with lock:
                running[rid] = caller
            threading.Thread(target=work, args=(rid, claimed), daemon=True).start()
        if once and not running:
            return
        time.sleep(poll)
        if time.time() - last_clean[0] > 3600:      # 261225 — 옛 판은 `% 600 == 0` 이라 거의 안 돌았다
            last_clean[0] = time.time()
            cleanup_old(d)


def cleanup_old(d: dict, days: int = 3) -> int:
    """res·work·out 의 3일 넘은 항목을 지운다(우리 창구 폴더 안만). 지운 개수."""
    n = 0
    for sub in ("res", "work", "out"):
        for q in d[sub].iterdir():
            try:
                if time.time() - q.stat().st_mtime > days * 86400:
                    shutil.rmtree(q, ignore_errors=True) if q.is_dir() else q.unlink()
                    n += 1
            except OSError:
                pass
    return n


def daemon_alive(base: pathlib.Path | None = None) -> bool:
    try:
        j = json.loads(((base or spool_dir()) / "alive").read_text(encoding="utf-8"))
        return time.time() - float(j["ts"]) < STALE_SEC
    except Exception:
        return False


# ── 클라이언트(직원 쪽) ───────────────────────────────────────────────────────
def request_from_args(args, prompt: str, given=None) -> dict:
    """fanout 의 파싱된 인자 → 요청. 화이트리스트 밖 인자가 있으면 ValueError(그 인자 이름)."""
    a = {}
    if getattr(args, "expect_file", None):
        a["expect_file"] = [str(x) for x in args.expect_file]
    for k in ("vendor", "model", "effort", "tier", "stage", "write_mode", "caller", "no_ladder", "no_checkpoint", "prefer", "seat_mode"):
        v = getattr(args, k, None)
        if v not in (None, ""):
            a[k] = str(v)
    if getattr(args, "level", None) is not None:
        a["level"] = str(args.level)
    # 270101 — 통과표: 부르는 쪽이 --plan-file 을 읽어 **해시만** 꺼내 plan_ticket 으로 보낸다(파일 경로는 보내지 않는다). --plan-ticket 직접 준 것도 같다.
    _h = (getattr(args, "plan_ticket", None) or "").strip()
    _pf = getattr(args, "plan_file", None)
    if not _h and _pf:
        try:
            _h = pathlib.Path(_pf).expanduser().read_text(encoding="utf-8").strip().split()[0]
        except Exception as _e:
            raise ValueError(f"--plan-file 을 읽지 못했다({type(_e).__name__}) — 파일에 통과표 해시 한 줄이 있어야 한다")
    if _h:
        a["plan_ticket"] = _h[:8]
    if not a.get("caller"):      # 직접 호출과 같게: --caller → BRAIN_CALLER → (샌드박스 안에선 추론이 무의미하니) FANOUT_CALLER
        a["caller"] = (os.environ.get("BRAIN_CALLER") or os.environ.get("FANOUT_CALLER") or "").strip()[:59]
        if not a["caller"]:
            del a["caller"]
    for k in _INT:
        v = getattr(args, k, None)
        if given is not None and k not in given:
            continue                                      # 사용자가 안 준 옵션(기본값)은 싣지 않는다 — rate_retry 처럼 기본값이 0 이 아닌 것이 늘 실려 가던 것을 막는다
        if v is not None and (v or (given is not None and k in given)):        # `--retries 0`·`--rate-retry 0` 처럼 0 도 사용자가 준 값이다
            a[k] = int(v)
    for k in _BOOL:
        if getattr(args, k, False) and (given is None or k in given):
            a[k] = True
    # 261231 — 받지 않는 옵션은 **조용히 버리지 않고** 까닭과 함께 오류로 알린다. 사용자가 실제로 준 것(given)만, 없으면 값이 있는 것만 본다.
    for bad, why in BLOCKED.items():
        if (bad in given) if given is not None else getattr(args, bad, None):
            raise ValueError(f"--{bad.replace('_', '-')} ({why})")
    if getattr(args, "prompt_file_extra", None):
        raise ValueError("--prompt-file-extra")
    if a.get("write_mode") in ("project", "readonly-project"):
        raise ValueError("write-mode " + a["write_mode"])
    return {"id": f"{time.strftime('%y%m%d-%H%M%S')}-{secrets.token_hex(3)}", "prompt": prompt, "args": a}


def client_run(args, prompt: str, wait_sec: int | None = None, given=None) -> int:
    base = spool_dir()
    if not daemon_alive(base):
        print("🛑 fanout 대행 창구(데몬)가 안 떠 있다 — 하트비트가 없다. team-infra 에 알려라(launchd com.board-mail.fanout-spool).", file=sys.stderr)
        return 3
    try:
        req = request_from_args(args, prompt, given)
    except ValueError as e:
        print(f"🛑 대행 창구는 `{e}` 를 받지 않는다(readonly·isolated 와 허용 옵션만). 이 호출은 샌드박스 밖에서 직접 불러야 한다.", file=sys.stderr)
        return 2
    err = validate(req)
    if err:
        print(f"🛑 대행 창구 요청이 거부된다: {err}", file=sys.stderr)
        return 2
    d = _dirs(base)
    rid = req["id"]
    tmp = d["req"] / f".{rid}.tmp"
    tmp.write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
    tmp.replace(d["req"] / f"{rid}.json")
    print(f"📮 대행 창구에 맡겼다({rid}) — 샌드박스 밖 데몬이 fanout 을 대신 부른다. 기다린다…", file=sys.stderr)
    limit = wait_sec or (int(req["args"].get("deadline") or 1200) + int(req["args"].get("slot_wait") or 0) + 360)   # 자리 대기분만큼 응답을 더 기다린다
    t0 = time.time()
    resp = d["res"] / f"{rid}.json"
    while time.time() - t0 < limit:
        if resp.exists():
            break
        time.sleep(1.0)
    else:
        print(f"🛑 대행 창구 응답이 {limit}초 안에 안 왔다({rid}). 요청 파일: {d['req']}", file=sys.stderr)
        return 124
    res = json.loads(resp.read_text(encoding="utf-8"))
    if res.get("error"):
        print(f"🛑 {res['error']}", file=sys.stderr)
    if res.get("stdout"):
        print(res["stdout"], end="" if res["stdout"].endswith("\n") else "\n")
    if res.get("stderr"):
        print(res["stderr"], file=sys.stderr, end="" if res["stderr"].endswith("\n") else "\n")
    outdir = getattr(args, "out", None)
    if outdir and res.get("out") and pathlib.Path(res["out"]).is_dir():
        try:
            shutil.copytree(res["out"], outdir, dirs_exist_ok=True)
            print(f"  💾 산출을 `{outdir}` 로 복사했다(원본: {res['out']})")
        except Exception as e:
            print(f"  ⚠️ 산출 복사 실패({type(e).__name__}) — 원본은 {res['out']}", file=sys.stderr)
    return int(res.get("exit_code") or 0)


def wanted(vendors: list, force: bool = False) -> bool:
    """대행이 필요한가 — 강제(`--via-spool`·환경변수)거나 샌드박스 안이면서 codex·claude 를 부를 때."""
    if os.environ.get("FANOUT_IN_SPOOL") == "1":
        return False
    if force or os.environ.get("FANOUT_VIA_SPOOL") == "1":
        return True
    try:
        import guards
        return guards.in_staff_sandbox() and any(v in ("codex", "claude", "agy") for v in vendors)   # 270102 agy(Gemini)도 — 직원 샌드박스 안에선 자체 샌드박스가 겹쳐 「Operation not permitted」로 0초에 죽었다(12/25·12/29·1/1)
    except Exception:
        return False


# ── 자체 시험 ────────────────────────────────────────────────────────────────
def _self_test() -> int:
    import tempfile, types
    n = 0
    ok = {"id": "t-0001", "prompt": "q", "args": {"vendor": "codex", "caller": "proj:x", "effort": "low", "write_mode": "isolated", "deadline": 60, "web": True}}
    assert validate(ok) is None; n += 1
    for bad in ({"args": {"vendor": "codex", "caller": "proj:x", "allow_bash": "x"}}, {"args": {"vendor": "codex; rm", "caller": "proj:x"}},
                {"args": {"vendor": "codex", "caller": "proj:x", "write_mode": "project"}}, {"args": {"vendor": "codex", "caller": "bad name"}},
                {"args": {"vendor": "codex", "caller": "proj:x", "deadline": 99999}}, {"args": {"vendor": "codex", "caller": "proj:x", "model": "a b"}},
                {"args": {"vendor": "codex", "caller": "proj:x", "out": "/etc"}}):
        r = dict(ok); r["args"] = bad["args"]
        assert validate(r), bad; n += 1
    assert validate({**ok, "id": "../x"}) and validate({**ok, "prompt": ""}) and validate({**ok, "prompt": "가" * (MAX_PROMPT + 1)}); n += 1
    assert validate({**ok, "prompt": "가" * MAX_PROMPT}) is None; n += 1       # 60만 자는 통과
    argv = build_argv(ok, pathlib.Path("/p/prompt.md"), pathlib.Path("/o"))
    assert argv[1].endswith("fanout.py") and "--prompt-file" in argv and "--out" in argv and "--web" in argv and argv[argv.index("--deadline") + 1] == "60"; n += 1
    assert not any(a in argv for a in ("--allow-net", "--allow-bash", "--browser")); n += 1
    a = types.SimpleNamespace(vendor="claude", model=None, effort="low", tier=None, stage="research", write_mode="readonly", caller="proj:x", expect_file=[],
                              no_ladder="t", no_checkpoint=None, level=None, rank=None, deadline=None, web=False, smoke=False, confirm_long=False, out=None)
    r = request_from_args(a, "질문"); assert validate(r) is None and r["args"]["vendor"] == "claude"; n += 1
    a2 = types.SimpleNamespace(**{**a.__dict__, "caller": None, "tier": "B1", "seats": 2, "prefer": "x|high", "vendor": "claude"})
    os.environ["BRAIN_CALLER"] = "desk_core"
    try:
        r2 = request_from_args(a2, "q"); assert r2["args"]["caller"] == "desk_core" and r2["args"]["seats"] == 2 and validate(r2) is None; n += 1
    finally:
        os.environ.pop("BRAIN_CALLER", None)
    a.allow_net = True
    try:
        request_from_args(a, "q"); assert False
    except ValueError:
        n += 1
    # 끝에서 끝: 가짜 fanout 으로 데몬 한 바퀴
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        stub = td / "stub.py"
        stub.write_text("import sys,pathlib\na=sys.argv[1:]\no=pathlib.Path(a[a.index('--out')+1]); o.mkdir(parents=True,exist_ok=True)\n"
                        "(o/'agy.txt').write_text(pathlib.Path(a[a.index('--prompt-file')+1]).read_text()+'!')\nprint('STUB-OK')\n", encoding="utf-8")
        global FANOUT
        old = FANOUT
        FANOUT = stub
        os.environ["FANOUT_SPOOL_DIR"] = str(td / "sp")
        try:
            assert not daemon_alive(td / "sp"); n += 1
            d = _dirs(td / "sp")
            rq = {"id": "t-e2e1", "prompt": "안녕", "args": {"vendor": "codex", "caller": "proj:x"}}
            (d["req"] / "t-e2e1.json").write_text(json.dumps(rq), encoding="utf-8")
            (d["req"] / "t-bad1.json").write_text(json.dumps({"id": "t-bad1", "prompt": "x", "args": {"vendor": "codex", "caller": "proj:x", "cmd": "rm"}}), encoding="utf-8")
            daemon_loop(td / "sp", once=True, poll=0.1)
            res = json.loads((d["res"] / "t-e2e1.json").read_text(encoding="utf-8"))
            assert res["exit_code"] == 0 and "STUB-OK" in res["stdout"] and (pathlib.Path(res["out"]) / "agy.txt").read_text() == "안녕!"; n += 1
            assert json.loads((d["res"] / "t-bad1.json").read_text(encoding="utf-8"))["exit_code"] == 2; n += 1
            assert daemon_alive(td / "sp"); n += 1
            # 261231 — 옵션 대조: fanout 의 모든 옵션은 창구가 받거나(_FLAG) · 일부러 막았거나(BLOCKED, 까닭 있음) · 부르는 쪽 몫(CLIENT_LOCAL)이어야 한다 — 조용히 버려지는 것이 없게
            import re as _re
            _src = (HERE / "fanout.py").read_text(encoding="utf-8")
            _dests = set()
            for _m in _re.finditer(r'p\.add_argument\(("--[a-z0-9-]+")(.*?)\n?\s*(?=p\.add_argument|\Z)', _src, _re.S):
                _dm = _re.search(r'dest="([a-z_]+)"', _m.group(2)[:400])
                _dests.add(_dm.group(1) if _dm else _m.group(1).strip('"')[2:].replace("-", "_"))
            _known = set(_FLAG) | set(BLOCKED) | set(CLIENT_LOCAL)
            _missing = sorted(_dests - _known)
            assert not _missing, f"창구가 모르는 fanout 옵션(받을지 막을지 정하고 까닭을 적어라): {_missing}"; n += 1
            assert all(BLOCKED[k] for k in BLOCKED); n += 1
            # 270101 — 데스크 명령 모양(--seat-mode · --plan-file) 통과
            _tf = td / "ticket.txt"; _tf.write_text("abcdef12\n", encoding="utf-8")
            _ns2 = types.SimpleNamespace(**{**a.__dict__, "seat_mode": "light", "plan_file": str(_tf), "plan_ticket": None})
            _r2 = request_from_args(_ns2, "q", given={"seat_mode", "plan_file"})
            assert _r2["args"]["seat_mode"] == "light" and _r2["args"]["plan_ticket"] == "abcdef12" and "plan_file" not in _r2["args"] and validate(_r2) is None; n += 1
            _av2 = build_argv(_r2, pathlib.Path("/p"), pathlib.Path("/o"))
            assert _av2[_av2.index("--seat-mode") + 1] == "light" and _av2[_av2.index("--plan-ticket") + 1] == "abcdef12" and "--plan-file" not in _av2; n += 1
            assert validate({**_r2, "args": {**_r2["args"], "seat_mode": "evil"}}) and validate({**_r2, "args": {**_r2["args"], "plan_ticket": "../../x"}}); n += 1
            _ns2.plan_file = str(td / "nope.txt")
            try:
                request_from_args(_ns2, "q", given={"plan_file"}); assert False
            except ValueError as _e2:
                assert "plan-file" in str(_e2); n += 1
            # 데스크 실행 프로그램들이 실제로 fanout 에 넘기는 옵션(270101 조사) — 창구가 받거나, 일부러 막고 까닭이 있어야 한다
            _desk = ["out","vendor","no_retry","write_mode","caller","tier","seats","effort","model","prefer","plan_file","seat_mode","prompt_file","no_verify","deadline",
                     "web","timeout","rate_retry","rank","level","max_chars","stage","smoke","no_ladder","retries"]
            _nok = [x for x in _desk if x not in _FLAG and x not in CLIENT_LOCAL and x not in BLOCKED]
            assert not _nok, f"데스크가 쓰는 옵션을 창구가 모른다: {_nok}"; n += 1
            assert not [x for x in _desk if x in BLOCKED], "데스크가 쓰는 옵션이 막혀 있다"; n += 1
            # 받지 않는 옵션은 오류로 알리고, 받는 옵션(slot_wait)은 요청에 실어 명령까지 간다
            _ns = types.SimpleNamespace(**{**a.__dict__, "slot_wait": 3600, "timeout": 90, "retries": 0, "pass_env": ["X"]})
            try:
                request_from_args(_ns, "q", given={"pass_env", "slot_wait"}); assert False
            except ValueError as _e:
                assert "pass-env" in str(_e) and "비밀" in str(_e); n += 1
            _ns.pass_env = None
            _ns.rate_retry = 2                                                   # 기본값(안 준 옵션)은 요청에 안 실린다
            _rq = request_from_args(_ns, "q", given={"slot_wait", "timeout", "retries"})
            assert "rate_retry" not in _rq["args"]; n += 1
            assert _rq["args"]["slot_wait"] == 3600 and _rq["args"]["timeout"] == 90 and _rq["args"]["retries"] == 0 and validate(_rq) is None; n += 1
            _av = build_argv(_rq, pathlib.Path("/p"), pathlib.Path("/o"))
            assert _av[_av.index("--slot-wait") + 1] == "3600" and _av[_av.index("--timeout") + 1] == "90" and _av[_av.index("--retries") + 1] == "0"; n += 1
            assert validate({**_rq, "args": {**_rq["args"], "slot_wait": 99999}}) and validate({**_rq, "args": {**_rq["args"], "pass_env": "x"}}); n += 1
            # 261231 — 동시 수·caller 당 상한: 6건을 한꺼번에 넣고(같은 caller 5 + 다른 1), 동시에 도는 최대를 잰다
            assert limits() == (8, 3); n += 1                                    # limits.json 의 spool 절
            slow = td / "slow.py"
            slow.write_text("import sys,pathlib,time\na=sys.argv[1:]\no=pathlib.Path(a[a.index('--out')+1]); o.mkdir(parents=True,exist_ok=True)\n"
                            "p=pathlib.Path('" + str(td) + "/peak'); p.mkdir(exist_ok=True)\nme=p/str(__import__('os').getpid()); me.write_text('1')\n"
                            "time.sleep(1.0)\nn=len(list(p.iterdir()))\n(o/'n.txt').write_text(str(n))\nme.unlink()\n", encoding="utf-8")
            FANOUT = slow
            d3 = _dirs(td / "sp3")
            for i in range(5):
                (d3["req"] / f"t-cap{i}1.json").write_text(json.dumps({"id": f"t-cap{i}1", "prompt": "x", "args": {"vendor": "codex", "caller": "proj:a"}}), encoding="utf-8")
            (d3["req"] / "t-capb01.json").write_text(json.dumps({"id": "t-capb01", "prompt": "x", "args": {"vendor": "codex", "caller": "proj:b"}}), encoding="utf-8")
            daemon_loop(td / "sp3", once=True, poll=0.05)
            peaks = [int((pathlib.Path(json.loads((d3["res"] / f"{r}.json").read_text())["out"]) / "n.txt").read_text()) for r in
                     [f"t-cap{i}1" for i in range(5)] + ["t-capb01"]]
            assert max(peaks) <= 4 and len(peaks) == 6, peaks; n += 1            # proj:a 는 3개까지 + proj:b 1개 = 동시 4 이하, 6건 모두 끝난다
            # 다시 켤 때: 집어 간 채 죽은 요청은 req 로 되돌리고, 결과가 있는 것은 치운다
            d4 = _dirs(td / "sp4")
            (d4["work"] / "t-orph1.req.json").write_text("{}", encoding="utf-8")
            (d4["work"] / "t-done1.req.json").write_text("{}", encoding="utf-8")
            (d4["res"] / "t-done1.json").write_text("{}", encoding="utf-8")
            back, alive = recover(d4)
            assert back == 1 and (d4["req"] / "t-orph1.json").exists() and not (d4["work"] / "t-done1.req.json").exists() and not alive; n += 1
            # 261231 — 창구가 내려가도 도는 호출은 이어받는다: 살아 있는 자식(새 세션)을 두고 새 창구를 켜면 끝난 뒤 파일에서 결과를 모은다
            d5 = _dirs(td / "sp5")
            wd5 = d5["work"] / "t-live1"; wd5.mkdir(parents=True)
            o5 = d5["out"] / "t-live1"
            kid = subprocess.Popen([sys.executable, "-c", "import time,pathlib;time.sleep(1.2);o=pathlib.Path(r'" + str(o5) + "');o.mkdir(parents=True);(o/'a.txt').write_text('x');print('KID-DONE')"],
                                   stdout=open(wd5 / "stdout.txt", "w"), stderr=open(wd5 / "stderr.txt", "w"), start_new_session=True)
            (wd5 / "pid").write_text(str(kid.pid), encoding="utf-8")
            threading.Thread(target=kid.wait, daemon=True).start()        # 시험에서만: 실제로는 옛 창구가 죽어 launchd 가 거둔다(좀비 방지)
            (d5["work"] / "t-live1.req.json").write_text("{}", encoding="utf-8")
            daemon_loop(td / "sp5", once=True, poll=0.1)
            r5 = json.loads((d5["res"] / "t-live1.json").read_text(encoding="utf-8"))
            assert r5["exit_code"] == 0 and "KID-DONE" in r5["stdout"], r5; n += 1
            FANOUT = stub
            # 클라이언트: 데몬 스레드를 띄워 한 번 주고받기
            th = threading.Thread(target=daemon_loop, kwargs={"base": td / "sp", "once": False, "poll": 0.1}, daemon=True)
            th.start()
            time.sleep(0.4)
            a2 = types.SimpleNamespace(**{**a.__dict__, "out": str(td / "copied")})
            del a2.allow_net
            import io, contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                rc = client_run(a2, "질문2", wait_sec=20)
            assert rc == 0 and "STUB-OK" in buf.getvalue() and (td / "copied" / "agy.txt").read_text() == "질문2!"; n += 1
        finally:
            FANOUT = old
            os.environ.pop("FANOUT_SPOOL_DIR", None)
    return n


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        print(f"spool 자체 시험 통과 ✅ ({_self_test()}개 단언)")
    elif "--status" in sys.argv:
        b = spool_dir()
        print(f"데몬: {'살아 있다' if daemon_alive(b) else '안 떠 있다'} · 폴더 {b}")
    elif "--daemon" in sys.argv:
        print(f"fanout 대행 창구 데몬 시작 · {spool_dir()}", flush=True)
        daemon_loop()
    else:
        print(__doc__)
