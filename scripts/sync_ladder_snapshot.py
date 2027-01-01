#!/usr/bin/env python3
"""공개 저장소용 사다리표 스냅샷을 `config/ladder/` 에 복사한다(읽기만 — audit 파일은 안 고친다).
쓰기: python3 scripts/sync_ladder_snapshot.py [--dest <fanout 폴더>]   (기본: 이 프로젝트)
복사(audit 와 같은 모양): generated/{desk_tiers.tsv,ladder.tsv,LADDER.md} · scripts/joint_fit.py(칸 이름 정규화) · config/tables/ 최신 models_v*.csv(별칭) + SNAPSHOT.txt.
공개판은 형제 audit 폴더가 없어 `--tier` 가 이 스냅샷을 쓴다. 최신 표로 바꾸려면 `FANOUT_TIERS=<폴더>` 를 준다."""
import argparse
import datetime
import pathlib
import re
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent.parent
AUDIT = next((p / "d260810_multivendor_audit_harness" for p in HERE.parents
              if (p / "d260810_multivendor_audit_harness").is_dir()), None)
if AUDIT is None:       # 270101 — 작업본이 볼트 밖(~/dev/fanout-work)이어도 볼트의 audit 폴더를 찾는다
    import os as _os
    _c = pathlib.Path(_os.environ.get("BRAIN_ROOT") or pathlib.Path.home() / "Brain") / "Code" / "d260810_multivendor_audit_harness"
    AUDIT = _c if _c.is_dir() else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=str(HERE))
    a = ap.parse_args()
    if AUDIT is None:
        print("audit 폴더를 못 찾았다", file=sys.stderr)
        return 1
    out = pathlib.Path(a.dest) / "config" / "ladder"
    out.mkdir(parents=True, exist_ok=True)
    models = sorted((AUDIT / "config" / "tables").glob("models_v*_*.csv"), key=lambda f: int(re.search(r"_v(\d+)_", f.name).group(1)))
    srcs = ["generated/desk_tiers.tsv", "generated/ladder.tsv", "generated/LADDER.md", "scripts/joint_fit.py"] + \
           ([str(models[-1].relative_to(AUDIT))] if models else [])
    for src in srcs:
        (out / src).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(AUDIT / src, out / src)
    rl = sorted((AUDIT / "rounds").glob("r*/extracted/relevel.tsv"), key=lambda q: int(re.sub(r"\D", "", q.parts[-3]) or 0))
    if rl:       # 270101 — 측정한 칸 전체(seats._relevel_path 가 찾는다). 없으면 스냅샷 판이 「측정 기록 없음」으로 읽는다
        (out / "rounds" / rl[-1].parts[-3] / "extracted").mkdir(parents=True, exist_ok=True)
        shutil.copy2(rl[-1], out / "rounds" / rl[-1].parts[-3] / "extracted" / "relevel.tsv")
    m = re.search(r"pareto_hull_ranks_(r\\d+)", (AUDIT / "generated" / "LADDER.md").read_text(encoding="utf-8"))
    (out / "SNAPSHOT.txt").write_text(
        f"사다리 스냅샷 · 회차 {m.group(1) if m else '?'} · {datetime.date.today()} 복사\\n"
        "최신 표를 쓰려면 환경변수 FANOUT_TIERS=<audit 와 같은 모양의 뿌리 폴더(generated/·scripts/·config/tables/)> 를 준다.\\n", encoding="utf-8")
    print("복사 완료:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
