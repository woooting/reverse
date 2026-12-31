const d = require('D:/git-project/逆向/boss/debug_detail_req.json');
console.log('URL params:', d.url.split('?')[1].slice(0, 80) + '...');
const raw = d.responseBody;
const bodyStr = typeof raw === 'string' ? raw : (raw.text || JSON.stringify(raw));
const body = JSON.parse(bodyStr);
console.log('--- top keys ---');
console.log(Object.keys(body).join(', '));
console.log('--- zpData keys ---');
console.log(body.zpData ? Object.keys(body.zpData).join(', ') : 'zpData is ' + typeof body.zpData);
const zi = (body.zpData && body.zpData.jobInfo) || {};
console.log('--- jobInfo keys ---');
console.log(Object.keys(zi).join(', '));
console.log('--- brandCom keys ---');
console.log(Object.keys(zi.brandCom || {}).join(', '));
console.log('--- 地址/公司相关字段 ---');
const bInfo = (body.zpData && body.zpData.brandComInfo) || {};
console.log(JSON.stringify({
  jobName: zi.jobName,
  salary: zi.salaryDesc,
  postDescription_len: (zi.postDescription || '').length,
  address: zi.address,
  lon: zi.longitude,
  lat: zi.latitude,
  showSkills: zi.showSkills,
  brandName: bInfo.brandName,
  brandScale: bInfo.brandScaleName,
  brandStage: bInfo.brandStageName,
  brandIndustry: bInfo.brandIndustry,
  bossName: (body.zpData.bossInfo || {}).name,
  bossTitle: (body.zpData.bossInfo || {}).title,
}, null, 2));
console.log('--- brandComInfo keys ---');
console.log(Object.keys(bInfo).join(', '));
