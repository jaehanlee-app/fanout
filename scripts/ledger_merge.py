#!/usr/bin/env python3
"""샌드박스 안(코덱스 직원 등)에서 쌓인 임시 대장을 본 대장(`~/.brain_runs/ledger.jsonl`)에 합친다.
사용: python3 scripts/ledger_merge.py <임시 대장 경로> [--dry-run]   — 같은 줄(ts·caller·vendor·model 일치)은 건너뛴다."""
import json, pathlib, sys
src = pathlib.Path(sys.argv[1]).expanduser()
dst = pathlib.Path.home() / ".brain_runs" / "ledger.jsonl"
key = lambda r: (r.get("ts"), r.get("caller"), r.get("vendor"), r.get("model"))
seen = set()
if dst.exists():
    with open(dst, "rb") as f:
        f.seek(0, 2); f.seek(max(0, f.tell() - 30_000_000)); f.readline()
        for l in f:
            try: seen.add(key(json.loads(l)))
            except Exception: pass
add = []
for l in src.read_text(encoding="utf-8").splitlines():
    try: r = json.loads(l)
    except Exception: continue
    if key(r) not in seen: add.append(l)
print(f"합칠 줄 {len(add)}개 (임시 대장 {src})")
if add and "--dry-run" not in sys.argv:
    with open(dst, "a", encoding="utf-8") as f:
        f.write("\n".join(add) + "\n")
    print("본 대장에 덧붙였다")
