// 探测 slide.js 的混淆结构：全局名 / 转发函数名 / XOR key / 段尾标记
const fs = require('fs');
const src = fs.readFileSync(String.raw`D:\workspace\project\逆向\reverse\slide.7.9.3.js`, 'utf8');

// 1. 全局名（文件头第一个 X.$_xxx=function）
const g = src.match(/^(\w+)\.\$_\w+=function/);
console.log('全局名:', g && g[1]);

// 2. 转发函数（引用 $_A_ 的那个 X.$_YY=function）
const fw = src.match(/(\w+)\.(\$_\w+)=function\(\)\{return typeof \1\.\$_A_[\s\S]{0,60}/);
console.log('转发函数:', fw && (fw[1] + '.' + fw[2]));

// 3. XOR key（$_A_ 定义尾部的 }('KEY')）
const a = src.indexOf('$_A_=function');
const k = src.indexOf('}(', a);
const key = src.slice(k + 2, src.indexOf(')', k));
console.log('XOR key:', JSON.stringify(key), '长度', key.length);

// 4. 段尾标记 function X(){}
const name = g[1];
const e = src.indexOf(`function ${name}(){}`);
console.log('function 声明位置:', e);

// 5. $_A_ 到段尾之间还定义了什么
console.log('头部定义序:',
  src.slice(0, e).match(new RegExp(name.replace(/\$/g, '\\$') + '\\.\\$_\\w+', 'g')).slice(0, 10).join(' '));
