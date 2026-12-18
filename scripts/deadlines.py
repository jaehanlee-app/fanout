#!/usr/bin/env python3
"""설정에 박힌 **날짜 있는 약속**을 점검한다.

🔴 **260902 신설.** 설정 곳곳에 *"이 날짜 이후에는 값을 바꾼다"* 가 적혀 있는데
**아무것도 그것을 강제하지 않았다.** 사람이 기억해 고치는 방식은 이 프로젝트가
반복해 잡아 온 **「적힌 것과 실제가 다르다」의 씨앗**이다.

⚠️ **모든 날짜를 보지 않는다.** 설명문에 나오는 날짜는 **서술**이지 약속이 아니다
(예: *"2026-07-30 인하 **후** 값이다"*). **키 이름이 약속을 표시할 때만** 본다:
  `_전환일`  — 그 날부터 값을 바꿔야 한다
  `_만료일`  — 그 날부터 그 값을 쓰면 안 된다(단가는 코드가 이미 거절한다)
  `_도입가`  — 한시가라 끝나면 갱신해야 한다
"""
import datetime
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ACTIONABLE = ("_전환일", "_만료일", "_도입가")
SOON_DAYS = 30


def walk(o, pre=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, str) and k.endswith(ACTIONABLE):
                for m in re.findall(r"20\d\d-\d\d-\d\d", v):
                    yield pre + k, m, v
            elif isinstance(v, (dict, list)):
                yield from walk(v, pre + k + ".")
    elif isinstance(o, list):
        for x in o:
            yield from walk(x, pre)


def main() -> int:
    today = datetime.date.today()
    print(f"오늘: {today.isoformat()}\n")
    passed, soon, later = [], [], []
    for f in sorted(ROOT.glob("config/*.json")):
        for key, date_s, text in walk(json.loads(f.read_text(encoding="utf-8"))):
            d = datetime.date.fromisoformat(date_s)
            done = "완료" in text
            row = (f.name, key, date_s, text[:100], done)
            if d <= today:
                (later if done else passed).append(row)
            elif (d - today).days <= SOON_DAYS:
                soon.append(row)
            else:
                later.append(row)

    for label, rows, mark in (("🔴 **지났는데 처리 안 됨**", passed, "🔴"),
                              (f"⏳ {SOON_DAYS}일 안", soon, "⏳"),
                              ("⚪ 나중 · 처리됨", later, "⚪")):
        if not rows:
            continue
        print(label)
        for fn, key, ds, txt, done in rows:
            print(f"  {mark} {ds}  {fn}:{key}{'  (완료 표시됨)' if done else ''}")
            print(f"       {txt}")
        print()

    if passed:
        print("🔴 **지난 약속을 처리하고 그 자리에 「완료」를 적어라** — "
              "적어 두지 않으면 다음 검사도 같은 것을 다시 띄운다.")
        return 1
    print("✅ 지난 약속 없음")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
