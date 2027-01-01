#!/usr/bin/env python3
"""볼트 프로젝트의 src·config·scripts 를 판 폴더의 `current` 를 가리키는 링크로 바꾼다(270101 team-infra 원자 내보내기).
부르는 길 `Code/d260817_multivendor_cli_wiring/src/fanout.py` 는 그대로 — 데스크가 고칠 것이 없다.
  python3 scripts/install_vault_links.py            링크로 바꾼다 (도는 호출이 있으면 멈춘다 — --force 로 무시)
  python3 scripts/install_vault_links.py --revert   옛 폴더(.pre_release_*)로 되돌린다(한 명령)
옛 폴더는 `.pre_release_<이름>` 으로 프로젝트 안에 남긴다(되돌리기용)."""
import argparse, os, pathlib, subprocess, sys, time

VAULT = pathlib.Path(os.environ.get("FANOUT_VAULT") or pathlib.Path.home() / "Brain" / "Code" / "d260817_multivendor_cli_wiring")
ROOT = pathlib.Path(os.environ.get("FANOUT_HOME") or pathlib.Path.home() / "apps" / "fanout_rel")
NAMES = ("src", "config", "scripts")


def running():
    out = subprocess.run(["pgrep", "-fl", r"d260817_multivendor_cli_wiring/(src|scripts)/|fanout_rel/.*/src/fanout\.py"], capture_output=True, text=True).stdout
    me = str(os.getpid())
    return [l for l in out.splitlines() if l and not l.startswith(me + " ") and "install_vault_links" not in l and "pgrep" not in l and "--daemon" not in l]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--revert", action="store_true"); ap.add_argument("--force", action="store_true"); ap.add_argument("--wait-quiet", type=int, metavar="분", help="도는 호출이 없어질 때까지 최대 N분 기다렸다가 바꾼다(없어진 순간 바로)")
    a = ap.parse_args()
    if a.revert:
        for n in NAMES:
            old = VAULT / f".pre_release_{n}"
            if not old.is_dir():
                raise SystemExit(f"되돌릴 옛 폴더가 없다: {old}")
        for n in NAMES:
            cur = VAULT / n
            tmp = VAULT / f".link_{n}"
            if cur.is_symlink():
                cur.rename(tmp)
            os.rename(VAULT / f".pre_release_{n}", cur)
            if tmp.is_symlink():
                tmp.unlink()
        print("↩️ 옛 폴더로 되돌렸다")
        return 0
    if not (ROOT / "current" / "src" / "fanout.py").exists():
        raise SystemExit("판이 없다 — 먼저 `release.py --release`")
    if any((VAULT / n).is_symlink() for n in NAMES):
        raise SystemExit("이미 링크다")
    busy = running()
    if busy and a.wait_quiet:
        end = time.time() + a.wait_quiet * 60
        while busy and time.time() < end:
            time.sleep(0.5)
            busy = running()
    if busy and not a.force:
        raise SystemExit("도는 호출이 있다 — 끝난 뒤 바꾼다(또는 --force):\n" + "\n".join(busy[:6]))
    ts = time.strftime("%y%m%d-%H%M%S")
    for n in NAMES:                                      # 폴더마다 옛 것을 비키고 링크를 놓는다(밀리초 간격)
        os.rename(VAULT / n, VAULT / f".pre_release_{n}")
        os.symlink(ROOT / "current" / n, VAULT / n)
    print(f"✅ 링크로 바꿨다 ({ts}) — 되돌리기: python3 scripts/install_vault_links.py --revert")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
