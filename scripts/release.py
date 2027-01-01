#!/usr/bin/env python3
"""fanout 판 내보내기 — 한 번에 바꾸고 한 명령으로 되돌린다 (270101 team-infra: 제자리 수정으로 호출 136건이 죽은 사고의 구조적 대책).

  python3 scripts/release.py --release       작업본(git HEAD, 깨끗해야 함) → 판 폴더를 통째로 만들고 시험을 통과시킨 뒤 `current` 를 한 번에 바꾼다
  python3 scripts/release.py --rollback      직전 판으로 `current` 를 되돌린다(한 명령)
  python3 scripts/release.py --status        지금 판·이전 판·폴더 목록
  python3 scripts/release.py --gc            오래돼 안 쓰는 옛 판을 치운다(현재·직전·24시간 안의 판은 남긴다)
  python3 scripts/release.py --check         `current` 의 파일 해시가 판 안 MANIFEST 와 같은지

구조: ~/apps/fanout_rel/releases/<버전>-<커밋>/ (읽기 전용) · ~/apps/fanout_rel/current → 그 중 하나(링크). 볼트의 src·config·scripts 는 current 를 가리키는 링크다.
🔴 **이미 도는 호출은 시작한 판을 끝까지 쓴다**: 진입 파일이 시작할 때 자기 폴더의 **실제 경로**(링크 풀린)를 잡아 sys.path 에 고정한다 — 도는 중 링크가 바뀌어도
늦은 `import` 가 새 판을 끌어오지 않는다. 옛 판은 24시간 안에는 치우지 않는다(호출 상한 60분).
FANOUT_HOME 으로 루트를 바꿀 수 있다(시험용).
"""
import argparse, datetime, hashlib, os, pathlib, re, shutil, subprocess, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent.parent
ROOT = pathlib.Path(os.environ.get("FANOUT_HOME") or pathlib.Path.home() / "apps" / "fanout_rel")
REL = ROOT / "releases"
CUR = ROOT / "current"
HIST = ROOT / "history.txt"
KEEP_HOURS = 24


def sh(*a, cwd=None, check=True, env=None):
    r = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env)
    if check and r.returncode:
        raise SystemExit(f"실패: {' '.join(a)}\n{(r.stdout + r.stderr)[-800:]}")
    return r


def unlock(p):
    for q in [p] + list(p.rglob("*")):
        try:
            os.chmod(q, 0o755 if q.is_dir() else 0o644)
        except OSError:
            pass


def lock(p):
    for q in sorted(p.rglob("*"), reverse=True):
        if q.is_symlink():
            continue
        os.chmod(q, 0o555 if q.is_dir() or os.access(q, os.X_OK) else 0o444)
    os.chmod(p, 0o555)


def manifest(d):
    out = []
    for f in sorted(d.rglob("*")):
        if f.is_file() and not f.is_symlink() and f.name != "MANIFEST.sha256" and "__pycache__" not in f.parts:
            out.append(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(d)}")
    return "\n".join(out) + "\n"


def cur_target():
    try:
        return pathlib.Path(os.path.realpath(CUR)) if CUR.exists() else None
    except OSError:
        return None


def swap(target: pathlib.Path):
    """`current` 를 target 으로 **한 번에** 바꾼다(임시 링크를 만들고 덮어쓴다 — 중간 상태가 없다)."""
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = ROOT / f".current.{os.getpid()}"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    os.symlink(target, tmp)
    os.replace(tmp, CUR)
    with HIST.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now().isoformat(timespec='seconds')} {target.name}\n")


def verify(d: pathlib.Path, py=sys.executable):
    """판 폴더 안에서: 모듈 불러오기 · --version · 자체 시험(fanout·spool·slots·android_spool). 하나라도 틀리면 종료."""
    src = d / "src"
    mods = sorted(p.stem for p in src.glob("*.py") if p.stem != "fanout")
    code = "import sys,importlib;sys.path.insert(0,%r);[importlib.import_module(m) for m in %r]" % (str(src), mods)
    r = sh(py, "-B", "-c", code, check=False, cwd=str(d))
    if r.returncode:
        raise SystemExit(f"불러오기 실패:\n{(r.stdout + r.stderr)[-600:]}")
    v = sh(py, "-B", str(src / "fanout.py"), "--version", cwd=str(d)).stdout.strip()
    for t in (["fanout.py", "--self-test"], ["spool.py", "--self-test"], ["slots.py", "--self-test"], ["android_spool.py", "--self-test"]):
        if not (src / t[0]).exists():
            continue
        r = sh(py, "-B", str(src / t[0]), t[1], check=False, cwd=str(d), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        if r.returncode:
            raise SystemExit(f"{t[0]} 자체 시험 실패:\n{(r.stdout + r.stderr)[-900:]}")
    return v


DOCS = ("README.md", "CHANGELOG.md", "QUICKSTART.md", "TOOL_CONTRACT.md", "VENDOR_LADDER.md", "VERSION_HISTORY.md")


def sync_docs():
    """문서는 볼트 프로젝트 폴더가 정본이다(사람이 거기서 고친다). 내보내기 전에 작업본으로 가져와 커밋한다 — 판 안 시험이 같은 문서를 본다."""
    vault = pathlib.Path(os.environ.get("FANOUT_VAULT") or pathlib.Path.home() / "Brain" / "Code" / "d260817_multivendor_cli_wiring")
    ch = []
    for n in DOCS:
        v, w = vault / n, HERE / n
        if v.is_file() and (not w.exists() or v.read_bytes() != w.read_bytes()):
            shutil.copy2(v, w)
            ch.append(n)
    if ch:
        sh("git", "add", *ch, cwd=str(HERE))
        sh("git", "-c", "user.name=fanout maintainers", "-c", "user.email=noreply@example.invalid", "commit", "-qm", "문서 동기화(볼트 → 작업본): " + ", ".join(ch), cwd=str(HERE))
        print("문서 동기화:", ", ".join(ch))


def release(skip_tests=False):
    sync_docs()
    st = sh("git", "status", "--porcelain", cwd=str(HERE)).stdout.strip()
    if st:
        raise SystemExit("작업본에 커밋 안 된 변경이 있다 — 커밋한 뒤 내보낸다:\n" + st[:400])
    ver = re.search(r'TOOL_VERSION\s*=\s*"([^"]+)"', (HERE / "src" / "version.py").read_text(encoding="utf-8")).group(1)
    sha = sh("git", "rev-parse", "--short=8", "HEAD", cwd=str(HERE)).stdout.strip()
    name = f"{ver}-{sha}"
    final = REL / name
    if final.exists():
        print(f"이미 있는 판이다: {name} — `current` 만 맞춘다")
    else:
        REL.mkdir(parents=True, exist_ok=True)
        tmp = pathlib.Path(tempfile.mkdtemp(prefix=".build-", dir=REL))
        try:
            ar = subprocess.run(["git", "archive", "HEAD"], cwd=str(HERE), capture_output=True, check=True)
            subprocess.run(["tar", "-x", "-C", str(tmp)], input=ar.stdout, check=True)
            sh(sys.executable, str(HERE / "scripts" / "sync_ladder_snapshot.py"), "--dest", str(tmp), check=False)   # 형제 audit 폴더가 없는 자리의 --tier 용 스냅샷
            (tmp / "VERSION").write_text(ver + "\n", encoding="utf-8")
            (tmp / "COMMIT").write_text(sha + "\n", encoding="utf-8")
            if not skip_tests:
                print(f"✅ 판 시험 통과: {verify(tmp)}")
            for p in list(tmp.rglob("__pycache__")):
                shutil.rmtree(p, ignore_errors=True)
            (tmp / "MANIFEST.sha256").write_text(manifest(tmp), encoding="utf-8")
            lock(tmp)
            os.rename(tmp, final)
        except BaseException:
            unlock(tmp)
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    prev = cur_target()
    swap(final)
    try:   # 코드 원본 백업: 볼트(iCloud 백업 대상) 프로젝트 폴더에 git bundle 을 갱신한다 — src 가 링크라 볼트 백업엔 코드가 없다
        vault = pathlib.Path(os.environ.get("FANOUT_VAULT") or pathlib.Path.home() / "Brain" / "Code" / "d260817_multivendor_cli_wiring")
        if vault.is_dir():
            (vault / "_backup").mkdir(exist_ok=True)
            sh("git", "bundle", "create", str(vault / "_backup" / "fanout-work.bundle"), "--all", cwd=str(HERE))
    except SystemExit as e:
        print("⚠️ 백업 번들 실패:", e)
    print(f"✅ 내보냈다: current → {name}" + (f"  (이전: {prev.name})" if prev and prev != final else ""))


def rollback():
    lines = [l.split()[1] for l in HIST.read_text(encoding="utf-8").splitlines() if l.strip()] if HIST.exists() else []
    cur = cur_target().name if cur_target() else None
    cand = next((x for x in reversed(lines) if x != cur and (REL / x).is_dir()), None)
    if not cand:
        raise SystemExit("되돌릴 이전 판이 없다")
    swap(REL / cand)
    print(f"↩️ 되돌렸다: current → {cand}")


def status():
    t = cur_target()
    print(f"current → {t.name if t else '(없음)'}")
    for d in sorted(REL.glob("[0-9]*"), key=lambda p: p.stat().st_mtime):
        print(f"  {'*' if t and d == t else ' '} {d.name}  {(time.time() - d.stat().st_mtime) / 3600:5.1f}시간 전")


def gc():
    t = cur_target()
    hist = [l.split()[1] for l in HIST.read_text(encoding="utf-8").splitlines() if l.strip()] if HIST.exists() else []
    keep = {t.name if t else None}
    for x in reversed(hist):                      # 직전 판 하나
        if x not in keep:
            keep.add(x)
            break
    n = 0
    for d in REL.glob("[0-9]*"):
        if d.name in keep or (time.time() - d.stat().st_mtime) < KEEP_HOURS * 3600:
            continue
        unlock(d)
        shutil.rmtree(d, ignore_errors=True)
        n += 1
        print("치웠다:", d.name)
    print(f"옛 판 {n}개를 치웠다")


def check():
    t = cur_target()
    if not t:
        raise SystemExit("current 가 없다")
    ok = (t / "MANIFEST.sha256").read_text(encoding="utf-8") == manifest(t)
    print("✅ 판이 MANIFEST 와 같다" if ok else "🛑 판 파일이 MANIFEST 와 다르다")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    for k in ("release", "rollback", "status", "gc", "check"):
        g.add_argument("--" + k, action="store_true")
    ap.add_argument("--skip-tests", action="store_true")
    a = ap.parse_args()
    if a.release:
        release(a.skip_tests)
    elif a.rollback:
        rollback()
    elif a.status:
        status()
    elif a.gc:
        gc()
    else:
        raise SystemExit(check())
