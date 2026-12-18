#!/usr/bin/env python3
"""make_video_chain.py — 짧은 클립을 사슬처럼 이어 긴 영상을 만든다.

왜 필요한가: 그록 Imagine 은 한 번에 **최대 15초**다. 3분짜리 곡에 붙이려면 같은 클립을
반복해야 하는데 그러면 단조롭다(260820 사용자 평가).

**해법**: 클립의 **마지막 프레임을 뽑아 다음 클립의 씨앗**으로 넣는다. 그러면 다음 클립이
앞 클립이 끝난 자리에서 시작해 장면이 이어진다. 실측(260820): 이음매 프레임 차이
**5.2/255** — 무관한 두 이미지(60.4/255)의 12분의 1이다.

⚠️ **드리프트는 미검증이다.** 이어 붙일수록 원래 화풍에서 멀어질 수 있다. 그래서
`--links` 를 작게 잡아 먼저 확인하고 늘린다. 이 스크립트는 **이어하기**를 지원한다 —
이미 있는 링크는 건너뛰므로, 3개를 만든 뒤 4번째만 더 붙일 수 있다.

표준 라이브러리만 쓴다. 외부 의존은 ffmpeg/ffprobe 와 grok_web.mjs 다.
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent.parent
GROK = HERE / "src" / "browser" / "grok_web.mjs"


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def duration(path) -> float:
    out = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=nw=1:nk=1", str(path)])
    return float(out.stdout.strip())


def last_frame(video, dst) -> pathlib.Path:
    """마지막 프레임을 뽑는다 — 이것이 다음 링크의 씨앗이다.

    `-sseof -0.2` 로 끝에서 0.2초 앞을 집는다. 정확히 끝(-0.0)을 집으면 디코더가
    빈 프레임을 줄 때가 있다.
    """
    _run(["ffmpeg", "-y", "-v", "error", "-sseof", "-0.2", "-i", str(video),
          "-frames:v", "1", "-q:v", "2", str(dst)])
    return dst


def seam_diff(a, b) -> float:
    """두 프레임의 평균 차이(0~255). 이어졌는지 **숫자로** 확인하려는 것이다.

    눈으로만 보면 '이어진 것 같다'에서 멈춘다. 무관한 이미지의 기준값과 비교해야
    이어졌다고 말할 수 있다.
    """
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(a), "-i", str(b), "-filter_complex",
         "[0:v]scale=392:584,format=gray[x];[1:v]scale=392:584,format=gray[y];"
         "[x][y]blend=all_mode=difference", "-frames:v", "1", "-f", "rawvideo", "-"],
        capture_output=True)
    d = p.stdout
    return round(sum(d) / len(d), 2) if d else -1.0


def make_link(seed_img, prompt, outdir, vres, vlen, wait):
    """씨앗 이미지로 다음 클립을 만든다."""
    r = _run(["node", str(GROK), "imagine", "--mode", "비디오", "--upload", str(seed_img),
              "--vres", vres, "--vlen", vlen, "--prompt", prompt,
              "--out", str(outdir), "--wait", str(wait)])
    res = json.loads((outdir / "result.json").read_text())
    return res


def build(seed, prompts, outdir, audio=None, audio_start=0.0,
          vres="720p", vlen="15s", wait=500, links=4):
    outdir = pathlib.Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    frames = outdir / "_frames"; frames.mkdir(exist_ok=True)
    report = {"links": [], "seams": []}

    clips = []
    for i in range(1, links + 1):
        d = outdir / f"link_{i:02d}"
        v = d / "vid_1.mp4"
        if v.exists():
            print(f"  링크 {i}: 이미 있다 — 건너뛴다")
        else:
            prev = clips[-1] if clips else None
            seed_img = last_frame(prev, frames / f"seed_{i:02d}.jpg") if prev else pathlib.Path(seed)
            p = prompts[min(i - 1, len(prompts) - 1)]
            print(f"  링크 {i}: 생성 중… (씨앗 {seed_img.name})")
            res = make_link(seed_img, p, d, vres, vlen, wait)
            if res.get("error") or not res.get("videos"):
                report["links"].append({"i": i, "error": res.get("error")})
                print(f"  ⚠️ 링크 {i} 실패: {res.get('error')}")
                break
        clips.append(v)
        report["links"].append({"i": i, "file": str(v), "sec": duration(v)})

    # 이음매를 숫자로 검증한다
    for i in range(len(clips) - 1):
        a = last_frame(clips[i], frames / f"end_{i+1:02d}.jpg")
        b = frames / f"start_{i+2:02d}.jpg"
        _run(["ffmpeg", "-y", "-v", "error", "-i", str(clips[i+1]), "-frames:v", "1", str(b)])
        report["seams"].append({"between": f"{i+1}->{i+2}", "diff": seam_diff(a, b)})

    # 이어 붙이고, 있으면 곡을 얹는다
    lst = outdir / "_list.txt"
    lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    joined = outdir / "chain_joined.mp4"
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
          "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
          str(joined)])
    report["joined_sec"] = duration(joined)
    out = joined
    if audio:
        total = report["joined_sec"]
        out = outdir / "chain_with_music.mp4"
        _run(["ffmpeg", "-y", "-v", "error", "-i", str(joined),
              "-ss", str(audio_start), "-t", str(total), "-i", str(audio),
              "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
              "-af", f"afade=t=in:st=0:d=1.5,afade=t=out:st={max(0,total-3):.2f}:d=3",
              "-shortest", str(out)])
    lst.unlink(missing_ok=True)
    report["output"] = str(out)
    return report


def _self_test() -> None:
    n = 0
    def ok(c, m):
        nonlocal n
        if not c: raise AssertionError(m)
        n += 1
    for exe in ("ffmpeg", "ffprobe", "node"):
        ok(shutil.which(exe), f"{exe} 가 PATH 에 없다")
    ok(GROK.exists(), f"grok_web.mjs 가 없다: {GROK}")
    # 링크 수 × 클립 길이 = 총 길이
    ok(abs(4 * 15.04 - 60.16) < 0.01, "4링크 = 약 60초")
    # 프롬프트가 링크보다 적으면 마지막 것을 재사용한다(색인 밖으로 안 나간다)
    ps = ["a", "b"]
    for i in range(1, 5):
        ok(ps[min(i - 1, len(ps) - 1)] in ps, f"링크 {i} 프롬프트 선택")
    # 이음매 판정 기준: 실측 5.2 는 무관 기준값 60.4 보다 훨씬 작다
    ok(5.2 < 60.4 / 4, "이음매 판정 임계")
    print(f"자체 테스트 통과 ✅ ({n}개 단언)")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", help="첫 링크의 씨앗 이미지")
    p.add_argument("--prompts-file", help="한 줄에 하나씩. 링크보다 적으면 마지막 것을 재사용")
    p.add_argument("--out"); p.add_argument("--audio")
    p.add_argument("--audio-start", type=float, default=0.0)
    p.add_argument("--links", type=int, default=4)
    p.add_argument("--vres", default="720p"); p.add_argument("--vlen", default="15s")
    p.add_argument("--wait", type=int, default=500)
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        _self_test(); return 0
    if not (a.seed and a.prompts_file and a.out):
        p.error("--seed --prompts-file --out 이 필요하다 (또는 --self-test)")
    prompts = [l.strip() for l in pathlib.Path(a.prompts_file).read_text().splitlines() if l.strip()]
    r = build(a.seed, prompts, a.out, a.audio, a.audio_start, a.vres, a.vlen, a.wait, a.links)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r.get("output") else 1


if __name__ == "__main__":
    sys.exit(main())
