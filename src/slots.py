#!/usr/bin/env python3
"""계정 전체 동시 호출 상한 (261225 team-infra 지시).

같은 기기의 모든 fanout 프로세스가 **파일 잠금 자리(slot) N개**를 나눠 쓴다 — 자리가 다 차면 빈자리가 날 때까지 기다린다.
프로세스가 죽으면 OS 가 잠금을 풀어 주므로 찌꺼기가 남지 않는다. 자리 폴더를 못 쓰면(샌드박스) 제한 없이 부른다(대행 창구가 대신 제한한다).
기본값 근거: 대장 12/25 codex 11,437건 — 동시 15개까지 실패율 1~2%, 16개부터 5%(16~19)·7%(20~23)·12%(24~27).
"""
from __future__ import annotations

import contextlib
import fcntl
import os
import pathlib
import time
import types

DEFAULT_MAX = {"codex": 12}


def _dir(base=None) -> pathlib.Path:
    return pathlib.Path(base or os.environ.get("BRAIN_RUN_BASE") or os.path.expanduser("~/.brain_runs")) / "slots"


@contextlib.contextmanager
def hold(vendor: str, n: int | None = None, wait_max: float = 900.0, base=None, poll: float = 0.5, log=None):
    """`vendor` 자리 하나를 잡고 있는 동안만 연다. 상한이 없거나 폴더를 못 쓰면 그냥 통과한다."""
    n = DEFAULT_MAX.get(vendor) if n is None else n
    fh = None
    waited = 0.0
    passed = False          # 자리 없이 기다림 상한을 넘겨 통과했나(261231 — 대장에 남긴다)
    if n and n > 0:
        try:
            d = _dir(base) / vendor
            d.mkdir(parents=True, exist_ok=True)
            t0 = time.time()
            told = False
            while fh is None:
                for i in range(n):
                    f = open(d / f"slot{i}.lock", "a+")
                    try:
                        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        fh = f
                        break
                    except OSError:
                        f.close()
                if fh is None:
                    if time.time() - t0 > wait_max:
                        passed = True
                        if log:
                            log(f"  ⚠️ {vendor} 자리 대기 상한 {wait_max:g}초를 넘겨 자리 없이 통과한다 — 상한을 늘리려면 --slot-wait")
                        break           # 너무 오래 기다리면 막지 않고 통과(교착 방지)
                    if log and not told and time.time() - t0 > 5:
                        told = True
                        log(f"  ⏳ {vendor} 동시 호출 상한 {n}개가 다 찼다 — 빈자리를 기다린다")
                    time.sleep(poll)
            waited = time.time() - t0
        except OSError:
            fh = None
    try:
        yield types.SimpleNamespace(waited=waited, passed=passed)
    finally:
        if fh is not None:
            try:
                fcntl.flock(fh, fcntl.LOCK_UN)
            finally:
                fh.close()


def _self_test() -> int:
    import tempfile
    import threading
    n = 0
    with tempfile.TemporaryDirectory() as b:
        cur, peak, lock = [0], [0], threading.Lock()

        def work():
            with hold("codex", 2, base=b, poll=0.02):
                with lock:
                    cur[0] += 1; peak[0] = max(peak[0], cur[0])
                time.sleep(0.15)
                with lock:
                    cur[0] -= 1
        ts = [threading.Thread(target=work) for _ in range(6)]
        [t.start() for t in ts]; [t.join() for t in ts]
        assert peak[0] <= 2 and peak[0] >= 1, peak; n += 1
        with hold("codex", 1, wait_max=0.2, base=b, poll=0.02):
            t0 = time.time()
            with hold("codex", 1, wait_max=0.2, base=b, poll=0.02):      # 자리가 없고 오래 기다리면 통과한다
                assert time.time() - t0 < 2; n += 1
        with hold("codex", 1, base=b, poll=0.02) as _h1:                 # 261231 — 기다린 초·통과 여부를 돌려준다
            with hold("codex", 1, wait_max=0.2, base=b, poll=0.02) as _h2:
                assert _h2.passed and _h2.waited >= 0.2 and not _h1.passed; n += 1
        with hold("grok", None, base=b):                                 # 상한 없는 벤더는 그냥 통과
            n += 1
        with hold("codex", 2, base="/proc/nonexistent/x"):               # 폴더를 못 쓰면 그냥 통과
            n += 1
    print(f"slots 자체 시험 통과 ✅ ({n}개 단언)")
    return 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
