#!/usr/bin/env node
/**
 * grok_web.mjs — 그록 웹을 브라우저로 구동해 이미지를 생성·회수한다.
 *
 * 왜 필요한가: 그록 CLI(`grok`)는 텍스트만 낸다. 이미지 생성은 웹 UI에만 있어서
 * 지금까지 그 두 단계(생성 지시·결과 회수)를 사람이 손으로 했다. 그 구간을 없앤다.
 *
 * 서비스 중립 부분(런타임 로더·프로필·동의 오버레이·층 조회·디버그 덤프·로그인 게이트)은
 * [`_common.mjs`](_common.mjs) 에 있다. 이 파일에는 **그록 고유의 것만** 남긴다 —
 * origin, 가입 게이트 문구, 이미지 회수 필터, 생성 흐름.
 *
 * 설계 원칙 셋은 `_common.mjs` 머리말에 있다(선택자는 낡는다 · 실패 경로를 읽는다 ·
 * 로그인은 사람만).
 */

import path from 'node:path';
import fs from 'node:fs/promises';

import {
  step, openContext, needsLogin as commonNeedsLogin, ensureElement,
  DEFAULT_COMPOSER_LAYERS, dumpDebug, runLogin, inventory, suppressConsentOverlays,
} from './_common.mjs';

const SERVICE = 'grok';
const ORIGIN = 'https://grok.com';

/** 입력창 조회 층 — 그록은 기본 채팅형이라 공용 3층을 그대로 쓴다. */
const composerLayers = (page) => DEFAULT_COMPOSER_LAYERS(page);

/** 로그인 화면인지 판정한다. 입력창이 잡히면 로그인된 것으로 본다. */
const needsLogin = (page) => commonNeedsLogin(page, { layers: composerLayers(page) });

/** 입력창을 확보한다(오버레이 숨김 + 새로고침 재시도는 공용 로직). */
const ensureComposer = (page, tries = 3) =>
  ensureElement(page, composerLayers(page), { tries, label: '입력창' });

/**
 * 가입 유도 게이트를 잡는다 — 익명 사용자는 이미지 생성이 막힌다(260819 실측).
 * 이것을 안 보면 그냥 "시간 안에 이미지가 안 나왔다"로 끝나 원인이 가려진다.
 * codex 오류 이벤트를 안 읽어 실패를 성공처럼 넘겼던 것과 같은 부류의 실수다.
 */
async function detectSignupGate(page) {
  const txt = await page.locator('body').innerText().catch(() => '');
  const gate = /무료로 가입하기|가입하세요|대화 계속하기|Sign up to continue|Sign up for free/i.test(txt);
  if (!gate) return null;
  const feature = /이미지 및 동영상 생성|image and video generation/i.test(txt);
  return feature
    ? '가입 게이트 — 익명 사용자는 이미지·동영상 생성이 막힌다. `login` 을 사람이 먼저 실행해야 한다'
    : '가입 게이트 — 익명 사용자 한도에 걸렸다. `login` 을 사람이 먼저 실행해야 한다';
}

/**
 * 생성된 이미지로 보이는 것만 고른다.
 *
 * ⚠️ 260819 사고: 문턱이 256px 이라 **300x300 프로필 사진이 통과했다**
 * (URL 이 `…-profile-pic`, 8.9KB WebP). 그것이 산출물로 저장되고 평가까지 갔다 —
 * claude 는 "열 수 없다"며 X 를 냈고 grok·agy 는 1.0 점을 줘 평균을 오염시켰다.
 * 실제 생성물은 1168x784 또는 784x1168, 200~600KB 다. 그래서 문턱을 셋으로 늘린다.
 */
async function collectImages(page, minPx = 700) {
  return page.evaluate((min) => {
    const AVATAR = /profile-pic|avatar|icon|logo|thumbnail/i;
    return Array.from(document.images)
      .filter(img => {
        const w = img.naturalWidth, h = img.naturalHeight;
        // ① 한 변이 충분히 크다  ② 정사각형 아바타를 배제  ③ 이름으로 배제
        if (Math.max(w, h) < min) return false;
        if (Math.min(w, h) < 400) return false;
        const src = img.currentSrc || img.src || '';
        if (AVATAR.test(src)) return false;
        return true;
      })
      .map(img => ({ src: img.currentSrc || img.src, w: img.naturalWidth, h: img.naturalHeight }))
      .filter(o => o.src && !o.src.startsWith('data:'));
  }, minPx);
}

// ---------------------------------------------------------------- 명령

/** 사람이 한 번 로그인한다. 세션은 프로필에 남아 이후 실행에서 재사용된다. */
const cmdLogin = () => runLogin({ service: SERVICE, origin: ORIGIN, loginCheck: needsLogin });

/** 호출 없이 상태만 본다 — 로그인됐나, 입력창을 찾을 수 있나. */
async function cmdProbe({ outDir }) {
  let ctx;
  try {
    ctx = await openContext({ service: SERVICE, headed: false });
  } catch (e) {
    console.log(JSON.stringify({ origin: ORIGIN, error: e.message }, null, 2));
    return 1;
  }
  const page = ctx.pages()[0] || await ctx.newPage();
  await page.goto(ORIGIN, { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(3000);
  const login = await needsLogin(page);
  const composer = await ensureComposer(page);
  const out = {
    origin: ORIGIN,
    needsLogin: login,
    composerFound: !!composer,
    signupGate: await detectSignupGate(page),
    inventory: await inventory(page),
    note: '익명이어도 입력창은 열린다. 이미지 생성은 가입 게이트에 막힌다(260819 실측).',
  };
  if (!composer) out.debug = await dumpDebug(page, outDir, 'probe');
  console.log(JSON.stringify(out, null, 2));
  await ctx.close();
  return (!login && composer) ? 0 : 1;
}

/**
 * 남은 사용량을 읽는다 — grok.com 설정 → 사용량(`/?_s=usage`) 화면 (261004 신설).
 *
 * 왜 화면인가: grok CLI 는 잔량을 주지 않는다. `grok -p "/usage"` 는 **명령이 아니라 질문으로 모델에 보낸다**
 * (261004 실측 — 잔량이 바닥이라 그 질문조차 `402 balance exhausted` 로 죽었다). `grok usage` 는 세션별 토큰이다.
 * 화면에는 주간 한도 · 사용 % · **초기화 시각** · 추가 크레딧이 있다.
 *
 * ⚠️ 화면 문구는 **언어 설정을 따른다**(한국어 UI 에서 "Used" 가 「중고」로 번역돼 나온다).
 *    그래서 **구조로** 읽는다 — 「NN%」 줄 바로 앞 줄을 칸 이름으로, 날짜 + 「초기화/Resets」 를 리셋으로.
 * ⚠️ 못 읽으면 지어내지 않는다 — `buckets: []` 와 원문(`raw`)을 그대로 낸다.
 */
export function parseUsageText(text) {
  const lines = (text || '').split('\n').map(s => s.trim()).filter(Boolean);
  const buckets = [];
  for (let i = 1; i < lines.length; i++) {
    const m = lines[i].match(/^(\d{1,3}(?:\.\d+)?)\s*%$/);
    if (m) buckets.push({ name: lines[i - 1], used_percent: parseFloat(m[1]) });
  }
  let reset_text = null, reset_iso = null;
  const ko = text.match(/(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일\s*(오전|오후)\s*(\d{1,2}):(\d{2})\s*초기화/);
  if (ko) {
    reset_text = ko[0];
    let h = parseInt(ko[5], 10) % 12; if (ko[4] === '오후') h += 12;
    const pad = n => String(n).padStart(2, '0');
    reset_iso = `${ko[1]}-${pad(ko[2])}-${pad(ko[3])}T${pad(h)}:${ko[6]}`;   // 현지 시각(브라우저 기준)
  } else if ((/(\d{1,2})월\s*(\d{1,2})일[^\n]*?(오전|오후)\s*(\d{1,2}):(\d{2})\s*초기화/).test(text)) {
    // 261230 — 화면이 「1월 3일 (일) at 오후 9:52 초기화」 형식(연도 없음)으로 바뀌었다. 연도는 오늘 이후로 가장 가까운 해로 채운다.
    const k2 = text.match(/(\d{1,2})월\s*(\d{1,2})일[^\n]*?(오전|오후)\s*(\d{1,2}):(\d{2})\s*초기화/);
    reset_text = k2[0];
    let h = parseInt(k2[4], 10) % 12; if (k2[3] === '오후') h += 12;
    const pad = n => String(n).padStart(2, '0');
    const now = new Date(); let y = now.getFullYear();
    if (new Date(`${y}-${pad(k2[1])}-${pad(k2[2])}T${pad(h)}:${k2[5]}`).getTime() < now.getTime() - 86400000) y += 1;
    reset_iso = `${y}-${pad(k2[1])}-${pad(k2[2])}T${pad(h)}:${k2[5]}`;
  } else {
    const en = text.match(/Resets?\s+(?:on\s+)?([^\n]+)/i);
    if (en) reset_text = en[0].trim();
  }
  const limit_reached = /한도에 도달|limit reached|reached your .*limit/i.test(text);
  if (!buckets.length && reset_text) {
    // 리셋 직후 — 칸이 안 그려진다. 「쓴 것 0」으로 읽되 **그렇게 읽었다는 사실을 남긴다.**
    buckets.push({ name: '주간', used_percent: 0, inferred: '화면에 % 칸이 없다 — 리셋 직후로 보고 0% 사용으로 읽었다' });
  }
  const cr = text.match(/(?:추가 (?:사용 )?크레딧|Extra (?:usage )?credits?)[^\n]*\n\s*([$₩]?\s?[\d,.]+)/i);
  return { buckets, reset_text, reset_iso, limit_reached, extra_credits: cr ? cr[1] : null };
}

async function cmdUsage() {
  let ctx;
  try {
    ctx = await openContext({ service: SERVICE, headed: false });
  } catch (e) {
    console.log(JSON.stringify({ ok: false, error: `브라우저를 못 열었다: ${e.message}` }));
    return 1;
  }
  try {
    const page = ctx.pages()[0] || await ctx.newPage();
    // ⚠️ 261004 — 첫 이동이 가끔 45초에 걸려 **JSON 없이 예외로 죽었다**(부르는 쪽이 「출력을 못 읽었다」만 봤다).
    //    한 번 더 시도하고, 그래도 안 되면 **JSON 으로** 실패를 알린다.
    let navErr = null;
    for (let t = 0; t < 2; t++) {
      try { await page.goto(`${ORIGIN}/?_s=usage`, { waitUntil: 'commit', timeout: 30000 }); navErr = null; break; }
      catch (e) { navErr = e; }
    }
    if (navErr) {
      console.log(JSON.stringify({ ok: false, error: `사용량 화면으로 못 갔다: ${navErr.name} ${String(navErr.message).split('\n')[0]}` }));
      return 1;
    }
    let text = null;
    for (let i = 0; i < 20 && !text; i++) {          // 대화상자가 늦게 뜬다 — 최대 20초 기다린다
      await page.waitForTimeout(1000);
      text = await page.evaluate(() => {
        // 🔴 261114 — 홍보 팝업(「Unlock the ultimate AI subscription」)도 role=dialog 라 첫 dialog 만 보면
        //    사용량 창을 놓쳤다(UI_CHANGED 오보). **모든 dialog 중 사용량 창**을 고른다.
        // ⚠️ 261004 — **리셋 직후엔 「NN%」 줄이 아예 없다**(쓴 게 없으면 칸을 안 그린다).
        //    % 만 기다리면 「화면을 못 찾았다」로 오판한다 → 초기화 문구가 보이면 다 뜬 것으로 본다.
        const ds = [...document.querySelectorAll('[role="dialog"]')];
        const d = ds.find(x => /사용량|Usage/i.test(x.innerText) && /%|초기화|Reset/i.test(x.innerText));
        return d ? d.innerText : null;
      });
    }
    if (!text) {
      const login = await needsLogin(page);
      console.log(JSON.stringify({ ok: false, needsLogin: login,
        error: login ? '로그인이 필요하다 — `node grok_web.mjs login` (사람이 한다)' : '사용량 화면을 못 찾았다(UI 변경?)' }));
      return 1;
    }
    console.log(JSON.stringify({ ok: true, as_of: new Date().toISOString(), ...parseUsageText(text), raw: text }));
    return 0;
  } finally {
    await ctx.close();
  }
}

/** 프롬프트를 보내고 생성된 이미지를 받아 저장한다. */
async function cmdGenerate({ prompt, outDir, waitMs, headed }) {
  await fs.mkdir(outDir, { recursive: true });
  const ctx = await openContext({ service: SERVICE, headed });
  const page = ctx.pages()[0] || await ctx.newPage();
  const t0 = Date.now();
  const result = { prompt, origin: ORIGIN, images: [], error: null, elapsed_sec: 0 };

  try {
    step('브라우저 준비 완료');
    await page.goto(ORIGIN, { waitUntil: 'domcontentloaded' });
    step('페이지 로드');
    await page.waitForTimeout(2500);

    if (await needsLogin(page)) {
      result.error = '로그인이 필요하다 — `login` 명령을 먼저 사람이 실행해야 한다';
      result.debug = await dumpDebug(page, outDir, 'needlogin');
      throw new Error(result.error);
    }

    const composer = await ensureComposer(page);
    if (!composer) {
      result.error = '입력창을 찾지 못했다 — 3층 조회와 오버레이 제거가 모두 실패했다(UI 변경 의심)';
      result.debug = await dumpDebug(page, outDir, 'nocomposer');
      throw new Error(result.error);
    }

    const before = new Set((await collectImages(page)).map(o => o.src));
    await composer.fill(prompt).catch(async () => { await composer.type(prompt, { delay: 8 }); });
    await page.keyboard.press('Enter');
    step('프롬프트 전송');

    // 새로 나타난 큰 이미지를 기다린다. 개수가 아니라 "이전에 없던 것"으로 판정한다.
    const deadline = Date.now() + waitMs;
    let fresh = [];
    while (Date.now() < deadline) {
      await page.waitForTimeout(2000);
      // 게이트를 먼저 본다 — 막힌 것을 시간 초과로 오인하지 않기 위해서다.
      const gate = await detectSignupGate(page);
      if (gate) {
        result.error = gate;
        result.debug = await dumpDebug(page, outDir, 'signupgate');
        throw new Error(gate);
      }
      fresh = (await collectImages(page)).filter(o => !before.has(o.src));
      if (fresh.length) {
        step(`새 이미지 ${fresh.length}개 감지`);
        await page.waitForTimeout(3000);   // 점진 로딩이 끝나길 잠깐 더 기다린다
        fresh = (await collectImages(page)).filter(o => !before.has(o.src));
        break;
      }
    }

    if (!fresh.length) {
      result.error = `제한 시간(${Math.round(waitMs / 1000)}초) 안에 새 이미지가 나타나지 않았다`;
      result.debug = await dumpDebug(page, outDir, 'noimage');
      throw new Error(result.error);
    }

    // 세션 쿠키를 그대로 쓰는 컨텍스트 요청으로 내려받는다.
    let i = 0;
    for (const img of fresh) {
      const res = await ctx.request.get(img.src).catch(() => null);
      if (!res || !res.ok()) continue;
      const buf = await res.body();
      // 확장자를 content-type 대로 붙인다. WebP 를 .jpg 로 저장해 뒷단에서 "열 수 없는
      // 파일"이 되는 사고가 있었다(260819).
      const ct = res.headers()['content-type'] || '';
      const ext = ct.includes('png') ? 'png' : ct.includes('webp') ? 'webp' : 'jpg';
      // 실제 생성물은 최소 수십 KB 다. 이보다 작으면 산출물이 아니다.
      if (buf.length < 50000) {
        step(`내려받은 것이 너무 작다 (${buf.length}B) — 산출물이 아니라고 보고 버린다`);
        continue;
      }
      const file = path.join(outDir, `grok_image_${++i}.${ext}`);
      await fs.writeFile(file, buf);
      result.images.push({ file, bytes: buf.length, w: img.w, h: img.h, src: img.src });
    }
    if (!result.images.length) {
      result.error = '이미지를 찾았으나 내려받지 못했다';
      result.debug = await dumpDebug(page, outDir, 'nodownload');
    }
  } catch (e) {
    const msg = String(e && e.message || e);
    // 탭 크래시는 우리 선택자 문제가 아니라 **자원 문제**다. 사유를 갈라 적지 않으면
    // 다음 사람이 선택자를 고치려 든다(260820 실측: 1080p·15초에서 발생).
    result.error = result.error || (/Page crashed|Target closed/i.test(msg)
      ? `브라우저 탭이 크래시했다 (${msg}) — 고해상도·장시간 영상에서 메모리가 부족했을 수 있다. `
        + '해상도나 길이를 낮춰 다시 시도하라.'
      : msg);
  } finally {
    result.elapsed_sec = +((Date.now() - t0) / 1000).toFixed(1);
    await fs.writeFile(path.join(outDir, 'result.json'),
      JSON.stringify(result, null, 2)).catch(() => {});
    await ctx.close();
  }

  console.log(JSON.stringify(result, null, 2));
  return result.error ? 1 : 0;
}


// ---------------------------------------------------------------- Imagine (이미지·비디오)

/**
 * `grok.com/imagine` 는 채팅과 **다른 화면**이고, 여기에만 품질·종횡비·개수 옵션이 있다
 * (260820 실측). 채팅창으로 이미지를 만들면 이 옵션들을 못 쓴다.
 *
 * 손잡이는 **aria-label 을 우선**한다 — 화면 글자(속도/품질)는 언어 설정에 따라 바뀌지만
 * aria-label 은 상대적으로 안정적이다. 다만 품질 토글만은 aria 가 없어 글자로 잡는다.
 */
const IMAGINE_URL = 'https://grok.com/imagine';

/** 실측된 옵션 값들. 값이 아니라 **얻는 방법**이 정본이지만, 검증한 목록은 남긴다. */
export const IMAGINE_OPTIONS = {
  mode:    ['이미지', '비디오', '에이전트'],
  // ⚠️ **모드마다 옵션 세트가 다르다**(260820 실측). 이미지 모드의 속도/품질·개수는
  // 비디오 모드에 아예 없고, 비디오는 해상도·길이·오디오를 따로 갖는다. 그래서 품질
  // 토글이 영상에 "효과가 없어 보였던" 것이다 — 없는 버튼을 누르려 했던 것이다.
  image: {
    quality: ['속도', '품질'],                       // 품질 버튼의 실제 글자는 '품질 (v2.0)'
    count:   ['Auto', '×2', '×4', '×8', '×12'],
    aspect:  ['2:3', '3:2', '1:1', '9:16', '16:9'],  // 긴세로·와이드·정사각형·수직·와이드스크린
  },
  video: {
    res:    ['480p', '720p', '1080p'],
    length: ['6s', '10s', '15s'],
    audio:  'Video audio',                           // 토글 버튼
    aspect: ['2:3', '3:2', '1:1', '9:16', '16:9'],
  },
};

/** 보이는 버튼을 글자 또는 aria-label 로 찾아 누른다. 못 찾으면 false. */
async function clickBtn(page, needle, { exact = true } = {}) {
  const idx = await page.evaluate(({ n, ex }) => {
    const bs = Array.from(document.querySelectorAll('button'));
    return bs.findIndex(e => {
      if (!(e.offsetWidth || e.offsetHeight)) return false;
      const t = (e.innerText || '').trim();
      const a = e.getAttribute('aria-label') || '';
      return ex ? (t === n || a === n) : (t.includes(n) || a.includes(n));
    });
  }, { n: needle, ex: exact });
  if (idx < 0) return false;
  await page.locator('button').nth(idx).click({ timeout: 6000 }).catch(() => {});
  await page.waitForTimeout(1200);
  return true;
}

/** 드롭다운을 열고 항목을 고른다(개수·종횡비). */
async function pickMenu(page, triggerAria, wanted) {
  if (!await clickBtn(page, triggerAria)) return false;
  const ok = await page.evaluate((w) => {
    const items = Array.from(document.querySelectorAll(
      '[role="menuitem"],[role="option"],[role="menuitemradio"],[data-radix-collection-item]'));
    const hit = items.find(e => (e.innerText || '').trim().split('\n')[0] === w);
    if (!hit) return false;
    hit.click();
    return true;
  }, wanted);
  await page.waitForTimeout(1200);
  if (!ok) await page.keyboard.press('Escape').catch(() => {});
  return ok;
}

/** 현재 눌려 있는 옵션을 읽는다 — 지정이 실제로 먹었는지 확인하려고. */
async function readOptions(page) {
  return page.evaluate(() => {
    const pick = (aria) => {
      const b = Array.from(document.querySelectorAll('button'))
        .find(e => (e.getAttribute('aria-label') || '') === aria);
      return b ? (b.innerText || '').trim() : null;
    };
    const sel = (name) => {
      const b = Array.from(document.querySelectorAll('button'))
        .find(e => (e.innerText || '').trim() === name);
      if (!b) return null;
      return b.getAttribute('aria-pressed') || b.getAttribute('data-state')
          || (b.className.includes('bg-') ? 'maybe-active' : null);
    };
    // 라디오 그룹에서 **지금 눌려 있는 것**을 읽는다 — 지정이 먹었는지 확인하려고.
    const activeIn = (names) => {
      for (const n of names) {
        const b = Array.from(document.querySelectorAll('button'))
          .find(e => (e.innerText || '').trim() === n);
        if (!b) continue;
        const st = b.getAttribute('aria-checked') || b.getAttribute('data-state')
                || b.getAttribute('aria-pressed');
        if (st === 'true' || st === 'on' || st === 'checked' || st === 'active') return n;
      }
      return null;
    };
    return {
      count: pick('이미지 개수'),
      aspect: pick('종횡비'),
      speedState: sel('속도'),
      qualityState: sel('품질 (v2.0)'),
      videoRes: activeIn(['480p', '720p', '1080p']),
      videoLen: activeIn(['6s', '10s', '15s']),
      videoResPresent: !!document.querySelector('button') &&
        ['480p','720p','1080p'].some(n => Array.from(document.querySelectorAll('button'))
          .some(e => (e.innerText||'').trim() === n)),
    };
  }).catch(() => null);
}


/**
 * 구독 등급을 페이지 상태에서 읽는다.
 *
 * 왜 필요한가: **1080p 는 SuperGrok Plus 전용**이다(x.ai/pricing 확인 260820 —
 * "Everything in SuperGrok, plus: Create 1080p videos"). 그런데 기본 등급에서도
 * **버튼이 눌리고 선택 상태까지 바뀐다.** 그리고 아무 일도 일어나지 않는다 —
 * 오류도, 업그레이드 안내도 없다. 실측 두 번 모두 500~900초를 버리고 빈손으로 끝났다.
 * 그래서 **부르기 전에** 등급을 보고 막는다.
 */
async function readTier(page) {
  return page.evaluate(() => {
    const html = document.documentElement.innerHTML;
    const get = (k) => {
      const m = html.match(new RegExp(k + '\\\\?":\\s*\\\\?(true|false)'));
      return m ? m[1] === 'true' : null;
    };
    return {
      superGrok: get('isSuperGrokUser'),
      plus: get('isSuperGrokPlusUser'),
      pro: get('isSuperGrokProUser'),
    };
  }).catch(() => ({ superGrok: null, plus: null, pro: null }));
}

/**
 * Imagine 화면에서 이미지 또는 비디오를 만든다.
 *
 * ⚠️ 옵션을 **지정한 뒤 다시 읽어 확인한다.** 수노에서 스타일이 화면에는 보이는데 산출물에는
 * 안 붙는 사고를 겪었다(260820) — 지정했다는 사실과 먹혔다는 사실은 다르다.
 */
async function cmdImagine({ prompt, outDir, quality, aspect, count, mode, upload,
                            vres, vlen, vaudio, waitMs, headed }) {
  await fs.mkdir(outDir, { recursive: true });
  const ctx = await openContext({ service: SERVICE, headed });
  const page = ctx.pages()[0] || await ctx.newPage();
  const t0 = Date.now();
  const result = { prompt, mode, quality, aspect, count, upload: upload || null,
                   vres: vres || null, vlen: vlen || null, vaudio: vaudio || null,
                   origin: IMAGINE_URL, images: [], videos: [], error: null, elapsed_sec: 0 };
  result.expected = mode === '비디오' ? 1
                  : (count && /^×(\d+)$/.test(count) ? parseInt(count.slice(1), 10) : null);
  try {
    await page.goto(IMAGINE_URL, { waitUntil: 'domcontentloaded' });
    await page.waitForTimeout(6000);
    await suppressConsentOverlays(page);
    await clickBtn(page, 'Dismiss');
    step('Imagine 화면 진입');

    if (await needsLogin(page)) {
      result.error = '로그인이 필요하다 — `login` 을 사람이 먼저 실행해야 한다';
      result.debug = await dumpDebug(page, outDir, 'needlogin');
      throw new Error(result.error);
    }

    // 요청한 개수를 숫자로 안다 — 회수를 언제 끝낼지 판단하는 근거가 된다.
    // 'Auto' 는 그록이 정하므로 모른다(null).
    const expected = mode === '비디오' ? 1
                   : (count && /^×(\d+)$/.test(count) ? parseInt(count.slice(1), 10) : null);
    const key = (o) => (o.src || '').split('?')[0];

    // 업로드가 있으면 붙인다(이미지→비디오 경로).
    if (upload) {
      const fileInput = page.locator('input[type="file"]').first();
      await fileInput.setInputFiles(upload).catch(async (e) => {
        step(`파일 입력 직접 주입 실패(${e.message}) — 업로드 버튼을 눌러 본다`);
        await clickBtn(page, '업로드');
        await page.locator('input[type="file"]').first().setInputFiles(upload).catch(() => {});
      });
      await page.waitForTimeout(4000);
      step(`이미지 업로드: ${path.basename(upload)}`);
    }

    // ⚠️ 기준선은 **업로드가 끝난 뒤** 잡는다. 올린 원본이 화면에 뜨는데, 그 전에 기준선을
    // 잡으면 **우리가 올린 그 파일이 '새로 생긴 것'** 이 되어 산출물로 회수된다
    // (260820 실측: 784×1168 원본이 img_1.jpg 로 저장됐다). 한 번 반대로 고쳤다가 같은
    // 사고를 반복했다 — 순서가 핵심이다.
    const before = new Set((await collectImagineAssets(page)).map(key));
    // 영상 URL 에는 `?cache=N` 이 붙는다. 값이 바뀌면 같은 영상이 '새 것'으로 보이거나
    // 반대로 사라진 것처럼 보인다 — 쿼리를 떼고 비교한다.
    const beforeVid = new Set((await collectVideos(page)).map(v => v.split('?')[0]));

    // ⚠️ **모드는 항상 명시적으로 누른다.** 영속 프로필이 지난번 모드를 기억하기 때문에
    // "기본값이니 안 눌러도 된다"가 성립하지 않는다 — 260820 실측에서 이미지를 요청했는데
    // 직전 실행의 비디오 모드가 남아 **영상이 나왔다**(오류도 안 났다).
    // 벤더 기본값에 맡기지 말고 모델을 항상 지정하라는 규칙(limits.json call_defaults)과
    // 같은 이유다 — 지정하지 않으면 무엇이 돌았는지 모른다.
    if (mode) {
      if (!await clickBtn(page, mode)) step(`⚠️ 모드 '${mode}' 버튼을 못 찾았다`);
      else step(`모드 → ${mode}`);
      await page.waitForTimeout(1200);
    }
    if (mode === '비디오') {
      // 비디오 전용: 해상도·길이·오디오. 라디오 그룹이라 버튼을 바로 누른다.
      result.tier = await readTier(page);
      if (vres === '1080p' && result.tier.plus === false) {
        result.error = '1080p 는 SuperGrok Plus 전용이다 (x.ai/pricing: "Create 1080p videos"). '
          + '이 계정은 기본 SuperGrok 이라 버튼은 눌려도 생성이 되지 않는다 — 실측 2회 모두 '
          + '오류 없이 빈손으로 끝났다. 720p 이하를 쓰거나 등급을 올려라.';
        result.debug = await dumpDebug(page, outDir, 'tiergate');
        throw new Error(result.error);
      }
      if (vres) {
        if (!await clickBtn(page, vres)) step(`⚠️ 해상도 '${vres}' 버튼을 못 찾았다`);
        else step(`해상도 → ${vres}`);
      }
      if (vlen) {
        if (!await clickBtn(page, vlen)) step(`⚠️ 길이 '${vlen}' 버튼을 못 찾았다`);
        else step(`길이 → ${vlen}`);
      }
      // ⚠️ **토글을 뒤집지 말고 원하는 상태로 맞춘다.** 누르기만 하면 결과가 직전 실행에
      // 좌우된다 — 260820 실측: `--vaudio off` 한 번이 프로필에 남아, 그 뒤 아무것도
      // 지정하지 않은 실행까지 **오디오 없는 영상**이 나왔다(오류는 없었다).
      // 모드가 기억되던 것과 같은 함정이고, 우리가 두 번 밟았다. 상태는 `aria-pressed` 다.
      const wantAudio = vaudio !== 'off';
      const audioNow = await page.evaluate(() => {
        const b = Array.from(document.querySelectorAll('button'))
          .find(e => (e.getAttribute('aria-label') || '') === 'Video audio');
        return b ? b.getAttribute('aria-pressed') === 'true' : null;
      }).catch(() => null);
      if (audioNow === null) step('⚠️ 오디오 토글을 못 찾았다 — 상태를 보장하지 못한다');
      else if (audioNow !== wantAudio) {
        await clickBtn(page, 'Video audio');
        step(`오디오 ${audioNow ? '켜짐' : '꺼짐'} → ${wantAudio ? '켜기' : '끄기'}`);
      } else step(`오디오 이미 ${wantAudio ? '켜짐' : '꺼짐'}`);
      result.audioWanted = wantAudio;
    } else if (quality) {
      const label = quality === '품질' ? '품질 (v2.0)' : '속도';
      if (!await clickBtn(page, label)) step(`⚠️ 품질 '${label}' 버튼을 못 찾았다`);
      else step(`품질 → ${label}`);
    }
    if (aspect && !await pickMenu(page, '종횡비', aspect)) step(`⚠️ 종횡비 '${aspect}' 선택 실패`);
    else if (aspect) step(`종횡비 → ${aspect}`);
    if (mode !== '비디오') {
      if (count && !await pickMenu(page, '이미지 개수', count)) step(`⚠️ 개수 '${count}' 선택 실패`);
      else if (count) step(`개수 → ${count}`);
    }

    result.optionsApplied = await readOptions(page);
    step(`옵션 확인: ${JSON.stringify(result.optionsApplied)}`);

    const composer = await ensureElement(page, [
      () => page.getByPlaceholder(/상상해|imagine/i).first(),
      () => page.locator('textarea').first(),
      () => page.getByRole('textbox').first(),
    ], { label: 'Imagine 입력창' });
    if (!composer) {
      result.error = 'Imagine 입력창을 찾지 못했다';
      result.debug = await dumpDebug(page, outDir, 'nocomposer');
      throw new Error(result.error);
    }

    await composer.fill(prompt).catch(async () => { await composer.type(prompt, { delay: 8 }); });
    await page.waitForTimeout(600);
    if (!await clickBtn(page, '제출')) await page.keyboard.press('Enter');
    step('생성 요청 전송');

    const deadline = Date.now() + waitMs;
    while (Date.now() < deadline) {
      await page.waitForTimeout(5000);
      const gate = await detectSignupGate(page);
      if (gate) { result.error = gate; result.debug = await dumpDebug(page, outDir, 'gate'); throw new Error(gate); }
      const vids = (await collectVideos(page)).filter(v => !beforeVid.has(v.split('?')[0]));
      const imgs = (await collectImagineAssets(page)).filter(o => !before.has(key(o)));
      if (mode === '비디오' ? vids.length : imgs.length) {
        step(`새 산출물 감지 (이미지 ${imgs.length} · 비디오 ${vids.length})`);
        // ⚠️ 개수를 ×2 이상으로 지정하면 산출물이 **차례로** 나타난다. 첫 장을 보자마자
        // 회수하면 나머지를 놓친다(260820 실측: ×2 지정에 1장만 받았다).
        // 그래서 **수가 늘지 않을 때까지** 기다린다 — 정해진 시간을 세지 않고 변화를 본다.
        // 기대 개수를 알면 **그 수까지** 기다린다. 모르면(Auto) 수가 멈출 때까지 본다.
        // ⚠️ 260820 실측: ×4 로 4장을 만들었는데 첫 장 뒤 12초만 기다려 **1장만 받았다.**
        // 나머지 3장은 54초쯤에 나타났다 — '잠깐 잠잠하다'와 '다 끝났다'는 다르다.
        const want = expected;
        let last = -1, stable = 0;
        while (Date.now() < deadline) {
          const n = mode === '비디오'
            ? (await collectVideos(page)).filter(v => !beforeVid.has(v.split('?')[0])).length
            : (await collectImagineAssets(page)).filter(o => !before.has(key(o))).length;
          if (n !== last) { step(`  산출물 ${n}${want ? '/' + want : ''}개…`); stable = 0; }
          else stable++;
          last = n;
          if (want && n >= want) { step(`기대 개수 ${want} 도달`); break; }
          if (!want && stable >= 4) { step('수가 더 늘지 않는다'); break; }
          if (want && stable >= 15) { step(`⚠️ ${n}/${want} 에서 멈췄다 — 더 안 늘어 여기서 끝낸다`); break; }
          await page.waitForTimeout(4000);
        }
        break;
      }
      step(`대기 중… (${Math.round((deadline - Date.now()) / 1000)}초 남음)`);
    }

    const freshImgs = (await collectImagineAssets(page)).filter(o => !before.has(key(o)));
    const freshVids = (await collectVideos(page)).filter(v => !beforeVid.has(v.split('?')[0]));
    if (!freshImgs.length && !freshVids.length) {
      result.error = `제한 시간(${Math.round(waitMs / 1000)}초) 안에 산출물이 나타나지 않았다`;
      result.debug = await dumpDebug(page, outDir, 'noresult');
      throw new Error(result.error);
    }

    // ⚠️ **비디오 모드에서는 이미지를 저장하지 않는다.** 두 가지가 딸려 오는데 둘 다
    // 산출물이 아니다(260820 실측):
    //   ① 업로드한 원본 — 올릴 때마다 `/<uuid>/content` 로 **새 URL** 이 생겨서
    //      기준선을 언제 잡든 '새 것'으로 보인다. 순서로는 못 막는다.
    //   ② 영상의 포스터(`preview_image.jpg`) — 영상의 부속물이지 별도 산출물이 아니다.
    // 모드로 가르는 것이 가장 확실하다. 영상을 요청했으면 영상만 받는다.
    let i = 0;
    for (const img of (mode === '비디오' ? [] : freshImgs)) {
      const res = await ctx.request.get(img.src).catch(() => null);
      if (!res || !res.ok()) continue;
      const buf = await res.body();
      if (buf.length < 50000) { step(`너무 작다 (${buf.length}B) — 버린다`); continue; }
      const ct = res.headers()['content-type'] || '';
      const ext = ct.includes('png') ? 'png' : ct.includes('webp') ? 'webp' : 'jpg';
      const file = path.join(outDir, `img_${++i}.${ext}`);
      await fs.writeFile(file, buf);
      result.images.push({ file, bytes: buf.length, w: img.w, h: img.h, src: img.src });
    }
    // ⚠️ 회수 시도를 기록한다. 예전에 **탐지는 됐는데 0개 저장**으로 끝나 원인이 안 보였다.
    result.fetchLog = [];
    let v = 0;
    for (const src of freshVids) {
      const res = await ctx.request.get(src).catch((e) => ({ err: e.message }));
      if (!res || res.err || !res.ok()) {
        const why = res && res.err ? res.err : (res ? `status ${res.status()}` : '요청 실패');
        result.fetchLog.push({ src, skipped: why });
        step(`영상 회수 실패: ${why}`);
        continue;
      }
      const buf = await res.body();
      if (buf.length < 100000) {
        result.fetchLog.push({ src, skipped: `너무 작다 ${buf.length}B` });
        step(`영상이 너무 작다 (${buf.length}B) — 버린다`); continue;
      }
      const file = path.join(outDir, `vid_${++v}.mp4`);
      await fs.writeFile(file, buf);
      result.videos.push({ file, bytes: buf.length, src });
    }
    result.detected = { images: freshImgs.length, videos: freshVids.length,
                        note: mode === '비디오' ? '비디오 모드라 이미지는 저장하지 않았다(업로드 원본·포스터)' : undefined };
    await dumpDebug(page, outDir, 'final');
  } catch (e) {
    const msg = String(e && e.message || e);
    // 탭 크래시는 우리 선택자 문제가 아니라 **자원 문제**다. 사유를 갈라 적지 않으면
    // 다음 사람이 선택자를 고치려 든다(260820 실측: 1080p·15초에서 발생).
    result.error = result.error || (/Page crashed|Target closed/i.test(msg)
      ? `브라우저 탭이 크래시했다 (${msg}) — 고해상도·장시간 영상에서 메모리가 부족했을 수 있다. `
        + '해상도나 길이를 낮춰 다시 시도하라.'
      : msg);
  } finally {
    result.elapsed_sec = +((Date.now() - t0) / 1000).toFixed(1);
    await fs.writeFile(path.join(outDir, 'result.json'),
      JSON.stringify(result, null, 2)).catch(() => {});
    await ctx.close();
  }
  console.log(JSON.stringify(result, null, 2));
  return result.error ? 1 : 0;
}


/**
 * Imagine 화면의 산출물 이미지를 모은다.
 *
 * ⚠️ 채팅용 `collectImages` 를 그대로 쓰면 안 된다(260820 실측). 그 함수는 **DOM 상의
 * 자연 크기 700px** 를 문턱으로 쓰는데, Imagine 은 여러 장을 그리드로 보여주며 **작은
 * 썸네일로 서빙**한다 — ×4 로 4장을 만들었는데 **1장만 회수됐다**(전체 해상도로 로드된
 * 한 장만 통과). 그래서 여기서는 **크기가 아니라 출처(호스트·경로)** 로 가른다.
 * 실제 크기 검사는 내려받은 바이트로 한다(썸네일이면 작아서 걸린다).
 */
async function collectImagineAssets(page) {
  return page.evaluate(() => {
    const OK = /imagine-public\.x\.ai\/imagine-public\/images\/|assets\.grok\.com\/users\/.+\/(generated|content)/;
    const AVATAR = /profile-pic|avatar|icon|logo/i;
    const out = new Map();
    document.querySelectorAll('img').forEach(img => {
      const src = img.currentSrc || img.src || '';
      if (!src || src.startsWith('data:') || !OK.test(src) || AVATAR.test(src)) return;
      // 같은 자산의 크기 변형(쿼리스트링 차이)을 한 장으로 본다
      const key = src.split('?')[0];
      const prev = out.get(key);
      const area = (img.naturalWidth || 0) * (img.naturalHeight || 0);
      if (!prev || area > prev.area) {
        out.set(key, { src, w: img.naturalWidth, h: img.naturalHeight, area });
      }
    });
    return [...out.values()];
  }).catch(() => []);
}

/** 영상 소스를 모은다. video 태그와 source 자식 둘 다 본다. */
async function collectVideos(page) {
  return page.evaluate(() => {
    const out = new Set();
    document.querySelectorAll('video').forEach(v => {
      if (v.currentSrc) out.add(v.currentSrc);
      if (v.src) out.add(v.src);
      v.querySelectorAll('source').forEach(s => { if (s.src) out.add(s.src); });
    });
    return [...out].filter(s => s && !s.startsWith('blob:') && !s.startsWith('data:'));
  }).catch(() => []);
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
  usage: () => cmdUsage(),
  generate: () => cmdGenerate({
    prompt: get('--prompt', ''),
    outDir,
    waitMs: parseInt(get('--wait', '180'), 10) * 1000,
    headed: args.includes('--headed'),
  }),
  imagine: () => cmdImagine({
    prompt: get('--prompt', ''),
    outDir,
    quality: get('--quality', null),   // 속도 | 품질
    aspect: get('--aspect', null),     // 2:3 | 3:2 | 1:1 | 9:16 | 16:9
    count: get('--count', null),       // Auto | ×2 | ×4 | ×8 | ×12
    mode: get('--mode', '이미지'),      // 이미지 | 비디오
    upload: get('--upload', null),     // 이미지→비디오용 원본 파일
    vres: get('--vres', null),         // 비디오 전용: 480p | 720p | 1080p
    vlen: get('--vlen', null),         // 비디오 전용: 6s | 10s | 15s
    vaudio: get('--vaudio', null),     // 비디오 전용: off 면 끈다. 기본은 **켬**(상태를 읽어 맞춘다)
    waitMs: parseInt(get('--wait', '300'), 10) * 1000,
    headed: args.includes('--headed'),
  }),
};

if (!table[cmd]) {
  console.log(`사용법:
  node grok_web.mjs login                        사람이 한 번 로그인한다(창이 열린다)
  node grok_web.mjs probe --out DIR              호출 없이 상태만 본다
  node grok_web.mjs usage                        남은 사용량(주간 한도 % · 초기화 시각) — JSON
  node grok_web.mjs generate --prompt "..." --out DIR [--wait 초] [--headed]
  node grok_web.mjs imagine  --prompt "..." --out DIR
        [--quality 속도|품질] [--aspect 2:3|3:2|1:1|9:16|16:9] [--count Auto|×2|×4|×8|×12]
        [--mode 이미지|비디오] [--upload 파일] [--wait 초] [--headed]
        비디오 전용: [--vres 480p|720p|1080p] [--vlen 6s|10s|15s] [--vaudio off]
        ↑ 옵션은 grok.com/imagine 에만 있다. 채팅창(generate)에는 없다.
        ⚠️ 모드마다 옵션이 다르다 — 속도/품질·개수는 이미지 전용, 해상도/길이는 비디오 전용.

로그인은 사람만 한다. 이 스크립트는 비밀번호를 다루지 않는다.`);
  process.exit(2);
}
process.exit(await table[cmd]());
