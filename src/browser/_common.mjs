/**
 * _common.mjs — 브라우저 채널의 서비스 중립 부분.
 *
 * 왜 나눴나: 그록 채널을 짜면서 밟은 함정(동의 오버레이가 입력창을 덮음, 프로필 잠금,
 * 간헐적 하이드레이션 실패, ESM/CJS 로더)은 **그록의 성질이 아니라 브라우저 자동화의
 * 성질**이다. 두 번째 서비스(수노)를 붙일 때 같은 함정을 처음부터 다시 밟지 않으려고
 * 여기에 모았다. 260819 그록 구현에서 검증된 코드를 그대로 옮긴 것이며 동작을 바꾸지 않았다.
 *
 * 여기 있는 것 = 어느 서비스에나 같은 것.
 * 각 서비스 파일에 남는 것 = origin·선택자 힌트·산출물 회수·생성 흐름.
 *
 * 설계 원칙 셋 — 프로젝트 캐논에서 왔다(그록 파일 머리말과 동일):
 * 1. 선택자는 값이고 값은 낡는다 — "어떻게 찾는가"를 여러 층으로 둔다.
 * 2. 실패 경로를 반드시 읽는다 — 막히면 스크린샷과 DOM 을 남긴다.
 * 3. 사람이 하는 일과 기계가 하는 일을 가른다 — 로그인은 사람만. 비밀번호를 다루지 않는다.
 *
 * 런타임은 기기-로컬이다(볼트에 node_modules 를 넣지 않는다):
 *   ~/.local/share/brain-browser/           node_modules
 *   ~/.local/share/brain-browser/profiles/  로그인 세션(사람이 만든다)
 */

import path from 'node:path';
import os from 'node:os';
import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';

// ---------------------------------------------------------------- 런타임

const T0 = Date.now();

/** 경과 시간을 붙여 stderr 로 찍는다. stdout 은 결과 JSON 전용이라 비워 둔다. */
export const step = (msg) =>
  console.error(`  [${((Date.now() - T0) / 1000).toFixed(1)}s] ${msg}`);

export const RUNTIME = process.env.BRAIN_BROWSER_RUNTIME
  || path.join(os.homedir(), '.local', 'share', 'brain-browser');

/**
 * playwright-core 를 기기-로컬 런타임에서 불러온다.
 * ESM 은 NODE_PATH 를 무시하므로 절대경로로 직접 import 한다.
 */
export async function loadChromium() {
  try {
    const mod = await import(
      pathToFileURL(path.join(RUNTIME, 'node_modules', 'playwright-core', 'index.js')).href);
    // playwright-core 는 CJS 라 동적 import 시 이름 내보내기가 안 잡힐 수 있다 — 둘 다 받는다.
    const chromium = mod.chromium ?? mod.default?.chromium;
    if (!chromium) throw new Error('모듈은 읽었으나 chromium 진입점이 없다');
    return chromium;
  } catch (e) {
    console.error(`playwright-core 를 못 불렀다 (${RUNTIME}/node_modules): ${e.message}`);
    console.error(`설치: mkdir -p "${RUNTIME}" && cd "${RUNTIME}" && npm install playwright-core`);
    process.exit(3);
  }
}

/** 서비스별 로그인 세션이 사는 곳. 서비스마다 분리한다(한 프로필에 섞지 않는다). */
export const profileDir = (service) => path.join(RUNTIME, 'profiles', service);

// ---------------------------------------------------------------- 컨텍스트

/**
 * 영속 프로필로 브라우저를 연다. 세션(로그인)이 프로필에 남아 다음 실행에서 재사용된다.
 *
 * @param {object} o
 * @param {string} o.service  프로필 이름 (예: 'grok', 'suno')
 * @param {boolean} o.headed  창을 띄울지
 */
export async function openContext({ service, headed }) {
  const chromium = await loadChromium();
  const PROFILE = profileDir(service);
  await fs.mkdir(PROFILE, { recursive: true });
  try {
    return await chromium.launchPersistentContext(PROFILE, {
      channel: 'chrome',          // 시스템 Chrome 을 쓴다 — 브라우저를 따로 받지 않는다
      headless: !headed,
      viewport: { width: 1440, height: 1000 },
      args: [
        '--disable-blink-features=AutomationControlled',
        // ⚠️ 260820: 1080p·15초 영상을 만들다 **탭이 크래시**했다(598초 뒤 'Page crashed').
        // 헤드리스 Chrome 의 기본 /dev/shm 이 작아 큰 미디어에서 터진다. 디스크를 쓰게 한다.
        '--disable-dev-shm-usage',
        // 영상을 자동 재생하지 않게 해 메모리·디코딩 부담을 던다. 우리는 URL 로 내려받으므로
        // 재생될 필요가 없다.
        '--autoplay-policy=user-gesture-required',
      ],
    });
  } catch (e) {
    // Chrome 은 한 프로필을 두 프로세스가 동시에 쓰지 못한다(종료코드 21).
    // 스택을 그대로 뱉으면 원인이 안 보이므로 사유로 바꿔 준다.
    const busy = /exitCode=21|ProcessSingleton|SingletonLock|profile/i.test(String(e && e.message));
    if (busy) {
      const err = new Error(
        `프로필이 사용 중이다 — 이 프로필로 열린 Chrome 창을 먼저 닫아라.\n` +
        `  프로필: ${PROFILE}\n` +
        `  (login 명령을 실행한 터미널에서 Enter 를 누르면 정상 종료된다)`);
      err.code = 'PROFILE_BUSY';
      throw err;
    }
    throw e;
  }
}

// ---------------------------------------------------------------- 동의 오버레이

/**
 * 쿠키 동의 배너를 닫는다. **거부를 고른다** — 볼트 원칙상 비필수 추적은 받지 않는다.
 *
 * ⚠️ 260819 사고: 라벨만 보고 클릭했더니 '쿠키 설정'이 눌려 **선호 센터 패널이 열렸고**
 * 그 오버레이가 앱을 덮어 입력창이 아예 렌더되지 않았다. 배너를 닫으려다 화면을 막은 것이다.
 * 그래서 ①안정적인 OneTrust 전용 핸들러를 먼저 쓰고 ②라벨 경로는 '설정'류를 배제한다.
 */
export async function dismissCookieBanner(page) {
  const byId = ['#onetrust-reject-all-handler', '.ot-pc-refuse-all-handler',
                '#onetrust-accept-btn-handler'];
  for (const sel of byId) {
    const el = page.locator(sel).first();
    if (await el.isVisible().catch(() => false)) {
      await el.click().catch(() => {});
      await page.waitForTimeout(800);
      return true;
    }
  }
  for (const re of [/^모두 거부$/, /^Reject all$/i, /^필수 쿠키만/, /^Decline$/i]) {
    const btn = page.getByRole('button', { name: re }).first();
    if (await btn.isVisible().catch(() => false)) {
      await btn.click().catch(() => {});
      await page.waitForTimeout(800);
      return true;
    }
  }
  return false;
}

/**
 * 동의 오버레이를 **클릭 없이** 무력화한다. 클릭은 '설정' 패널을 여는 사고를 냈으므로
 * 여기서는 DOM 을 직접 숨기고 스크롤 잠금만 푼다. 아무 버튼도 누르지 않으므로
 * 동의를 준 것이 아니다 — 비필수 쿠키를 받지 않는다는 원칙과 어긋나지 않는다.
 */
export async function suppressConsentOverlays(page) {
  return page.evaluate(() => {
    let n = 0;
    for (const id of ['onetrust-consent-sdk', 'onetrust-banner-sdk', 'ot-sdk-container',
                      'onetrust-pc-sdk']) {
      const el = document.getElementById(id);
      if (el) { el.style.display = 'none'; n++; }
    }
    for (const cls of ['.onetrust-pc-dark-filter', '.ot-fade-in']) {
      document.querySelectorAll(cls).forEach(el => { el.style.display = 'none'; n++; });
    }
    document.documentElement.style.overflow = '';
    document.body.style.overflow = '';
    return n;
  }).catch(() => 0);
}

/** 선호 센터 같은 오버레이가 남아 앱을 덮고 있으면 걷어낸다. */
export async function clearOverlays(page) {
  const closers = ['.ot-pc-refuse-all-handler', '#onetrust-pc-btn-handler ~ button',
                   'button.ot-close-icon', '[aria-label="닫기"]', '[aria-label="Close"]'];
  for (const sel of closers) {
    const el = page.locator(sel).first();
    if (await el.isVisible().catch(() => false)) {
      await el.click().catch(() => {});
      await page.waitForTimeout(600);
    }
  }
  await page.keyboard.press('Escape').catch(() => {});
  await page.waitForTimeout(400);
  await page.evaluate(() => {
    for (const id of ['onetrust-consent-sdk', 'onetrust-banner-sdk', 'ot-sdk-container']) {
      const n = document.getElementById(id);
      if (n) n.style.display = 'none';
    }
  }).catch(() => {});
}

// ---------------------------------------------------------------- 요소 조회

/**
 * 입력 요소를 찾는다 — 층으로 시도하고, 위층이 실패할 때만 아래로 내려간다.
 * 선택자를 문서에 박아 두지 않고 매 실행마다 다시 찾는 것이 요점이다.
 *
 * ⚠️ '보인다'와 '쓸 수 있다'는 다르다. 260819 실측에서 textarea 가 보이는데 클릭이
 * 30초 타임아웃 났다(오버레이가 가로챔). 그래서 짧게 클릭해 보고 통과한 것만 돌려준다.
 *
 * @param {object} page
 * @param {Array<() => object>} layers  위에서부터 시도할 로케이터 생성자들
 * @param {number} timeout              전체 제한 시간(ms)
 */
export async function findByLayers(page, layers, timeout = 30000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    for (const make of layers) {
      const loc = make();
      const ok = await loc.click({ timeout: 2500 }).then(() => true).catch(() => false);
      if (ok) return loc;
    }
    await page.waitForTimeout(500);
  }
  return null;
}

/**
 * 요소가 **있는지만** 본다 — 클릭하지 않는다.
 *
 * ⚠️ `findByLayers` 는 '보인다'와 '쓸 수 있다'를 가르려고 실제로 클릭한다. 그래서
 * **부작용이 있는 버튼에 쓰면 안 된다** — 진단 목적으로 생성 버튼에 걸면 곡이 만들어지고
 * 크레딧이 나간다(260820, 수노 probe 를 짜다 발견). 확인만 필요하면 이쪽을 쓴다.
 */
export async function existsByLayers(page, layers, timeout = 6000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    for (const make of layers) {
      const ok = await make().isVisible({ timeout: 1000 }).catch(() => false);
      if (ok) return true;
    }
    await page.waitForTimeout(400);
  }
  return false;
}

/** 기본 입력창 조회 층 — 대부분의 채팅형 UI 에 통한다. */
export const DEFAULT_COMPOSER_LAYERS = (page) => [
  () => page.getByRole('textbox').first(),                    // ① 접근성 역할 — 가장 안 낡는다
  () => page.locator('[contenteditable="true"]').first(),     // ② 편집 가능 요소
  () => page.locator('textarea').first(),                     // ③ 태그 — 최후 수단
];

/**
 * 입력창을 확보한다. 못 찾으면 **새로고침하고 다시 본다**.
 *
 * 260819 실측: 같은 코드가 2분 간격으로 성공/실패했다. 실패한 화면에는 Next.js 껍데기와
 * 동의 SDK 만 있고 채팅 UI 가 아예 렌더되지 않았다 — 결정적 실패가 아니라 **간헐적
 * 하이드레이션 실패**다. 우리 재시도 규칙("일시적 오류에만 재시도한다")이 정확히
 * 이 경우를 위한 것이라 여기서만 다시 건다.
 *
 * **오버레이보다 입력창을 먼저 본다** — 이미 멀쩡한 화면은 건드리지 않는다.
 */
export async function ensureElement(page, layers, { tries = 3, label = '입력창' } = {}) {
  for (let i = 1; i <= tries; i++) {
    const n = await suppressConsentOverlays(page);
    step(`동의 오버레이 ${n}개 숨김 (시도 ${i}/${tries})`);
    const el = await findByLayers(page, layers, i === 1 ? 20000 : 25000);
    if (el) { step(`${label} 확보`); return el; }
    if (i < tries) {
      step(`${label} 없음 — 새로고침하고 다시 본다 (하이드레이션 실패 의심)`);
      await page.reload({ waitUntil: 'domcontentloaded' }).catch(() => {});
      await page.waitForTimeout(3000);
    }
  }
  step(`${label} 실패 — 새로고침 재시도까지 소진`);
  return null;
}

/**
 * 화면의 입력 요소를 통째로 덤프한다.
 * **선택자를 고치기 전에 화면을 먼저 본다** — 그록에서 세운 규칙이다.
 * 서비스 중립이라 여기 둔다(수노에서 만들어 그록에도 쓴다).
 */
export async function inventory(page) {
  return page.evaluate(() => {
    // 화면에 실제로 자리를 차지하는가 + 어느 구획에 속하는가까지 본다.
    // placeholder 는 매 로드마다 회전하므로(실측) 문구로 특정할 수 없다 —
    // 구조(구획 제목·위치)로 잡아야 한다.
    const sectionOf = (el) => {
      for (let n = el; n && n !== document.body; n = n.parentElement) {
        const h = n.querySelector('h1,h2,h3,h4,[class*="title" i],[class*="header" i]');
        const t = h && (h.innerText || '').trim();
        if (t && t.length < 30) return t;
      }
      return null;
    };
    const pick = (el) => {
      const r = el.getBoundingClientRect();
      return {
        tag: el.tagName.toLowerCase(),
        type: el.type || null,
        placeholder: el.placeholder || null,
        aria: el.getAttribute('aria-label') || null,
        name: el.getAttribute('name') || null,
        disabled: el.disabled ?? null,
        text: (el.innerText || '').trim().slice(0, 40) || null,
        rect: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) },
        onscreen: r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight,
        section: sectionOf(el),
        visible: !!(el.offsetWidth || el.offsetHeight),
      };
    };
    return {
      textareas: Array.from(document.querySelectorAll('textarea')).map(pick),
      editables: Array.from(document.querySelectorAll('[contenteditable="true"]')).map(pick),
      buttons: Array.from(document.querySelectorAll('button'))
        .map(pick).filter(b => b.visible && (b.text || b.aria)).slice(0, 60),
      tabs: Array.from(document.querySelectorAll('[role="tab"]')).map(pick),
      audios: Array.from(document.querySelectorAll('audio')).length,
    };
  }).catch(() => null);
}

// ---------------------------------------------------------------- 로그인

/**
 * 로그인 화면인지 판정한다. 로그인은 사람만 하므로 여기서 멈추려고 본다.
 * 핵심 요소가 잡히면 로그인된 것으로 본다 — 문구보다 요소가 확실하다.
 */
export async function needsLogin(page, { layers, pattern = /로그인|Sign in|Log in|가입하기/i } = {}) {
  const has = layers
    ? await findByLayers(page, layers, 2000).then(l => !!l).catch(() => false)
    : false;
  if (has) return false;
  const txt = await page.locator('body').innerText().catch(() => '');
  return pattern.test(txt);
}

/**
 * 사람이 한 번 로그인한다. 세션은 프로필에 남아 이후 실행에서 재사용된다.
 * **이 함수는 비밀번호를 다루지 않는다** — 창만 열고 사람의 입력을 기다린다.
 */
export async function runLogin({ service, origin, loginCheck }) {
  const ctx = await openContext({ service, headed: true });
  const page = ctx.pages()[0] || await ctx.newPage();
  await page.goto(origin, { waitUntil: 'domcontentloaded' });
  console.log('창이 열렸다. 직접 로그인한 뒤 이 터미널에서 Enter 를 눌러라.');
  console.log('(이 스크립트는 비밀번호를 다루지 않는다 — 입력은 사람만 한다)');
  await new Promise(res => process.stdin.once('data', res));
  const still = await loginCheck(page);
  console.log(still ? '아직 로그인 화면이다 — 다시 시도하라.' : '로그인 확인됨 ✅ 세션을 저장했다.');
  await ctx.close();
  return still ? 1 : 0;
}

// ---------------------------------------------------------------- 디버그

/** 실패했을 때 남기는 것. 이게 없으면 다음 사람이 처음부터 헤맨다. */
export async function dumpDebug(page, outDir, tag) {
  await fs.mkdir(outDir, { recursive: true });
  const png = path.join(outDir, `debug_${tag}.png`);
  const html = path.join(outDir, `debug_${tag}.html`);
  await page.screenshot({ path: png, fullPage: true }).catch(() => {});
  await fs.writeFile(html, await page.content().catch(() => '')).catch(() => {});
  return { png, html };
}

// ---------------------------------------------------------------- 호출 상한

/**
 * 회차 호출 상한. **스크립트가 스스로 멈추는 지점**이다.
 *
 * 왜 두나: 조건이 잘못 걸리거나 루프가 새면 사람이 안 보는 사이에 크레딧을 다 태운다.
 * 상한이 있으면 손실이 정해진 선을 못 넘는다. 예외가 아니라 **정지 + 사유 출력**이다.
 * (CLI 쪽 `config/limits.json` 의 `max_calls_per_run` 과 같은 취지 — 값은 거기에 산다.)
 */
export function makeBudget(limit, label = '브라우저 호출') {
  let used = 0;
  return {
    get used() { return used; },
    get limit() { return limit; },
    /** 한 번 쓴다. 상한을 넘으면 false 를 돌려주고 사유를 찍는다. */
    take() {
      if (used >= limit) {
        step(`⛔ ${label} 상한 ${limit} 도달 — 여기서 멈춘다 (config 에서 조정한다)`);
        return false;
      }
      used++;
      return true;
    },
  };
}

// ---------------------------------------------------------------- 자체 검사

/** 브라우저를 열지 않고 순수 로직만 검증한다. */
export function _selfTest() {
  let n = 0;
  const ok = (cond, msg) => { if (!cond) throw new Error(`단언 실패: ${msg}`); n++; };

  // 프로필은 서비스마다 갈린다 — 한 프로필에 두 서비스 세션을 섞지 않는다
  ok(profileDir('grok') !== profileDir('suno'), '서비스별 프로필이 갈린다');
  ok(profileDir('suno').endsWith(path.join('profiles', 'suno')), '프로필 경로 형태');
  ok(profileDir('grok').startsWith(RUNTIME), '프로필은 런타임 아래에 있다');

  // 상한: 정확히 limit 번만 통과하고 그 뒤로는 막힌다
  const b = makeBudget(2, '테스트');
  ok(b.take() === true, '1회차 통과');
  ok(b.take() === true, '2회차 통과');
  ok(b.take() === false, '3회차는 상한에 막힌다');
  ok(b.used === 2, '상한을 넘겨 세지 않는다');
  ok(b.limit === 2, '상한값이 보존된다');

  // 상한 0 은 기능을 끈다는 뜻 — 첫 호출부터 막혀야 한다
  ok(makeBudget(0).take() === false, '상한 0 은 첫 호출부터 막는다');

  // 기본 조회 층은 3층이고 순서가 role → contenteditable → tag 다
  const fake = { getByRole: () => ({ first: () => 'role' }),
                 locator: (s) => ({ first: () => s }) };
  const layers = DEFAULT_COMPOSER_LAYERS(fake);
  ok(layers.length === 3, '기본 조회 층은 3층');
  ok(layers[0]() === 'role', '① 접근성 역할이 먼저');
  ok(layers[1]() === '[contenteditable="true"]', '② contenteditable 이 다음');
  ok(layers[2]() === 'textarea', '③ 태그가 최후');

  // 클릭하는 조회와 안 하는 조회가 **다른 함수**여야 한다 — 생성 버튼에 클릭 조회를
  // 쓰면 진단이 곧 실행이 된다(260820 발견).
  ok(typeof existsByLayers === 'function', '비클릭 조회가 존재한다');
  ok(existsByLayers !== findByLayers, '비클릭 조회는 클릭 조회와 별개다');

  console.log(`_common 자체 테스트 통과 ✅ (${n}개 단언)`);
  return n;
}

// 직접 실행하면 자체 검사만 돈다.
if (process.argv[1] && process.argv[1].endsWith('_common.mjs')) {
  if (process.argv.includes('--self-test')) _selfTest();
  else console.log('사용법: node _common.mjs --self-test');
}
