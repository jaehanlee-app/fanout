#!/usr/bin/env python3
"""「이 일이면 이 칸」 한 장(LADDER_BY_TASK.md) 생성 — 사다리 원자료(`desk_tiers.tsv`)를 직원이 읽을 수 있게 번역한다.
손으로 고치지 않는다(다음 생성에 덮인다). 원본이 바뀌면 `python3 scripts/build_task_ladder.py` 로 다시 만든다.
쓰지 않기로 한 벤더(`limits.json guards.cancelled_vendors`)의 칸은 뺀다."""
import csv, json, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
TSV = ROOT.parent / "d260810_multivendor_audit_harness/generated/desk_tiers.tsv"
cancelled = set((json.loads((ROOT / "config/limits.json").read_text(encoding="utf-8")).get("guards", {}) or {}).get("cancelled_vendors", {}))
rows = list(csv.DictReader(open(TSV, encoding="utf-8"), delimiter="\t"))

def seats(tier):
    out = []
    for r in rows:
        for st in (r.get("seat_tiers") or "").split(","):
            if ":" in st and st.split(":")[0] == tier:
                out.append((int(st.split(":")[1]), r["cell"], r["vendor"]))
    out.sort()
    return [(n, c, v) for n, c, v in out if not any(x in c.lower() for x in cancelled)]

def pretty(cell):
    m, _, e = cell.partition("|")
    return m.strip().title().replace("Mimo", "MiMo") + (f" · {e}" if e and e != "none" else "")

TASKS = [
    ("B1", "기계적인 일 — 형식 바꾸기, 목록 뽑기, 분류, 번역", "가장 싸다. 판단이 거의 없다."),
    ("B2", "조사 · 자료 읽기 · 두 글 비교(대조)", "읽고 모아 오는 일. 결론은 사람이나 윗단계가 낸다."),
    ("B3", "보통의 판단 · 종합 · 글쓰기 초안", "잘 모르겠으면 여기서 시작한다."),
    ("B4", "검증 · 비판 · 확정 — 틀리면 비싼 일", "일부러 약점을 찾는 호출은 여기."),
    ("B5", "어려운 문제 · 연구 설계", "한 번에 길게 시키지 말고 단계를 나눈다."),
    ("B6", "아주 어려운 문제", "사용자가 「최상위」라고 했을 때만."),
]
L = ["---", "type: guide", "domain: code", "status: active", "program: agent-system", "author: <주소>", "created: 261220", "updated: 261220", "tags: [fanout, ladder]", "---", "",
     "# 이 일이면 이 칸 — 사다리 한 장", "",
     "> 🔴 이 문서는 `scripts/build_task_ladder.py` 가 만든다(손으로 고치지 마라). 원자료는 `Code/d260810_multivendor_audit_harness/generated/desk_tiers.tsv`.",
     "", "**쓰는 법:** 아래에서 내 일에 맞는 줄을 찾아 `--tier B?` 만 붙이면 된다. 칸(모델·노력)은 도구가 1번부터 골라 준다. 어느 칸인지 외울 필요 없다.", "",
     "| 이 일이면 | 이렇게 붙인다 | 도구가 고르는 칸 (1번 → 2번 → 3번) | 한마디 |", "|---|---|---|---|"]
for tier, what, note in TASKS:
    s = seats(tier)[:3]
    cells = " → ".join(f"{pretty(c)}" for _, c, _ in s) or "—"
    L.append(f"| {what} | `--tier {tier}` | {cells} | {note} |")
L += ["", "**같이 지킬 것 셋**", "1. 일을 **단계로 나눠** 따로 부른다: 조사 → 집필 → 비판 → 변호. 한 호출에 둘 이상 시키지 않는다(`--stage research|write|critic|defense`).",
      "2. 호출마다 **자리**를 붙인다: `--tier B?` (또는 `--level`·`--rank`). 없으면 12/22부터 거부된다.",
      "3. **글쓰기(집필)·비판은 이 표의 순서를 그대로 쓰지 않는다** — 사다리에 작문 점수가 없다(MODEL_CHOICE §4). 집필은 `--vendor codex --model … --effort …` 를 직접 정해 따로 부르고, **집필마다 비판 호출을 따로 붙이고**, 글 속 숫자는 스크립트로 다시 계산한다. 조사 호출에 글쓰기를 얹지 않는다.", "",
      "grok 칸은 이 표에 없다(사다리표에 grok 칸이 없다) — grok 은 `--vendor grok` 으로 직접 부른다. 지금 어느 벤더가 막혔는지는 `python3 src/fanout.py --quota` 가 보여 준다."]
_rt = json.loads((ROOT / "config/routes.json").read_text(encoding="utf-8")).get("routes", [])
L += ["", "## 기능으로 고르는 칸 (사다리와 별개 — 네 벤더가 모두 쓰이게)", "",
      "난이도가 아니라 **일의 성격**으로 벤더를 고른다. `--plan \"할 일\"` 이 이 칸을 알아서 권한다. 칸 밖 모델이라 `--no-ladder \"사유\"` 를 붙인다.", "",
      "| 이런 일이면 | 벤더·모델·노력 | 상태 | 참고 |", "|---|---|---|---|"]
for r in _rt:
    L.append(f"| {r['label']} | `--vendor {r['vendor']} --model {r['model']}`" + (f" `--effort {r['effort']}`" if r.get("effort") else "") + f" | {r['status']} | {r.get('note') or ''} |")
(ROOT / "LADDER_BY_TASK.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("LADDER_BY_TASK.md 생성")
