#!/usr/bin/env python3
"""fanout 호출 한 건을 **단계별로 잰다** (270101 team-infra·desk 요청 — 호출 밖에서 사라지는 시간). 운영 코드는 안 고친다:
fanout 의 함수를 감싸 시간만 잰 뒤 본 호출을 그대로 한다.

    python3 scripts/call_stages.py <fanout 인자 그대로>      예: --vendor codex --level -1 --rank 1 --stage research -p "OK" --out /tmp/x
단계: 시작→조립 · 단가표 읽기 · 앞 한도 조회 · 자리 대기 · 벤더 CLI(모델) · 뒤 한도 조회 · 원장 기록 · 리포트·저장 · 나머지
"""
import collections, os, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "src"))
sys.path.insert(0, str(HERE / "scripts"))
T = collections.Counter()
N = collections.Counter()


def wrap(mod, name, label):
    f = getattr(mod, name)

    def g(*a, **k):
        t = time.time()
        try:
            return f(*a, **k)
        finally:
            T[label] += time.time() - t
            N[label] += 1
    setattr(mod, name, g)


def main():
    t0 = time.time()
    import fanout, quota, slots
    wrap(fanout, "load_pricing", "단가표 읽기")
    wrap(fanout, "call_once", "벤더 CLI(모델 포함)")
    wrap(fanout, "ledger_append", "원장 기록")
    wrap(fanout, "report", "리포트·저장")
    wrap(quota, "cached", "한도 조회(앞·뒤 합)")
    wrap(quota, "codex_reset_signal", "codex 리셋 신호")
    wrap(quota, "refresh_in_background", "한도 백그라운드 갱신 시작")
    orig_hold = slots.hold
    import contextlib

    @contextlib.contextmanager
    def hold(*a, **k):
        t = time.time()
        with orig_hold(*a, **k) as s:
            T["자리 대기"] += time.time() - t
            N["자리 대기"] += 1
            yield s
    fanout._slots.hold = hold
    sys.argv = ["fanout.py"] + sys.argv[1:]
    rc = 0
    try:
        rc = fanout.main()
    except SystemExit as e:
        rc = e.code or 0
    total = time.time() - t0
    known = sum(T.values())
    print("\n── 단계별 시간(초) ──", file=sys.stderr)
    for k, v in sorted(T.items(), key=lambda kv: -kv[1]):
        print(f"{k:<24} {v:7.2f}  ({N[k]}회)", file=sys.stderr)
    print(f"{'잰 단계 합':<24} {known:7.2f}\n{'전체(프로세스 안)':<24} {total:7.2f}\n{'나머지(조립·기타)':<24} {total - known:7.2f}", file=sys.stderr)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
