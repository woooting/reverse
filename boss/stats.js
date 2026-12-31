const fs = require('fs');
const jobs = JSON.parse(fs.readFileSync('D:/git-project/逆向/boss/jobs_all.json', 'utf8'));
const sal = jobs.map(j => {
  const m = String(j.salaryDesc || '').match(/(\d+)(?:-(\d+))?K/);
  if (!m) return null;
  const lo = +m[1], hi = m[2] ? +m[2] : +m[1];
  return (lo + hi) / 2;
}).filter(x => x);
const scale = {};
jobs.forEach(j => { const s = j.brandScaleName || '未知'; scale[s] = (scale[s] || 0) + 1; });
const areas = {};
jobs.forEach(j => { const a = j.areaDistrict || '未标区域'; areas[a] = (areas[a] || 0) + 1; });
const top = Object.entries(areas).sort((x, y) => y[1] - x[1]).slice(0, 8);
console.log('=== 广州爬虫岗位数据概览 ===');
console.log('职位总数:', jobs.length);
console.log('薪资均值:', (sal.reduce((a, b) => a + b, 0) / sal.length).toFixed(1), 'K; 中位数:', sal.sort((a, b) => a - b)[Math.floor(sal.length / 2)], 'K; 范围:', Math.min(...sal), '-', Math.max(...sal), 'K');
console.log('公司规模分布:', JSON.stringify(scale));
console.log('区域TOP8:', top.map(([k, v]) => k + '(' + v + ')').join(' '));
