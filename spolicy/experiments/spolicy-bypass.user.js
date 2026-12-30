// ==UserScript==
// @name         spolicy 反调试绕过 (Function hook)
// @namespace    local.spolicy
// @version      1.2
// @description  拦截 Function("debugger") 动态生成，绕过 spolicy.com 的 debugProtection 反调试
// @match        https://www.spolicy.com/*
// @match        https://spolicy.com/*
// @run-at       document-start
// @grant        none
// ==/UserScript==

(function () {
  'use strict';

  function hookInPage() {
    if (window.__spolicyAntiDebugHooked) return;
    try {
      var OrigFunction = Function;
      var NOOP = function () {};
      var DEBUG_ONLY = /^\s*debugger\s*;?\s*$/;

      function patchArgs(args) {
        if (!args || !args.length) return args;
        var last = args[args.length - 1];
        if (typeof last === 'string' && last.indexOf('debugger') !== -1) {
          var arr = Array.prototype.slice.call(args);
          arr[arr.length - 1] = last.replace(/debugger/g, '');
          return arr;
        }
        return args;
      }

      function isDebugOnly(args) {
        if (!args || !args.length) return false;
        var code = args[args.length - 1];
        return typeof code === 'string' && DEBUG_ONLY.test(code);
      }

      var P = new Proxy(OrigFunction, {
        apply: function (target, thisArg, args) {
          // 纯 debugger 代码：直接返回缓存的空函数，不调用原生 Function。
          // 否则每轮递归都会新建一个 VM 脚本，DevTools 会被 scriptParsed 事件淹没卡死。
          if (isDebugOnly(args)) return NOOP;
          return Reflect.apply(target, thisArg, patchArgs(args));
        },
        construct: function (target, args, newTarget) {
          if (isDebugOnly(args)) return NOOP;
          return Reflect.construct(target, patchArgs(args), newTarget);
        }
      });

      Object.defineProperty(Function.prototype, 'constructor', {
        value: P,
        writable: true,
        enumerable: false,
        configurable: true
      });

      Object.defineProperty(window, 'Function', {
        value: P,
        writable: true,
        enumerable: false,
        configurable: true
      });

      window.__spolicyAntiDebugHooked = true;
    } catch (e) {
      // 静默失败，不影响页面
    }
  }

  // 1) 直接执行（@grant none 且运行在页面主世界时生效）
  hookInPage();

  // 2) 双保险：往页面主世界注入一次（隔离环境下这一层生效）
  function injectToMain() {
    try {
      var host = document.head || document.documentElement;
      if (!host) return false;
      var s = document.createElement('script');
      s.textContent = '(' + hookInPage.toString() + ')();';
      host.appendChild(s);
      s.remove();
      return true;
    } catch (e) {
      return false;
    }
  }

  if (!injectToMain()) {
    // document-start 太早、还没有 <html> 时：等 DOM 一出现就立刻注入（仍早于 module 脚本执行）
    try {
      var mo = new MutationObserver(function () {
        if (injectToMain()) {
          try { mo.disconnect(); } catch (e) {}
        }
      });
      mo.observe(document, { childList: true, subtree: true });
      setTimeout(function () {
        if (injectToMain()) {
          try { mo.disconnect(); } catch (e) {}
        }
      }, 0);
    } catch (e) {}
  }
})();
