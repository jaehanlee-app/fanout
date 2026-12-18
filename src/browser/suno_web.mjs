#!/usr/bin/env node
/**
 * suno_web.mjs — 수노 웹을 브라우저로 구동해 곡을 생성·회수한다.
 *
 * 왜 필요한가: 수노는 **공식 API 가 없다**(260820 확인 — 파트너 프로그램 인테이크 단계일 뿐).
 * 그래서 CLI 로 부를 방법이 없고, 웹 UI 가 유일한 경로다.
 *
 * 서비스 중립 부분은 [`_common.mjs`](_common.mjs) 에 있다. 이 파일에는 수노 고유의 것만 —
 * origin · Advanced 모드 필드 · 생성 폴링 · 곡 회수.
 *
 * ⚠️ 그록과 다른 점 넷 (설계에 반영돼 있다):
 *   1. 생성이 **1~3분** 걸린다 (그록 이미지는 초 단위) → 폴링 간격을 길게 잡는다.
 *   2. **1회 생성 = 2곡**이 나온다 (그록은 1:1) → 회수 로직이 복수를 전제한다.
 *   3. 입력 필드가 **둘**이다 (가사 · 스타일) → Advanced 모드.
 *   4. 회수가 **다운로드 버튼** 경로다 (그록은 이미지 스크래핑).
 *
 * ⚠️ 다운로드에 월 한도가 있다 — 2026-09-03 부터 Pro 20 · Premier 60(공식 공지 260810).
 * 회차 상한은 `config/limits.json` 의 `max_suno_calls_per_run` 에 산다. 그 값을 넘기지 않는다.
 *
 * 선택자는 260820 프로브 실측으로 한 번 교정했다. UI 가 바뀌면 `probe` 가 화면의 요소
 * 목록을 덤프하므로 그것을 보고 다시 고친다 — 선택자를 정본으로 적지 않는 원칙이다.
 */

import path from 'node:path';
import fs from 'node:fs/promises';

import {
  step, openContext, needsLogin as commonNeedsLogin, findByLayers, ensureElement,
  dumpDebug, runLogin, suppressConsentOverlays, existsByLayers, inventory,
} from './_common.mjs';

const SERVICE = 'suno';
const ORIGIN = 'https://suno.com';
const CREATE_URL = `${ORIGIN}/create`;

// ---------------------------------------------------------------- 요소 조회 (260820 실측)

/**
 * 모드 전환. 수노 탭은 **Simple / Advanced / Sounds** 다 (260820 프로브 실측).
 * 우리가 쓰는 것은 **Advanced** — 가사와 스타일을 따로 넣어 통제 변수를 늘린다.
 * Simple 은 "Song Description" 한 칸만 받는다.
 * ⚠️ 처음엔 'Custom' 으로 추정했으나 그런 탭은 없다. 프로브가 잡아냈다.
 */
const advancedTabLayers = (page) => [
  () => page.getByRole('tab', { name: /^Advanced$/i }).first(),
  () => page.getByRole('button', { name: /^Advanced$/i }).first(),
];

/**
 * 가사 입력 — **textarea 가 아니라 contenteditable div** 다 (실측).
 * `aria-label="Lyrics editor"` 가 가장 안 낡는 손잡이다.
 */
const lyricsLayers = (page) => [
  () => page.locator('[aria-label="Lyrics editor"]').first(),
  () => page.getByRole('textbox', { name: /lyrics editor|가사/i }).first(),
  () => page.locator('[contenteditable="true"]').first(),
];

/**
 * 스타일 입력.
 *
 * ⚠️ **placeholder 로 잡으면 안 된다** — 매 로드마다 회전한다(실측 3회:
 * "e-minor, subtle percussion, jpop…" → "ketipung, epic rock…" → "soulful ballad…").
 * 값이 낡는 게 아니라 **매번 다르다.** 그래서 구조로 잡는다 — 'Styles' 제목 아래에 있고,
 * 가사 편집기(y≈228)보다 아래(y≈680)에 온다. Cowriter 입력(h≈35)과는 높이로 갈린다.
 */
const styleLayers = (page) => [
  () => page.locator('textarea:below(:text-is("Styles"))').first(),
  () => page.getByRole('textbox', { name: /style|스타일/i }).first(),
  () => page.locator('textarea').nth(1),
];

/**
 * 생성 버튼 후보.
 *
 * ⚠️ 실제 접근성 이름은 **`Create song`** 이다(실측). 화면 글자는 'Create' 뿐이라
 * `/^Create$/` 로 잡으면 빗나가고, 같은 화면에 `Create new workspace` 도 있어 부분일치는
 * 위험하다. 또 `Generate` 라는 **계속 disabled 인 다른 버튼**이 있어 이름만으로 첫 번째를
 * 집으면 늘 "비활성"으로 읽힌다 — 그래서 **활성인 것을 골라야 한다**(`pickEnabled`).
 */
const createLayers = (page) => [
  () => page.getByRole('button', { name: /^Create song$/i }).first(),
  () => page.locator('button[aria-label="Create song"]').first(),
  () => page.getByRole('button', { name: /^Generate$/i }).first(),
];

/** 후보 중 **실제로 누를 수 있는 것**을 고른다. 이름이 겹칠 때 이름만으로는 못 가른다. */
async function pickEnabled(page, layers, timeout = 10000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    for (const make of layers) {
      const loc = make();
      const vis = await loc.isVisible({ timeout: 800 }).catch(() => false);
      if (vis && await loc.isEnabled().catch(() => false)) return loc;
    }
    await page.waitForTimeout(500);
  }
  return null;
}

/** 로그인 판정 — 가사 입력창이 잡히면 로그인된 것으로 본다. */
const needsLogin = (page) =>
  commonNeedsLogin(page, {
    layers: lyricsLayers(page),
    pattern: /Log in|Sign up|로그인|가입/i,
  });

/**
 * 작업공간의 곡 목록을 읽는다.
 *
 * ⚠️ 처음엔 `<audio>` 로 완료를 판정했는데 **틀렸다**(260820 실측). 오디오 요소는 재생을
 * 눌러야 src 가 붙어서, 곡이 다 만들어져도 안 나타난다. 7분을 기다리고도 "안 됐다"로
 * 끝났다. 실제 신호는 목록의 **곡 행**이다:
 *   data-testid="clip-row" · data-clip-status="complete" · href="/song/<uuid>"
 * 상태 값이 있으니 **생성 중과 완료를 구분**할 수 있다 — 이게 진짜 완료 신호다.
 */
async function collectClips(page) {
  return page.evaluate(() =>
    Array.from(document.querySelectorAll('[data-testid="clip-row"]')).map(row => {
      const a = row.querySelector('a[href^="/song/"]');
      return {
        id: a ? a.getAttribute('href').split('/').pop() : null,
        status: row.getAttribute('data-clip-status')
              || (row.querySelector('[data-clip-status]') || {}).getAttribute?.('data-clip-status')
              || null,
        title: (row.innerText || '').split('\n')[0].trim().slice(0, 40),
      };
    }).filter(c => c.id)
  ).catch(() => []);
}

// ---------------------------------------------------------------- 진단

// ---------------------------------------------------------------- 명령

/** 사람이 한 번 로그인한다. 세션은 프로필에 남아 이후 실행에서 재사용된다. */
const cmdLogin = () => runLogin({ service: SERVICE, origin: ORIGIN, loginCheck: needsLogin });

/**
 * 호출 없이 상태만 본다 — 로그인됐나, 어떤 요소가 있나.
 * **크레딧을 쓰지 않는다**(생성 0회).
 */
async function cmdProbe({ outDir }) {
  let ctx;
  try {
    ctx = await openContext({ service: SERVICE, headed: false });
  } catch (e) {
    console.log(JSON.stringify({ origin: ORIGIN, error: e.message }, null, 2));
    return 1;
  }
  const page = ctx.pages()[0] || await ctx.newPage();
  await page.goto(CREATE_URL, { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(4000);
  await suppressConsentOverlays(page);

  const login = await needsLogin(page);
  const custom = await findByLayers(page, advancedTabLayers(page), 6000);
  if (custom) { step('Advanced 모드로 전환'); await page.waitForTimeout(1500); }

  const out = {
    origin: ORIGIN,
    url: page.url(),
    needsLogin: login,
    advancedTabFound: !!custom,
    lyricsFound: !!(await findByLayers(page, lyricsLayers(page), 6000)),
    styleFound: !!(await findByLayers(page, styleLayers(page), 6000)),
    // ⚠️ 클릭 조회를 쓰면 안 된다 — 진단이 곧 생성이 되어 크레딧이 나간다.
    createButtonFound: await existsByLayers(page, createLayers(page), 6000),
    inventory: await inventory(page),
    note: '생성은 하지 않았다(크레딧 0). 선택자가 안 맞으면 inventory 를 보고 고친다.',
  };
  out.debug = await dumpDebug(page, outDir, 'probe');
  console.log(JSON.stringify(out, null, 2));
  await ctx.close();
  return (!login && out.lyricsFound) ? 0 : 1;
}

/**
 * 가사·스타일을 넣고 생성한 뒤 결과 곡을 회수한다.
 * ⚠️ 2단계 프로브로 선택자를 확정하기 전에는 쓰지 않는다.
 */
async function cmdGenerate({ lyrics, style, outDir, waitMs, headed }) {
  await fs.mkdir(outDir, { recursive: true });
  const ctx = await openContext({ service: SERVICE, headed });
  const page = ctx.pages()[0] || await ctx.newPage();
  const t0 = Date.now();
  const result = { style, lyrics_chars: (lyrics || '').length, origin: ORIGIN,
                   songs: [], error: null, elapsed_sec: 0 };

  try {
    step('브라우저 준비 완료');
    await page.goto(CREATE_URL, { waitUntil: 'domcontentloaded' });
    await page.waitForTimeout(3000);
    await suppressConsentOverlays(page);

    if (await needsLogin(page)) {
      result.error = '로그인이 필요하다 — `login` 명령을 먼저 사람이 실행해야 한다';
      result.debug = await dumpDebug(page, outDir, 'needlogin');
      throw new Error(result.error);
    }

    const custom = await findByLayers(page, advancedTabLayers(page), 8000);
    if (!custom) step('⚠️ Advanced 탭을 못 찾았다 — 이미 Advanced 이거나 UI 가 바뀌었다');
    await page.waitForTimeout(1500);

    const lyricsBox = await ensureElement(page, lyricsLayers(page), { label: '가사 입력창' });
    if (!lyricsBox) {
      result.error = '가사 입력창을 찾지 못했다 — 층 조회 실패(UI 변경 의심). probe 로 화면을 먼저 봐라';
      result.debug = await dumpDebug(page, outDir, 'nolyrics');
      throw new Error(result.error);
    }
    await lyricsBox.fill(lyrics).catch(async () => { await lyricsBox.type(lyrics, { delay: 5 }); });
    // ⚠️ contenteditable 에 fill() 은 **성공했다고 하면서 줄바꿈을 뭉갤 수 있다.**
    // 하위 보고를 믿지 않고 직접 다시 센다(프로젝트 캐논: 정량은 오케스트레이터가 확인한다).
    // 줄이 뭉개진 채 생성되면 크레딧을 쓰고 나서야 알게 된다.
    const wroteLines = await lyricsBox.evaluate(el => (el.innerText || '').split('\n')
                                        .filter(l => l.trim()).length).catch(() => 0);
    const wantLines = lyrics.split('\n').filter(l => l.trim()).length;
    step(`가사 입력 확인: ${wroteLines}/${wantLines}줄`);
    if (wroteLines < wantLines * 0.8) {
      result.error = `가사가 제대로 안 들어갔다 (${wroteLines}/${wantLines}줄) — 줄바꿈이 뭉개졌을 수 있다`;
      result.debug = await dumpDebug(page, outDir, 'lyricsmangled');
      throw new Error(result.error);
    }

    const styleBox = await findByLayers(page, styleLayers(page), 8000);
    if (!styleBox) {
      result.error = '스타일 입력창을 찾지 못했다';
      result.debug = await dumpDebug(page, outDir, 'nostyle');
      throw new Error(result.error);
    }
    await styleBox.fill(style).catch(async () => { await styleBox.type(style, { delay: 5 }); });
    // ⚠️ 260820 사고: 화면에는 스타일이 렌더돼 있었는데 **곡에는 안 붙었다**(`(no styles)`).
    // fill() 이 DOM 만 바꾸고 프레임워크 상태에 안 닿은 것으로 보인다. 가사에는 검증을 넣고
    // 스타일에는 안 넣어서 **한쪽만 조용히 샜다** — 검증은 입력하는 모든 칸에 건다.
    // 값이 안 잡히면 타이핑으로 한 번 더 시도한다(실제 키 입력은 상태를 바꾼다).
    let wroteStyle = await styleBox.inputValue().catch(() => '');
    if (wroteStyle.trim().length < style.trim().length * 0.8) {
      step('스타일이 값으로 안 잡혔다 — 직접 타이핑으로 다시 넣는다');
      await styleBox.fill('').catch(() => {});
      await styleBox.type(style, { delay: 3 }).catch(() => {});
      wroteStyle = await styleBox.inputValue().catch(() => '');
    }
    step(`스타일 입력 확인: ${wroteStyle.trim().length}/${style.trim().length}자`);
    if (wroteStyle.trim().length < style.trim().length * 0.8) {
      result.error = `스타일이 제대로 안 들어갔다 (${wroteStyle.trim().length}/${style.trim().length}자) — 이대로 만들면 스타일 없는 곡이 나온다`;
      result.debug = await dumpDebug(page, outDir, 'stylemangled');
      throw new Error(result.error);
    }

    // ⚠️ 입력이 비면 버튼이 disabled 인데 **클릭해도 오류가 안 난다** — 그대로 두면
    // "전송했다"로 넘어가 타임아웃으로 끝나고 원인이 가려진다('신호 없는 실패').
    // 게다가 이름이 비슷한 버튼이 둘이라 이름만으로 잡으면 늘 비활성인 쪽을 집는다(실측).
    const createBtn = await pickEnabled(page, createLayers(page));
    if (!createBtn) {
      result.error = '생성 버튼이 비활성이다 — 가사·스타일이 실제로 입력되지 않았을 수 있다';
      result.debug = await dumpDebug(page, outDir, 'disabled');
      throw new Error(result.error);
    }
    // ⚠️ 260820 실측: 생성 **전에도** 페이지에 <audio> 가 3개 있다(라이브러리 목록·플레이어).
    // 개수로 판정하면 요청하자마자 "다 됐다"가 되어 남의 곡을 산출물로 회수한다.
    // 그래서 그록과 같은 방식 — **이전에 없던 것**만 새 산출물로 본다.
    const before = new Set((await collectClips(page)).map(c => c.id));
    step(`기존 곡 ${before.size}개 기록 — 이후 새로 생긴 것만 산출물로 본다`);

    // ⚠️ 클릭 실패를 삼키지 않는다. `.catch(() => {})` 로 덮으면 **안 눌렸는데 눌렀다고**
    // 넘어가 타임아웃으로 끝나고, 원인이 클릭인지 생성인지 영영 갈리지 않는다(260820 실측).
    try {
      await createBtn.click({ timeout: 10000 });
    } catch (e) {
      result.error = `생성 버튼 클릭이 실패했다: ${e.message}`;
      result.debug = await dumpDebug(page, outDir, 'clickfail');
      throw new Error(result.error);
    }
    step('생성 요청 전송');

    // ① 먼저 **새 곡 행이 생겼는지**만 본다. 안 생기면 클릭이 안 먹은 것이라 빨리 끝낸다.
    let appeared = [];
    const appearBy = Date.now() + 45000;
    while (Date.now() < appearBy) {
      await page.waitForTimeout(3000);
      appeared = (await collectClips(page)).filter(c => !before.has(c.id));
      if (appeared.length) break;
    }
    if (!appeared.length) {
      result.error = '버튼은 눌렸는데 45초 안에 새 곡이 목록에 안 생겼다 — 요청이 접수되지 않았다';
      result.debug = await dumpDebug(page, outDir, 'notqueued');
      throw new Error(result.error);
    }
    step(`새 곡 ${appeared.length}개 접수됨 — 완성까지 기다린다 (1~3분)`);

    // ② 그 곡들이 complete 가 될 때까지 기다린다. 상태 값이 있으니 추측하지 않는다.
    const deadline = Date.now() + waitMs;
    let done = [];
    while (Date.now() < deadline) {
      const now = (await collectClips(page)).filter(c => !before.has(c.id));
      done = now.filter(c => c.status === 'complete');
      if (done.length && done.length === now.length) { step(`곡 ${done.length}개 완료`); break; }
      step(`대기 중… ${done.length}/${now.length} 완료 (${Math.round((deadline - Date.now()) / 1000)}초 남음)`);
      await page.waitForTimeout(10000);
    }

    if (!done.length) {
      result.error = `제한 시간(${Math.round(waitMs / 1000)}초) 안에 곡이 완성되지 않았다`;
      result.debug = await dumpDebug(page, outDir, 'notready');
      throw new Error(result.error);
    }
    result.clips = done;
    const ready = done.map(c => `https://cdn1.suno.ai/${c.id}.mp3`);

    if (!ready.length) {
      result.error = `제한 시간(${Math.round(waitMs / 1000)}초) 안에 곡이 준비되지 않았다`;
      result.debug = await dumpDebug(page, outDir, 'notready');
      throw new Error(result.error);
    }

    // 세션 쿠키를 그대로 쓰는 컨텍스트 요청으로 내려받는다.
    let i = 0;
    for (const src of ready) {
      const res = await ctx.request.get(src).catch(() => null);
      if (!res || !res.ok()) continue;
      const buf = await res.body();
      // 완성곡은 최소 수백 KB 다. 미리듣기 클립·효과음을 산출물로 오인하지 않기 위한 하한.
      // (그록에서 300x300 프로필 사진을 산출물로 회수한 사고의 오디오판 방어다.)
      if (buf.length < 300000) {
        step(`내려받은 것이 너무 작다 (${buf.length}B) — 산출물이 아니라고 보고 버린다`);
        continue;
      }
      const ct = res.headers()['content-type'] || '';
      const ext = ct.includes('wav') ? 'wav' : ct.includes('mp4') ? 'mp4' : 'mp3';
      const file = path.join(outDir, `suno_song_${++i}.${ext}`);
      await fs.writeFile(file, buf);
      result.songs.push({ file, bytes: buf.length, src });
    }
    if (!result.songs.length) {
      result.error = '곡을 찾았으나 내려받지 못했다';
      result.debug = await dumpDebug(page, outDir, 'nodownload');
    }
  } catch (e) {
    result.error = result.error || String(e && e.message || e);
  } finally {
    result.elapsed_sec = +((Date.now() - t0) / 1000).toFixed(1);
    await fs.writeFile(path.join(outDir, 'result.json'),
      JSON.stringify(result, null, 2)).catch(() => {});
    await ctx.close();
  }

  console.log(JSON.stringify(result, null, 2));
  return result.error ? 1 : 0;
}

// ---------------------------------------------------------------- 진입점

const args = process.argv.slice(2);
const cmd = args[0];
const get = (flag, dflt) => {
  const i = args.indexOf(flag);
  return i >= 0 && args[i + 1] ? args[i + 1] : dflt;
};
const outDir = path.resolve(get('--out', './browser_out'));

const table = {
  login: () => cmdLogin(),
  probe: () => cmdProbe({ outDir }),
  generate: () => cmdGenerate({
    lyrics: get('--lyrics', ''),
    style: get('--style', ''),
    outDir,
    waitMs: parseInt(get('--wait', '300'), 10) * 1000,   // 기본 5분 — 생성이 1~3분 걸린다
    headed: args.includes('--headed'),
  }),
};

if (!table[cmd]) {
  console.log(`사용법:
  node suno_web.mjs login                        사람이 한 번 로그인한다(창이 열린다)
  node suno_web.mjs probe --out DIR              생성 없이 화면 구조만 본다(크레딧 0)
  node suno_web.mjs generate --lyrics "..." --style "..." --out DIR [--wait 초] [--headed]

로그인은 사람만 한다. 이 스크립트는 비밀번호를 다루지 않는다.
⚠️ 선택자는 미검증이다 — generate 전에 probe 로 화면을 먼저 확인하라.`);
  process.exit(2);
}
process.exit(await table[cmd]());
