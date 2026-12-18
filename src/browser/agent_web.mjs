#!/usr/bin/env node
/**
 * 하위 에이전트 전용 브라우저. 사람의 로그인 프로필과 연결하지 않는다.
 * 서버가 만든 임시 프로필만 이어 쓰며 stdout 은 한 줄 JSON 전용이다.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import net from 'node:net';
import { createServer, request as httpRequest } from 'node:http';
import { lookup } from 'node:dns/promises';
import { pathToFileURL } from 'node:url';
import assert from 'node:assert/strict';
import { loadChromium, step } from './_common.mjs';

const HUMAN_PROFILES = path.join(os.homedir(), '.local/share/brain-browser/profiles');
const inside = (root, target) => {
  const rel = path.relative(root, target);
  return rel === '' || (!rel.startsWith(`..${path.sep}`) && rel !== '..' && !path.isAbsolute(rel));
};

// 아직 없는 자식 경로도 가장 가까운 부모의 심볼릭 링크를 해석해야 한다.
async function realTarget(target) {
  const abs = path.resolve(target);
  try { return await fs.realpath(abs); }
  catch (e) {
    if (e.code !== 'ENOENT') throw e;
    // 끊긴 링크는 나중에 목적지가 생길 수 있으므로 허용하지 않는다.
    if (await fs.lstat(abs).catch(() => null)) throw new Error('끊긴 심볼릭 링크는 거절한다');
    const parent = path.dirname(abs);
    if (parent === abs) throw e;
    return path.join(await realTarget(parent), path.basename(abs));
  }
}

export async function validateProfile(value) {
  if (typeof value !== 'string' || !value.trim()) throw new Error('--profile-dir 가 필수다');
  const abs = path.resolve(value);
  const temp = await fs.realpath(os.tmpdir());
  const real = await fs.realpath(abs);
  const parent = await fs.realpath(path.dirname(abs));
  if (parent !== temp || path.dirname(real) !== temp ||
      !path.basename(abs).startsWith('brain_agent_browser_') ||
      !path.basename(real).startsWith('brain_agent_browser_') ||
      (await fs.lstat(abs)).isSymbolicLink() || !(await fs.stat(real)).isDirectory()) {
    throw new Error('시스템 임시 폴더의 brain_agent_browser_ 프로필만 허용한다');
  }
  return real;
}

export async function profileFile(profile, value) {
  const abs = path.resolve(profile, value);
  const real = await realTarget(abs);
  if (!inside(profile, abs) || !inside(profile, real) || real === profile) {
    throw new Error('파일 경로는 profile-dir 안이어야 한다');
  }
  return real;
}

export function isGlobalUnicast(h) {
  if (net.isIP(h) === 4) {
    const [a, b, c] = h.split('.').map(Number);
    return !(a === 0 || a === 10 || a === 127 || a >= 224
      || a === 100 && b >= 64 && b <= 127
      || a === 169 && b === 254 || a === 172 && b >= 16 && b <= 31
      || a === 192 && (b === 168 || b === 0 && (c === 0 || c === 2) || b === 88 && c === 99)
      || a === 198 && (b === 18 || b === 19 || b === 51 && c === 100)
      || a === 203 && b === 0 && c === 113);
  }
  if (net.isIP(h) === 6) {
    // 전역 유니캐스트 2000::/3 만 허용한다. ULA·링크/사이트 로컬·매핑·멀티캐스트는 제외된다.
    const first = parseInt(h.split(':')[0], 16);
    const second = parseInt(h.split(':')[1] || '0', 16);
    return first >= 0x2000 && first <= 0x3fff && first !== 0x2002
      && !(first === 0x2001 && (second <= 0x1ff || second === 0xdb8))
      && !(first === 0x3fff && second <= 0xfff);
  }
  return false;
}

function blockedHost(host) {
  const h = host.toLowerCase().replace(/^\[|\]$/g, '').replace(/\.$/, '');
  if (h === 'localhost' || h.endsWith('.localhost') || h.endsWith('.local')) return true;
  return net.isIP(h) !== 0 && !isGlobalUnicast(h);
}

export function validateUrl(value) {
  if (typeof value !== 'string') throw new Error('URL 은 문자열이어야 한다');
  let url;
  try { url = new URL(value); } catch { throw new Error('올바른 URL 이 아니다'); }
  if (url.href === 'about:blank') return url.href;
  if (!['http:', 'https:'].includes(url.protocol) || blockedHost(url.hostname)) {
    throw new Error('로컬·사설망 또는 허용하지 않는 URL 이다');
  }
  if (url.username || url.password) throw new Error('인증 정보가 든 URL 은 거절한다');
  return url.href;
}

async function networkUrl(value, resolve = lookup) {
  const url = validateUrl(value);
  if (url === 'about:blank') return;
  const host = new URL(url).hostname.replace(/^\[|\]$/g, '');
  const addresses = net.isIP(host) ? [{ address: host }] : await resolve(host, { all: true });
  if (!addresses.length || addresses.some(a => blockedHost(a.address))) {
    throw new Error('로컬·사설망으로 해석되는 호스트는 거절한다');
  }
  return addresses[0];
}

// URL 검사 뒤 Chrome 이 DNS 를 다시 풀면 주소가 바뀔 수 있다.
// 프록시가 검증한 IP 에 직접 연결해 리디렉션과 DNS 재바인딩에도 같은 경계를 건다.
function createProxy() {
  const sockets = new Set();
  const proxy = createServer(async (req, res) => {
    try {
      const url = new URL(validateUrl(req.url));
      if (url.protocol !== 'http:') throw new Error('HTTP 프록시 요청 형식이 아니다');
      const address = await networkUrl(url.href);
      const upstream = httpRequest({ hostname: address.address, family: address.family,
        port: url.port || 80, method: req.method, path: url.pathname + url.search,
        headers: { ...req.headers, host: url.host } }, response => {
        res.writeHead(response.statusCode, response.headers);
        response.pipe(res);
      });
      upstream.on('socket', socket => {
        sockets.add(socket);
        socket.once('close', () => sockets.delete(socket));
      });
      upstream.on('error', () => res.destroy());
      req.on('error', () => upstream.destroy());
      res.on('close', () => upstream.destroy());
      req.pipe(upstream);
    } catch { res.writeHead(403); res.end(); }
  });
  proxy.on('connect', async (req, client, head) => {
    try {
      const url = new URL(validateUrl(`https://${req.url}`));
      const address = await networkUrl(url.href);
      if (client.destroyed) return;
      const upstream = net.connect({ host: address.address, family: address.family,
        port: Number(url.port || 443) });
      sockets.add(upstream);
      upstream.once('close', () => sockets.delete(upstream));
      upstream.on('connect', () => {
        client.write('HTTP/1.1 200 Connection Established\r\n\r\n');
        if (head.length) upstream.write(head);
        client.pipe(upstream).pipe(client);
      });
      upstream.on('error', () => client.destroy());
      client.on('close', () => upstream.destroy());
    } catch { client.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n'); }
  });
  proxy.on('connection', socket => {
    sockets.add(socket);
    socket.on('error', () => socket.destroy());
    socket.once('close', () => sockets.delete(socket));
  });
  return { proxy, sockets };
}

async function startProxy() {
  const { proxy, sockets } = createProxy();
  await new Promise((resolve, reject) => {
    proxy.once('error', reject);
    proxy.listen(0, '127.0.0.1', resolve);
  });
  return { server: `http://127.0.0.1:${proxy.address().port}`, close: async () => {
    for (const socket of sockets) socket.destroy();
    await new Promise(resolve => proxy.close(resolve));
  } };
}

function parseArgs(argv) {
  const args = [...argv];
  const i = args.indexOf('--profile-dir');
  if (i < 0 || !args[i + 1] || args[i + 1].startsWith('--')) {
    throw new Error('--profile-dir <dir> 가 필수다');
  }
  const profile = args.splice(i, 2)[1];
  const [command, ...values] = args;
  const arity = { open: 1, links: 0, click: 1, fill: 2, screenshot: 1 };
  if (!Object.hasOwn(arity, command) || values.length !== arity[command]) {
    throw new Error('사용법: --profile-dir <dir> open <url> | links | click <대상> | fill <선택자> <값> | screenshot <png경로>');
  }
  return { profile, command, values };
}

export async function run(argv) {
  const { profile: rawProfile, command, values } = parseArgs(argv);
  const profile = await validateProfile(rawProfile);
  const statePath = await profileFile(profile, 'state.json');
  let state = { url: 'about:blank', fields: [] };
  try { state = JSON.parse(await fs.readFile(statePath, 'utf8')); }
  catch (e) { if (e.code !== 'ENOENT') throw new Error('state.json 을 읽을 수 없다'); }
  const initialUrl = validateUrl(command === 'open' ? values[0] : state.url);
  if (command === 'screenshot' && !/^[A-Za-z0-9_-]+\.png$/.test(values[0])) {
    throw new Error('스크린샷은 단일 .png 파일 이름이어야 한다');
  }
  await networkUrl(initialUrl);
  await fs.mkdir(profile, { recursive: true, mode: 0o700 });
  const chromium = await loadChromium();
  step('격리 브라우저 시작');
  const proxy = await startProxy();
  let context;
  try {
    context = await chromium.launchPersistentContext(profile, {
      channel: 'chrome', headless: true, serviceWorkers: 'block', acceptDownloads: false,
      proxy: { server: proxy.server, bypass: '<-loopback>' },
      viewport: { width: 1440, height: 1000 },
      args: ['--disable-dev-shm-usage', '--disable-background-networking', '--disable-quic',
        '--force-webrtc-ip-handling-policy=disable_non_proxied_udp'],
    });
    context.setDefaultTimeout(15000);
    context.setDefaultNavigationTimeout(30000);
    // 클릭·리디렉션·하위 리소스에도 같은 문턱을 건다. 서비스워커는 이 검사를 우회한다.
    await context.route('**/*', async route => {
      try { await networkUrl(route.request().url()); }
      catch { await route.abort('blockedbyclient'); return; }
      await route.continue();
    });
    // 웹소켓은 HTTP 라우팅을 거치지 않으므로 별도로 닫는다.
    await context.routeWebSocket('**/*', socket => socket.close());
    const page = context.pages()[0] || await context.newPage();
    await page.goto(initialUrl, { waitUntil: 'domcontentloaded' });
    let fields = command === 'open' || page.url() !== state.url ? [] : (state.fields || []);
    // 프로세스를 다시 열어도 fill 다음 click 에 입력값이 남아 있어야 한다.
    for (const field of fields) await page.locator(field.selector).fill(field.value);
    let result;
    if (command === 'click') {
      const target = values[0].startsWith('text=')
        ? page.getByText(values[0].slice(5), { exact: true }) : page.locator(values[0]);
      const href = await target.first().getAttribute('href');
      if (href) await networkUrl(new URL(href, page.url()).href);
      await target.first().click();
      await page.waitForLoadState('domcontentloaded');
    } else if (command === 'fill') {
      await page.locator(values[0]).fill(values[1]);
      fields = fields.filter(f => f.selector !== values[0]);
      fields.push({ selector: values[0], value: values[1] });
      result = { ok: true };
    } else if (command === 'links') {
      result = await page.locator('a[href]').evaluateAll(nodes => nodes.slice(0, 200)
        .map(a => ({ text: (a.innerText || '').trim(), href: a.href })));
    } else if (command === 'screenshot') {
      // 파일 경로를 Chrome 에 주지 않는다. 서버가 고정한 디렉터리 FD 로만 저장한다.
      const bytes = await page.screenshot({ type: 'png', fullPage: true });
      result = { ok: true, png_base64: bytes.toString('base64') };
    }
    const url = validateUrl(page.url());
    if (command === 'open' || command === 'click') {
      result = { ...(command === 'open' ? { ok: true } : {}), url,
        title: await page.title(), text: await page.locator('body').innerText().then(t => t.slice(0, 20000)) };
    }
    await fs.writeFile(statePath, JSON.stringify({ url, fields: url === initialUrl ? fields : [] }), { mode: 0o600 });
    return result;
  } finally {
    try { if (context) await context.close(); }
    finally { await proxy.close(); }
  }
}

export async function selfTest() {
  for (const url of ['file:///etc/passwd', 'chrome://settings', 'about:config',
    'http://localhost', 'http://LOCALHOST.', 'http://a.localhost', 'http://127.0.0.1',
    'http://127.42.0.9', 'http://10.1.2.3', 'http://192.168.1.1', 'http://172.16.0.1',
    'http://172.31.255.255', 'http://169.254.169.254', 'http://[::1]',
    'http://2130706433', 'http://0x7f000001', 'http://127.1', 'http://[::ffff:127.0.0.1]',
    'http://[fc00::1]', 'http://100.64.0.1', 'http://100.100.100.200',
    'http://[fec0::1]', 'http://[fe80::1]', 'http://0.1.2.3', 'http://224.0.0.1',
    'http://240.0.0.1', 'http://[ff02::1]', 'ftp://example.com', 'javascript:alert(1)']) {
    assert.throws(() => validateUrl(url), undefined, url);
  }
  for (const url of ['https://example.com/', 'http://example.com/', 'about:blank',
    'http://172.15.0.1/', 'http://172.32.0.1/']) assert.equal(validateUrl(url), url);
  await assert.rejects(() => networkUrl('https://example.com', async () => [
    { address: '93.184.216.34', family: 4 }, { address: '10.0.0.1', family: 4 },
  ]));
  assert.deepEqual(await networkUrl('https://example.com', async () => [
    { address: '93.184.216.34', family: 4 },
  ]), { address: '93.184.216.34', family: 4 });
  for (const address of ['100.64.0.1', '100.100.100.200', 'fec0::1', 'fc00::1',
    'fe80::1', '0.1.2.3', '224.0.0.1', '240.0.0.1']) {
    await assert.rejects(() => networkUrl('https://example.com', async () => [{ address }]));
  }
  assert.equal(isGlobalUnicast('2606:4700:4700::1111'), true);
  // 소켓을 열지 않고 실제 요청 핸들러에 금지 목적지를 넣는다.
  const { proxy } = createProxy();
  const httpStatus = await new Promise(resolve => {
    let status;
    proxy.emit('request', { url: 'http://127.0.0.1/' }, {
      writeHead: code => { status = code; }, end: () => resolve(status),
    });
  });
  assert.equal(httpStatus, 403);
  const tunnelReply = await new Promise(resolve => {
    proxy.emit('connect', { url: '127.0.0.1:443' }, { end: resolve }, Buffer.alloc(0));
  });
  assert.match(tunnelReply, /^HTTP\/1.1 403 Forbidden/);
  await assert.rejects(() => validateProfile(''));
  await assert.rejects(() => validateProfile(os.homedir()));
  await assert.rejects(() => validateProfile(os.tmpdir()));
  await assert.rejects(() => validateProfile(HUMAN_PROFILES));
  await assert.rejects(() => validateProfile(path.join(HUMAN_PROFILES, 'grok')));
  assert.throws(() => parseArgs(['open', 'https://example.com']));
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'brain_agent_browser_'));
  try {
    const real = await fs.realpath(dir);
    assert.equal(await validateProfile(dir), real);
    await fs.symlink(HUMAN_PROFILES, path.join(dir, 'human'));
    await assert.rejects(() => validateProfile(path.join(dir, 'human/grok')));
    await fs.symlink(os.tmpdir(), path.join(dir, 'outside'));
    await assert.rejects(() => profileFile(real, 'outside/escape.png'));
    await assert.rejects(() => profileFile(real, '../escape.png'));
    assert.equal(await profileFile(real, 'shot.png'), path.join(real, 'shot.png'));
    // 금지 입력이 런타임 로더 이전에 거절되는지 실제 진입점도 확인한다.
    await assert.rejects(() => run(['--profile-dir', dir, 'open', 'http://127.0.0.1']));
    await assert.rejects(() => run(['--profile-dir', dir, 'screenshot', '../escape.png']));
  } finally { await fs.rm(dir, { recursive: true, force: true }); }
  return { ok: true, message: 'agent_web 자체 시험 통과 ✅' };
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  try {
    const result = process.argv.slice(2).length === 1 && process.argv[2] === '--self-test'
      ? await selfTest() : await run(process.argv.slice(2));
    console.log(JSON.stringify(result));
  } catch (e) {
    step('격리 브라우저 명령 실패');
    console.log(JSON.stringify({ ok: false, error: e.message }));
    process.exitCode = 1;
  }
}
