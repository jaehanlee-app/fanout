#!/usr/bin/env python3
"""동시 적합 — 흩어진 자를 하나로 (METHOD.md §4 구현).

무엇을 하나:
  모델×노력 조합마다 잠재 능력 θ, 소스마다 변환 (a_s, b_s) 를 **한 번에** 추정한다.
  짝지어 회귀하지 않는 이유: 겹치는 모델이 적은 소스가 연결에서 떨어져 나간다.

모형 (변환 후 선형):
  z(m,s) = g_s(y(m,s)) ≈ a_s + b_s · θ_m
  g = logit  (pct·frac — 0~1 에 갇혀 위쪽에서 눌리므로)
  g = 항등    (elo·rel — 이미 로그오즈/상대 척도)

푸는 법: 교대 최소제곱(ALS). scipy 없이도 돌게 numpy 만 쓴다.
  ① θ 고정 → 소스별 (a,b) 를 OLS
  ② (a,b) 고정 → θ 를 OLS
  ③ θ 를 평균0·표준편차1로 고정(식별성) → 수렴까지 반복

산출 둘:
  - θ (모델×노력별 잠재 능력) — 한 자로 올린 값
  - **소스별 잔차 RMSE** ← 이것이 frontier.py 의 오차를 추측에서 실측으로 바꾼다

독립 대조: 순위 집계(Borda)를 따로 계산해 θ 순서와 비교한다.
  두 방법이 같은 순서를 주면 신뢰도가 오르고, 갈리는 자리가 불확실한 칸이다.

사용법:
    python3 joint_fit.py <관측TSV> [출력디렉터리]
    python3 joint_fit.py --self-test
"""
import csv
import json
import os
import re
import sys
from collections import defaultdict

# ⚠️ **numpy 를 지연 임포트한다** (260910).
# `canon_model()` 은 순수 문자열 처리인데 모듈 최상단 임포트 때문에 numpy 가 없으면
# **불러올 수조차 없었다.** 260910 에 이 기기의 모든 파이썬에서 numpy 가 사라졌고,
# 그 순간 이름 정규화까지 함께 죽었다 — **수치 스택과 어휘를 묶어 둔 것이 결함이다.**
def _np():
    import numpy as np
    return np


LOGIT_SCALES = {"pct", "frac"}
EPS = 1e-3


def _robust_norm(v):
    """🔴 **식별성 고정은 중앙값·MAD 로 한다 — 평균·표준편차가 아니다** (260913).

    `θ` 와 `b` 는 **척도까지만 식별된다**(`a + b·θ` 에서 θ 를 c 배 하고 b 를 1/c 배 해도 같다).
    그래서 매 반복에서 θ 의 척도를 고정해야 하는데, **평균·표준편차로 고정하면
    칸 하나가 튀는 순간 나머지 전부가 눌린다.**

    **실측(260913)**: 소스 86개·조합 377개 적합에서 `opus 4.6|medium` 한 칸이 θ=+19.4 로 튀어
    **376/377 이 |θ|<1 로 눌렸다.** 그 칸은 **소스가 하나뿐**이었다 — 기울기를 제대로 추정할 수
    없는 칸이 표 전체의 눈금을 정한 것이다.

    중앙값·MAD 는 **절반이 망가져야** 흔들린다. 극단 칸은 여전히 멀리 놓이지만
    **나머지의 간격이 살아 있다.**
    """
    np = _np()
    med = np.median(v)
    mad = np.median(np.abs(v - med))
    scale = 1.4826 * mad          # 정규분포에서 표준편차와 같아지는 상수
    if not np.isfinite(scale) or scale < 1e-9:
        scale = v.std() or 1.0    # 절반 이상이 같은 값이면 MAD 가 0 이다
    return (v - med) / scale


def to_z(y, scale):
    """척도별 변환. pct·frac 은 로짓, 나머지는 항등."""
    if scale == "pct":
        p = _np().clip(y / 100.0, EPS, 1 - EPS)
        return _np().log(p / (1 - p))
    if scale == "frac":
        p = _np().clip(y, EPS, 1 - EPS)
        return _np().log(p / (1 - p))
    return y


# 모델 계열 어휘. 이름 안에서 계열어와 버전 숫자를 **순서와 무관하게** 찾는다.
# ⚠️ 260812 실측 버그: 초판이 문자열을 그대로 썼더니 `Claude 4.6 Opus` 와 `Opus 4.6` 이
# 다른 조합으로 갈려 같은 모델의 θ 가 +3.523 과 +1.045 로 쪼개졌다. 어순이 소스마다 다르다.
# `astra`(GPT-6, 260910 출시)를 **`gpt` 보다 앞에** 둔다 — 뒤에 두면 `gpt 6` 으로 잡혀
# `sol 5.6`·`terra 5.6` 과 같은 규격을 못 지킨다. 세대 점프마다 이 목록을 늘려야 한다.
FAMILIES = ("fable", "opus", "sonnet", "haiku", "astra", "sol", "terra", "luna", "gpt",
            "gemini", "gemma", "grok", "deepseek", "kimi", "qwen", "glm", "mimo",
            "muse", "ernie", "mistral", "seed", "hy", "o3", "o4")
# 러너·하네스 접두 (같은 모델을 다른 에이전트로 돌린 것 — 모델 식별에서 뗀다)
RUNNERS = ("hal generalist", "hf opendeepresearch", "hf open deep research",
           "claude code", "terminus 2", "terminus", "codex", "cursor cli",
           "gemini cli", "mini swe agent", "mini-swe-agent")


def load_candidates(path):
    """ROUTINE 규칙 7 — 후보 표(`rounds/rNN/candidates.csv`)를 읽어 별칭·벤더를 돌려준다."""
    alias, vendor = {}, {}
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            cid = r["canon_id"].strip()
            vendor[cid] = r["vendor"].strip()
            for a in [r.get("board_name", "")] + (r.get("aliases") or "").split("|"):
                a = a.strip().lower()
                if a:
                    alias[a] = cid
    return alias, vendor


# 🔴 **별칭은 후보 표가 있는 회차에만** — 환경변수 `AUDIT_CANDIDATES` 가 없으면 비어 있고,
#    `canon_model` 은 예전과 **한 글자도 다르지 않게** 돈다(현행 칸 이름을 바꾸지 않는다 · 규칙 7).
#    왜 별칭인가 — `canon()` 은 등급어를 버려 `GLM-5.3-Flash` 와 `GLM-5.3` 이 한 칸이 된다(r06 실측:
#    Qwen 3.8 의 Max·Flash-Next·27B·2.4T 넷이 `qwen 3.8` 한 칸으로 뭉쳤다).
ALIAS, CAND_VENDOR = ({}, {})
if os.environ.get("AUDIT_CANDIDATES"):
    ALIAS, CAND_VENDOR = load_candidates(os.environ["AUDIT_CANDIDATES"])


def _models_aliases():
    """ROUTINE §2.1 머리 — **models 표의 `aliases` 열**(있으면)도 별칭 우선(261005 · MiMo 2.5 Pro / 2.5 가
    `canon()` 에서 한 칸이 되는 것을 막는다). 표의 판 번호가 가장 큰 파일 · 후보 표 별칭보다 먼저."""
    import glob
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "tables")
    fs = sorted(glob.glob(os.path.join(d, "models_v*_*.csv")),
                key=lambda f: int(re.search(r"_v(\d+)_", f).group(1)))
    out = {}
    if fs:
        for r in csv.DictReader(open(fs[-1], encoding="utf-8")):
            for a in (r.get("aliases") or "").split("|"):
                a = a.strip().lower()
                if a:
                    out[a] = r["canon_id"].strip()
    return out


MODEL_ALIAS = _models_aliases()
ALIAS = {**ALIAS, **MODEL_ALIAS}


def canon_model(name, whitelist=False):
    """모델명 정규화 — 계열 + 버전으로 환원한다.

    **세대 번호는 절대 뭉개지 않는다** — 선행 조사 실측: 한 세대 차이로 결론이 반대가 됐다.
    어순은 뭉갠다 — 같은 모델을 소스마다 다른 순서로 적기 때문이다.
    러너(하네스)는 뗀다 — 러너가 다르면 성능이 달라지지만 그것은 `source` 축이 담는다.
    """
    # 🔴 화이트리스트 이름에는 **models 표 별칭만**(ROUTINE §2.6) — 후보 표 별칭을 쓰면 「못 쓰는 후보」가
    #    화이트리스트의 같은 이름으로 기준판 callable 이 된다(261014 Gemini 4 Argon 실측)
    a = (MODEL_ALIAS if whitelist else ALIAS).get(name.strip().lower())
    if a:
        return a
    s = name.lower().replace("-", " ").replace("_", " ")
    s = s.split("(")[0]
    for rn in RUNNERS:
        s = s.replace(rn, " ")
    s = s.replace("+", " ")
    s = " ".join(s.split())
    fam = next((f for f in FAMILIES if f in s), None)
    import re as _re
    toks = s.split()
    ver = _re.findall(r"\d+(?:\.\d+)*", s)
    # 🔴 **API 이름은 소수점을 하이픈으로 쓴다** — `claude-fable-5-1` 은 `5.1` 이다 (260913).
    # 위에서 하이픈을 공백으로 바꾸므로 `5` 와 `1` 이 **따로** 잡혀 `fable 5` 가 됐다.
    # **실측**: 그래서 `Fable 5.1`(리더보드 표기)과 `claude-fable-5-1`(화이트리스트 표기)이
    # 서로 다른 칸이 됐고, **사다리의 `Fable 5.1` 다섯 칸이 전부 「호출 불가」로 잘못 찍혔다.**
    # `Opus 4.8`·`Haiku 4.5` 도 같이 깨져 있었다.
    # ⚠️ meta 가 260910 에 보고한 것과 **같은 부류**다 — *"이름 정규화가 못 보는 형태"*.
    if fam in toks:
        i = toks.index(fam)
        nums = []
        for tk in toks[i + 1:]:
            if not tk.replace(".", "").isdigit():
                break
            nums.append(tk)
        if nums:
            if "." in nums[0]:
                ver = [nums[0]] + ver          # 이미 소수점이 있으면 그대로
            elif len(nums) >= 2 and len(nums[1]) <= 2:
                ver = [f"{nums[0]}.{nums[1]}"] + ver   # `4 8` → `4.8` (뒤의 날짜는 무시)
            else:
                ver = [nums[0]] + ver
    if fam:
        # 계열어 자체에 숫자가 붙은 경우(o3·o4·hy3)는 버전으로 세지 않는다
        if fam in ("o3", "o4") or (fam == "hy" and ver):
            return f"{fam}{ver[0]}" if fam == "hy" and ver else fam
        return f"{fam} {ver[0]}" if ver else fam
    return s or name.lower()


def runner_of(name):
    """모델명에 붙은 러너(하네스)를 뽑는다. 없으면 빈 문자열."""
    s = name.lower().replace("-", " ").replace("_", " ")
    for rn in RUNNERS:
        if rn in s:
            return rn.replace(" ", "")
    return ""


def load(path):
    """관측을 읽고 (조합, 소스)를 정한다.

    ⚠️ **러너는 소스 쪽에 붙인다** (260812 정정).
    초판은 러너를 떼어 버렸는데, 그러면 **같은 모델을 다른 하네스로 돌린 두 행이
    한 조합으로 뭉개진다.** 실측: `hal_swebench_verified_mini` 에서
    `HAL Generalist + GPT-4.1` = 2.00% 인데 `SWE-Agent + GPT-4.1` = 44.00% 다 — **22배**.
    교차 대조(E1 vs E1b)가 이 불일치를 드러내 버그를 찾았다.

    하네스는 **측정 장치의 일부**다. 그래서 벤치마크와 같은 축(source)에 두고,
    θ 는 순수한 모델 능력으로 남긴다 — 하네스 효과는 f_s 가 흡수한다.
    """
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            try:
                r["score"] = float(r["score"])
            except (ValueError, TypeError):
                continue
            if r["score"] != r["score"] or r["score"] in (float("inf"), float("-inf")):
                continue                  # nan·inf — 남기면 적합 전체가 nan 이 된다(ROUTINE 2.2)
            if not r.get("model") or not r.get("source"):
                continue
            r["combo"] = f"{canon_model(r['model'])}|{r['effort'] or 'none'}"
            # 러너 열이 있으면 그것을 쓰고, 없으면(r01 구본) 모델명에서 긁어 본다.
            rn = (r.get("runner") or "").strip()
            if rn.upper() in ("", "NA", "-", "—"):
                rn = runner_of(r["model"])
            rn = re.sub(r"[^a-z0-9]", "", rn.lower())
            r["source"] = f"{r['source']}@{rn}" if rn else r["source"]
            rows.append(r)
    return rows


def connectivity(rows):
    """모델-소스 이분 그래프가 연결됐나. 끊긴 덩어리는 별도 자로 남는다."""
    adj = defaultdict(set)
    for r in rows:
        adj[("m", r["combo"])].add(("s", r["source"]))
        adj[("s", r["source"])].add(("m", r["combo"]))
    seen, comps = set(), []
    for n in adj:
        if n in seen:
            continue
        stack, comp = [n], []
        while stack:
            c = stack.pop()
            if c in seen:
                continue
            seen.add(c)
            comp.append(c)
            stack += [x for x in adj[c] if x not in seen]
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    return comps


RIDGE = 0.1


def fit(rows, iters=200, sigma_floor=None):
    """동시 적합. `sigma_floor` = {소스: 최소 σ_z} — 발행된 신뢰구간에서 온 오차 하한.

    하한을 왜 받나: 잔차만으로 σ 를 잡으면 **적합이 잘 맞을수록 오차가 0 으로 간다.**
    그건 "이 자로 재면 일관된다"는 뜻일 뿐 "참값을 그만큼 정확히 안다"는 뜻이 아니다.
    소스가 스스로 밝힌 구간(`scripts/extract_ci.py`)을 하한으로 깔아 과신을 막는다.
    """
    combos = sorted({r["combo"] for r in rows})
    srcs = sorted({r["source"] for r in rows})
    ci = {c: i for i, c in enumerate(combos)}
    si = {s: i for i, s in enumerate(srcs)}

    m = _np().array([ci[r["combo"]] for r in rows])
    s = _np().array([si[r["source"]] for r in rows])
    z = _np().array([to_z(r["score"], r["score_scale"]) for r in rows], dtype=float)

    # 초기값: 소스 안에서 표준화한 값의 평균
    theta = _np().zeros(len(combos))
    for k in range(len(srcs)):
        sel = s == k
        if sel.sum() >= 2:
            v = z[sel]
            zz = (v - v.mean()) / (v.std() or 1.0)
            _np().add.at(theta, m[sel], zz)
    cnt = _np().bincount(m, minlength=len(combos)).astype(float)
    theta = theta / _np().maximum(cnt, 1)
    theta = _robust_norm(theta)

    a = _np().zeros(len(srcs))
    b = _np().ones(len(srcs))
    # 소스 무게 `AUDIT_WEIGHT`(ROUTINE §2.4b · 260930 채택): 기본 ivar · `none` = 옛 방식(행마다 무게 1).
    #   ivar  = 행 무게 1/σ_s²(소스 잔차 분산) — 척도 단위에 무관해진다(Elo·상대지수 b² 편향 제거)
    #   sqrtn = ivar × 1/√n_s — 행 수 영향 완화
    #   eqsrc = ivar × 1/n_s — 소스마다 총 무게 같게
    WMODE = os.environ.get("AUDIT_WEIGHT", "ivar")      # 🟢 260930 사용자 승인 — 기본 = ivar(ROUTINE §2.4b). 옛 방식은 AUDIT_WEIGHT=none
    WMODE = "" if WMODE == "none" else WMODE
    nsrc_rows = _np().bincount(s, minlength=len(srcs)).astype(float)
    sig2 = _np().ones(len(srcs))
    def _w():
        w = 1.0 / sig2
        if WMODE == "sqrtn":
            w = w / _np().sqrt(nsrc_rows)
        elif WMODE == "eqsrc":
            w = w / nsrc_rows
        return w / _np().median(w)      # 능선 λ 의 상대 세기를 예전과 비슷하게 유지
    for it_ in range(iters):
        # ① 소스별 (a,b)
        for k in range(len(srcs)):
            sel = s == k
            t, v = theta[m[sel]], z[sel]
            if sel.sum() >= 2 and t.std() > 1e-9:
                bb = ((t - t.mean()) * (v - v.mean())).sum() / (((t - t.mean()) ** 2).sum())
                b[k] = bb if abs(bb) > 1e-9 else 1.0
                a[k] = v.mean() - b[k] * t.mean()
            else:                       # 관측 1개뿐이면 기울기를 추정할 수 없다
                b[k] = 1.0
                a[k] = (v - theta[m[sel]]).mean() if sel.sum() else 0.0
        # ② θ
        num = _np().zeros(len(combos))
        den = _np().zeros(len(combos))
        if WMODE:
            if it_ >= 5:            # 처음 몇 번은 무게 1 로 굴려 잔차가 자리 잡게 한다
                # 🔴 정확히(ROUTINE §2.4b · 재현 9라운드 모호점): 잔차 = 이번 반복 ①의 a·b + ② 이전 θ.
                #    σ²_s = 행 3개 이상 소스의 잔차 제곱 평균 · 중앙값 M = 그런 소스들의 σ² 중앙값 ·
                #    행 3개 미만 소스 = M · 하한 = M/4. 무게는 소스들에 대한 중앙값으로 나눈다(_w).
                r_ = z - (a[s] + b[s] * theta[m])
                ok = _np().zeros(len(srcs), dtype=bool)
                for k in range(len(srcs)):
                    sel = s == k
                    if sel.sum() >= 3:
                        sig2[k] = float((r_[sel] ** 2).mean()); ok[k] = True
                M = float(_np().median(sig2[ok])) if ok.any() else 1.0
                sig2[~ok] = M
                sig2[:] = _np().maximum(sig2, 0.25 * M)
            ww = _w()[s]
        else:
            ww = 1.0
        _np().add.at(num, m, ww * b[s] * (z - a[s]))
        _np().add.at(den, m, ww * b[s] ** 2)
        # 🔴 **능선 사전(λ)** — θ 를 0 쪽으로 아주 약하게 당긴다 (260924 신설).
        #    기울기 b 가 0 에 가까운 소스에만 실린 칸은 θ = (z−a)/b 가 **발산한다.**
        #    실측(r05): `opus 4.6|medium`(FutureSearch 1행)이 θ=+2803 으로 튀었다. r04 의 중앙값·MAD
        #    교체는 「다른 칸이 눌리는 것」을 막았을 뿐 **그 칸 자체의 발산**은 못 막는다.
        #    λ=0.1 이면 소스 n 개 칸(den≈n)은 거의 안 움직이고, 한 평평한 소스에만 선 칸은 중앙에 묶인다.
        theta = num / (den + RIDGE)
        # ③ 식별성 고정 — **중앙값·MAD**(위 `_robust_norm` 머리말: 평균·표준편차는 칸 하나에 무너진다)
        theta = _robust_norm(theta)

    pred = a[s] + b[s] * theta[m]
    resid = z - pred
    per_src = {}
    sig = _np().zeros(len(srcs))          # 소스별 잔차 표준편차 σ_s
    for k, name in enumerate(srcs):
        sel = s == k
        rr = resid[sel]
        zz = z[sel]
        ss_tot = ((zz - zz.mean()) ** 2).sum()
        rmse_k = float(_np().sqrt((rr ** 2).mean())) if sel.sum() else 0.0
        floor_k = float((sigma_floor or {}).get(name.split("@")[0], 0.0))
        sig[k] = max(rmse_k, floor_k)     # 발행 구간이 더 넓으면 그쪽을 쓴다
        per_src[name] = {
            "n": int(sel.sum()),
            "rmse_z": rmse_k if sel.sum() else None,
            "sigma_used": sig[k], "sigma_floor": floor_k,
            "r2": float(1 - (rr ** 2).sum() / ss_tot) if ss_tot > 1e-12 else None,
            "a": float(a[k]), "b": float(b[k]),
        }

    # ── θ 의 표준오차 ──
    # θ_m = Σ b_s(z_i − a_s) / Σ b_s²  이므로 오차가 그대로 전파된다:
    #   Var(θ_m) = Σ b_s²·σ_s² / (Σ b_s²)²
    # **이것이 frontier 판정의 오차를 추측에서 실측으로 바꾼다.** 이전 판은 축별 기본값
    # (pct=1.5 등)을 손으로 넣었고, 그 값에 판정이 통째로 의존했다.
    num_v = _np().zeros(len(combos))
    den_v = _np().zeros(len(combos))
    _np().add.at(num_v, m, (b[s] ** 2) * (sig[s] ** 2))
    _np().add.at(den_v, m, b[s] ** 2)
    # 소스가 하나뿐인 조합은 잔차가 0이 되어 오차 0으로 보인다 — **과신이다.**
    # 그래서 관측 1개 조합에는 전체 RMSE를 하한으로 깐다.
    glob = float(_np().sqrt((resid ** 2).mean()))
    se = _np().where(den_v > 1e-12, _np().sqrt(num_v) / _np().maximum(den_v, 1e-12), glob)
    se = _np().maximum(se, _np().where(cnt <= 1, glob, 0.0))
    return combos, theta, se, per_src, glob


def borda(rows):
    """순위 집계 — 척도를 안 쓰는 독립 대조."""
    pts = defaultdict(float)
    seen = defaultdict(int)
    by_src = defaultdict(list)
    for r in rows:
        by_src[r["source"]].append(r)
    for _, rs in by_src.items():
        rs = sorted(rs, key=lambda r: -r["score"])
        n = len(rs)
        for i, r in enumerate(rs):
            pts[r["combo"]] += (n - 1 - i) / max(n - 1, 1)
            seen[r["combo"]] += 1
    return {c: pts[c] / seen[c] for c in pts}


def main(path, outdir=None):
    rows = load(path)
    comps = connectivity(rows)
    print(f"관측 {len(rows)}행 · 조합 {len({r['combo'] for r in rows})} · 소스 {len({r['source'] for r in rows})}")
    print(f"연결 덩어리 {len(comps)}개 — 최대 {len(comps[0])}노드")
    if len(comps) > 1:
        print("  ⚠️ 그래프가 끊겼다. 작은 덩어리는 별도 자로 남아 비교 불가:")
        for c in comps[1:]:
            print("   ", [x[1] for x in c if x[0] == "m"][:6])
    else:
        print("  ✅ 연결됨 — 전 조합이 한 자에 올라간다")

    combos, theta, se, per_src, rmse = fit(rows)
    print(f"\n전체 잔차 RMSE(변환공간) {rmse:.4f}")
    print("\n=== 소스별 적합 (RMSE 가 frontier 오차의 실측 근거다) ===")
    for k, v in sorted(per_src.items(), key=lambda kv: -kv[1]["n"]):
        r2 = f"{v['r2']:.3f}" if v["r2"] is not None else "  —  "
        rm = f"{v['rmse_z']:.3f}" if v["rmse_z"] is not None else "  —  "
        print(f"  {k:28s} n={v['n']:>3}  R²={r2}  RMSE={rm}  b={v['b']:+.3f}")

    bd = borda(rows)
    order_t = [c for c in sorted(combos, key=lambda c: -theta[combos.index(c)])]
    order_b = sorted(bd, key=lambda c: -bd[c])
    common = [c for c in order_t if c in bd]
    rt = {c: i for i, c in enumerate(common)}
    rb = {c: i for i, c in enumerate([c for c in order_b if c in rt])}
    if len(rt) >= 3:
        x = _np().array([rt[c] for c in rt]); y = _np().array([rb[c] for c in rt])
        conc = _np().corrcoef(x, y)[0, 1]
        print(f"\n=== 독립 대조: θ 순위 vs 순위집계(Borda) 상관 {conc:+.3f} ===")
        print("  (1에 가까우면 두 방법이 같은 순서 — 신뢰도 상승)")

    print("\n=== 능력 상위 20 (θ, 한 자로 올린 값) ===")
    for c in order_t[:20]:
        i = combos.index(c)
        print(f"  {theta[i]:+.3f}  {c}")

    if outdir:
        os.makedirs(outdir, exist_ok=True)
        json.dump({"theta": {c: float(theta[i]) for i, c in enumerate(combos)},
                   "per_source": per_src, "rmse_z": rmse,
                   "borda": bd, "components": len(comps)},
                  open(os.path.join(outdir, "joint_fit.json"), "w"), ensure_ascii=False, indent=1)
        print(f"\n→ {outdir}/joint_fit.json")


def self_test():
    # 진짜 θ 를 만들고 두 소스가 서로 다른 자로 관측하게 한 뒤 복원되는지 본다
    rng = _np().random.default_rng(0)
    true = {f"m{i}|none": v for i, v in enumerate(_np().linspace(-1.5, 1.5, 8))}
    rows = []
    for src, (a, b) in (("s1", (0.0, 1.0)), ("s2", (2.0, 0.5))):
        for c, t in true.items():
            z = a + b * t + rng.normal(0, 0.02)
            p = 1 / (1 + _np().exp(-z))
            rows.append({"source": src, "model": c.split("|")[0], "effort": "none",
                         "score": p * 100, "score_scale": "pct", "combo": c})
    combos, theta, se, per_src, rmse = fit(rows)
    got = [combos[i] for i in _np().argsort(-theta)]
    want = [c for c, _ in sorted(true.items(), key=lambda kv: -kv[1])]
    assert got == want, f"순서 복원 실패\n got={got}\nwant={want}"
    assert rmse < 0.1, f"잔차 과대: {rmse}"
    comps = connectivity(rows)
    assert len(comps) == 1, "연결 판정 실패"
    # 🔴 회귀(260913) — **API 하이픈 표기와 리더보드 표기가 같은 칸이어야 한다**
    # 이걸 어기면 화이트리스트 대조가 전부 어긋나 멀쩡한 칸이 「호출 불가」로 찍힌다.
    for api, board in [("claude-fable-5-1", "Claude Fable 5.1 Max Effort"),
                       ("claude-opus-4-8", "Opus 4.8 Max"),
                       ("claude-haiku-4-5", "Claude Haiku 4.5"),
                       ("gpt-5.6-sol", "GPT-5.6 Sol Max Effort"),
                       ("gemini-3.1-pro", "Gemini 3.1 Pro Preview High")]:
        assert canon_model(api) == canon_model(board), \
            f"API 표기와 표시명이 갈렸다: {api}→{canon_model(api)} vs {board}→{canon_model(board)}"
    assert canon_model("claude-fable-5-1") == "fable 5.1"
    assert canon_model("claude-fable-5") == "fable 5", "5.1 과 5 를 뭉개면 안 된다"
    # 날짜 접미는 버전으로 세지 않는다
    assert canon_model("claude-haiku-4-5-20251001") == "haiku 4.5"

    # 🔴 회귀(260913) — **칸 하나가 튀어도 나머지 간격이 살아 있나**
    # 실제 결함: `opus 4.6|medium` 한 칸이 θ=+19.4 로 튀어 **376/377 이 |θ|<1 로 눌렸다.**
    # 그 칸은 소스가 하나뿐이었다 — **기울기를 못 재는 칸이 표 전체 눈금을 정했다.**
    np = _np()
    ok = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])
    wild = np.concatenate([ok, [500.0]])          # 이상치 하나를 섞는다
    r = _robust_norm(wild)
    spread = float(r[:5].max() - r[:5].min())
    assert spread > 1.0, f"이상치 하나에 정상 칸들이 눌렸다 (폭 {spread:.4f})"
    assert float(r[5]) > 10.0, "이상치는 여전히 멀리 놓여야 한다 — 지우는 것이 아니다"
    # 절반 이상이 같은 값이면 MAD 가 0 이다 — 그때도 죽지 않아야 한다
    flat = np.array([1.0, 1.0, 1.0, 1.0, 9.0])
    assert np.all(np.isfinite(_robust_norm(flat))), "MAD=0 에서 무한대가 났다"

    # 🔴 회귀(260924) — **평평한 소스에만 실린 칸이 발산하지 않나**
    # 실제 결함: r05 에서 `opus 4.6|medium`(FutureSearch 1행)이 θ=+2803. 중앙값·MAD 는 다른 칸을
    # 지켰지만 그 칸 자체는 θ=(z−a)/b, b≈0 으로 날아갔다. 능선 사전(RIDGE)이 막는다.
    flat_rows = list(rows)
    for c, t in true.items():                      # 거의 반응하지 않는 소스(기울기 ≈ 0)
        p = 1 / (1 + np.exp(-(0.3 + 0.001 * t)))
        flat_rows.append({"source": "flat", "model": c.split("|")[0], "effort": "none",
                          "score": p * 100, "score_scale": "pct", "combo": c})
    flat_rows.append({"source": "flat", "model": "x", "effort": "none",
                      "score": 90.0, "score_scale": "pct", "combo": "x|none"})
    c2, th2, _, _, _ = fit(flat_rows)
    tx = float(th2[c2.index("x|none")])
    assert abs(tx) < 10, f"🔴 평평한 소스 한 곳에만 실린 칸이 발산했다: θ={tx:.1f}"
    got2 = [c for c in (c2[i] for i in np.argsort(-th2)) if c != "x|none"]
    assert got2 == want, "능선 사전이 잘 잰 칸들의 순서를 흔들었다"

    print(f"자체 점검 통과 ✅ — 서로 다른 자(a,b 다름)로 관측된 8조합의 순서를 복원 (RMSE {rmse:.4f}), 연결성 판정 정상 · **이상치 한 칸이 눈금을 먹지 않는다** · **평평한 소스 단독 칸이 발산하지 않는다**")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        sys.exit(self_test())
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
