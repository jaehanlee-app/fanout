#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""안드로이드 대행 창구 — 샌드박스 안 직원은 서명 키·에뮬레이터·adb 를 못 쓴다(종료 132). 샌드박스 밖 데몬이 대신 한다. 261225 team-infra(사용자).

  직원(어느 벤더든)                      데몬(launchd · 샌드박스 밖)
  python3 src/android_spool.py --app 앱 --apk <경로> --tasks sign,install,test,screenshot
        ──req/<id>.json──▶  서명(키는 데몬만) → 에뮬레이터 부팅 → 설치 → 실행 스모크 → 스크린샷
        ◀──res/<id>.json──  성공 여부 · 단계별 결과 · 파일 경로(서명 APK·로그·스크린샷)

안전: 허용 APK 는 `Brain/Code/*` 아래 .apk 만 · 앱 이름은 [a-z0-9_] · 일은 sign·install·test·screenshot 만 · 동시 1개 ·
서명 키는 `~/.config/<앱>/{upload.jks,storepass}`(700/600) — 없으면 데몬이 만든다. **키·비밀번호 값은 출력·결과·로그 어디에도 안 쓴다.**
쓰는 법: --daemon | --status | --self-test | (요청) --app A --apk P [--tasks ...]"""
from __future__ import annotations

import json, os, pathlib, re, secrets, shutil, subprocess, sys, time

SDK = pathlib.Path(os.environ.get("ANDROID_SDK_ROOT") or "/opt/homebrew/share/android-commandlinetools")
BRAIN_CODE = pathlib.Path(os.environ.get("BRAIN_CODE_ROOT") or "/Users/<you>/Brain/Code")
AVD = os.environ.get("ANDROID_AVD") or "ci36"
TASKS = ("sign", "install", "test", "screenshot")
STALE_SEC = 30
MAX_APK = 300 * 1024 * 1024


def spool_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get("ANDROID_SPOOL_DIR") or (pathlib.Path.home() / ".brain_runs" / "android_spool"))


def _dirs(base):
    d = {n: base / n for n in ("req", "res", "work", "out")}
    for p in d.values():
        p.mkdir(parents=True, exist_ok=True)
    return d


def validate(req: dict):
    if not isinstance(req, dict):
        return "요청 모양이 아니다"
    if not re.fullmatch(r"[A-Za-z0-9._-]{4,80}", str(req.get("id") or "")):
        return "id 모양이 아니다"
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,29}", str(req.get("app") or "")):
        return "app 은 소문자·숫자·밑줄 2~30자다"
    t = req.get("tasks")
    if not isinstance(t, list) or not t or any(x not in TASKS for x in t):
        return f"tasks 는 {'·'.join(TASKS)} 중에서 고른다"
    apk = req.get("apk")
    if not isinstance(apk, str) or not apk.endswith(".apk"):
        return "apk 는 .apk 경로다"
    try:
        real = pathlib.Path(apk).resolve(strict=True)
        root = BRAIN_CODE.resolve()
    except Exception:
        return "apk 파일이 없다"
    if root not in real.parents:
        return f"apk 는 `{BRAIN_CODE}/` 아래만 허용한다"
    if not real.is_file() or real.stat().st_size > MAX_APK:
        return "apk 가 파일이 아니거나 300MB 를 넘는다"
    return None


def _tool(name: str) -> str:
    for p in sorted((SDK / "build-tools").glob(f"*/{name}"), reverse=True):
        return str(p)
    return shutil.which(name) or name


def _adb() -> str:
    return shutil.which("adb") or str(SDK / "platform-tools" / "adb")


def _java_home() -> str | None:
    for c in (os.environ.get("JAVA_HOME"), "/opt/homebrew/opt/openjdk@17", "/opt/homebrew/opt/openjdk", "/opt/homebrew/opt/openjdk@27"):
        if c and (pathlib.Path(c) / "bin" / "java").exists():
            return c
    return None


def _env() -> dict:
    e = dict(os.environ)
    jh = _java_home()
    if jh:
        e["JAVA_HOME"] = jh
        e["PATH"] = f"{jh}/bin:" + e.get("PATH", "")
    e["PATH"] = e.get("PATH", "") + f":/opt/homebrew/bin:{SDK}/platform-tools"
    return e


def _run(cmd, timeout=300, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, env=_env(), **kw)


def ensure_key(app: str) -> pathlib.Path:
    """`~/.config/<app>/upload.jks` — 없으면 만든다. 비밀번호는 파일에만 쓰고 어디에도 출력하지 않는다."""
    d = pathlib.Path.home() / ".config" / app
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    ks, pw = d / "upload.jks", d / "storepass"
    if not ks.exists():
        if not pw.exists():
            pw.write_text(secrets.token_urlsafe(24), encoding="utf-8")
            os.chmod(pw, 0o600)
        r = _run(["keytool", "-genkeypair", "-keystore", str(ks), "-storepass:file", str(pw), "-keypass:file", str(pw),
                  "-alias", "upload", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", f"CN={app}"], timeout=60)
        if r.returncode != 0:
            raise RuntimeError("키 생성 실패(keytool)")
        os.chmod(ks, 0o600)
    return ks


def _scrub(txt: str, app: str) -> str:
    """결과에 비밀번호가 새지 않게 — storepass 값이 보이면 지운다."""
    try:
        pw = (pathlib.Path.home() / ".config" / app / "storepass").read_text(encoding="utf-8").strip()
        if pw:
            txt = txt.replace(pw, "***")
    except OSError:
        pass
    return txt


def step_sign(req, wd, out):
    app = req["app"]
    ks = ensure_key(app)
    pw = ks.parent / "storepass"
    aligned = wd / "aligned.apk"
    signed = out / f"{app}-signed.apk"
    r = _run([_tool("zipalign"), "-p", "-f", "4", req["apk"], str(aligned)], timeout=120)
    if r.returncode != 0:
        return False, "zipalign 실패: " + _scrub(r.stderr or r.stdout, app)[-300:]
    r = _run([_tool("apksigner"), "sign", "--ks", str(ks), "--ks-pass", f"file:{pw}", "--out", str(signed), str(aligned)], timeout=120)
    if r.returncode != 0:
        return False, "apksigner 실패: " + _scrub(r.stderr or r.stdout, app)[-300:]
    v = _run([_tool("apksigner"), "verify", str(signed)], timeout=60)
    return v.returncode == 0, f"서명·검증 {'통과' if v.returncode == 0 else '실패'} → {signed.name}"


def emulator_up(wd) -> tuple:
    """(adb 장치 이름, 우리가 띄웠나 프로세스)."""
    adb = _adb()
    out = _run([adb, "devices"], timeout=30).stdout
    m = re.search(r"^(emulator-\d+)\s+device", out, re.M)
    if m:
        return m.group(1), None
    emu = SDK / "emulator" / "emulator"
    log = open(wd / "emulator.log", "w")
    proc = subprocess.Popen([str(emu), "-avd", AVD, "-no-window", "-no-audio", "-no-boot-anim", "-gpu", "swiftshader_indirect", "-no-snapshot-save"],
                            stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True, env=_env())
    t0 = time.time()
    while time.time() - t0 < 300:
        if proc.poll() is not None:
            raise RuntimeError(f"에뮬레이터가 종료됐다(코드 {proc.returncode}) — {wd / 'emulator.log'}")
        out = _run([adb, "devices"], timeout=30).stdout
        m = re.search(r"^(emulator-\d+)\s+device", out, re.M)
        if m:
            b = _run([adb, "-s", m.group(1), "shell", "getprop", "sys.boot_completed"], timeout=30).stdout.strip()
            if b == "1":
                return m.group(1), proc
        time.sleep(3)
    proc.terminate()
    raise RuntimeError("에뮬레이터 부팅이 300초 안에 안 끝났다")


def pkg_info(apk: str):
    """(패키지, 실행 액티비티 또는 None)"""
    r = _run([_tool("aapt2"), "dump", "badging", apk], timeout=60)
    p = re.search(r"package: name='([^']+)'", r.stdout)
    a = re.search(r"launchable-activity: name='([^']+)'", r.stdout)
    return (p.group(1) if p else None, a.group(1) if a else None)


def process(req: dict, base: pathlib.Path) -> dict:
    d = _dirs(base)
    rid = req["id"]
    wd, out = d["work"] / rid, d["out"] / rid
    wd.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    steps, files = [], []
    t0 = time.time()
    tasks = [t for t in TASKS if t in req["tasks"]]
    apk_to_install = req["apk"]
    ok_all = True
    proc = None
    dev = None
    try:
        if "sign" in tasks:
            ok, note = step_sign(req, wd, out)
            steps.append({"name": "sign", "ok": ok, "note": note})
            ok_all &= ok
            if ok:
                apk_to_install = str(out / f"{req['app']}-signed.apk")
                files.append(apk_to_install)
        need_dev = any(t in tasks for t in ("install", "test", "screenshot"))
        if need_dev and ok_all:
            dev, proc = emulator_up(wd)
            steps.append({"name": "emulator", "ok": True, "note": f"{dev}{' (이번에 띄움)' if proc else ' (이미 켜져 있음)'}"})
        pkg, act = pkg_info(apk_to_install) if need_dev and ok_all else (None, None)
        adb = _adb()
        if "install" in tasks and ok_all:
            r = _run([adb, "-s", dev, "install", "-r", apk_to_install], timeout=240)
            ok = r.returncode == 0 and "Success" in r.stdout
            steps.append({"name": "install", "ok": ok, "note": (r.stdout + r.stderr).strip()[-300:]})
            ok_all &= ok
        if "test" in tasks and ok_all and pkg:
            _run([adb, "-s", dev, "logcat", "-c"], timeout=30)
            if act:
                _run([adb, "-s", dev, "shell", "am", "start", "-W", "-n", f"{pkg}/{act}"], timeout=90)
            else:
                _run([adb, "-s", dev, "shell", "monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1"], timeout=60)
            time.sleep(6)
            alive = _run([adb, "-s", dev, "shell", "pidof", pkg], timeout=30).stdout.strip()
            lg = _run([adb, "-s", dev, "logcat", "-d", "-t", "400"], timeout=60).stdout
            (out / "logcat.txt").write_text(lg, encoding="utf-8")
            files.append(str(out / "logcat.txt"))
            crashed = "FATAL EXCEPTION" in lg and pkg in lg
            ok = bool(alive) and not crashed
            steps.append({"name": "test", "ok": ok, "note": f"{pkg} 프로세스 {'살아 있음' if alive else '없음'} · 크래시 {'있음' if crashed else '없음'}"})
            ok_all &= ok
        if "screenshot" in tasks and ok_all and dev:
            png = out / "screen.png"
            r = subprocess.run([adb, "-s", dev, "exec-out", "screencap", "-p"], capture_output=True, timeout=60, stdin=subprocess.DEVNULL, env=_env())
            png.write_bytes(r.stdout)
            ok = r.returncode == 0 and len(r.stdout) > 1000
            steps.append({"name": "screenshot", "ok": ok, "note": f"{len(r.stdout)} bytes"})
            if ok:
                files.append(str(png))
            ok_all &= ok
    except Exception as e:
        steps.append({"name": "error", "ok": False, "note": _scrub(f"{type(e).__name__}: {e}", req["app"])[:300]})
        ok_all = False
    finally:
        if proc is not None:
            try:
                _run([_adb(), "-s", dev, "emu", "kill"], timeout=30)
            except Exception:
                pass
            try:
                proc.wait(timeout=20)
            except Exception:
                proc.kill()
    return {"id": rid, "ok": bool(ok_all), "steps": steps, "files": files, "out": str(out), "seconds": round(time.time() - t0, 1), "app": req["app"]}


def _write_res(rd, rid, obj):
    tmp = rd / f".{rid}.tmp"
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    tmp.replace(rd / f"{rid}.json")


def cleanup_old(d: dict, days: int = 3) -> int:
    """out·work·res 의 3일 넘은 항목 삭제(서명 APK·스크린샷이 쌓인다). 창구 폴더 안만."""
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


def daemon_loop(base=None, once=False, poll=2.0, handler=process):
    base = base or spool_dir()
    d = _dirs(base)
    last_clean = 0.0
    while True:
        if time.time() - last_clean > 3600:
            last_clean = time.time()
            cleanup_old(d)
        (base / "alive").write_text(json.dumps({"pid": os.getpid(), "ts": time.time()}), encoding="utf-8")
        did = False
        for p in sorted(d["req"].glob("*.json")):
            rid = p.stem
            did = True
            try:
                req = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                _write_res(d["res"], rid, {"id": rid, "ok": False, "steps": [{"name": "read", "ok": False, "note": "요청을 못 읽었다"}]})
                p.unlink(missing_ok=True)
                continue
            req["id"] = req.get("id") or rid
            err = validate(req) if req["id"] == rid else "id 가 파일 이름과 다르다"
            if err:
                _write_res(d["res"], rid, {"id": rid, "ok": False, "steps": [{"name": "validate", "ok": False, "note": "거부: " + err}]})
            else:
                try:
                    res = handler(req, base)
                except Exception as e:
                    res = {"id": rid, "ok": False, "steps": [{"name": "error", "ok": False, "note": f"{type(e).__name__}"}]}
                _write_res(d["res"], rid, res)
            p.unlink(missing_ok=True)
        if once and not did:
            return
        if once and did:
            return
        time.sleep(poll)


def daemon_alive(base=None) -> bool:
    try:
        j = json.loads(((base or spool_dir()) / "alive").read_text(encoding="utf-8"))
        return time.time() - float(j["ts"]) < STALE_SEC
    except Exception:
        return False


def client(app, apk, tasks, wait=1500) -> int:
    base = spool_dir()
    if not daemon_alive(base):
        print("🛑 안드로이드 대행 창구 데몬이 안 떠 있다(하트비트 없음) — team-infra 에 알려라(launchd com.board-mail.android-spool).", file=sys.stderr)
        return 3
    req = {"id": f"{time.strftime('%y%m%d-%H%M%S')}-{secrets.token_hex(3)}", "app": app, "apk": str(pathlib.Path(apk).resolve()), "tasks": tasks}
    err = validate(req)
    if err:
        print(f"🛑 요청 거부: {err}", file=sys.stderr)
        return 2
    d = _dirs(base)
    tmp = d["req"] / f".{req['id']}.tmp"
    tmp.write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
    tmp.replace(d["req"] / f"{req['id']}.json")
    print(f"📮 안드로이드 창구에 맡겼다({req['id']}) — 기다린다…", file=sys.stderr)
    resp = d["res"] / f"{req['id']}.json"
    t0 = time.time()
    while time.time() - t0 < wait:
        if resp.exists():
            break
        time.sleep(2)
    else:
        print(f"🛑 {wait}초 안에 응답이 없다({req['id']})", file=sys.stderr)
        return 124
    res = json.loads(resp.read_text(encoding="utf-8"))
    print(("✅ 성공" if res.get("ok") else "❌ 실패") + f" · {res.get('seconds', '?')}초 · 결과 폴더 {res.get('out')}")
    for s in res.get("steps", []):
        print(f"  {'✔' if s['ok'] else '✖'} {s['name']}: {s['note']}")
    for f in res.get("files", []):
        print(f"  📎 {f}")
    return 0 if res.get("ok") else 1


def _self_test() -> int:
    import tempfile
    n = 0
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        global BRAIN_CODE
        old = BRAIN_CODE
        BRAIN_CODE = td / "Code"
        (BRAIN_CODE / "p").mkdir(parents=True)
        good = BRAIN_CODE / "p" / "a.apk"
        good.write_bytes(b"x")
        outside = td / "b.apk"
        outside.write_bytes(b"x")
        link = BRAIN_CODE / "p" / "l.apk"
        link.symlink_to(outside)
        base = {"id": "t-0001", "app": "boardgame", "tasks": ["sign", "test"], "apk": str(good)}
        try:
            assert validate(base) is None; n += 1
            for bad in ({"apk": str(outside)}, {"apk": str(link)}, {"apk": str(BRAIN_CODE / "p" / "none.apk")}, {"apk": str(good) + "x"},
                        {"app": "Bad App"}, {"app": "../x"}, {"tasks": ["sign", "shell"]}, {"tasks": []}, {"id": "../x"}):
                assert validate({**base, **bad}), bad; n += 1
            sp = td / "sp"
            d = _dirs(sp)
            (d["req"] / "t-0001.json").write_text(json.dumps(base), encoding="utf-8")
            (d["req"] / "t-bad1.json").write_text(json.dumps({**base, "id": "t-bad1", "apk": str(outside)}), encoding="utf-8")
            daemon_loop(sp, once=True, poll=0.1, handler=lambda r, b: {"id": r["id"], "ok": True, "steps": [], "files": [], "out": "x"})
            assert json.loads((d["res"] / "t-0001.json").read_text())["ok"] is True; n += 1
            r2 = json.loads((d["res"] / "t-bad1.json").read_text())
            assert r2["ok"] is False and "거부" in r2["steps"][0]["note"]; n += 1
            assert daemon_alive(sp); n += 1
            assert _scrub("a SECRETPW b", "no_such_app") == "a SECRETPW b"; n += 1
            old_dir = d["out"] / "old1"; old_dir.mkdir(); os.utime(old_dir, (1, 1))
            assert cleanup_old(d) >= 1 and not old_dir.exists(); n += 1
        finally:
            BRAIN_CODE = old
    return n


def main():
    import argparse
    p = argparse.ArgumentParser(description="안드로이드 대행 창구")
    p.add_argument("--daemon", action="store_true")
    p.add_argument("--status", action="store_true")
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--app")
    p.add_argument("--apk")
    p.add_argument("--tasks", default="sign,install,test,screenshot")
    p.add_argument("--wait", type=int, default=1500)
    a = p.parse_args()
    if a.self_test:
        print(f"android_spool 자체 시험 통과 ✅ ({_self_test()}개 단언)")
    elif a.status:
        print(f"데몬: {'살아 있다' if daemon_alive() else '안 떠 있다'} · 폴더 {spool_dir()}")
    elif a.daemon:
        print(f"안드로이드 대행 창구 데몬 시작 · {spool_dir()}", flush=True)
        daemon_loop()
    elif a.app and a.apk:
        sys.exit(client(a.app, a.apk, [t.strip() for t in a.tasks.split(",") if t.strip()], a.wait))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
