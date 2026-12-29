#!/usr/bin/env python3
"""seats.py — 「비용 등급 + 자리 수」로 부를 칸을 고른다 (261012 신설, desk 요청 `261011_001`).

왜: Desk 10곳이 판단 모델을 **이름으로 고정**해 왔다. 사다리는 57일에 11번 바뀌었고(고정 모델은 퇴행),
벤더 잔량은 고르지 않다(mimo 월 0%·grok 주간 0% 때 채권 데스크가 402 로 한 자리만 남았다).
이제 `fanout.py --tier B4 --seats 2` 로 부르면 **audit 등급표(`desk_tiers.tsv`)의 1→5번 순서**에서
**지금 부를 수 있는 칸**을 고른다.

원칙
- **조용히 바꾸지 않는다** — 대체는 호출자가 `--tier` 로 명시적으로 맡겼을 때만 하고, 대장에
  `seat`·`fallback_from`(원래 칸)·`fallback_why`·`ladder_round` 를 남긴다.
- 「부를 수 있다」 = 화이트리스트에 있고 · 벤더가 켜져 있고 · `--quota` 가 **소진(0%)** 을 말하지 않는다.
  잔량을 **모르면** 부른다(모름은 피할 이유가 아니다 — 261009 사용자 결정).
- 모드: `deep`(기본) = 자리마다 **다른 벤더**를 먼저 채운다(교차 확인) · `light` = 부를 수 있는 최상위 칸을 N번.
"""
from __future__ import annotations

import csv
import pathlib
import os
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
# 사다리표 위치 — 찾는 순서(261225 공개판 대응). 뿌리 폴더는 audit 프로젝트와 같은 모양이다:
#   <뿌리>/generated/{desk_tiers.tsv,ladder.tsv,LADDER.md} · <뿌리>/scripts/joint_fit.py · <뿌리>/config/tables/models_v*.csv
#   ① 환경변수 FANOUT_TIERS = 뿌리 폴더
#   ② 형제 audit 프로젝트(`d260810_multivendor_audit_harness`, 보관본 versions/vX 에서도) — 살아 있는 표
#   ③ 같이 실린 스냅샷 `config/ladder/` (공개 저장소 — `scripts/sync_ladder_snapshot.py` 가 공개 동기화 때 복사)
AUDIT = next((p / "d260810_multivendor_audit_harness" for p in HERE.parents
              if (p / "d260810_multivendor_audit_harness").is_dir()), None)
_SNAP = HERE.parent / "config" / "ladder"


def _root() -> pathlib.Path:
    env = os.environ.get("FANOUT_TIERS")
    if env:
        return pathlib.Path(env).expanduser()
    if AUDIT is not None and (AUDIT / "generated" / "desk_tiers.tsv").exists():
        return AUDIT
    return _SNAP


_ROOT = _root()
TIERS_TSV = _ROOT / "generated" / "desk_tiers.tsv"
LADDER_MD = _ROOT / "generated" / "LADDER.md"
LADDER_TSV = _ROOT / "generated" / "ladder.tsv"
_SCRIPTS = _ROOT / "scripts"       # joint_fit.py 위치


# 등급표 `vendor` 열(기원) → fanout 벤더. agy 가 호스팅하는 Anthropic 모델은 **claude 벤더로 부른다**(본가).
ORIGIN_TO_VENDOR = {"OpenAI": "codex", "Claude": "claude", "Anthropic": "claude", "xAI": "grok",
                    "Google": "agy", "Xiaomi": "mimo"}


def _canon():
    sys.path.insert(0, str(_SCRIPTS))
    from joint_fit import canon_model  # noqa: E402  — 칸 이름 정본은 audit 의 정규화다
    return canon_model


LADDER_WARN_SEAT = 4       # 261113 사용자 지시 — 이 번호 **이하 순위**(4번·5번 칸)를 요청하면 무조건 경고한다
LADDER_LINKS = ("Code/d260810_multivendor_audit_harness/generated/LADDER.md", "_meta/MODEL_CHOICE.md")


def _relevel_path() -> pathlib.Path | None:
    """측정한 칸 **전체**(`rounds/rNN/extracted/relevel.tsv`) — 최신 회차. 없으면 None."""
    found = sorted((_ROOT / "rounds").glob("r*/extracted/relevel.tsv"),
                   key=lambda q: int(re.sub(r"\D", "", q.parts[-3]) or 0))
    return found[-1] if found else None


def ladder_position(model: str, effort: str | None, path: pathlib.Path = LADDER_TSV) -> dict | None:
    """요청한 (모델, 노력)이 **어디에 앉아 있나** — 세 가지가 서로 다르다(261113 audit 정정).

    ① `seats`: `ladder.tsv`(레벨별 **상위 1~5번 자리만**) 안의 (레벨, 번호)
    ② `measured`: 상위 자리엔 없어도 **측정은 된** 칸 — `relevel.tsv` 의 (레벨, 레벨 안 순서, 호출가능)
    ③ 둘 다 없으면 **재어 둔 값이 없다**. 사다리 밖 = 측정 안 됨 이 **아니다**.
    표를 못 읽으면 None(경고를 못 낼 뿐 호출은 막지 않는다).
    """
    try:
        name = _canon()(model)
        key = f"{name}|{effort or 'none'}".lower()
        seats_, efforts, measured = [], set(), []
        # 🔴 261113 — `canon_model` 은 모르는 변형 이름을 **잘라 버린다**(`gemini-4-hydrogen` → `gemini 4`).
        #    그러면 **다른 모델의 측정 칸과 우연히 맞는다.** 원래 이름의 글자 조각이 정규 이름에 없으면 일치로 안 친다.
        _brand = {"gpt", "claude", "gemini", "grok", "mimo", "oss", "medium", "high", "low", "max"}
        _raw = {t for t in re.findall(r"[a-z]+", model.lower()) if t not in _brand and len(t) > 1}
        if any(t not in name.lower() for t in _raw):
            return {"seats": [], "measured": [], "model_on_ladder": False, "efforts": []}
        with open(path, encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                cell = (r.get("cell") or "").lower()
                n, _, e = cell.partition("|")
                if n == name:
                    efforts.add(e)
                if cell == key:
                    seats_.append((r["level"], int(r["seat"])))
        rp = _relevel_path()
        if rp:
            with open(rp, encoding="utf-8") as fh:
                for r in csv.DictReader(fh, delimiter="\t"):
                    cell = (r.get("cell") or "").lower()
                    n, _, e = cell.partition("|")
                    if n == name:
                        efforts.add(e)
                    if cell == key:
                        measured.append((r["level"], int(r["rank"]), r.get("callable") == "예"))
        return {"seats": seats_, "measured": measured, "model_on_ladder": bool(efforts),
                "efforts": sorted(efforts)}
    except Exception:
        return None


def ladder_warning(vendor: str, model: str | None, effort: str | None) -> str | None:
    """🔴 261113 — 상위 자리 밖이거나 `LADDER_WARN_SEAT` 번 이하 칸이면 **무조건** 한 줄 + 정독 링크. 막지는 않는다.
    문구는 세 경우를 **가른다**: 측정 안 됨 · 측정은 됐지만 상위 5자리 밖 · 하위 순위."""
    if not model:
        return None
    pos = ladder_position(model, effort)
    if pos is None:
        return None
    links = " · ".join(f"[[{x.rsplit('/', 1)[-1][:-3]}]]({x})" for x in LADDER_LINKS)
    tail = f" — 이 칸을 고른 이유가 있나? 칸 순서·근거는 정독하라: {links}"
    if pos["seats"]:
        best = min(s for _, s in pos["seats"])
        if best < LADDER_WARN_SEAT:
            return None
        lv = ", ".join(f"{l}레벨 {s}번" for l, s in sorted(pos["seats"]))
        return f"🪜 {vendor}/{model}·{effort or '없음'} 은 사다리 **하위 순위**({lv})다{tail}"
    if pos["measured"]:
        lv = ", ".join(f"{l}레벨 안 {r}번째" + ("" if c else "(호출 불가)") for l, r, c in sorted(pos["measured"]))
        return (f"🪜 {vendor}/{model}·{effort or '없음'} 은 **측정은 됐지만 상위 5자리 밖**이다({lv}) — "
                f"사다리 표에는 안 실린다{tail}")
    if pos["model_on_ladder"]:
        return (f"🪜 {vendor}/{model} 은 측정된 모델이지만 **`{effort or '노력 없음'}` 칸은 안 쟀다**"
                f"(잰 노력: {', '.join(pos['efforts'])}){tail}")
    return f"🪜 {vendor}/{model}(노력 {effort or '없음'}) 은 **측정 기록이 없다**(사다리에도 측정표에도 없음){tail}"


def ladder_round() -> str | None:
    """현행 사다리 회차(예: `r11`). LADDER.md 머리의 그림 이름에서 읽는다."""
    try:
        m = re.search(r"pareto_hull_ranks_(r\d+)\.png", LADDER_MD.read_text(encoding="utf-8"))
        return m.group(1) if m else None
    except OSError:
        return None


def next_ladder_seat(ladder=None, path=None, model=None, effort=None) -> str:
    """레벨·열 순번 다음 칸을 제안만 한다. 레벨 불명은 −4 조사 행."""
    ladder = ladder or {}
    level = ladder.get("level")
    target = str(int(level)) if level is not None else "-4"
    rank = ladder.get("rank") if level is not None else None
    try:
        lines = pathlib.Path(path or LADDER_MD).read_text(encoding="utf-8").splitlines()
        for line in lines:
            cols = [c.strip() for c in line.split("|")[1:-1]]
            if len(cols) < 8 or cols[0].replace("**", "").lstrip("+") != target:
                continue
            # 순번이 없으면 호출한 모델·노력이 있는 열 다음을 찾는다(grok 취소 진단).
            if rank is None and model:
                normalize = lambda s: re.sub(r"[^a-z0-9.]", "", s.lower())
                wanted = normalize(model)
                for i, cell in enumerate(cols[3:8], 1):
                    match = re.search(r"`([^`]+)`", cell)
                    if not match:
                        continue
                    name, _, cell_effort = match.group(1).partition(" · ")
                    if normalize(name) == wanted and (cell_effort or None) == (effort or None):
                        rank = i
                        break
            # rank는 사다리 열 1~5이며, 뒤의 「N순위」(등고선 순위)가 아니다.
            for i in range(int(rank or 0), 5):
                if cols[3+i] not in ("—", "-", ""):
                    return f"레벨 {target} · {i+1}번 {cols[3+i]}"
            return f"레벨 {target}: 다음 순위 없음 — 조건을 바꿔라"
    except (OSError, ValueError, TypeError):
        pass
    return f"레벨 {target}: 사다리 조회 불가 — audit generated/LADDER.md 확인"


_TIERS_OVERRIDE = None     # 261225 — 자체 시험이 audit 의 살아 있는 등급표 대신 고정 표를 쓰게(audit 이 표를 고칠 때마다 시험이 깨졌다)


def load_tier(tier: str, path: pathlib.Path | None = None) -> list[dict]:
    """등급 `tier`(예: B4)의 자리 1~5를 순서대로. 행: {cell, rank, origin}.
    🆕 261016 — **B0** 은 desk 정의(261012)로 「B1 행을 1자리만」이다. 오딧 표에는 없으므로 B1 을 읽는다."""
    if tier == "B0":
        tier = "B1"
    path = path or _TIERS_OVERRIDE or TIERS_TSV
    out = []
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            for st in (r.get("seat_tiers") or "").split(","):
                st = st.strip()
                if ":" in st and st.split(":")[0] == tier:
                    out.append({"cell": r["cell"], "rank": int(st.split(":")[1]), "origin": r.get("vendor")})
    return sorted(out, key=lambda x: x["rank"])


def tier_members(tier: str, path: pathlib.Path | None = None) -> list[dict]:
    """등급 `tier` 에 **속한** 칸 전부(`tier` 열) — 자리 번호(`seat_tiers`)가 없는 칸도 포함한다.
    🆕 261206 desk 요청 — `--prefer` 가 자리 1~5번만 받아 `sol 6.1|medium`(tier=B4, 자리 없음)을 못 골랐다.
    행: {cell, rank(자리 번호 또는 None), origin}. B0 은 load_tier 와 같이 B1 로 읽는다."""
    if tier == "B0":
        tier = "B1"
    path = path or _TIERS_OVERRIDE or TIERS_TSV
    seated = {r["cell"]: r["rank"] for r in load_tier(tier, path)}
    out = []
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if (r.get("tier") or "").strip() == tier or r["cell"] in seated:
                out.append({"cell": r["cell"], "rank": seated.get(r["cell"]), "origin": r.get("vendor")})
    return out


def resolve_cell(cell: str, origin: str | None, known: dict) -> dict | None:
    """칸(`sol 6.1|medium`) → {vendor, model, effort}. `known` = {벤더: {모델: {efforts}}} (models.json).
    못 찾으면 None — 지어내지 않는다."""
    canon = _canon()
    name, _, eff = cell.partition("|")
    eff = None if eff in ("", "none") else eff
    order = [ORIGIN_TO_VENDOR.get(origin or "")] + ["codex", "claude", "grok", "mimo", "agy"]
    for v in [x for i, x in enumerate(order) if x and x not in order[:i]]:
        for m, spec in (known.get(v) or {}).items():
            if canon(m) != name:
                continue
            if (spec or {}).get("_차단"):
                continue           # 261014 — 벤더에서 사라졌거나 구독으로 안 열리는 모델은 칸에 못 앉힌다
            efforts = (spec or {}).get("efforts") or []
            if eff and eff not in efforts:
                continue
            return {"vendor": v, "model": m, "effort": eff}
    return None


def _lv_norm(level) -> str:
    n = int(str(level).strip().replace("−", "-"))
    return f"{n:+d}" if n else "0"


def ladder_seats(level, path: pathlib.Path | None = None) -> list[dict]:
    """일반 과업용 사다리(`generated/ladder.tsv` — LADDER.md 와 같은 회차)의 레벨 `level` 1~5번 자리. 행: {seat, cell, origin}.
    ⚠️ 데스크 비용 등급표(`desk_tiers.tsv`·B1~B6)와 다른 표다 — 일반 과업은 이쪽을 쓴다."""
    lv = _lv_norm(level)
    out = []
    with open(path or LADDER_TSV, encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if r["level"].strip() == lv:
                out.append({"seat": int(r["seat"]), "cell": r["cell"], "origin": r.get("vendor")})
    return sorted(out, key=lambda x: x["seat"])


def ladder_pick(level, rank, vendor, known: dict, path: pathlib.Path | None = None) -> dict:
    """`--level L [--rank N] [--vendor V]` → 칸의 {vendor, model, effort, seat, cell}. 못 고르면 ValueError(사유에 그 레벨 칸 목록).
    rank 가 있으면 그 번호 칸(벤더가 다르면 거절) · 없으면 벤더 V 의 첫 칸(V 도 없으면 1번)."""
    rows = ladder_seats(level, path)
    res = []
    for r in rows:
        c = resolve_cell(r["cell"], r["origin"], known)
        res.append((r, c))
    listing = " · ".join(f"{r['seat']}번 {r['cell']}" + ("" if c else "(이 기기에서 못 부름)") for r, c in res) or "(표에 없다)"
    if rank is not None:
        hit = next(((r, c) for r, c in res if r["seat"] == rank), None)
        if not hit or not hit[1]:
            raise ValueError(f"레벨 {_lv_norm(level)} {rank}번 칸을 부를 수 없다 — 이 레벨의 칸: {listing}")
        r, c = hit
        if vendor and c["vendor"] != vendor:
            raise ValueError(f"레벨 {_lv_norm(level)} {rank}번 칸({r['cell']})은 {c['vendor']} 의 것이다 — `--vendor {vendor}` 와 다르다. "
                             f"이 레벨의 칸: {listing}")
    else:
        pool = [(r, c) for r, c in res if c and (not vendor or c["vendor"] == vendor)]
        if not pool:
            raise ValueError(f"레벨 {_lv_norm(level)} 에 {vendor or '부를 수 있는'} 칸이 없다 — 이 레벨의 칸: {listing}")
        r, c = pool[0]
    return {**c, "seat": r["seat"], "cell": r["cell"]}


def callable_now(vendor: str, model: str, quota_rows: list, enabled: set) -> tuple[bool, str | None]:
    """(부를 수 있나, 못 부르면 사유)."""
    if vendor not in enabled:
        return False, f"{vendor} 꺼짐"
    try:
        import quota
        for r in quota.relevant(vendor, model, quota_rows):
            rem = r.get("effective", r.get("remaining"))
            if rem is not None and rem <= 0:
                return False, f"{vendor} 한도 소진({r.get('group')} · {r.get('window')} · 리셋 {r.get('reset')})"
    except Exception:
        pass                       # 잔량을 모르면 부른다
    return True, None


def select(tier: str, seats: int, mode: str, known: dict, enabled: set, quota_of,
           prefer: str | None = None, rejected=None) -> tuple[list, list]:
    """반환: (자리 목록, 건너뛴 칸 목록). 자리 = {seat, vendor, model, effort, cell, rank, fallback_from, fallback_why, alternates}.
    `quota_of(vendor)` → 잔량 행. 자리마다 **뒤 순번 후보(alternates)** 를 같이 준다 — 실행 중 한도 오류가 나면 넘어간다."""
    rows = load_tier(tier)
    if not rows:
        raise ValueError(f"등급 {tier} 이 등급표에 없다: {TIERS_TSV}")
    # 🆕 261206 desk 요청 — 「선호 칸 + 같은 등급 대체」. 선호 칸은 **실행 시점의 등급표**에 있어야 한다(없으면 호출 전 거절 —
    #   사다리 개정(r19 등)으로 등급이 바뀌면 낡은 선호가 조용히 다른 칸을 부르지 않게). 있으면 맨 앞으로 올리고,
    #   부를 수 없을 때(차단·소멸·한도 소진·**거절 기억**)만 원래 순서의 다음 칸으로 넘어간다.
    pref_row = None
    if prefer:
        want = prefer.strip().lower().replace(" ", "")
        norm = lambda c: c.strip().lower().replace(" ", "")
        pref_row = next((r for r in rows if norm(r["cell"]) == want), None)
        if not pref_row:          # 자리 번호는 없지만 `tier` 열로 이 등급에 속하는 칸(261206)
            members = tier_members(tier)
            pref_row = next((r for r in members if norm(r["cell"]) == want), None)
        if not pref_row:
            raise ValueError(f"선호 칸 {prefer!r} 은 등급 {tier} 에 속하지 않는다 — 이 등급의 칸: "
                             + ", ".join((f"{r['rank']}번 " if r["rank"] else "자리 없음 ") + r["cell"] for r in sorted(tier_members(tier), key=lambda x: (x["rank"] is None, x["rank"] or 0)))
                             + " (등급표는 실행 시점 `desk_tiers.tsv` 기준이다)")
        rows = [pref_row] + [r for r in rows if r["cell"] != pref_row["cell"]]
    cands, skipped = [], []
    for r in rows:
        spec = resolve_cell(r["cell"], r["origin"], known)
        if not spec:
            skipped.append({**r, "why": "화이트리스트에 대응 모델 없음(차단·소멸)"})
            continue
        why_rej = rejected(spec["vendor"], spec["model"], spec["effort"]) if rejected else None
        if why_rej:
            skipped.append({**r, **spec, "why": "거절 기억 — CLI 가 이 구성을 거절했다(--retry-rejected 로 시험)"})
            continue
        ok, why = callable_now(spec["vendor"], spec["model"], quota_of(spec["vendor"]), enabled)
        (cands if ok else skipped).append({**r, **spec, **({} if ok else {"why": why})})
    if not cands:
        return [], skipped
    picked = []
    if mode == "light":
        picked = [cands[0]] * seats
    else:                          # deep — 다른 벤더 먼저, 모자라면 순번대로 다시
        used = set()
        for c in cands:
            if len(picked) < seats and c["vendor"] not in used:
                picked.append(c)
                used.add(c["vendor"])
        i = 0
        while len(picked) < seats:
            picked.append(cands[i % len(cands)])
            i += 1
    top = rows[0]          # prefer 가 있으면 선호 칸이 1번이다(위에서 앞으로 올렸다)
    out = []
    for n, c in enumerate(picked, 1):
        # 이 자리가 원래 받았어야 할 칸 = 등급표 n번(deep) 또는 1번(light)
        intended = rows[min(n - 1, len(rows) - 1)] if mode != "light" else top
        moved = c["cell"] != intended["cell"]
        why = next((s["why"] for s in skipped if s["cell"] == intended["cell"]), None) if moved else None
        out.append({"seat": n, "vendor": c["vendor"], "model": c["model"], "effort": c["effort"],
                    "cell": c["cell"], "rank": c["rank"], "tier": tier,
                    "fallback_from": intended["cell"] if moved else None,
                    "fallback_why": why or ("교차 확인(다른 벤더 우선)" if moved else None),
                    "alternates": [x for x in cands if x["cell"] != c["cell"]]})
    return out, skipped


def _self_test() -> int:
    global _TIERS_OVERRIDE
    _TIERS_OVERRIDE = pathlib.Path(__file__).resolve().parents[1] / "config" / "fixtures" / "desk_tiers_fixture.tsv"   # 고정 표 — audit 의 살아 있는 표에 시험이 끌려다니지 않게
    try:
        return _self_test_body()
    finally:
        _TIERS_OVERRIDE = None


def _self_test_body() -> int:
    n = 0
    rows = load_tier("B4"); n += 1
    assert [r["rank"] for r in rows] == sorted(r["rank"] for r in rows) and rows, rows
    known = {"codex": {"gpt-6.1-sol": {"efforts": ["low", "medium", "high", "xhigh", "max"]},
                       "gpt-6.2-sol": {"efforts": ["low", "medium", "high", "xhigh", "max"]}},
             "mimo": {"mimo-v2.6-pro": {"efforts": []}},
             "claude": {"claude-haiku-5-5": {"efforts": ["low", "medium", "high", "xhigh", "max"]},
                        "claude-sonnet-5-6": {"efforts": ["low", "medium", "high", "xhigh", "max"]},
                        "claude-opus-5-6": {"efforts": ["low", "medium", "high", "xhigh", "max"]}},
             "agy": {"gemini-3.7-flash": {"efforts": ["low", "medium", "high"]}, "gemini-helium": {"efforts": ["low", "medium", "high"]}},
             "grok": {"grok-4.6": {"efforts": ["low", "medium", "high", "xhigh"]}}}
    assert resolve_cell("sol 6.1|medium", "OpenAI", known) == {"vendor": "codex", "model": "gpt-6.1-sol", "effort": "medium"}; n += 1
    assert resolve_cell("mimo 2.6 pro|none", "Xiaomi", known)["effort"] is None; n += 1
    assert resolve_cell("nonexistent 9|low", "OpenAI", known) is None; n += 1
    en = {"codex", "mimo", "claude", "agy", "grok"}
    dead = {"mimo": [{"vendor": "mimo", "group": "Token Plan", "window": "monthly", "remaining": 0.0, "reset": "x"}]}
    # 5자리 전부 부른다 — 소진된 mimo 가 사다리 몇 번에 있든(r15 에서 2번→5번으로 옮겨졌다) 대체 사유가 남아야 한다
    s, sk = select("B4", 5, "deep", known, en, lambda v: dead.get(v, [])); n += 1
    assert [x["vendor"] for x in s][:2] == ["codex", "claude"], s
    assert any(x["fallback_from"] and x["fallback_from"].startswith("mimo") and "소진" in (x["fallback_why"] or "") for x in s), "소진 대체 사유를 안 남긴다"
    assert any(x["cell"].startswith("mimo") for x in sk); n += 1
    assert load_tier("B0") == load_tier("B1"); n += 1
    s2, _ = select("B4", 3, "light", known, en, lambda v: []); n += 1
    assert len({x["cell"] for x in s2}) == 1 and s2[0]["fallback_from"] is None
    # 🆕 261206 선호 칸 — 등급표는 실행 시점 값이라 셀 이름을 박지 않고 표에서 고른다
    t4 = load_tier("B4")
    _res = [r for r in t4 if resolve_cell(r["cell"], r["origin"], known)]
    pref = _res[1]                      # 1번이 아닌 칸을 선호
    sp, _ = select("B4", 1, "deep", known, en, lambda v: [], prefer=pref["cell"]); n += 1
    assert sp[0]["cell"] == pref["cell"] and sp[0]["fallback_from"] is None, "선호 칸을 안 쓴다"
    try:
        select("B4", 1, "deep", known, en, lambda v: [], prefer="없는 칸 9|low")
        raise AssertionError("등급에 없는 선호 칸을 호출 전에 거절하지 않는다")
    except ValueError as _e:
        assert "등급 B4 에 속하지 않는다" in str(_e), _e
    n += 1
    _pv = resolve_cell(pref["cell"], pref["origin"], known)
    _rj = lambda v, m, e: "x" if (v, m) == (_pv["vendor"], _pv["model"]) else None
    s3, sk3 = select("B4", 1, "light", known, en, lambda v: [], prefer=pref["cell"], rejected=_rj); n += 1
    assert s3 and s3[0]["cell"] != pref["cell"] and s3[0]["fallback_from"] == pref["cell"], s3
    assert any("거절 기억" in x["why"] for x in sk3), "거절 기억으로 건너뛴 사유를 안 남긴다"
    # 자리 번호 없는 같은 등급 칸(`tier` 열) — B4 소속인데 seat_tiers 에 B4 가 없는 해석 가능한 칸을 표에서 찾는다
    _un = [m for m in tier_members("B4") if m["rank"] is None and resolve_cell(m["cell"], m["origin"], known)]
    if _un:
        su, _ = select("B4", 1, "deep", known, en, lambda v: [], prefer=_un[0]["cell"]); n += 1
        assert su[0]["cell"] == _un[0]["cell"] and su[0]["fallback_from"] is None, "자리 없는 소속 칸을 선호로 못 받는다"
        _pu = resolve_cell(_un[0]["cell"], _un[0]["origin"], known)
        su2, _ = select("B4", 1, "light", known, en, lambda v: [],
                        prefer=_un[0]["cell"], rejected=lambda v, m, e: "x" if (v, m) == (_pu["vendor"], _pu["model"]) else None); n += 1
        assert su2[0]["fallback_from"] == _un[0]["cell"] and su2[0]["cell"] == t4[0]["cell"] or su2[0]["rank"] in (1, 2, 3, 4, 5), \
            "자리 없는 선호 칸이 막히면 그 등급 자리 1→5번으로 대체해야 한다"
    s4, _ = select("B4", 3, "light", known, en, lambda v: [], prefer=pref["cell"]); n += 1
    assert len({x["cell"] for x in s4}) == 1 and len(s4) == 3 and s4[0]["cell"] == pref["cell"], "같은 칸 N회가 아니다"
    # 261229 — 일반 과업 사다리(--level/--rank)에서 칸의 모델·노력을 채운다(고정 표)
    _lt = pathlib.Path(__file__).resolve().parents[1] / "config" / "fixtures" / "ladder_fixture.tsv"
    assert ladder_pick("-1", 1, None, known, _lt)["model"] == "gpt-6.2-sol" and ladder_pick(-1, None, "codex", known, _lt)["effort"] == "low"; n += 1
    assert ladder_pick(0, None, "claude", known, _lt)["model"] == "claude-sonnet-5-6" and ladder_pick("0", 1, "codex", known, _lt)["seat"] == 1; n += 1
    try:
        ladder_pick(-1, 2, "codex", known, _lt)
        raise AssertionError("벤더가 다른 칸을 거절하지 않는다")
    except ValueError as _e:
        assert "agy" in str(_e) and "1번 sol 6.2|low" in str(_e), _e
    n += 1
    print(f"seats 자체 테스트 통과 ✅ ({n}개 단언)")
    return 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
