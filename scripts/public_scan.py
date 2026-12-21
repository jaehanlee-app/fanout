#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공개 전 검사 — 추적 파일(현재)과 git 이력 전체에서 공개하면 안 되는 것을 센다. 쓰는 법: python3 scripts/public_scan.py [--history] [--list]"""
import re, subprocess, sys, collections
from pathlib import Path
CATS = {
 "열쇠·토큰": r"(sk|ghp|gho|ghs|xox[bpa]|AIza)[-_A-Za-z0-9]{20,}|AKIA[0-9A-Z]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY|(api[_-]?key|token|secret|password)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}",
 "메일": r"[A-Za-z0-9._%+-]+@(?!example\.|users\.noreply)[A-Za-z0-9-]+\.(com|net|io|kr|me|app|org)\b",
 "홈 경로": r"/Users/(?!<|you|name|user\b|me\b|\$)[A-Za-z0-9_.-]+",
 "내부 주소": r"\.ts\.net|tailscale",
 "계정·기기 이름": r"[A-Z][a-z]+s-MacBook|[A-Za-z0-9-]+\.local\b",
 "역할 주소": r"\b(proj|role):(?!(a|b|x)\b)[A-Za-z0-9@._-]+",
}
def _local_terms():
    """저장소 밖(.gitignore)의 `.public_scan_terms` — 한 줄에 정규식 하나(개인 이름·내부 도메인 등). 찾는 말 자체를 저장소에 싣지 않으려고 파일로 뺐다."""
    f = Path(__file__).resolve().parents[1] / ".public_scan_terms"
    try:
        return [l.strip() for l in f.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    except OSError:
        return []


_T = _local_terms()
if _T:
    CATS["로컬 목록(.public_scan_terms)"] = "|".join(_T)


def run(*a):
    return subprocess.run(a, capture_output=True, text=True, errors="replace").stdout
def scan(revs):
    out = collections.Counter(); files = collections.defaultdict(collections.Counter)
    for name, pat in CATS.items():
        for rev in revs:
            for ln in run("git", "grep", "-IPn", "-e", pat, *( [rev] if rev else [] ), "--", ".", ":!scripts/public_scan.py").splitlines():
                f = ln.split(":")[1 if rev else 0]
                out[name] += 1; files[name][f] += 1
    return out, files
if __name__ == "__main__":
    revs = run("git", "rev-list", "--all").split() if "--history" in sys.argv else [None]
    out, files = scan(revs)
    print(("이력 %d 커밋" % len(revs)) if revs[0] else "현재 추적 파일")
    for k in CATS: print(f"  {k}: {out[k]}건 · {len(files[k])}파일")
    tot = sum(out.values())
    au = [l for l in run("git", "log", "--all", "--format=%an <%ae>%n%cn <%ce>").splitlines() if re.search(r"\b(proj|role):|\.local\b|@(?!example\.)", l)]
    print(f"  커밋 작성자·커미터(역할명·호스트·메일): {len(set(au))}종")
    tot += len(set(au)); print("  합계:", tot)
    if "--list" in sys.argv:
        for k in CATS:
            for f, n in files[k].most_common(8): print(f"    [{k}] {f}: {n}")
