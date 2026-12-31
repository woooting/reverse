// 验证:Playwright launch 的自动化特征 + 页面被踢回 about:blank 的时间线
const { chromium } = require('playwright-core');
(async () => {
  const context = await chromium.launchPersistentContext('C:\\Users\\lijinghao\\.cache\\chrome-devtools-mcp\\chrome-profile', {
    executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    headless: false, viewport: null,
    ignoreDefaultArgs: ['--enable-automation'],
    args: ['--disable-blink-features=AutomationControlled', '--no-first-run', '--test-type'],
  });
  const page = await context.newPage();
  const navs = [];
  page.on('framenavigated', (f) => { if (f === page.mainFrame()) navs.push(f.url().slice(0, 70)); });
  await page.goto('https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100', { waitUntil: 'domcontentloaded', timeout: 30000 });
  const wd = await page.evaluate(() => navigator.webdriver).catch(e => 'err');
  await page.waitForTimeout(6000);
  const wd2 = await page.evaluate(() => navigator.webdriver).catch(e => 'err');
  const ua = await page.evaluate(() => navigator.userAgent).catch(() => '?');
  console.log(JSON.stringify({ webdriver初期: wd, webdriver6秒后: wd2, 最终URL: page.url().slice(0, 70), 导航轨迹: navs, UA含Headless: /Headless/i.test(String(ua)) }, null, 2));
  await context.close();
})().catch(e => { console.log('失败:', e.message); process.exit(1); });
