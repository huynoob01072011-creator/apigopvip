import { chromium } from 'playwright';
import { Session } from './session.js';
import { unwrapAuthentication } from './http.js';
export async function browserLogin({ username, password, file = 'sessions/session.json', url = process.env.C789_WEB_URL || 'https://play.789club.hamburg/?affId=789', executablePath = process.env.C789_CHROMIUM_PATH, headed = false, keepBrowser = false, onPage } = {}) {
  if (!username || !password) throw new Error('Set C789_USERNAME and C789_PASSWORD locally, or provide a session file.');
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
    // 789club names its lobby scene "game" (SceneName.lobby = "game"); other
    // deployments use a node named "lobby". Accept either before the form step.
    await page.waitForFunction(() => {
      const cc = window.cc; const scene = cc?.director?.getScene();
      if (!scene) return false;
      const find = n => ((n.name === 'lobby' || n.name === 'game') && n.activeInHierarchy) || n.children.some(find);
      return find(scene);
    }, null, { timeout: 120000 });
    await page.waitForTimeout(4000);
    // The 789club login form is drawn inside the Cocos canvas (no DOM inputs):
    // open it from the bottom bar, then type into the EditBoxes by their world
    // position. Coordinates are read from the scene, so layout changes are safe
    // as long as the node names stay the same.
    const point = name => page.evaluate(nodeName => {
      const cc = window.cc; const scene = cc?.director?.getScene(); let target = null;
      const walk = n => { if (n.name === nodeName) target = n; n.children.forEach(walk); };
      if (scene) walk(scene);
      if (!target) return null;
      const w = target.getWorldPosition();
      return { x: Math.round(w.x), y: Math.round(window.innerHeight - w.y) };
    }, name);
    await page.mouse.click(535, 715);
    await page.waitForTimeout(2500);
    let formOpen = await page.evaluate(() => {
      const scene = window.cc?.director?.getScene(); let open = false;
      const walk = n => { if (n.name === 'lb_edit_box_ten') open = true; n.children.forEach(walk); };
      if (scene) walk(scene); return open;
    });
    for (let attempt = 0; attempt < 4 && !formOpen; attempt++) {
      await page.waitForTimeout(1500);
      await page.mouse.click(535, 715);
      await page.waitForTimeout(1500);
      formOpen = await page.evaluate(() => {
        const scene = window.cc?.director?.getScene(); let open = false;
        const walk = n => { if (n.name === 'lb_edit_box_ten') open = true; n.children.forEach(walk); };
        if (scene) walk(scene); return open;
      });
    }
    if (!formOpen) throw new Error('Login form did not open from the lobby bar');
    const userBox = await point('lb_edit_box_ten');
    if (!userBox) throw new Error('Login form inputs not found in the lobby scene');
    await page.mouse.click(userBox.x, userBox.y);
    await page.waitForFunction(() => document.querySelectorAll('input[id^="EditBoxId_"]').length >= 2, null, { timeout: 15000 });
    // Cocos mirrors each EditBox into a hidden DOM input. Headless keyboard
    // typing does not reach them reliably, so set the values and fire the
    // input/change events Cocos listens for; EditBox.string updates before submit.
    await page.evaluate(({ name, pass }) => {
      const box = [...document.querySelectorAll('input[id^="EditBoxId_"]')];
      const fill = (el, value) => {
        const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')?.set;
        setter ? setter.call(el, value) : (el.value = value);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
      };
      fill(box[0], name); fill(box[1], pass);
    }, { name: username, pass: password });
    await page.mouse.click(795, 472);
    const deadline = Date.now() + 60000;
    while (!authentication && !loginFailure && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 250));
    if (!authentication) throw new Error(loginFailure ? `Login rejected: ${loginFailure}` : 'Login did not return a valid token. Check credentials, captcha, or changed UI.');
    session = new Session(authentication, { file }); await session.save(); completed = true; if (keepBrowser) { session.browser = browser; session.page = page; } return session;
  } catch (error) { if (page) { try { await page.screenshot({ path: 'artifacts/login-error.png' }); } catch { } } throw error; } finally { if (!completed || !keepBrowser) await browser.close(); }
}
