import re, html as h

src = r'D:\git-project\逆向\boss\iv8：Python 原生 V8 运行时，补环境新思路（附瑞数6_zp_stoken 等实战） - 吾爱破解 - 52pojie.cn.html'
raw = open(src, 'rb').read().decode('utf-8', 'ignore')
posts = re.findall(r'<td[^>]*class="t_f"[^>]*>(.*?)</td>', raw, re.S)
print('posts:', len(posts))
out = []
for i, p in enumerate(posts):
    t = re.sub(r'<br\s*/?>', '\n', p)
    t = re.sub(r'</(div|p|li|pre|h[1-6])>', '\n', t)
    t = re.sub(r'<[^>]+>', '', t)
    t = h.unescape(t)
    out.append(f'===== 帖子{i} =====\n' + t.strip())
open(r'D:\git-project\逆向\boss\iv8_article.txt', 'w', encoding='utf-8').write('\n\n'.join(out))
print('ok')
