/**
 * Playwright 对照实验:真实浏览器页面搜索(带登录 profile)
 * 目的:验证 code=36 软限流在真实页面渲染上的表现(还是正常出职位列表?)
 * 观察点:①URL 是否被踢 about:blank(Playwright 反调试) ②职位卡数量 ③有无频控提示
 */
const { chromium } = require('playwright-core');

(async () => {
  const ctx = await chromium.launchPersistentContext(
    'C:\\Users\\lijinghao\\.cache\\chrome-devtools-mcp\\chrome-profile',
    {
      executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
      headless: false,
      viewport: { width: 1536, height: 776 },
      args: ['--disable-blink-features=AutomationControlled', '--no-first-run', '--no-default-browser-check'],
    }
  );
  const page = ctx.pages()[0] || (await ctx.newPage());
  console.log('[1] goto 搜索页(java 广州)...');
  await page.goto('https://www.zhipin.com/web/geek/job?query=java&city=101280100', {
    waitUntil: 'domcontentloaded',
    timeout: 60000,
  }).catch(e => console.log('  goto:', e.message));

  // BOSS 两段式导航(安全检查跳转)+ 渲染:等 12 秒
  for (let i = 0; i < 12; i++) {
    await page.waitForTimeout(1000);
    process.stdout.write(`  等待渲染 ${i + 1}s url=${page.url().slice(0, 60)}\r`);
  }
  console.log('');

  const url = page.url();
  const title = await page.title().catch(() => '');
  let info = {};
  try {
    info = await page.evaluate(() => {
      const cards = document.querySelectorAll('.job-card-wrapper, .job-card-box, li[class*="job-card"], [class*="job-card"]');
      const empty = document.querySelector('.job-empty, [class*="empty"], .search-empty');
      const body = document.body ? document.body.innerText : '';
      return {
        cards: cards.length,
        emptyHint: empty ? (empty.textContent || '').trim().slice(0, 150) : null,
        bodyLen: body.length,
        bodyHead: body.replace(/\s+/g, ' ').slice(0, 300),
        loginName: (document.querySelector('.user-name, [class*="user-info"] .name, .geek-name') || {}).textContent || null,
      };
    });
  } catch (e) {
    info = { error: String(e).slice(0, 200) };
  }
  await page.screenshot({ path: 'playwright_probe.png' }).catch(() => {});

  console.log('=== 结果 ===');
  console.log('URL   :', url);
  console.log('Title :', title);
  console.log('DOM   :', JSON.stringify(info, null, 2).slice(0, 800));

  if (url.startsWith('about:blank')) {
    console.log('\n>>> 被反调试踢到 about:blank(与 auto_crawl_playwright 时代一致)');
  } else if (info.cards && info.cards > 0) {
    console.log(`\n>>> 真实页面搜索正常:${info.cards} 张职位卡 -> code36 只限协议侧,不限真实浏览器页面`);
  } else if (info.emptyHint) {
    console.log(`\n>>> 页面有空态提示:"${info.emptyHint}" -> 账号级限流在页面上也有体现`);
  } else {
    console.log('\n>>> 形态未知,看 bodyHead 人工判断');
  }
  await ctx.close();
})().catch(e => { console.log('错误:', e.message); process.exit(1); });
