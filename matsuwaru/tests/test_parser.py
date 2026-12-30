# -*- coding: utf-8 -*-
"""記事の読み取りの試験。実際の記事の形をまねた作り物の記事を使う（ブログの本文は置かない）。
   python3 matsuwaru/tests/test_parser.py
   手元に過去の記事があるときは、全部を読み直して raw.json と食い違わないかも確かめる:
   python3 matsuwaru/tests/test_parser.py <記事HTMLのフォルダ>"""
import os, sys, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import lib
from names import sequel_ok

ENT = '2026-12-08-083013'
SIG = '— 店長 (@tencho) December 6, 2026'


def page(sig=SIG, title='12月7日のまとめ', head=None, hints=None, quote=True, foot='<footer></footer>'):
    head = head if head is not None else ['<p>説明の文章。</p>', '<p>ファンキー2</p>', '<p>番長4<br>青ブタ、七つま</p>']
    hints = hints if hints is not None else ['ファンキー2', '・これ一本→ワン', '番長4', '・笹→パンダ']
    tw = '<p lang="ja">こんばんは<br>新宿<br>エンドウです</p>%s' % sig
    if quote: tw = '<blockquote class="twitter-tweet">%s <a href="https://twitter.com/t/status/1">x</a></blockquote>' % tw
    else: tw = '<p>%s</p>' % tw
    return ('<title>%s - ブログ</title><div class="entry-content hatenablog-entry">%s%s%s</div>%s'
            % (title, ''.join(head), tw, ''.join('<p>%s</p>' % h for h in hints), foot))


FAIL = []
def check(name, got, want):
    if got != want:
        FAIL.append('%s: %r （期待 %r）' % (name, got, want))

def machines(a):
    return sorted({x['machine'] for x in a['assoc']})

BASE = ['ファンキー2', '番長4']
a = lib.parse_html(page(), ENT)
check('基本の見出し', machines(a), BASE)
check('対象日', a['targetDate'], '2026-12-07')
check('一覧', a['listed'], ['ファンキー2', '番長4', '青ブタ', '七つま'])

for s in ['2026年12月6日', 'December 6, 2026', 'Dec 6, 2026', '6 December 2026', '2026/12/6', '2026-12-06', '12月6日']:
    a = lib.parse_html(page(sig='— 店長 (@tencho) ' + s), ENT)
    check('日付の書き方 ' + s, (a['postDate'], machines(a)), ('2026-12-06', BASE))

a = lib.parse_html(page(sig='— 店長 (@tencho) 昨日'), ENT)
check('読めない日付でも示唆は取る', machines(a), BASE)
a = lib.parse_html(page(sig=''), ENT)
check('署名行が無い', machines(a), BASE)
a = lib.parse_html(page(foot='</article>'), ENT)
check('本文の終わりの形が違う', machines(a), BASE)
a = lib.parse_html(page(hints=['ファンキー2', '・これ一本⇨ワン', '番長4', '・笹->パンダ']), ENT)
check('矢印の種類', machines(a), BASE)
a = lib.parse_html(page(title='まとめ'), ENT)
check('タイトルに日付が無い', a['targetDate'], '2026-12-07')
a = lib.parse_html(page(title='12月17日のまとめ'), ENT)
check('タイトルの書き間違い', a['targetDate'], '2026-12-07')

a = lib.parse_html(page(head=['<p>見える子</p>'], hints=['・見える子', '・視界', '・カレー→霊']), ENT)
check('単独の示唆ワードを機種にしない', machines(a), ['見える子'])

head = ['<p>④はポスターが示唆する2機種狙い。</p>', '<p>・からくり</p>', '<p>・北斗</p>', '<p>上記は定番の機種。</p>',
        '<p>エウレカ</p>', '<p>差枚-100枚</p>', '<p>鏡（931-939番台）</p>', '<p>SAO（緑）</p>', '<p>化物語</p>']
a = lib.parse_html(page(head=head), ENT)
check('一覧に入れないもの', a['listed'], ['化物語'])

check('続編は別の機種', sequel_ok('新鬼武者2', 'L新鬼武者3SA'), False)
check('型番の数字は数えない', sequel_ok('番長3', 'L押忍!番長4 A3'), False)
for n, o in [('番長4', 'L押忍!番長4 A3'), ('モンキーV', 'Lモンキーターン5CE'), ('マイジャグV', 'SマイジャグラーVKD'),
             ('マイジャグⅥ', 'SマイジャグラーVIKK'), ('バイオRE:2', 'SバイオハザードRE:2 XB'), ('SAOⅡ', 'L/ソードアート・オンラインII/PA1')]:
    check('同じ番号 ' + n, sequel_ok(n, o), True)
check('マイジャグV と VI', sequel_ok('マイジャグV', 'SマイジャグラーVIKK'), False)

# --- 手元の過去記事で、保存してある内容と変わらないか ---
if len(sys.argv) > 1:
    raw = json.load(open(os.path.join(ROOT, 'toho', 'raw.json'), encoding='utf-8'))
    n = 0
    for old in raw:
        if not old['articleUrl'].startswith('http'): continue
        ent = old['articleUrl'].split('/entry/')[1].replace('/', '-')
        f = os.path.join(sys.argv[1], ent + '.html')
        if not os.path.exists(f): continue
        n += 1
        new = lib.parse_html(open(f, encoding='utf-8').read(), ent)
        for k in ('targetDate', 'results', 'assoc'):
            if new[k] != old[k]: FAIL.append('過去記事 %s の %s が変わった' % (ent, k))
    print('過去記事 %d件を読み直した' % n)

print('\n'.join(FAIL) if FAIL else 'OK')
sys.exit(1 if FAIL else 0)
