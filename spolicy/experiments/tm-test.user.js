// ==UserScript==
// @name         TM 测试脚本 (百度)
// @namespace    local.test
// @version      1.0
// @description  验证 Tampermonkey 是否在百度页面正常执行
// @match        https://www.baidu.com/*
// @match        https://baidu.com/*
// @run-at       document-end
// @grant        none
// ==/UserScript==

(function () {
  'use strict';

  // 1) 标签页标题变化（最明显）
  document.title = '[TM已生效] ' + document.title;

  // 2) 控制台输出
  console.log('[TM测试] 脚本已执行', location.href);

  // 3) 页面左上角红色横幅
  try {
    var d = document.createElement('div');
    d.id = 'tm-test-banner';
    d.textContent = '✅ Tampermonkey 脚本已生效';
    d.style.cssText = [
      'position:fixed', 'top:0', 'left:0', 'z-index:2147483647',
      'background:#e53935', 'color:#fff', 'padding:6px 12px',
      'font-size:14px', 'border-radius:0 0 6px 0',
      'box-shadow:0 2px 6px rgba(0,0,0,.3)'
    ].join(';');
    (document.body || document.documentElement).appendChild(d);
  } catch (e) {}
})();
