import { chromium } from 'playwright';
import { mkdir } from 'node:fs/promises';
import { Session, normalizeAuth } from './session.js';
import { b52Origin } from './b52-url.js';

// B52 draws its login form inside the Cocos canvas (no DOM inputs), so the
// browser flow clicks the ĐĂNG NHẬP button and the two EditBoxes by screen
// position, then captures the real login.aspx response to obtain the same
// token the HTTP-only project uses. Coordinates are the ones verified against
// the live lobby (viewport 1365x768); override with B52_*_BOX if the layout
// changes, e.g. B52_SUBMIT_BOX=682,512.
const DEFAULTS = {
  loginButton: process.env.B52_LOGIN_BUTTON || '400,702',
  userBox: process.env.B52_USER_BOX || '682,300',
  passBox: process.env.B52_PASS_BOX || '682,375',
  submitBox: process.env.B52_SUBMIT_BOX || '682,512',
};

function point(value) {
  const [x, y] = String(value).split(',').map(Number);
  if (!Number.isFinite(x) || !Number.isFinite(y)) throw new Error(`Invalid click point: ${value}. Use x,y.`);
  return { x, y };
}

async function fillVisibleEditBoxes(page, username, password) {
  // Cocos mirrors an EditBox into a hidden DOM input when it gets focus. If
  // keyboard typing did not land (headless can drop it), set the value the way
  // the engine does and fire the events it listens for.
  const boxes = await page.$$('input[id^="EditBoxId_"]');
  if (boxes.length < 2) return false;
  const values = await page.evaluate(() => [...document.querySelectorAll('input[id^="EditBoxId_"]')].map(input => input.value));
  if (values[0] === username && values[1] === password) return true;
  await page.evaluate(({ name, pass }) => {
    const inputs = [...document.querySelectorAll('input[id^="EditBoxId_"]')];
    const fill = (el, value) => {
      const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')?.set;
      setter ? setter.call(el, value) : (el.value = value);
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
    };
    fill(inputs[0], name); fill(inputs[1], pass);
  }, { name: username, pass: password });
  return true;
}

export async function browserLogin({
  username, password, file = 'sessions/b52-session.json',
  url = process.env.B52_URL || 'https://play.b52.promo',
  executablePath = process.env.B52_CHROMIUM_PATH,
  headed = process.env.B52_HEADED === '1',
  keepBrowser = false, timeoutMs = 180000,
} = {}) {
  if (!username || !password) throw new Error('Set B52_USERNAME and B52_PASSWORD locally, or provide a session file.');
  const proxy = process.env.HTTPS_PROXY || process.env.HTTP_PROXY;
  const browser = await chromium.launch({
    headless: !headed,
    ...(executablePath ? { executablePath } : {}),
    ...(proxy ? { proxy: { server: proxy } } : {}),
    args: ['--disable-dev-shm-usage'],
  });
  let authentication, loginFailure, page, completed = false;
  try {
    page = await browser.newPage({ viewport: { width: 1365, height: 768 } });
    page.on('response', async response => {
      if (!response.url().includes('/user/login.aspx')) return;
      try {
        const payload = await response.json();
        const item = Array.isArray(payload?.data) ? payload.data[0] : payload?.data;
        if (item?.token) authentication = normalizeAuth(item);
        else loginFailure = payload?.message || 'login.aspx returned no token';
      } catch { }
    });
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
    await page.waitForFunction(() => window.cc?.director?.getScene(), null, { timeout: 120000 });
    await page.waitForTimeout(4000);
    await page.mouse.click(point(DEFAULTS.loginButton).x, point(DEFAULTS.loginButton).y);
    await page.waitForTimeout(2500);
    const user = point(DEFAULTS.userBox), pass = point(DEFAULTS.passBox), submit = point(DEFAULTS.submitBox);
    await page.mouse.click(user.x, user.y);
    await page.keyboard.type(username, { delay: 40 });
    await page.mouse.click(pass.x, pass.y);
    await page.keyboard.type(password, { delay: 40 });
    await fillVisibleEditBoxes(page, username, password);
    await page.mouse.click(submit.x, submit.y);
    const deadline = Date.now() + timeoutMs;
    let lastRetry = Date.now();
    while (!authentication && Date.now() < deadline) {
      await new Promise(resolve => setTimeout(resolve, 250));
      // Some builds reopen the form after a slow first submit; retry every
      // 30 seconds while the page is still alive.
      if (!authentication && Date.now() - lastRetry > 30000) {
        lastRetry = Date.now();
        await fillVisibleEditBoxes(page, username, password);
        await page.mouse.click(submit.x, submit.y).catch(() => {});
      }
    }
    if (!authentication) throw new Error(loginFailure ? `Login rejected: ${loginFailure}` : 'Login did not return a token. Check credentials, captcha, or changed UI.');
    const session = new Session(authentication, { file });
    await session.save();
    completed = true;
    if (keepBrowser) { session.browser = browser; session.page = page; }
    return session;
  } catch (error) {
    if (page) {
      try { await mkdir('artifacts', { recursive: true }); await page.screenshot({ path: 'artifacts/login-error.png' }); } catch { }
    }
    throw error;
  } finally { if (!completed || !keepBrowser) await browser.close(); }
}

export const b52LoginUrl = () => `${b52Origin()}/?app_id=B52`;
