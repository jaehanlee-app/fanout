"""벤더별 **남은 사용량** 조회 + 소진 경고 (261004 신설 · 사용자 지시).

왜: 한도가 바닥나면 호출은 실패하는데, 부르는 쪽은 **실패를 보고서야** 안다.
260906 하루에 grok 428건이 5~30초 즉시 실패로 죽었고, 사유를 몰랐다.
**부르기 전에** 남은 양을 보여 주면 그 자리를 다른 날로 미루거나 사용자에게 먼저 알릴 수 있다.

벤더마다 수단이 다르다 — 전부 실측(261004):

| 벤더 | 수단 | 토큰 | 한도 칸 |
|---|---|---|---|
| agy | `agy --output-format json -p "/usage"` (구조화 JSON) | 0 | 묶음 2 × 창 2 = **4** |
| claude | `claude -p --output-format json "/usage"` (문장 → 파싱) | 0 | 세션 · 주간 전체 · 주간 Fable = **3** |
| codex | `~/.codex/sessions/**.jsonl` 의 마지막 `rate_limits` 스냅숏 | 0 | 창별 + 크레딧 잔액 |
| grok | `node src/browser/grok_web.mjs usage` — grok.com 설정→사용량 **화면**(261004) | 0 | 주간 한도 % · 초기화 시각 · 추가 크레딧 |

⚠️ codex 는 **능동 조회가 아니라 마지막 호출이 남긴 기록**이다 — 시각(`as_of`)을 반드시 함께 보인다.
⚠️ 조회 실패를 「0%」로 적지 않는다 — 「못 물어봤다」와 「없다」는 다르다(260902 agy 목록 교훈).
"""
from __future__ import annotations

import datetime
import glob
import json
import os
import pathlib
import re
import shutil
import subprocess
import time

WARN_FRACTION = 0.20      # 남은 양이 이 아래면 ⚠️
CRIT_FRACTION = 0.05      # 이 아래면 🔴 소진 임박
CACHE_TTL_SEC = 600       # 호출마다 CLI 를 띄우지 않는다(claude /usage 는 수 초 걸린다)


def _run(cmd, timeout=60):
    # 🔴 261004 — **x86(Rosetta) 파이썬에서 부르면 grok 화면 조회가 90초 멈췄다**(셸에선 18초).
    #    자식 브라우저가 번역 환경을 물려받는다. 하네스 본체가 이미 쓰는 `native_cmd` 로 네이티브로 띄운다.
    try:
        import vendors
        cmd = vendors.native_cmd(cmd)
    except Exception:
        pass
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
        return r.stdout
    except Exception:
        return None


def _bucket(vendor, group, window, remaining, reset, source, as_of=None, note=None):
    return {"vendor": vendor, "group": group, "window": window,
            "remaining": remaining, "reset": reset, "source": source,
            "as_of": as_of or datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "note": note}


# ── agy ─────────────────────────────────────────────────────────────────────
def parse_agy(raw: str) -> list:
    d = json.loads(raw)
    out = []
    for g in ((d.get("command") or {}).get("data") or {}).get("groups") or []:
        for b in g.get("buckets") or []:
            out.append(_bucket("agy", g.get("name"), b.get("window") or b.get("name"),
                               b.get("remaining_fraction"), b.get("reset_time"), "agy /usage"))
    return out


def agy_quota(binary="agy") -> list:
    raw = _run([binary, "--output-format", "json", "-p", "/usage"])
    if not raw:
        return [_bucket("agy", None, None, None, None, "agy /usage", note="조회 실패 — 「없다」가 아니라 「못 물어봤다」")]
    try:
        return parse_agy(raw) or [_bucket("agy", None, None, None, None, "agy /usage", note="응답에 한도 칸이 없다")]
    except (json.JSONDecodeError, AttributeError):
        return [_bucket("agy", None, None, None, None, "agy /usage", note="응답 형식을 못 읽었다")]


# ── claude ──────────────────────────────────────────────────────────────────
_CLAUDE_LINE = re.compile(r"^(Current [^:]+):\s*(\d+(?:\.\d+)?)%\s*used\s*·\s*resets\s*(.+)$", re.M)


def claude_account() -> str:
    """claude CLI 가 **지금 로그인한 계정**(가린 이메일). 🔴 261004 — 사용자 구독이 **둘**이다.

    `/usage` 는 **로그인된 한 계정**의 한도만 보인다. 어느 계정인지 안 적으면 두 구독의 숫자가
    한 줄로 섞여 `--quota-rate` 가 엉뚱한 환율을 낸다. 그래서 묶음 이름에 계정을 박는다.
    """
    try:
        a = json.loads(pathlib.Path(os.path.expanduser("~/.claude.json")).read_text(encoding="utf-8")).get("oauthAccount") or {}
        e = a.get("emailAddress") or ""
        return (e[:3] + "***" + e[e.find("@"):]) if "@" in e else (e or "계정 미상")
    except Exception:
        return "계정 미상"


def parse_claude(text: str, account: str = "구독") -> list:
    out = []
    for name, used, reset in _CLAUDE_LINE.findall(text or ""):
        out.append(_bucket("claude", account, name.replace("Current ", ""),
                           round(1 - float(used) / 100, 4), reset.strip(), "claude /usage"))
    # 🔴 261009 — **「week (Fable): 남음 100%」를 「Fable 은 넉넉하다」로 읽은 에이전트가 있었다**(주간 전체 6% 일 때).
    #    Fable 호출은 **Fable 칸과 전체 칸(그리고 세션 칸)을 동시에 깎는다** — 실제로 쓸 수 있는 양은 셋 중 최솟값이다.
    #    그래서 Fable 칸에 **실효 잔량**을 붙이고, 표시·경고가 그것을 쓴다.
    general = [r["remaining"] for r in out if "fable" not in (r.get("window") or "").lower()]
    for r in out:
        if "fable" in (r.get("window") or "").lower() and general:
            eff = min([r["remaining"]] + general)
            if eff < r["remaining"]:
                r["effective"] = eff
                r["note"] = (f"⚠️ Fable 도 전체 주간·세션 한도를 함께 깎는다 — **실제로 쓸 수 있는 양은 {eff*100:.0f}%**. "
                             f"Fable 칸이 넉넉해도 다른 모델보다 여유가 있는 것이 아니다")
    return out


def claude_quota(binary="claude") -> list:
    # 🔴 261101 — 다른 호출과 겹치면 /usage 가 60초 넘게 걸려 빈 출력이 왔고, 그것이 「형식 변경」으로 보였다.
    #    실측: 한가할 때 31초. 제한시간을 늘리고 한 번 다시 묻는다. 끝내 못 읽으면 원인(시간초과/형식)을 구분해 적는다.
    rows, raw = [], ""
    for _ in range(2):
        raw = _run([binary, "-p", "--output-format", "json", "/usage"], timeout=150)
        try:
            res = (json.loads(raw) or {}).get("result") if raw else None
        except json.JSONDecodeError:
            res = None
        rows = parse_claude(res or "", f"구독 {claude_account()}")
        if rows:
            return rows
    why = "응답 없음(시간초과 가능)" if not raw else "응답은 왔으나 형식 변경"
    return [_bucket("claude", None, None, None, None, "claude /usage",
                    note=f"조회 실패 — {why} — 「못 물어봤다」")]


# ── codex ───────────────────────────────────────────────────────────────────
def parse_codex_rate_limits(rl: dict, as_of: str, src: str = "codex 세션 기록(마지막 호출)") -> list:
    out = []
    for slot in ("primary", "secondary"):
        w = rl.get(slot)
        if not w:
            continue
        mins = w.get("window_minutes")
        label = {300: "5h", 10080: "weekly"}.get(mins, f"{mins}분")
        reset = (datetime.datetime.fromtimestamp(w["resets_at"]).astimezone().isoformat(timespec="minutes")
                 if w.get("resets_at") else None)
        out.append(_bucket("codex", rl.get("limit_id") or "codex", label,
                           round(1 - float(w.get("used_percent", 0)) / 100, 4), reset,
                           src, as_of))
    cr = rl.get("credits") or {}
    if cr.get("has_credits") and not cr.get("unlimited") and cr.get("balance") is not None:
        out.append(_bucket("codex", "크레딧", "잔액", None, None, src, as_of,
                           note=f"잔액 {float(cr['balance']):,.0f}"))
    # 🔴 261108 사용자 지적 ×2 — 주간 창이 0% 여도 **크레딧 잔액이 있으면 호출은 나간다**(잔액이 실제로 줄었다).
    #    창 칸에 「크레딧으로 덮임」 표식을 달아 fmt·warnings 가 「소진=차단」으로 읽히지 않게 한다.
    _bal = next((float(r["note"].split()[-1].replace(",", "")) for r in out
                 if r.get("group") == "크레딧" and r.get("note")), 0.0)
    if _bal > 0:
        for r in out:
            if r.get("remaining") is not None and r["remaining"] <= CRIT_FRACTION:
                r["credit_covered"] = _bal
    if rl.get("rate_limit_reached_type"):
        out.append(_bucket("codex", rl.get("limit_id") or "codex", "도달", 0.0, None,
                           src, as_of,
                           note=f"rate_limit_reached_type={rl['rate_limit_reached_type']}"))
    return out


_CODEX_LIVE_CACHE: dict = {}


def codex_quota_live(binary=None, timeout=20):
    """🆕 261206 — `codex app-server` 의 `account/rateLimits/read` 로 **지금** 잔량을 읽는다.
    🔴 원인: 261204 `--ephemeral` 로 1회성 호출이 세션 파일(rollout)을 안 남기자 옛 방식(rollout 의 마지막
    rate_limits)이 12/03 에서 멈췄다(「사용 0%」). 서버 질의라 호출 기록에 의존하지 않는다. 실패하면 None."""
    import select, subprocess
    exe = binary or next((c for c in ("/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex",
                                      "/Applications/ChatGPT.app/Contents/Resources/codex",
                                      shutil.which("codex") or "") if c and os.access(c, os.X_OK)), None)
    if not exe:
        return None
    p = None
    try:
        p = subprocess.Popen([exe, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True)
        def send(o):
            p.stdin.write(json.dumps(o) + "\n"); p.stdin.flush()
        buf = bytearray()
        def recv(t):
            # 리뷰 D4 — select 는 파이프만 보고 readline 은 파이썬 버퍼에서 읽어, 두 줄이 한꺼번에 오면 응답을 놓쳤다.
            # 파이프를 직접(os.read) 읽고 줄은 우리 버퍼에서 자른다.
            fd = p.stdout.fileno()
            end_t = time.time() + t
            while b"\n" not in buf:
                left = end_t - time.time()
                if left <= 0:
                    return None
                r, _, _ = select.select([fd], [], [], left)
                if not r:
                    return None
                chunk = os.read(fd, 65536)
                if not chunk:
                    return None
                buf.extend(chunk)
            i = buf.index(b"\n")
            line = bytes(buf[:i + 1]).decode("utf-8", "replace")
            del buf[:i + 1]
            return line
        end = time.time() + timeout
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "fanout-quota", "version": "1"}}})
        if not recv(max(1, end - time.time())):
            return None
        send({"method": "initialized"})
        send({"id": 2, "method": "account/rateLimits/read"})
        while time.time() < end:
            line = recv(max(0.5, end - time.time()))
            if not line:
                continue
            d = json.loads(line)
            if d.get("id") == 2:
                rl = (d.get("result") or {}).get("rateLimits")
                if not rl:
                    return None
                def win(w):
                    return None if not w else {"used_percent": w.get("usedPercent"),
                                               "window_minutes": w.get("windowDurationMins"),
                                               "resets_at": w.get("resetsAt")}
                cr = rl.get("credits") or {}
                conv = {"limit_id": rl.get("limitId"), "primary": win(rl.get("primary")),
                        "secondary": win(rl.get("secondary")),
                        "credits": {"has_credits": cr.get("hasCredits"), "unlimited": cr.get("unlimited"),
                                    "balance": cr.get("balance")},
                        "rate_limit_reached_type": rl.get("rateLimitReachedType")}
                now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
                return parse_codex_rate_limits(conv, now, "codex 서버 실시간(app-server)") or None
        return None
    except Exception:
        return None
    finally:
        if p:
            try:
                p.terminate()
                try:
                    p.wait(timeout=2)           # 리뷰 D5 — 기다리지 않으면 SIGTERM 을 무시하는 서버가 남는다
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=2)
            except Exception:
                pass


def codex_quota(home=None) -> list:
    if home is None:                           # 시험이 home 을 주면 기록 읽기만(결정적)
        # 동시 40호출이 각자 app-server 를 띄우지 않게 10초 캐시(잔량은 % 정수라 10초 지연은 무해)
        _c = _CODEX_LIVE_CACHE
        if _c.get("rows") and time.time() - _c["t"] < 10:
            return _c["rows"]
        # 261211 U3 — 프로세스 안 캐시만으로는 별개 프로세스 40개의 중복 기동을 못 막는다 → 파일 캐시(10초)도 둔다
        _fc = pathlib.Path(os.environ.get("FANOUT_CODEX_QUOTA_CACHE") or os.path.expanduser("~/.brain_runs/codex_quota_live.json"))
        try:
            _fd = json.loads(_fc.read_text(encoding="utf-8"))
            if time.time() - float(_fd["t"]) < 10 and _fd.get("rows"):
                _c["rows"], _c["t"] = _fd["rows"], float(_fd["t"])
                return _fd["rows"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        _live = codex_quota_live()
        if _live:
            _c["rows"], _c["t"] = _live, time.time()
            try:
                _tmp = _fc.with_suffix(f".{os.getpid()}.tmp")
                _tmp.write_text(json.dumps({"t": time.time(), "rows": _live}, ensure_ascii=False), encoding="utf-8")
                os.replace(_tmp, _fc)
            except OSError:
                pass
            return _live
    root = pathlib.Path(home or os.path.expanduser("~/.codex")) / "sessions"
    files = sorted(glob.glob(str(root / "*" / "*" / "*" / "*.jsonl")), key=os.path.getmtime, reverse=True)
    for f in files[:30]:                      # 최근 것부터 — 스냅숏이 있는 첫 파일
        last = None
        try:
            for line in open(f, encoding="utf-8"):
                if '"rate_limits"' in line:
                    last = line
        except OSError:
            continue
        if last:
            d = json.loads(last)
            rl = (d.get("payload") or {}).get("rate_limits") or {}
            rows = parse_codex_rate_limits(rl, d.get("timestamp"))
            if rows:
                return rows
    return [_bucket("codex", None, None, None, None, "codex 세션 기록",
                    note="스냅숏이 없다 — codex 를 한 번 부르면 생긴다")]


def safe_browser_reason(reason):
    """화면 오류 원문은 알려진 사유 코드 또는 마스킹한 160자로만 보여 준다."""
    text = str(reason or "원인 미상")
    known = ((r"node 없음", "NODE_MISSING: node 없음(설치: brew install node + 브라우저 런타임)"),
             (r"grok_web\.mjs 없음", "SCRIPT_MISSING: grok_web.mjs 없음"),
             (r"needs.?login|로그인|not authenticated", "LOGIN_REQUIRED: 로그인 필요"),
             (r"timeout|timed out|시간 초과", "TIMEOUT: 화면 조회 시간 초과"),
             (r"출력을 못 읽었다", "INVALID_OUTPUT: 출력을 못 읽었다"),
             (r"사용량 화면을 못 찾았다", "UI_CHANGED: 사용량 화면을 못 찾았다"),
             (r"브라우저를 못 열었다", "BROWSER_FAILED: 브라우저를 못 열었다"))
    for pattern, code in known:
        if re.search(pattern, text, re.I):
            return code
    import vendors
    text = vendors.redact_secrets(text)
    text = re.sub(r"(?i)\bBearer\s+[^\s,;\"']+", "Bearer ***", text)
    text = re.sub(r"(?i)(\b[\w-]{0,128}(?:token|secret|password|api[_-]?key|cookie|session)[\w-]{0,128}[\"']?\s*[:=]\s*)[\"']?[^\s,;\"']+", r"\1***", text)
    text = re.sub(r"(https?://)[^/\s@]+@", r"\1***@", text)
    text = " ".join(text.split())
    return text[:159] + "…" if len(text) > 160 else text


def parse_grok(d: dict) -> list:
    """`grok_web.mjs usage` 의 JSON → 칸. 화면에 칸이 여럿이면 여럿이다(리셋 시각은 화면에 하나뿐이다)."""
    if not d.get("ok"):
        return [_bucket("grok", None, None, None, None, "grok.com 사용량 화면",
                        note=f"잔량 모름 — {safe_browser_reason(d.get('error'))} · **부르는 데 문제 없다**(소진이면 곧바로 한도 오류가 난다)")]
    rows = [_bucket("grok", "SuperGrok 주간", b.get("name"), round(1 - float(b["used_percent"]) / 100, 4),
                    d.get("reset_iso") or d.get("reset_text"), "grok.com 사용량 화면", d.get("as_of"),
                    note=("주간 한도 도달" if d.get("limit_reached") else b.get("inferred")))
            for b in d.get("buckets") or []]
    if d.get("extra_credits"):
        rows.append(_bucket("grok", "추가 크레딧", "잔액", None, None, "grok.com 사용량 화면", d.get("as_of"),
                            note=f"잔액 {d['extra_credits']}"))
    return rows or [_bucket("grok", None, None, None, None, "grok.com 사용량 화면",
                            note="화면에서 % 칸을 못 읽었다(UI 변경?) — 원문은 `node src/browser/grok_web.mjs usage`")]


def grok_quota() -> list:
    """🟢 261004 — **웹 화면으로 읽는다**(CLI 에는 수단이 없다). 브라우저를 띄우므로 수 초~십수 초 걸린다.

    ⚠️ **같은 프로필을 두 브라우저가 동시에 열 수 없다** — 병렬 호출이 한꺼번에 조회하지 않도록 잠금 파일을 둔다.
    잠겨 있으면 띄우지 않고 「조회 중」으로 돌려준다(캐시가 다음 호출을 채운다).
    """
    import shutil
    node = shutil.which("node")
    script = pathlib.Path(__file__).resolve().parent / "browser" / "grok_web.mjs"
    if not node or not script.exists():
        return [_bucket("grok", None, None, None, None, "grok.com 사용량 화면",
                        note=("잔량 모름 — node 없음(설치: brew install node + 브라우저 런타임)"
                              if not node else "잔량 모름 — grok_web.mjs 없음"))]
    lock = pathlib.Path(os.environ.get("TMPDIR", "/tmp")) / "brain_grok_usage.lock"
    try:
        if lock.exists() and time.time() - lock.stat().st_mtime < 120:
            return [_bucket("grok", None, None, None, None, "grok.com 사용량 화면",
                            note="잔량 모름(다른 호출이 조회 중) — **부르는 데 문제 없다**")]
        lock.write_text(str(os.getpid()))
        raw = _run([node, str(script), "usage"], timeout=90)
    finally:
        try:
            lock.unlink()
        except OSError:
            pass
    try:
        d = json.loads((raw or "").strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        d = {"ok": False, "error": "출력을 못 읽었다"}
    return parse_grok(d)


def _bin(v):
    try:
        import vendors
        return vendors.binary(v)
    except Exception:
        return v


def parse_mimo(d: dict) -> list:
    """`mimo_web.mjs usage` JSON → 칸 하나(월 크레딧). 261009 실화면으로 맞췄다."""
    src = "MiMo 콘솔 화면"
    if not d.get("ok") or not d.get("total"):
        return []
    rem = max(0.0, 1 - float(d["used"]) / float(d["total"]))
    note = f"{d.get('plan') or 'Token Plan'} · {int(d['used']):,} / {int(d['total']):,} 크레딧"
    if d.get("valid_until_utc"):
        note += " · 이 시각에 월 갱신(자동 갱신)되며 크레딧이 다시 채워진다" if d.get("auto_renew") else " · 구독 만료 시각"
    return [_bucket("mimo", "Token Plan", "monthly", round(rem, 4), d.get("valid_until_utc"), src, d.get("as_of"), note)]


def mimo_api_probe() -> list:
    """🟢 261009 — **키로 0.7초 만에 「소진」만은 알 수 있다**: 1토큰 요청에 `429 quota exhausted` 가 온다.
    잔량 %·갱신일은 안 준다(응답 헤더에도 없다). 화면 조회가 안 될 때의 대체다."""
    import urllib.request, urllib.error
    import vendors
    key = os.environ.get("MIMO_API_KEY")
    if not key:
        return []
    url = (os.environ.get("MIMO_BASE_URL") or vendors.MIMO_BASE_URL_DEFAULT).rstrip("/") + "/v1/messages"
    body = json.dumps({"model": "mimo-v2.6-flash", "max_tokens": 1,
                       "messages": [{"role": "user", "content": "ok"}]}).encode()
    req = urllib.request.Request(url, body, {"x-api-key": key, "anthropic-version": "2023-06-01",
                                             "content-type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20).read()
        return [_bucket("mimo", "Token Plan", "monthly", None, None, "MiMo API 시험 요청", note="응답 정상 — 소진 아님(잔량 % 는 모른다)")]
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        if e.code == 429 and "quota" in txt.lower():
            return [_bucket("mimo", "Token Plan", "monthly", 0.0, None, "MiMo API 시험 요청",
                            note="429 quota exhausted — 크레딧 소진")]
        return []
    except Exception:
        return []


def mimo_quota() -> list:
    """MiMo Token Plan — **콘솔 화면으로 읽는다**(261009, 사람이 한 번 로그인). 안 되면 API 시험 요청으로 소진 여부만 본다."""
    import shutil
    node = shutil.which("node")
    script = pathlib.Path(__file__).resolve().parent / "browser" / "mimo_web.mjs"
    d = {"ok": False}
    lock = pathlib.Path(os.environ.get("TMPDIR", "/tmp")) / "brain_mimo_usage.lock"
    if node and script.exists() and not (lock.exists() and time.time() - lock.stat().st_mtime < 120):
        try:
            lock.write_text(str(os.getpid()))
            raw = _run([node, str(script), "usage"], timeout=90)
            d = json.loads((raw or "").strip().splitlines()[-1])
        except Exception:
            d = {"ok": False}
        finally:
            try:
                lock.unlink()
            except OSError:
                pass
    rows = parse_mimo(d)
    if rows:
        return rows
    rows = mimo_api_probe()
    why = "로그인 필요 — `node src/browser/mimo_web.mjs login`" if d.get("needsLogin") else (d.get("error") or "화면 조회 실패")
    for r in rows:
        r["note"] = f"{r['note']} · 갱신일은 화면에서만 — {why}"
    return rows or [_bucket("mimo", None, None, None, None, "MiMo 콘솔 화면", note=f"조회 실패 — {why}")]


QUERIES = {"mimo": mimo_quota, "agy": lambda: agy_quota(_bin("agy")), "claude": lambda: claude_quota(_bin("claude")),
           "codex": codex_quota, "grok": grok_quota}


# ── codex 비정기 초기화 공지 (261018) ──────────────────────────────────────
# 사용자 요청: 「스케줄상 초기화가 한참 남았어도 공지로 초기화 임박이 뜨면 급하다고 알려라」.
# 실측(9/18~10/18): codex 주간 초기화 10회 중 정기 1회 — 나머지는 Codex 리드(@thsottiaux)의 기습 전체 리셋이었다.
# 그는 「28일 ship-or-reset」 연재 중이고, 예고(「by EOD PST」「within 2 hours」)를 먼저 올린 뒤 「Done」을 올린다.
# 제3자 추적기 codex-reset.com 이 그 글을 모아 공개 API 로 준다. 공식 채널이 아니다 — **신호로만** 쓴다.
# 🔴 codex Sol 6.1 적대 검토(261018) 반영: 답글 「Done and dusted」 완료 인식 · lane 필터 제거 · 줄 단위 Day 패턴 ·
#    시각은 datetime 으로 비교 · 미래 글 무시 · 계산 실패도 None · 호출 경로는 **캐시만** 읽고 갱신은 뒤에서 · 피드 캐시 분리.
CODEX_RESET_FEED = "https://codex-reset.com/api/feed"
CODEX_SIGNAL_TTL = 600            # 평소
CODEX_SIGNAL_TTL_HOT = 120        # 「임박」 중에는 자주 다시 본다(완료를 빨리 반영)
CODEX_ANNOUNCE_WINDOW_H = 30      # 예고 뒤 이 시간 안에 완료가 없으면 아직 「임박」
CODEX_DONE_RECENT_H = 6
_ANNOUNCE = re.compile(r"(reset|landing|land)\b.*\b(today|tonight|by eod|eod|within|soon|coming|in the next|hours?)"
                       r"|^\s*day \d+\s*/\s*(le )?(limit )?reset"
                       r"|^\s*day \d+\s*/.*\b(a|and|that'?s a|the)\s+reset\b", re.I | re.M)   # 261025: 「Day 20/ Rest and reset」「…that's a reset!」를 놓쳤다
_TIMING = re.compile(r"\b(by midnight|before \d{1,2}\s*(am|pm)|by eod|landing|lands|within \d+ hours?)\b", re.I)
_DONE = re.compile(r"\b(done|propagated|in the bag|it'?s live|has landed|landed|processed|enjoy)\b", re.I)
_DONE_SHORT = re.compile(r"^\s*(it'?s\s+)?done\b", re.I)


def _ts(x):
    """ISO 문자열 → aware datetime(UTC). 실패·무오프셋은 None/UTC 간주."""
    try:
        d = datetime.datetime.fromisoformat(str(x).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)
    except (ValueError, TypeError):
        return None


def classify_reset_post(text: str, in_announce_thread: bool = False) -> str | None:
    """Tibo 글 하나 → 'done' · 'announce' · None.
    완료는 **리셋 단어가 함께 있거나**, 예고 글 타래의 답글이 「Done…」으로 시작할 때만이다
    (「We've landed a series of changes」 같은 개선 출시를 완료로 읽지 않는다)."""
    t = (text or "").strip()
    if in_announce_thread and _DONE_SHORT.search(t):
        return "done"
    if in_announce_thread and _TIMING.search(t) and not _DONE.search(t.replace("Landing", "").replace("Lands", "")):
        return "announce"          # 예고 글 타래의 시각 답글(「By midnight PST」「Landing tomorrow before 10am PST」)
    if not re.search(r"reset|landing|land|propagat", t, re.I):
        return None
    future = re.search(r"\b(will|by eod|within|today|tonight|soon)\b", t, re.I)
    if _DONE.search(t) and re.search(r"reset|propagat", t, re.I) and not future:
        return "done"
    if _ANNOUNCE.search(t):
        return "announce"
    return None


def codex_reset_state(posts, now=None, window_start=None) -> dict | None:
    """posts: [{at, text, url, conv?}] → {'state': 'imminent'|'just_done', ...} 또는 None. **어떤 실패도 None.**
    `window_start` = 우리 잔량 기록상 현 주간 창 시작(다음 리셋 − 7일) — 예고 뒤에 창이 새로 시작했으면
    추적기가 「완료」를 아직 안 올렸어도 이미 초기화된 것이다(261018: 05:40 리셋 뒤에도 「임박」이 떠 있었다)."""
    try:
        now = now or datetime.datetime.now(datetime.timezone.utc)
        ps = [dict(p, _t=_ts(p.get("at"))) for p in posts or []]
        ps = sorted([p for p in ps if p["_t"] and p["_t"] <= now], key=lambda p: p["_t"])
        ann = done = None
        ann_convs = set()
        for p in ps:
            k = classify_reset_post(p.get("text"), in_announce_thread=bool(p.get("conv")) and p.get("conv") in ann_convs)
            if k == "announce":
                ann = p
                if p.get("conv"):
                    ann_convs.add(p["conv"])
            elif k == "done":
                done = p
        if ann and window_start and window_start > ann["_t"] and (not done or done["_t"] < window_start):
            done = {"_t": window_start, "text": "우리 잔량 기록상 새 주간 창 시작(100%)", "url": ann.get("url")}
        age = lambda p: (now - p["_t"]).total_seconds() / 3600
        if ann and (not done or done["_t"] < ann["_t"]) and 0 <= age(ann) <= CODEX_ANNOUNCE_WINDOW_H:
            return {"state": "imminent", "at": ann["_t"].isoformat(), "text": ann.get("text"), "url": ann.get("url"), "age_h": age(ann)}
        if done and 0 <= age(done) <= CODEX_DONE_RECENT_H:
            return {"state": "just_done", "at": done["_t"].isoformat(), "text": done.get("text"), "url": done.get("url"), "age_h": age(done)}
        return None
    except Exception:
        return None


def codex_window_start(rows):
    """codex 잔량 행(주간)의 다음 리셋 시각 − 7일 = 현 창 시작."""
    for r in rows or []:
        if r.get("vendor") == "codex" and r.get("window") == "weekly":
            d = reset_dt(r.get("reset"))
            if d:
                return d - datetime.timedelta(days=7)
    return None


def _feed_cache_path(cache_path):
    return pathlib.Path(cache_path).with_name("codex_reset_feed.json") if cache_path else None


def fetch_codex_feed(cache_path, timeout=8):
    """피드를 받아 **별도 캐시 파일**에 쓴다. 실패도 시각과 함께 적어 장애 때 매 호출 재시도하지 않는다."""
    import urllib.request
    fc = _feed_cache_path(cache_path)
    posts, ok = None, False
    try:
        req = urllib.request.Request(CODEX_RESET_FEED, headers={"User-Agent": "brain-fanout"})
        raw = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8"))
        posts = [{"at": t.get("at"), "text": t.get("text"), "url": t.get("url"),
                  "conv": t.get("conversation_id")} for t in raw.get("tweets") or [] if t.get("at")]
        ok = True
    except Exception:
        pass
    if fc:
        try:
            tmp = fc.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps({"t": time.time(), "ok": ok, "posts": posts}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, fc)
        except OSError:
            pass
    return posts


def codex_reset_signal(cache_path=None, window_start=None, fresh=False) -> dict | None:
    """`fresh=True`(사람이 `--quota` 로 물을 때)만 그 자리에서 받는다. **호출 경로는 캐시만 읽고**,
    낡았으면 뒤에서 갱신을 띄운다(호출을 기다리게 하지 않는다). 못 읽으면 None."""
    fc = _feed_cache_path(cache_path)
    c = {}
    if fc:
        try:
            c = json.loads(fc.read_text(encoding="utf-8"))
        except Exception:
            c = {}
    posts = c.get("posts")
    if fresh:
        got = fetch_codex_feed(cache_path)
        posts = got if got is not None else posts
    else:
        st = codex_reset_state(posts or [], window_start=window_start)
        ttl = CODEX_SIGNAL_TTL_HOT if st and st["state"] == "imminent" else CODEX_SIGNAL_TTL
        if time.time() - c.get("t", 0) >= ttl and cache_path:
            try:
                import sys as _sys
                subprocess.Popen([_sys.executable, str(pathlib.Path(__file__).resolve()), "--codex-feed", str(cache_path)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            except OSError:
                pass
    return codex_reset_state(posts or [], window_start=window_start)


def fmt_codex_signal(s: dict | None) -> list:
    if not s:
        return []
    if s["state"] == "imminent":
        return [f"🚨 **codex 비정기 초기화 임박(공지)** — {s['age_h']:.1f}시간 전 예고: 「{(s['text'] or '')[:60]}」 "
                f"→ **정기 초기화가 멀어도 지금 남은 codex 몫은 곧 버려진다. 당겨 써라.** ({s['url']}) "
                f"· 출처: 제3자 추적기 codex-reset.com(공식 아님)"]
    return [f"🔄 codex 방금 초기화됨({s['age_h']:.1f}시간 전: 「{(s['text'] or '')[:40]}」) — 잔량이 100% 로 찼을 것이다"]


# ── codex 페이스 (261021) ─────────────────────────────────────────────────────
# 비정기 초기화가 한 달에 11번쯤(평균 3일 안쪽) 온다. 그래서 「주간 한도」는 실제로 **3일 안에 쓸 몫**이다.
# 261020 15:33 에 22%만 쓰고 78%(정가 환산 약 $550)가 사라졌다. 공지가 없어도(예고 없는 초기화) 경고한다.
CODEX_TYPICAL_RESET_DAYS = 3.0   # 관측 평균(한 달 11회). 이 안에 쓸 몫으로 본다
CODEX_PACE_SLACK = 0.15          # 목표 사용률보다 이만큼 이상 뒤처지면 경고
CODEX_SHARE_TARGET = 0.75        # 사용자 지시 261021 — 배정 호출의 codex 몫 하한


def codex_pace(rows, now=None):
    """codex 주간 잔량 행 → {'days','used','target','behind','waste'} 또는 None(못 재면 조용히 None).
    days = 현 창 시작(다음 리셋 − 7일)부터 지난 날. 비정기 초기화 뒤에는 새 창이 시작하므로 마지막 초기화 이후 일수다."""
    try:
        now = now or datetime.datetime.now(datetime.timezone.utc)
        ws = codex_window_start(rows)
        if ws is None:
            return None
        rem = next(r.get("remaining") for r in rows if r.get("vendor") == "codex" and r.get("window") == "weekly")
        if rem is None:
            return None
        days = (now - ws).total_seconds() / 86400
        if days < 0 or days >= 7:       # 기록의 리셋 시각이 이미 지났다 = 낡은 잔량 → 경고하지 않는다(감사 261023)
            return None
        used = 1.0 - rem
        target = min(1.0, days / CODEX_TYPICAL_RESET_DAYS)
        return {"days": days, "used": used, "target": target, "waste": rem,
                "behind": days >= 1.0 and used < target - CODEX_PACE_SLACK}
    except Exception:
        return None


def fmt_codex_verdict(rows) -> list:
    """읽는 쪽이 해석하지 않게 한 단어: codex 사용 가능 / 차단. 창이 0% 여도 크레딧 잔액이 있으면 사용 가능이다."""
    cx = [r for r in rows if r.get("vendor") == "codex" and r.get("remaining") is not None]
    if not cx:
        return []
    bal = next((float(r["note"].split()[-1].replace(",", "")) for r in rows
                if r.get("vendor") == "codex" and r.get("group") == "크레딧" and r.get("note")), 0.0)
    blocked = [r for r in cx if r["remaining"] <= CRIT_FRACTION]
    if not blocked:
        return ["✅ codex: **사용 가능** (창 잔량 있음)"]
    if bal > 0:
        return [f"🟡 codex: **사용 가능** — 주간 창은 소진이지만 크레딧 잔액 {bal:,.0f}으로 호출된다(사다리 1번 칸을 건너뛰지 마라)"]
    return ["🔴 codex: **차단** — 주간 창 소진이고 크레딧 잔액도 없다"]


def fmt_codex_pace(rows, now=None) -> list:
    c = codex_pace(rows, now)
    if not c:
        return []
    head = f"창 시작(마지막 초기화) 후 {c['days']:.1f}일 · 사용 {c['used']*100:.0f}% · 남음 {c['waste']*100:.0f}%"
    if not c["behind"]:
        return [f"ℹ️ codex 페이스: {head}"]
    return [f"🟠 **codex 페이스 뒤처짐** — {head}. 초기화는 예고 없이 평균 {CODEX_TYPICAL_RESET_DAYS:.0f}일 안쪽으로 오고 "
            f"그때 남은 몫은 버려진다({c['days']:.1f}일 시점 목표 사용 {c['target']*100:.0f}%). "
            f"**하위 에이전트 배정의 {CODEX_SHARE_TARGET*100:.0f}% 이상을 codex 칸으로 잡아라**(사용자 지시 261021)."]


# ── 초기화 긴급 (261009) ──────────────────────────────────────────────────────
# 사용자 결정: **평소에는 일반 배정(사다리표)대로 간다.** 잔량 %로 순서를 바꾸지 않는다 —
# 「50% 남았으니 거기부터」가 바로 잔량에 매몰된 오판이다. **초기화가 임박했는데 평소 속도로는
# 다 못 쓰고 버려질 양이 클 때만** 그 벤더를 앞세운다(「아직 4일 남았는데 우위로 삼는 건 곤란하다」).
URGENT_HOURS = 24          # 초기화까지 이 시간 이하일 때만 긴급 후보
URGENT_MIN_WASTE = 0.05    # 버려질 양이 이 이상일 때만 긴급
BURN_LOOKBACK_H = 72       # 평소 사용 속도를 잴 기간
BURN_MIN_SPAN_H = 6        # 기록이 이보다 짧으면 속도를 모른다고 한다

_MON = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


def reset_dt(reset, now=None):
    """초기화 표기를 시각으로. ISO(Z·오프셋·무오프셋=로컬)와 claude 의 `Oct 9 at 4pm (Asia/Seoul)` 을 읽는다."""
    if not reset:
        return None
    now = now or datetime.datetime.now().astimezone()
    s = str(reset).strip()
    try:
        d = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d if d.tzinfo else d.astimezone()
    except ValueError:
        pass
    m = re.match(r"([A-Z][a-z]{2})\s+(\d{1,2})(?:,\s*(\d{4}))?\s+at\s+(\d{1,2})(?::(\d{2}))?\s*([ap]m)", s)   # 261230 — `Jan 1, 2027 at 4pm` 도
    if not m or m.group(1) not in _MON:
        return None
    h = int(m.group(4)) % 12 + (12 if m.group(6) == "pm" else 0)
    d = now.replace(month=_MON[m.group(1)], day=int(m.group(2)), hour=h, minute=int(m.group(5) or 0),
                    second=0, microsecond=0)
    if m.group(3):
        d = d.replace(year=int(m.group(3)))
    elif d < now - datetime.timedelta(days=180):
        d = d.replace(year=d.year + 1)
    return d


def history(vendor, group, window, paths, hours=BURN_LOOKBACK_H, now=None):
    """`quota_log.jsonl`·대장 `quota_after` 에서 이 칸의 (시각, 잔량) 기록을 모은다."""
    now = now or datetime.datetime.now().astimezone()
    lo = now - datetime.timedelta(hours=hours)
    pts = []
    for p in paths:
        try:
            fh = open(p, encoding="utf-8")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"quota_after"' not in line or vendor not in line:
                    continue
                try:
                    r = json.loads(line)
                    t = datetime.datetime.strptime(r["ts"], "%Y-%m-%dT%H:%M:%S%z")
                except Exception:
                    continue
                if r.get("vendor") != vendor or t < lo:
                    continue
                for q in r.get("quota_after") or []:
                    if len(q) >= 3 and q[0] == group and q[1] == window and q[2] is not None:
                        pts.append((t, float(q[2])))
    return sorted(pts)


def burn_per_hour(pts):
    """줄어든 양만 더해 시간으로 나눈다(초기화로 뛰어오른 구간은 뺀다). 기록이 짧으면 None."""
    if len(pts) < 2:
        return None
    span = (pts[-1][0] - pts[0][0]).total_seconds() / 3600
    if span < BURN_MIN_SPAN_H:
        return None
    drop = sum(max(0.0, a[1] - b[1]) for a, b in zip(pts, pts[1:]))
    return drop / span


def urgency(rows, paths=(), now=None):
    """초기화 긴급 칸만 돌려준다 — **없으면 빈 목록**(=평소대로 배정)."""
    now = now or datetime.datetime.now().astimezone()
    out = []
    for r in rows:
        # 5시간·세션 창은 **늘 몇 시간 안에 초기화된다** — 매번 「긴급」이 돼 신호가 안 된다. 주간·월간만 본다.
        if re.search(r"session|5h|hour", str(r.get("window") or ""), re.I):
            continue
        rem = r.get("effective", r.get("remaining"))     # Fable 은 실효 잔량(전체 한도에 묶인다)
        rd = reset_dt(r.get("reset"), now)
        if rem is None or rem <= 0 or rd is None:
            continue
        hrs = (rd - now).total_seconds() / 3600
        if hrs <= 0 or hrs > URGENT_HOURS:
            continue
        burn = burn_per_hour(history(r["vendor"], r.get("group"), r.get("window"), paths, now=now))
        waste = rem - (burn or 0.0) * hrs
        if waste >= URGENT_MIN_WASTE:
            out.append({"vendor": r["vendor"], "group": r.get("group"), "window": r.get("window"),
                        "remaining": rem, "hours_left": hrs, "burn": burn, "waste": waste})
    # 긴급끼리는 **먼저 사라지는 것부터** 쓴다(4시간 뒤 8% → 하루 뒤 20%). 버려질 양은 함께 보여 준다.
    return sorted(out, key=lambda u: (u["hours_left"], -u["waste"]))


def fmt_urgency(us) -> list:
    if not us:
        return ["✅ 초기화 긴급 없음 — **평소대로(사다리표) 배정한다.** 잔량 %로 순서를 바꾸지 마라."]
    out = [f"🚨 **초기화 긴급** — 아래 칸은 초기화 전에 평소 속도로는 다 못 쓴다. **사다리표 후보가 비슷하면 이 벤더를 앞세운다**(긴급일 때만):"]
    for u in us:
        sp = f"평소 {u['burn']*100:.1f}%/시간" if u["burn"] is not None else "평소 속도 모름(기록 부족 — 남은 양 전부를 버려질 양으로 본다)"
        out.append(f"   {u['vendor']} · {u['group']} · {u['window']}: 남음 {u['remaining']*100:.0f}% · "
                   f"초기화까지 {u['hours_left']:.1f}시간 · {sp} → **버려질 양 약 {u['waste']*100:.0f}%**")
    return out


def grok_next_reset(now=None):
    """grok 주간 한도는 **일요일 23:52(로컬)** 에 초기화된다(260930·261006 화면 실측). %를 몰라도 시각은 안다."""
    now = now or datetime.datetime.now().astimezone()
    d = now.replace(hour=23, minute=52, second=0, microsecond=0) + datetime.timedelta(days=(6 - now.weekday()) % 7)
    return d if d > now else d + datetime.timedelta(days=7)


def grok_fallback(paths, why, now=None):
    """화면을 못 읽었을 때 — **피하라는 신호로 읽히지 않게** 마지막 화면 값과 초기화 시각을 준다(261009)."""
    now = now or datetime.datetime.now().astimezone()
    nr = grok_next_reset(now)
    last = None
    for p in paths:
        try:
            fh = open(p, encoding="utf-8")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"grok"' in line and '"quota_after"' in line:
                    try:
                        r = json.loads(line)
                        if r.get("vendor") == "grok" and r.get("quota_after"):
                            last = r
                    except Exception:
                        pass
    why = safe_browser_reason(why.removeprefix("잔량 모름 — "))
    base = (f"잔량 모름({why}) — **부르는 데 문제 없다.** 소진이면 그 호출이 곧바로 한도 오류로 알려 준다. "
            f"초기화는 {nr:%m-%d %H:%M}")
    if last:
        t = datetime.datetime.strptime(last["ts"], "%Y-%m-%dT%H:%M:%S%z")
        q = last["quota_after"][0]
        if reset_dt(q[3], now) and reset_dt(q[3], now) > now:   # 그 뒤로 초기화가 없었을 때만 참고값
            if q[2] == 0:   # 마지막 화면이 0% 이고 아직 초기화 전이면 **여전히 소진**이다 — 모른다고 하지 않는다
                return [_bucket("grok", q[0], q[1], 0.0, q[3], "grok.com 사용량 화면(마지막 값)",
                                note=f"{t:%m-%d %H:%M} 화면에서 소진 · 초기화 {q[3]} 전까지 그대로")]
            return [_bucket("grok", q[0], q[1], None, q[3], "grok.com 사용량 화면(마지막 값)",
                            note=f"{base} · 참고: {t:%m-%d %H:%M} 화면 {q[2]*100:.0f}% 남음(그 뒤 사용분은 빠지지 않았다)")]
    return [_bucket("grok", "SuperGrok 주간", None, None, nr.isoformat(timespec="minutes"), "grok 초기화 규칙", note=base)]


# ── 캐시 ────────────────────────────────────────────────────────────────────
def cache_age(vendor: str, cache_path: pathlib.Path) -> float | None:
    try:
        return time.time() - json.loads(cache_path.read_text(encoding="utf-8"))[vendor]["t"]
    except Exception:
        return None


def refresh_in_background(vendor: str, cache_path: pathlib.Path, max_age=3600) -> bool:
    """🟢 261009 — grok 화면은 수십 초 걸려 호출 앞에서 못 기다린다. **캐시가 1시간 넘게 묵었으면 뒤에서 새로 읽어 둔다**
    (부르는 쪽은 기다리지 않는다). 다음 호출부터 「잔량 모름」이 덜 뜬다."""
    age = cache_age(vendor, cache_path)
    if age is not None and age < max_age:
        return False
    try:
        import sys
        subprocess.Popen([sys.executable, str(pathlib.Path(__file__).resolve()), "--refresh", vendor, str(cache_path)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True
    except OSError:
        return False


def cached(vendor: str, cache_path: pathlib.Path, fresh=False) -> list:
    try:
        c = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        c = {}
    ent = c.get(vendor)
    if not fresh and ent and time.time() - ent.get("t", 0) < CACHE_TTL_SEC:
        return ent["rows"]
    rows = QUERIES[vendor]()
    if vendor == "grok" and all(r.get("remaining") is None for r in rows):
        # 화면 실패 — 마지막 값·초기화 시각으로 채운다. **캐시에 넣지 않는다**(다음 호출이 다시 화면을 시도하게).
        why = (rows[0].get("note") or "화면 조회 실패") if rows else "화면 조회 실패"
        return grok_fallback([cache_path.parent / "quota_log.jsonl"], why)
    c[vendor] = {"t": time.time(), "rows": rows}
    try:
        tmp = cache_path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, cache_path)            # 병렬 호출이 반쯤 쓴 파일을 읽지 않게
    except OSError:
        pass
    return rows


# ── 어느 칸이 이 호출에 걸리나 ───────────────────────────────────────────────
def relevant(vendor: str, model: str | None, rows: list) -> list:
    m = (model or "").lower()
    if vendor == "agy":
        want = "gemini" if (not m or m.startswith("gemini")) else "claude and gpt"
        return [r for r in rows if r.get("group") is None or want in (r["group"] or "").lower()]
    if vendor == "claude":
        return [r for r in rows if "fable" not in (r.get("window") or "").lower() or "fable" in m]
    return rows


def fmt(r: dict) -> str:
    if r.get("remaining") is None:
        tail = r.get("note") or ""
        head = f"{r['vendor']}" + (f" · {r['group']}" if r.get("group") else "") + (f" · {r['window']}" if r.get("window") else "")
        return f"{head} — {tail}"
    pct = r["remaining"] * 100
    if r.get("credit_covered"):
        s = (f"🟡 {r['vendor']} · {r['group']} · {r['window']}: 주간 창 소진(남음 {pct:.0f}%) · "
             f"**크레딧으로 사용 가능(잔액 {r['credit_covered']:,.0f})**")
        if r.get("reset"):
            s += f" (창 리셋 {r['reset']})"
        return s + f" — 기준 {r['as_of']}"
    eff = r.get("effective", r["remaining"])
    mark = "🔴" if eff <= CRIT_FRACTION else ("⚠️" if eff <= WARN_FRACTION else "🟢")
    s = f"{mark} {r['vendor']} · {r['group']} · {r['window']}: 남음 {pct:.0f}%"
    if "effective" in r:
        s += f" → **실효 {eff*100:.0f}%** (전체 한도를 같이 깎는다)"
    if r.get("reset"):
        s += f" (리셋 {r['reset']})"
    if r["source"].startswith("codex"):
        s += f" — 기준 {r['as_of']}"
    return s


def warnings(vendor: str, model: str | None, rows: list) -> list:
    """부르기 전 경고 — **막지 않는다.** 소진이면 왜 실패할지 미리 말해 준다."""
    out = []
    for r in relevant(vendor, model, rows):
        rem = r.get("remaining")
        if rem is None:
            continue
        if r.get("credit_covered"):
            out.append(f"🟡 {r['vendor']} {r['group']} · {r['window']} 창은 소진이지만 **크레딧으로 호출된다**"
                       f"(잔액 {r['credit_covered']:,.0f}) — 차단 아님. 크레딧이 줄어든다.")
            continue
        if rem <= 0.0:
            out.append(f"🔴 {r['vendor']} 한도 **소진** — {r['group']} · {r['window']} (리셋 {r.get('reset')}). "
                       f"이 호출은 실패할 것이다. **다른 벤더로 조용히 바꾸지 말고 사용자에게 알려라.** "
                       f"📖 README.md §「뭔가 이상할 때」")
        elif rem <= CRIT_FRACTION:
            out.append(f"🔴 {r['vendor']} 한도 **소진 임박** — {r['group']} · {r['window']} 남음 {rem*100:.0f}% "
                       f"(리셋 {r.get('reset')})")
        elif rem <= WARN_FRACTION:
            out.append(f"⚠️ {r['vendor']} 한도 낮음 — {r['group']} · {r['window']} 남음 {rem*100:.0f}% "
                       f"(리셋 {r.get('reset')})")
    return out


def snapshot(vendor: str, model: str | None, rows: list) -> list:
    """대장에 남길 **작은** 스냅숏 — 그 호출에 걸리는 칸만 `[묶음, 창, 남은비율, 리셋, 기준시각]`.

    261004 사용자 지시: *"구독 할당 100% 가 실제 몇 달러인지 정보가 없다. 호출 전후 할당과 비용을
    기록해 두면 사후에 계산할 수 있다."* — 대장 한 줄은 원자적 쓰기 한도(3000B) 안에 있어야 하므로 줄여 적는다.
    """
    return [[r.get("group"), r.get("window"), r.get("remaining"), r.get("reset"), r.get("as_of")]
            for r in relevant(vendor, model, rows) if r.get("remaining") is not None]


def _self_test() -> int:
    from unittest import mock
    import tempfile
    with tempfile.TemporaryDirectory() as td, mock.patch("shutil.which", return_value=None):
        rows = grok_quota()
        assert "node 없음" in rows[0]["note"] and "brew install node" in rows[0]["note"]
        rows = cached("grok", pathlib.Path(td) / "quota.json", fresh=True)
        assert "node 없음" in rows[0]["note"] and "브라우저 런타임" in rows[0]["note"]
    n = 2
    secret_error = "Bearer fake-bearer-token-123 token=fake-token-456 " + "x" * 10000
    safe = safe_browser_reason(secret_error)
    assert len(safe) <= 160 and "fake-bearer" not in safe and "fake-token" not in safe; n += 1
    assert safe_browser_reason("TimeoutError: " + secret_error) == "TIMEOUT: 화면 조회 시간 초과"; n += 1
    rows = parse_grok({"ok": False, "error": secret_error})
    assert len(fmt(rows[0])) < 300 and "fake-bearer" not in fmt(rows[0]); n += 1
    with tempfile.TemporaryDirectory() as td, mock.patch.dict(QUERIES, {"grok": lambda: rows}):
        fallback = cached("grok", pathlib.Path(td) / "quota.json", fresh=True)
        assert len(fmt(fallback[0])) < 600 and "fake-token" not in fmt(fallback[0]); n += 1
    agy_raw = json.dumps({"command": {"data": {"groups": [
        {"name": "Gemini Models", "buckets": [
            {"window": "weekly", "remaining_fraction": 0.87, "reset_time": "2026-10-09T12:21:08Z"},
            {"window": "5h", "remaining_fraction": 1.0, "reset_time": "2026-10-04T15:42:58Z"}]},
        {"name": "Claude and GPT models", "buckets": [
            {"window": "weekly", "remaining_fraction": 0.03, "reset_time": "x"},
            {"window": "5h", "remaining_fraction": 0.0, "reset_time": "y"}]}]}}})
    mm = parse_mimo({"ok": True, "used": 4116983572, "total": 4100000000, "plan": "Lite Monthly Plan",
                     "valid_until_utc": "2026-11-04T23:59:59Z", "auto_renew": True, "as_of": "x"}); n += 1
    assert mm[0]["remaining"] == 0.0 and mm[0]["reset"] == "2026-11-04T23:59:59Z", mm
    assert any("소진" in x for x in warnings("mimo", "mimo-v2.6-pro", mm)), "MiMo 소진 경고"; n += 1
    assert parse_mimo({"ok": False, "needsLogin": True}) == []; n += 1
    rows = parse_agy(agy_raw); n += 1
    assert len(rows) == 4, "agy 는 묶음 2 × 창 2 = 4칸이다"
    assert len(relevant("agy", "gemini-3.8-flash", rows)) == 2; n += 1
    assert len(relevant("agy", "claude-opus-5-5", rows)) == 2; n += 1
    w = warnings("agy", "claude-opus-5-5", rows); n += 1
    assert any("소진**" in x for x in w) and any("임박" in x for x in w), w
    assert warnings("agy", "gemini-3.8-flash", rows) == [], "남은 Gemini 묶음에 경고가 뜬다"; n += 1
    txt = ("Current session: 12% used · resets Oct 4 at 9:39pm (Asia/Seoul)\n"
           "Current week (all models): 33% used · resets Oct 9 at 3:59pm (Asia/Seoul)\n"
           "Current week (Fable): 100% used · resets Oct 9 at 4pm (Asia/Seoul)\n")
    c = parse_claude(txt); n += 1
    assert len(c) == 3 and abs(c[1]["remaining"] - 0.67) < 1e-9, c
    assert len(relevant("claude", "claude-opus-5-5", c)) == 2, "Fable 칸이 Opus 호출에 걸린다"; n += 1
    assert len(relevant("claude", "claude-fable-5-1", c)) == 3; n += 1
    assert any("소진" in x for x in warnings("claude", "claude-fable-5-1", c)); n += 1
    c2 = parse_claude("Current session: 9% used · resets x\nCurrent week (all models): 94% used · resets y\n"
                      "Current week (Fable): 0% used · resets y\n"); n += 1
    assert abs(c2[2]["effective"] - 0.06) < 1e-9 and "실효 6%" in fmt(c2[2]), "Fable 칸은 전체 한도로 묶인다"
    rl = {"limit_id": "codex", "primary": {"used_percent": 36.0, "window_minutes": 10080, "resets_at": 1791581179},
          "secondary": None, "credits": {"has_credits": True, "unlimited": False, "balance": "61772.9"}}
    cx = parse_codex_rate_limits(rl, "2026-10-04T11:08:30Z"); n += 1
    assert cx[0]["window"] == "weekly" and abs(cx[0]["remaining"] - 0.64) < 1e-9, cx
    assert any("잔액" in (r.get("note") or "") for r in cx); n += 1
    _g = parse_grok({"ok": True, "as_of": "t", "buckets": [{"name": "Grok 빌드", "used_percent": 100}],
                     "reset_iso": "2026-10-04T23:52", "limit_reached": True}); n += 1
    assert _g[0]["remaining"] == 0.0 and _g[0]["reset"] == "2026-10-04T23:52", _g
    assert any("소진**" in x for x in warnings("grok", "grok-4.7", _g)), "grok 소진을 안 알린다"; n += 1
    _gf = parse_grok({"ok": False, "error": "로그인이 필요하다"}); n += 1
    assert _gf[0]["remaining"] is None and "잔량 모름" in _gf[0]["note"] and "문제 없다" in _gf[0]["note"], "조회 실패를 0% 로 적는다"
    assert warnings("grok", None, _gf) == [], "모르는 것을 소진으로 경고한다"; n += 1
    _sn = snapshot("agy", "gemini-3.8-flash", rows); n += 1
    assert len(_sn) == 2 and _sn[0][0] == "Gemini Models", _sn
    assert snapshot("grok", None, _gf) == [], "모르는 칸을 스냅숏에 적는다"; n += 1
    # 초기화 긴급(261009) — 평소엔 비어 있어야 한다
    _now = datetime.datetime(2026, 10, 9, 12, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=9)))
    _r = [_bucket("x", "g", "w1", 0.50, "2026-10-15T12:00+09:00", "t"),     # 50% · 6일 뒤
          _bucket("x", "g", "w2", 0.20, "2026-10-10T12:00+09:00", "t"),     # 20% · 1일 뒤
          _bucket("x", "g", "w3", 0.08, "2026-10-09T16:00+09:00", "t")]     # 8% · 4시간 뒤
    _u = urgency(_r, now=_now); n += 1
    assert [u["window"] for u in _u] == ["w3", "w2"], f"6일 남은 칸은 긴급이 아니다 · 먼저 사라지는 것부터: {_u}"
    assert urgency(_r[:1], now=_now) == [] and "평소대로" in fmt_urgency([])[0]; n += 1
    assert reset_dt("Oct 9 at 4pm (Asia/Seoul)", _now).hour == 16; n += 1
    assert reset_dt("Jan 1, 2027 at 4pm (Asia/Seoul)").year == 2027 and reset_dt("Jan 1, 2027 at 4pm (Asia/Seoul)").hour == 16, "연도 든 claude 초기화 표기를 못 읽는다"; n += 1
    assert reset_dt("Oct 9 at 7:10pm (Asia/Seoul)", _now).minute == 10; n += 1
    assert urgency([_bucket("x", "g", "5h", 0.9, "2026-10-09T13:00+09:00", "t")], now=_now) == [], "5시간 창은 긴급 대상이 아니다"; n += 1
    _gn = grok_next_reset(_now); n += 1
    assert _gn.weekday() == 6 and (_gn.hour, _gn.minute) == (23, 52), _gn
    _p = [(_now - datetime.timedelta(hours=10), 0.5), (_now - datetime.timedelta(hours=5), 0.4),
          (_now - datetime.timedelta(hours=4), 1.0), (_now, 0.9)]
    assert abs(burn_per_hour(_p) - 0.02) < 1e-9, "초기화로 뛴 구간을 빼고 시간당 소모를 잰다"; n += 1
    # 261018 codex 공지 신호
    assert classify_reset_post("Landing sometime today by EOD PST") == "announce"; n += 1
    assert classify_reset_post("Global reset landing by EOD PST time. Enjoy") == "announce"; n += 1
    assert classify_reset_post("Landing within the next 2 hours") == "announce"; n += 1
    assert classify_reset_post("Day 13/ Le limit reset https://t.co/x") == "announce"; n += 1
    assert classify_reset_post("Put the reset in the bag. All propagated.") == "done"; n += 1
    assert classify_reset_post("What would you like with your side of reset? It's done.") == "done"; n += 1
    assert classify_reset_post("Pot committed") is None; n += 1
    # 261025: 형식이 바뀐 공지를 놓쳐 사용자가 직접 알려야 했다 — 실제 글로 고정
    assert classify_reset_post("Day 20/ Rest and reset") == "announce"; n += 1
    assert classify_reset_post("Day 18/ Decisions API is GA, and Uber is going all-in. But yes… that’s a reset!") == "announce"; n += 1
    assert classify_reset_post("By midnight PST", in_announce_thread=True) == "announce"; n += 1
    assert classify_reset_post("Landing tomorrow before 10am PST together with a small ship.", in_announce_thread=True) == "announce"; n += 1
    assert classify_reset_post("By midnight PST") is None, "타래 밖의 시각 문구는 예고가 아니다"; n += 1
    assert classify_reset_post("Day 15/ Nevermind, we're still cooking... and reset. Enjoy") == "done"; n += 1
    _u = datetime.timezone.utc
    _n = datetime.datetime(2026, 10, 17, 20, 0, tzinfo=_u)
    _p = [{"at": "2026-10-15T06:13:00Z", "text": "Done and dusted. reset propagated", "url": "u0"},
          {"at": "2026-10-17T16:20:57Z", "text": "Day 13/ Le limit reset", "url": "u1"}]
    assert codex_reset_state(_p, _n)["state"] == "imminent"; n += 1
    _p2 = _p + [{"at": "2026-10-17T20:41:00Z", "text": "It's done. Reset propagated.", "url": "u2"}]
    assert codex_reset_state(_p2, datetime.datetime(2026, 10, 17, 22, 0, tzinfo=_u))["state"] == "just_done"; n += 1
    assert codex_reset_state(_p2, datetime.datetime(2026, 10, 19, 0, 0, tzinfo=_u)) is None, "오래된 완료는 신호가 아니다"; n += 1
    assert classify_reset_post("Day 11/ We've landed a series of changes and more compute") is None, "개선 출시를 완료로 읽는다"; n += 1
    _ws = datetime.datetime(2026, 10, 17, 20, 40, tzinfo=_u)
    assert codex_reset_state(_p, datetime.datetime(2026, 10, 18, 2, 0, tzinfo=_u), window_start=_ws)["state"] == "just_done"; n += 1
    # 검토 반영: 타래 답글 「Done and dusted」 · 줄 단위 Day · 시각 비교 · 미래 글 · 깨진 입력
    _th = [{"at": "2026-10-15T04:56:07Z", "text": "Landing within the next 2 hours", "conv": "C1", "url": "a"},
           {"at": "2026-10-15T06:13:01Z", "text": "Done and dusted.", "conv": "C1", "url": "b"}]
    assert codex_reset_state(_th, datetime.datetime(2026, 10, 15, 8, 0, tzinfo=_u))["state"] == "just_done", "타래 완료를 못 본다"; n += 1
    assert classify_reset_post("The reports of my reset button being lost are greatly exaggerated\n\nDay 10/ Reset") == "announce"; n += 1
    assert classify_reset_post("Therefore the reset has been processed. Enjoy!") == "done"; n += 1
    _tz = [{"at": "2026-10-15T10:00:00+09:00", "text": "Landing within the next 2 hours", "url": "a"},
           {"at": "2026-10-15T02:00:00Z", "text": "Reset done and propagated.", "url": "b"}]
    assert codex_reset_state(_tz, datetime.datetime(2026, 10, 15, 3, 0, tzinfo=_u))["state"] == "just_done", "문자열 비교로 시각을 잘못 본다"; n += 1
    assert codex_reset_state([{"at": "2027-01-01T00:00:00Z", "text": "Landing today", "url": "x"}], _n) is None, "미래 글"; n += 1
    assert codex_reset_state([{"at": "garbage", "text": "x"}, {"at": None}], _n) is None and codex_reset_state(None, _n) is None; n += 1
    _nowp = datetime.datetime(2026, 10, 22, 12, 0, tzinfo=datetime.timezone.utc)
    _rw = lambda rem, d: [{"vendor": "codex", "window": "weekly", "remaining": rem,
                           "reset": (_nowp - datetime.timedelta(days=d) + datetime.timedelta(days=7)).isoformat()}]
    assert codex_pace(_rw(0.78, 2.0), _nowp)["behind"] is True; n += 1       # 2일·22% 사용 → 목표 67%
    assert codex_pace(_rw(0.30, 2.0), _nowp)["behind"] is False; n += 1      # 70% 사용 → 정상
    assert codex_pace(_rw(0.99, 0.5), _nowp)["behind"] is False; n += 1      # 1일 미만은 경고 안 함
    assert codex_pace([], _nowp) is None; n += 1
    assert "뒤처짐" in fmt_codex_pace(_rw(0.78, 2.0), _nowp)[0] and "75%" in fmt_codex_pace(_rw(0.78, 2.0), _nowp)[0]; n += 1
    assert fmt_codex_pace(_rw(0.30, 2.0), _nowp)[0].startswith("ℹ️"); n += 1
    # 261108 — 주간 창 0% + 크레딧 잔액 > 0 이면 🔴 소진·차단이 아니라 🟡 「크레딧으로 사용 가능」
    _rl = {"limit_id": "codex", "primary": None,
           "secondary": {"window_minutes": 10080, "used_percent": 100, "resets_at": 1894000000},
           "credits": {"has_credits": True, "unlimited": False, "balance": "54082.4"}}
    _cr = parse_codex_rate_limits(_rl, "t")
    _wk = next(r for r in _cr if r["window"] == "weekly")
    assert _wk["credit_covered"] == 54082 and fmt(_wk).startswith("🟡") and "크레딧으로 사용 가능" in fmt(_wk); n += 1
    _w = warnings("codex", None, _cr)
    assert len(_w) == 1 and _w[0].startswith("🟡") and "실패할 것이다" not in _w[0]; n += 1
    _v = fmt_codex_verdict(_cr)
    assert len(_v) == 1 and "사용 가능" in _v[0] and "차단" not in _v[0].replace("차단 아님", ""); n += 1
    _rl["credits"] = {"has_credits": False, "unlimited": False, "balance": "0"}   # 크레딧도 0 → 진짜 차단
    _c0 = parse_codex_rate_limits(_rl, "t")
    _w0 = next(r for r in _c0 if r["window"] == "weekly")
    assert "credit_covered" not in _w0 and fmt(_w0).startswith("🔴"); n += 1
    assert warnings("codex", None, _c0)[0].startswith("🔴") and "차단" in fmt_codex_verdict(_c0)[0]; n += 1
    print(f"quota 자체 테스트 통과 ✅ ({n}개 단언)")
    return 0


if __name__ == "__main__":
    import sys
    if "--self-test" in sys.argv:
        raise SystemExit(_self_test())
    if "--codex-feed" in sys.argv:        # 뒤에서 띄운다: quota.py --codex-feed <캐시경로>
        fetch_codex_feed(pathlib.Path(sys.argv[sys.argv.index("--codex-feed") + 1]))
        raise SystemExit(0)
    if "--refresh" in sys.argv:          # fanout 이 뒤에서 띄운다: quota.py --refresh grok <캐시경로>
        i = sys.argv.index("--refresh")
        cached(sys.argv[i + 1], pathlib.Path(sys.argv[i + 2]), fresh=True)
        raise SystemExit(0)
    for v, q in QUERIES.items():
        for r in q():
            print(fmt(r))
