/**
 * 打开登录态浏览器,停在安全验证页,等用户人工完成图形验证码
 * 验证通过(URL 跳回搜索页)后自动确认渲染结果并关闭
 */
const { chromium } = require('playwright-core');

(async () => {
  const ctx = await chromium.launchPersistentContext(
    'C:\\Users\\lijinghao\\.cache\\chrome-devtools-mcp\\chrome-profile',
    {
      executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
      headless: false,
      viewport: { width: 1536, height: 776 },
      args: ['--disable-blink-features=AutomationControlled', '--no-first-run', '--no-default-browser-check', '--no-proxy-server'],
    }
  );
  const page = ctx.pages()[0] || (await ctx.newPage());
  console.log('[1] goto 搜索页(预期跳安全验证)...');
  for (let try_i = 0; try_i < 3; try_i++) {
    try {
      await page.goto('https://www.zhipin.com/web/geek/job?query=java&city=101280100', {
        waitUntil: 'domcontentloaded', timeout: 60000,
      });
      break;
    } catch (e) {
      console.log(`  goto(第${try_i + 1}次): ${String(e.message || e).slice(0, 80)}`);
      if (try_i === 2) { console.log('  导航 3 次失败,退出'); await ctx.close(); return; }
      await page.waitForTimeout(3000);
    }
  }
  await page.waitForTimeout(3000);
  console.log('[2] 当前页面:', page.url().slice(0, 80));
  if (page.url().startsWith('chrome-error')) {
    console.log('    !! 浏览器错误页,导航未成功');
    await ctx.close();
    return;
  }
  if (!page.url().includes('verify')) {
    console.log('    !! 没有跳验证页(可能验证已通过),直接读渲染');
  } else {
    console.log('    >>> 请在浏览器窗口完成图形验证码(选图中所有目标)');
  }

  // 轮询等待用户完成验证(最长 8 分钟)
  let passed = false;
  for (let i = 0; i < 240; i++) {
    await page.waitForTimeout(2000);
    const u = page.url();
    if (u.startsWith('chrome-error') || u.startsWith('about:blank')) { continue; }  // 错误页/空白页不算通过
    if (!u.includes('verify')) { passed = true; console.log(`[3] ${(i + 1) * 2}s: 验证通过!跳回: ${u.slice(0, 80)}`); break; }
    if (i % 15 === 14) console.log(`    等待验证中 ${((i + 1) * 2)}s ...`);
  }

  if (!passed) {
    console.log('[3] 8 分钟未完成验证,退出(浏览器即将关闭,重跑本脚本再试)');
    await ctx.close();
    return;
  }

  await page.waitForTimeout(8000);  // 等搜索结果渲染
  let info = {};
  try {
    info = await page.evaluate(() => {
      const cards = document.querySelectorAll('.job-card-wrapper, .job-card-box, li[class*="job-card"], [class*="job-card"]');
      const name = document.querySelector('.user-name, [class*="user-info"] .name, .geek-name');
      return { cards: cards.length, loginName: name ? (name.textContent || '').trim() : null };
    });
  } catch (e) { info = { error: String(e).slice(0, 150) }; }
  console.log('[4] 验证后渲染:', JSON.stringify(info));
  if (info.cards > 0) {
    console.log(`\n>>> 账号恢复正常:${info.cards} 张职位卡${info.loginName ? '(登录:' + info.loginName + ')' : ''}`);
    console.log('    >>> 可以继续采集(先 probe_once.py 确认 36 解除)');
  } else {
    console.log('\n>>> 验证过了但卡片 0,人工看浏览器窗口确认');
  }
  await ctx.close();
})().catch(e => { console.log('错误:', e.message); process.exit(1); });
