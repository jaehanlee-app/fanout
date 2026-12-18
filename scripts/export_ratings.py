#!/usr/bin/env python3
"""평가 원자료를 CSV 로 뽑는다 — 표계산·통계 도구에서 바로 열 수 있게.

JSON 은 기계가 읽기 좋지만 사람이 정렬·필터하기 나쁘다. 실험 결과는 **다시 분석될 것**이고
(우열 판단은 자매 프로젝트 소관), 그쪽이 우리 파이썬 없이도 열 수 있어야 한다.

세 파일을 낸다:
  ratings_long.csv   평가 1건 = 1행 (243행) — 모든 분석의 원본
  images_wide.csv    이미지 1장 = 1행 (27행) — 평가자 9명이 열로
  prompts.csv        프롬프트 1개 = 1행 (9행) — 원문 포함

표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import argparse
import csv
import json
import pathlib
import statistics as st


def load(root: pathlib.Path):
    prompts = json.loads((root / "01_prompts" / "prompts.json").read_text(encoding="utf-8"))
    mapping = json.loads((root / "03_blind" / "mapping.json").read_text(encoding="utf-8"))
    ratings = json.loads((root / "03_blind" / "ratings.json").read_text(encoding="utf-8"))
    ledger_f = root / "02_images" / "ledger.json"
    ledger = json.loads(ledger_f.read_text(encoding="utf-8")) if ledger_f.exists() else []
    return prompts, mapping, ratings, ledger


def main() -> int:
    ap = argparse.ArgumentParser(description="평가 원자료를 CSV 로 내보낸다.")
    ap.add_argument("--root", required=True, help="실험 디렉터리 (exp_art)")
    ap.add_argument("--out", default=None, help="CSV 를 둘 곳 (기본: root/csv)")
    a = ap.parse_args()

    root = pathlib.Path(a.root)
    out = pathlib.Path(a.out) if a.out else root / "csv"
    out.mkdir(parents=True, exist_ok=True)

    prompts, mapping, ratings, ledger = load(root)
    pmap = {p["id"]: p for p in prompts}
    imap = {m["img"]: m for m in mapping}
    # 이미지별 파일 크기·해상도(있으면)
    fmap = {}
    for r in ledger:
        if r.get("ok"):
            fmap[(r["prompt_id"], r["take"])] = r.get("file")

    # ── 1) long: 평가 1건 = 1행
    long_rows = []
    for r in ratings:
        m = imap.get(r["img"], {})
        p = pmap.get(m.get("prompt_id"), {})
        long_rows.append({
            "img": r["img"],
            "rater_vendor": r["rater"],
            "rater_round": r["round"],
            "score": "" if r["score"] is None else r["score"],
            "unreadable": 1 if r["score"] is None else 0,
            "reason": (r.get("why") or "").replace("\n", " ").strip(),
            "prompt_id": m.get("prompt_id", ""),
            "prompt_vendor": m.get("vendor", ""),
            "prompt_round": p.get("round", ""),
            "take": m.get("take", ""),
            "prompt_chars": p.get("chars", ""),
            "self_rating": 1 if r["rater"] == m.get("vendor") else 0,
        })
    with (out / "ratings_long.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(long_rows[0].keys()))
        w.writeheader()
        w.writerows(long_rows)

    # ── 2) wide: 이미지 1장 = 1행, 평가자 9명이 열
    raters = sorted({(r["rater"], r["round"]) for r in ratings})
    wide = []
    for img in sorted(imap):
        m = imap[img]
        p = pmap[m["prompt_id"]]
        row = {"img": img, "prompt_id": m["prompt_id"], "prompt_vendor": m["vendor"],
               "take": m["take"], "prompt_chars": p["chars"],
               "file": fmap.get((m["prompt_id"], m["take"]), "")}
        vals = []
        for rv, rd in raters:
            hit = next((x for x in ratings if x["img"] == img and x["rater"] == rv
                        and x["round"] == rd), None)
            v = hit["score"] if hit and hit["score"] is not None else ""
            row[f"{rv}_r{rd}"] = v
            if v != "":
                vals.append(v)
        row["n"] = len(vals)
        row["mean"] = round(st.mean(vals), 3) if vals else ""
        row["sd"] = round(st.pstdev(vals), 3) if len(vals) > 1 else ""
        row["min"] = min(vals) if vals else ""
        row["max"] = max(vals) if vals else ""
        wide.append(row)
    with (out / "images_wide.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(wide[0].keys()))
        w.writeheader()
        w.writerows(wide)

    # ── 3) prompts: 원문까지 (다시 분석하려면 프롬프트 자체가 필요하다)
    prows = []
    for p in prompts:
        sc = [r["score"] for r in ratings
              if r["score"] is not None and imap.get(r["img"], {}).get("prompt_id") == p["id"]]
        prows.append({"prompt_id": p["id"], "vendor": p["vendor"], "round": p["round"],
                      "chars": p["chars"], "n_ratings": len(sc),
                      "mean": round(st.mean(sc), 3) if sc else "",
                      "sd": round(st.pstdev(sc), 3) if len(sc) > 1 else "",
                      "text": p["text"].replace("\n", " ").strip()})
    with (out / "prompts.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(prows[0].keys()))
        w.writeheader()
        w.writerows(prows)

    for name, n in (("ratings_long.csv", len(long_rows)), ("images_wide.csv", len(wide)),
                    ("prompts.csv", len(prows))):
        print(f"  {name:<20} {n:>4}행  {out / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
