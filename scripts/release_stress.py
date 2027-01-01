#!/usr/bin/env python3
"""판 바꾸기 스트레스 시험(270101 team-infra): 가짜 호출 100개가 도는 동안 `current` 를 열 번 바꿔도 실패 0, 한 호출 안에서 판이 섞이지 않는다.
임시 루트에 판 둘(A·B — 버전 표시만 다르다)을 만들고, 볼트처럼 `V/src → current/src` 링크로 부른다. 가짜 호출은 실제 fanout 과 같은 방식(자기 실제 폴더를
sys.path 에 고정 → 몇 초 뒤 늦은 import)을 쓰고 자기 판·늦게 불러온 판을 찍는다. 실제 `fanout.py --version` 도 섞어 부른다.
사용: python3 scripts/release_stress.py [--calls 100] [--swaps 10]"""
import argparse, concurrent.futures as cf, os, pathlib, random, re, shutil, subprocess, sys, tempfile, threading, time

HERE = pathlib.Path(__file__).resolve().parent.parent
PROBE = '''import os, sys, time, pathlib, random
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))      # fanout.py 와 같다: 자기 **실제** 폴더를 고정
own = os.path.dirname(os.path.realpath(__file__))               # 시작할 때 잡은 자기 판
from version import TOOL_VERSION as V0
time.sleep(float(sys.argv[1]))                                        # 사고 때처럼 도는 중 늦게 import 한다
import spool, guards, quota, seats                                    # noqa
from version import TOOL_VERSION as V1
ds = {os.path.dirname(os.path.realpath(m.__file__)) for m in (spool, guards, quota, seats)}
ok = len(ds) == 1 and V0 == V1 and ds == {own}
print("OK" if ok else "MIX", V0, V1, sorted(ds))
'''


def build(root: pathlib.Path, name: str, ver: str):
    d = root / "releases" / name
    d.mkdir(parents=True)
    ar = subprocess.run(["git", "archive", "HEAD"], cwd=str(HERE), capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(d)], input=ar.stdout, check=True)
    v = (d / "src" / "version.py").read_text(encoding="utf-8")
    (d / "src" / "version.py").write_text(re.sub(r'TOOL_VERSION\s*=\s*"[^"]+"', f'TOOL_VERSION = "{ver}"', v, count=1), encoding="utf-8")
    (d / "src" / "_probe.py").write_text(PROBE, encoding="utf-8")
    return d


def swap(root, target):
    tmp = root / f".cur.{random.random()}"
    os.symlink(target, tmp)
    os.replace(tmp, root / "current")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--calls", type=int, default=100); ap.add_argument("--swaps", type=int, default=10)
    a = ap.parse_args()
    root = pathlib.Path(tempfile.mkdtemp(prefix="fo_stress_"))
    A, B = build(root, "A", "1.0.A"), build(root, "B", "2.0.B")
    swap(root, A)
    V = root / "vault"; V.mkdir(); os.symlink(root / "current" / "src", V / "src")
    stop = threading.Event(); swapped = [0]

    def swapper():
        cur = A
        while not stop.is_set() and swapped[0] < a.swaps:
            time.sleep(0.6); cur = B if cur == A else A; swap(root, cur); swapped[0] += 1
    th = threading.Thread(target=swapper); th.start()

    def one(i):
        if i % 10 == 9:                                                 # 실제 진입 파일도 섞는다
            r = subprocess.run([sys.executable, "-B", str(V / "src" / "fanout.py"), "--version"], capture_output=True, text=True)
            return r.returncode == 0 and "fanout" in r.stdout, r.stdout + r.stderr
        r = subprocess.run([sys.executable, "-B", str(V / "src" / "_probe.py"), str(random.uniform(0.3, 5.0))], capture_output=True, text=True)
        return r.returncode == 0 and r.stdout.startswith("OK"), r.stdout + r.stderr
    with cf.ThreadPoolExecutor(20) as ex:
        res = list(ex.map(one, range(a.calls)))
    stop.set(); th.join()
    bad = [o for ok, o in res if not ok]
    print(f"호출 {a.calls}건 · 판 바꿈 {swapped[0]}번 · 실패 {len(bad)}건")
    for b in bad[:3]:
        print("  ✖", b[-300:])
    shutil.rmtree(root, ignore_errors=True)
    return 0 if not bad and swapped[0] >= a.swaps else 1


if __name__ == "__main__":
    raise SystemExit(main())
