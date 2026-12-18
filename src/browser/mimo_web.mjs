#!/usr/bin/env node
/**
 * mimo_web.mjs — Xiaomi MiMo 콘솔에서 **Token Plan 잔여 크레딧**을 읽는다 (261005 신설).
 *
 * 왜 화면인가: MiMo 에는 키로 잔량을 묻는 API 가 **없다** — `/v1/usage` 등 후보 여섯이 전부 404 였고,
 * 공식 저장소에 같은 요청이 열려 있다(XiaomiMiMo/MiMo-Code#2495). 잔량은 콘솔
 * `platform.xiaomimimo.com/#/console/plan-manage` 에만 있다. grok 과 같은 방식이다(`grok_web.mjs usage`).
 *
 * ⚠️ **로그인은 사람만 한다** — `node mimo_web.mjs login` 이 창을 열고 기다린다. 이 스크립트는 비밀번호를 다루지 않는다.
 * ⚠️ 화면 구조를 아직 못 봤다(261005: 로그인 전) — 그래서 **원문(`raw`)을 반드시 함께 낸다.** 읽기 규칙은
 *    「숫자 + %」·「숫자 / 숫자」·「남은/剩余/Remaining」 근처 숫자만 잡는 보수적인 것이다. 못 읽으면 지어내지 않는다.
 */
import { step, openContext, needsLogin as commonNeedsLogin, runLogin } from './_common.mjs';

const SERVICE = 'mimo';
const ORIGIN = 'https://platform.xiaomimimo.com';
const PLAN_URL = `${ORIGIN}/#/console/plan-manage`;

const needsLogin = (page) => commonNeedsLogin(page, { pattern: /로그인|Sign in|Log in|登录|Login/i });

export function parsePlanText(text) {
  const t = (text || '').replace(/ /g, ' ');
  const pct = [...t.matchAll(/(\d{1,3}(?:\.\d+)?)\s*%/g)].map(m => parseFloat(m[1]));
  const frac = [...t.matchAll(/([\d,.]+)\s*([KMB亿万]?)\s*\/\s*([\d,.]+)\s*([KMB亿万]?)/g)].map(m => m[0]);
  const near = [...t.matchAll(/(?:Remaining|剩余|남은|可用|Balance|余额)[^\d\n]{0,20}([\d,.]+\s*[KMB亿万]?)/gi)].map(m => m[1]);
  const plan = (t.match(/\b(Lite|Standard|Pro|Max)\b/) || [])[1] || null;
  const reset = (t.match(/(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?:[ T]\d{1,2}:\d{2})?)/) || [])[1] || null;
  // 🟢 261009 — 로그인 후 실제 화면을 봤다: 「Current plan usage\n\n4,116,983,572 / 4,100,000,000\nUsed 100.0%」
  //   · 「Valid until 2026-11-04 23:59:59 (UTC)」 · 「Lite Monthly Plan」 · 「Auto-Renewal Monthly」 · 「4.1 Billion Credits」.
  const num = (s) => parseFloat(String(s).replace(/,/g, ''));
  const cu = t.match(/Current plan usage\s*([\d,]+)\s*\/\s*([\d,]+)/i);
  const vu = t.match(/Valid until\s*(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)\s*\(?UTC\)?/i);
  const planName = (t.match(/\b(Lite|Standard|Pro|Max)\s+Monthly Plan/i) || [])[0] || plan;
  return { plan: planName, percents: pct, fractions: frac, remaining_text: near, date_seen: reset,
           used: cu ? num(cu[1]) : null, total: cu ? num(cu[2]) : null,
           valid_until_utc: vu ? vu[1].replace(' ', 'T') + (vu[1].length === 16 ? ':00' : '') + 'Z' : null,
           auto_renew: /Auto-Renewal Monthly/i.test(t) };
}

async function cmdUsage() {
  let ctx;
  try { ctx = await openContext({ service: SERVICE, headed: false }); }
  catch (e) { console.log(JSON.stringify({ ok: false, error: `브라우저를 못 열었다: ${e.message}` })); return 1; }
  try {
    const page = ctx.pages()[0] || await ctx.newPage();
    try { await page.goto(PLAN_URL, { waitUntil: 'commit', timeout: 30000 }); }
    catch (e) { console.log(JSON.stringify({ ok: false, error: `콘솔로 못 갔다: ${e.name}` })); return 1; }
    await page.waitForTimeout(8000);
    if (await needsLogin(page)) {
      console.log(JSON.stringify({ ok: false, needsLogin: true,
        error: '로그인이 필요하다 — `node src/browser/mimo_web.mjs login` (사람이 한 번 한다)' }));
      return 1;
    }
    const text = await page.locator('body').innerText().catch(() => '');
    console.log(JSON.stringify({ ok: true, as_of: new Date().toISOString(), ...parsePlanText(text),
                                 raw: text.slice(0, 4000) }));
    return 0;
  } finally { await ctx.close(); }
}

const cmd = process.argv[2];
const table = {
  login: () => runLogin({ service: SERVICE, origin: PLAN_URL, loginCheck: needsLogin }),
  usage: () => cmdUsage(),
};
if (!table[cmd]) {
  console.log(`사용법:
  node mimo_web.mjs login     사람이 한 번 로그인한다(창이 열린다 — Xiaomi 계정)
  node mimo_web.mjs usage     Token Plan 잔여 크레딧 화면을 읽는다 — JSON(원문 포함)

로그인은 사람만 한다. 이 스크립트는 비밀번호를 다루지 않는다.`);
  process.exit(2);
}
step(`mimo_web ${cmd}`);
process.exit(await table[cmd]());
