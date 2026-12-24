import { chromium } from 'playwright';
import { Session } from './session.js';
import { unwrapAuthentication } from './http.js';
export async function browserLogin({ username, password, file = 'sessions/session.json', url = 'https://web.sunwin.republican/?affId=Sunwin', executablePath = process.env.SUNWIN_CHROMIUM_PATH, headed = false, keepBrowser = false, onPage } = {}) {
  if (!username || !password) throw new Error('Set SUNWIN_USERNAME and SUNWIN_PASSWORD locally, or provide a session file.');
  const proxy = process.env.HTTPS_PROXY || process.env.HTTP_PROXY;
  const browser = await chromium.launch({ headless: !headed, ...(executablePath ? { executablePath } : {}), ...(proxy ? { proxy: { server: proxy } } : {}), args: ['--disable-dev-shm-usage'] });
  let authentication, loginFailure, session, page, completed = false;
  try {
    page = await browser.newPage({ viewport: { width: 1365, height: 768 } });
    if (onPage) await onPage(page);
    page.on('response', async response => {
      if (!response.url().includes('/auth/token') && !response.url().includes('command=loginAccessToken') && !/\/id(?:\?|$)/.test(response.url())) return;
      try {
        const payload = await response.json(), status = Number(payload?.status);
        if (Number.isFinite(status) && status !== 0) {
          if (response.request().method() === 'POST' || response.url().includes('/auth/token')) loginFailure = payload?.data?.message || payload?.message || `login status ${status}`;
          return;
        }
        authentication = unwrapAuthentication(payload); if (session) { session.auth = authentication; await session.save(); }
      } catch { }
    });
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
    await page.waitForFunction(() => {
      const cc = window.cc; const scene = cc?.director?.getScene();
      if (!scene) return false;
      const find = n => n.name === 'lobby' && n.activeInHierarchy || n.children.some(find);
      return find(scene);
    }, null, { timeout: 120000 });
    const formDeadline = Date.now() + 60000;
    while (await page.locator('input[id^="EditBoxId_"]').count() < 2) {
      if (Date.now() > formDeadline) throw new Error('Login form unavailable after lobby loading');
      await page.mouse.click(805, 40); await page.waitForTimeout(1200);
    }
    await page.mouse.click(615, 326); await page.keyboard.type(username, { delay: 40 });
    await page.mouse.click(608, 409); await page.keyboard.type(password, { delay: 40 });
    await page.mouse.click(778, 492);
    const deadline = Date.now() + 60000;
    while (!authentication && !loginFailure && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 250));
    if (!authentication) throw new Error(loginFailure ? `Login rejected: ${loginFailure}` : 'Login did not return a valid token. Check credentials, captcha, or changed UI.');
    session = new Session(authentication, { file }); await session.save(); completed = true; if (keepBrowser) { session.browser = browser; session.page = page; } return session;
  } catch (error) { if (page) { try { await page.screenshot({ path: 'artifacts/login-error.png' }); } catch { } } throw error; } finally { if (!completed || !keepBrowser) await browser.close(); }
}
