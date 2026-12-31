// 用关键词"有鱼"搜索职位(验证该公司是否在广州发布职位)
// 复用 9223 Chrome(独立标签,不影响补采进程的标签)
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

async function main() {
  class WS {
    constructor(url) { this.url = url; this.id = 0; this.pending = new Map(); }
    connect() { return new Promise((res, rej) => { this.ws = new WebSocket(this.url); this.ws.onopen = () => res(); this.ws.onerror = () => rej(new Error('WS失败')); this.ws.onmessage = (ev) => { const m = JSON.parse(ev.data); if (m.id && this.pending.has(m.id)) { const p = this.pending.get(m.id); this.pending.delete(m.id); m.error ? p.rej(new Error(m.error.message)) : p.res(m.result); } }; }); }
    send(method, params = {}) { const id = ++this.id; this.ws.send(JSON.stringify({ id, method, params })); return new Promise((res, rej) => { this.pending.set(id, { res, rej }); setTimeout(() => { if (this.pending.has(id)) { this.pending.delete(id); rej(new Error('timeout ' + method)); } }, 60000); }); }
    close() { try { this.ws.close(); } catch (e) {} }
  }
  const ver = await (await fetch('http://127.0.0.1:9223/json/version')).json();
  const bws = new WS(ver.webSocketDebuggerUrl);
  await bws.connect();
  const { targetId } = await bws.send('Target.createTarget', { url: 'https://www.zhipin.com/web/geek/job?query=%E6%9C%89%E9%B1%BC&city=101280100' });
  let pageWsUrl = null;
  for (let i = 0; i < 30; i++) {
    const list = await (await fetch('http://127.0.0.1:9223/json/list')).json();
    const hit = list.find(p => p.id === targetId);
    if (hit) { pageWsUrl = hit.webSocketDebuggerUrl; break; }
    await sleep(500);
  }
  const pws = new WS(pageWsUrl);
  await pws.connect();
  for (let i = 0; i < 50; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'document.readyState', returnByValue: true }); if (r.result && r.result.value === 'complete') break; } catch (e) {}
    await sleep(500);
  }
  for (let i = 0; i < 25; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'location.href', returnByValue: true }); if (r.result && String(r.result.value).includes('/web/geek/jobs')) break; } catch (e) {}
    await sleep(700);
  }
  await sleep(4000);
  const r = await pws.send('Runtime.evaluate', {
    returnByValue: true, awaitPromise: true,
    expression: `(async () => {
      const getCookie = (name) => { try { return (document.cookie.match(new RegExp('(?:^|;\\\\s*)' + name + '=([^;]*)')) || [])[1]; } catch (e) { return undefined; } };
      const pageToken = ((window._PAGE || {}).token || '').split('|')[0];
      const headers = { 'accept': 'application/json, text/plain, */*', 'x-requested-with': 'XMLHttpRequest', 'token': pageToken, 'zp_token': getCookie('bst'), 'traceid': 'F-' + Math.random().toString(36).slice(2, 26) };
      const body = new URLSearchParams({ page: '1', pageSize: '30', city: '101280100', query: '有鱼', expectInfo: '', multiSubway: '', multiBusinessDistrict: '', position: '', jobType: '', salary: '', experience: '', degree: '', industry: '', scale: '', stage: '', scene: '1', encryptExpectId: '' }).toString();
      const resp = await fetch('https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=' + Date.now(), {
        method: 'POST', credentials: 'same-origin',
        headers: { ...headers, 'content-type': 'application/x-www-form-urlencoded' },
        body,
      });
      const json = await resp.json().catch(() => null);
      if (!json || json.code !== 0) return { error: json && json.code + ' ' + (json && json.message) };
      const target = (json.zpData.jobList || []).find(j => j.brandName === '有鱼科技' && /爬虫/.test(j.jobName || ''));
      if (!target) return { error: '未找到有鱼科技的爬虫职位' };
      const dResp = await fetch('https://www.zhipin.com/wapi/zpgeek/job/detail.json?securityId=' + encodeURIComponent(target.securityId) + '&lid=' + encodeURIComponent((json.zpData.lid || '7FgQobL6jfc') + '.search.' + (target.itemId || 1)) + '&_=' + Date.now(), {
        method: 'GET', credentials: 'same-origin', headers,
      });
      const dJson = await dResp.json().catch(() => null);
      if (!dJson || dJson.code !== 0) return { error: '详情失败: ' + (dJson && dJson.code), job: { jobName: target.jobName, salary: target.salaryDesc } };
      const ji = dJson.zpData.jobInfo || {}, bc = dJson.zpData.brandComInfo || {}, boss = dJson.zpData.bossInfo || {};
      const record = {
        encryptJobId: target.encryptJobId,
        jd: ji.postDescription || '',
        address: ji.address || '',
        lon: ji.longitude, lat: ji.latitude,
        showSkills: ji.showSkills || [],
        recruitmentCountDesc: ji.recruitmentCountDesc || '',
        brandName: bc.brandName || '', scaleName: bc.scaleName || '',
        stageName: bc.stageName || '', industryName: bc.industryName || '',
        bossName: boss.name || '', bossTitle: boss.title || '',
      };
      // 组装并合并进主数据(jobs_all.json + detail_auto_results.json)
      const fs2 = typeof require !== 'undefined' ? null : null;
      const listEntry = {
        securityId: target.securityId, encryptJobId: target.encryptJobId, itemId: target.itemId,
        jobName: target.jobName, salaryDesc: target.salaryDesc,
        jobLabels: target.jobLabels || [], jobExperience: target.jobExperience || '5-10年', jobDegree: target.jobDegree || '本科',
        skills: target.skills || [], cityName: target.cityName || '广州',
        areaDistrict: target.areaDistrict || '海珠区', businessDistrict: target.businessDistrict || '琶洲',
        brandName: target.brandName, brandScaleName: target.brandScaleName, brandStageName: bc.stageName || '',
        brandIndustry: bc.industryName || '', welfareList: target.welfareList || [],
        bossName: boss.name || '', bossTitle: boss.title || '',
        encryptBrandId: target.encryptBrandId || '', gps: null,
      };
      return { record, listEntry, summary: {
        jobName: ji.jobName || target.jobName, salary: ji.salaryDesc || target.salaryDesc,
        experience: ji.experienceName, degree: ji.degreeName,
        address: ji.address, brand: bc.brandName, scale: bc.scaleName,
        stage: bc.stageName, industry: bc.industryName, boss: (boss.name || '') + ' ' + (boss.title || ''),
      } };
    })()`,
  });
  const fs = require('fs');
  const out = r.result.value;
  if (out.error) { console.log('失败:', JSON.stringify(out)); process.exit(1); }
  // 追加进主数据(已存在则跳过)
  const jobsPath = 'D:/git-project/逆向/boss/jobs_all.json';
  const detPath = 'D:/git-project/逆向/boss/detail_auto_results.json';
  const jobs = JSON.parse(fs.readFileSync(jobsPath, 'utf8'));
  if (!jobs.some(j => j.encryptJobId === out.listEntry.encryptJobId)) {
    jobs.push(out.listEntry);
    fs.writeFileSync(jobsPath, JSON.stringify(jobs, null, 1));
    let det = [];
    try { det = JSON.parse(fs.readFileSync(detPath, 'utf8')); } catch (e) {}
    if (!det.some(d => d.encryptJobId === out.record.encryptJobId)) {
      det.push(out.record);
      fs.writeFileSync(detPath, JSON.stringify(det, null, 1));
    }
    console.log('已合并进 Excel 数据源(职位+JD)');
  } else {
    console.log('该职位已在数据中,跳过合并');
  }
  console.log('摘要:', JSON.stringify(out.summary, null, 2));
  console.log('JD 已保存(见 detail_auto_results.json)');
  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
