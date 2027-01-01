#!/usr/bin/env python3
"""대행 창구가 돌리는 코드를 **볼트 밖 사본**(`~/apps/fanout/`)으로 내보낸다 (261231·270101 team-infra 안).

왜: 창구 데몬은 샌드박스 밖 권한으로 돈다. 코드가 볼트 안에 있으면 Codex 직원이 `spool.py`·`fanout.py` 를 고쳤을 때 그 코드가
바깥 권한으로 돈다. 사본은 볼트 밖(직원 샌드박스가 쓰기 못 하는 자리)에 있고, **판을 올릴 때만** 이 스크립트로 갱신한다.

복사: src/ · scripts/(extract_response 등 fanout 이 읽음) · config/ (+ 사다리표 스냅샷 config/ladder/ — 형제 audit 폴더가 사본에는 없으므로). 사본에 MANIFEST.sha256 · VERSION 을 남기고
끝나면 파일을 읽기 전용으로 잠근다. `--restart` 면 창구를 다시 켠다(요청은 창구의 재시작 복구로 잃지 않는다).

    python3 scripts/publish_spool_copy.py [--dest ~/apps/fanout] [--restart] [--check]
--check: 사본이 원본과 같은지(해시)만 본다 — 다르면 1. 코드를 고치고 나서 사본을 안 갱신한 채 두는 것을 막는 점검이다."""
import argparse, hashlib, os, pathlib, shutil, stat, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent.parent
LABEL = "com.board-mail.fanout-spool"


TOP = ("README.md",)          # 자체 시험이 읽는 최상위 문서(런타임엔 안 쓴다)


def files(root: pathlib.Path):
    for t in TOP:
        if (root / t).is_file():
            yield pathlib.Path(t)
    for sub in ("src", "config", "scripts"):
        for f in sorted((root / sub).rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix not in (".pyc",) and not f.name.startswith("."):
                yield f.relative_to(root)


def digest(root: pathlib.Path) -> dict:
    return {str(r): hashlib.sha256((root / r).read_bytes()).hexdigest() for r in files(root)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dest", default=os.path.expanduser("~/apps/fanout"))
    ap.add_argument("--restart", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    dest = pathlib.Path(a.dest).expanduser()
    src_h = digest(HERE)
    if a.check:
        dst_h = digest(dest) if dest.exists() else {}
        diff = sorted(k for k in set(src_h) | set(dst_h) if src_h.get(k) != dst_h.get(k) and not k.startswith("config/ladder/"))
        print("사본이 원본과 같다 ✅" if not diff else f"사본이 원본과 다르다 ({len(diff)}개): " + ", ".join(diff[:8]))
        return 1 if diff else 0
    if dest.exists():                                   # 잠긴 사본은 쓰기 권한을 잠시 푼다
        for f in [dest] + sorted(dest.rglob("*")):
            try:
                f.chmod(f.stat().st_mode | stat.S_IWUSR | (stat.S_IXUSR if f.is_dir() else 0))
            except OSError:
                pass
        for sub in ("src", "config", "scripts"):
            shutil.rmtree(dest / sub, ignore_errors=True)
    for r in files(HERE):
        t = dest / r
        t.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(HERE / r, t)
    subprocess.run([sys.executable, str(HERE / "scripts" / "sync_ladder_snapshot.py"), "--dest", str(dest)], check=False,
                   capture_output=True)
    ver = subprocess.run([sys.executable, "-c", "import sys;sys.path.insert(0,'src');import version;print(version.TOOL_VERSION)"],
                         cwd=str(dest), capture_output=True, text=True).stdout.strip()
    allh = digest(dest)
    (dest / "MANIFEST.sha256").write_text("".join(f"{h}  {k}\n" for k, h in sorted(allh.items())), encoding="utf-8")
    (dest / "VERSION").write_text(ver + "\n", encoding="utf-8")
    for f in [p for p in dest.rglob("*") if p.is_file()]:
        f.chmod(0o444)
    for d_ in [p for p in dest.rglob("*") if p.is_dir()] + [dest]:
        d_.chmod(0o555)
    print(f"✅ 사본 {dest} · 판 {ver} · 파일 {len(allh)}개 · 읽기 전용")
    if a.restart:
        r = subprocess.run(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{LABEL}"], capture_output=True, text=True)
        print("창구 다시 켬" if r.returncode == 0 else f"창구 재기동 실패: {r.stderr.strip()[:120]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
