# -*- coding: utf-8 -*-
"""記事HTMLの解析（parse.py / sync.py から共用）"""
import re, html, os, unicodedata, json

# ブログ側の日付の書き間違いを直す（記事ID → 正しい対象日）。date_overrides.json に手で書く
_ovp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'date_overrides.json')
DATE_OVERRIDE = {k: v for k, v in json.load(open(_ovp, encoding='utf-8')).items()
                 if not k.startswith('_')} if os.path.exists(_ovp) else {}

def totext(s):
    m = re.search(r'<div class="entry-content[^"]*">(.*?)</div>\s*<(?:footer|div class="entry-footer)', s, re.S)
    b = m.group(1) if m else ''
    tw = re.findall(r'https://(?:twitter|x)\.com/[A-Za-z0-9_]+/status/\d+', b)
    b = re.sub(r'<script.*?</script>', '', b, flags=re.S)
    b = re.sub(r'<br\s*/?>', '\n', b)
    b = re.sub(r'</(p|div|li|h\d|tr|table|blockquote)>', '\n', b)
    b = html.unescape(re.sub(r'<[^>]+>', '', b))
    b = re.sub(r'[ \t　]+', ' ', b)
    lines = [l.strip() for l in b.split('\n')]
    title = re.search(r'<title>(.*?)</title>', s, re.S)
    return (title.group(1) if title else ''), (tw[0] if tw else None), lines

# 不定期イベントの検出。記事タイトルと本文から拾う
IRREGULAR = [
    ('あかまる取材', r'あかまる取材|あかまる来店|アカマル取材'),
    ('ダンち',      r'ダンち|ダンチ'),
    ('エグち',      r'エグち|エグチ'),
    ('やばたにえん', r'やばたにえん'),
    ('東京大戦',    r'東京大戦'),
]

ARROW = '[→➡👉⇒]'
DAIS  = re.compile(r'^([+\-]?\d+)/(\d+)台')
AVG   = re.compile(r'平均\s*([+\-]?[\d,]+)\s*枚')

def norm(s):
    s = unicodedata.normalize('NFKC', s)
    return re.sub(r'[\s　]+', '', s)

_MONTHS = {m: i + 1 for i, m in enumerate(
    ['January', 'February', 'March', 'April', 'May', 'June',
     'July', 'August', 'September', 'October', 'November', 'December'])}


def parse_html(src, ent):
    """src=記事HTML, ent='YYYY-MM-DD-HHMMSS'"""
    title, tweet_url, lines = totext(src)
    article_date = '-'.join(ent.split('-')[:3])
    m = re.match(r'(\d+)月(\d+)日', title)
    y = int(article_date[:4])
    target = None
    if m:
        mo, d = int(m.group(1)), int(m.group(2))
        ty = y - 1 if (mo == 12 and article_date[5:7] == '01') else y
        target = '%04d-%02d-%02d' % (ty, mo, d)

    # 店長ポストの投稿者・投稿日（引用の署名行）
    tenchou, post_date, sig_i = None, None, None
    # 埋め込みポストの日付は「2026年12月6日」と「December 6, 2026」の2通りがある
    # （2026-12-07 の記事から英語表記になり、署名行が見つからず連想が1件も取れなかった）
    for i, l in enumerate(lines):
        mm = re.match(r'^[—\-–]\s*(.+?)\s*\((@\w+)\)\s*(\d{4})年(\d+)月(\d+)日', l)
        me = re.match(r'^[—\-–]\s*(.+?)\s*\((@\w+)\)\s*([A-Z][a-z]+)\s+(\d{1,2}),\s*(\d{4})', l)
        if mm:
            post_date = '%s-%02d-%02d' % (mm.group(3), int(mm.group(4)), int(mm.group(5)))
        elif me and me.group(3) in _MONTHS:
            post_date = '%s-%02d-%02d' % (me.group(5), _MONTHS[me.group(3)], int(me.group(4)))
        else:
            continue
        tenchou = (mm or me).group(2)
        sig_i = i
        break

    # --- 結果セクション: 機種名 + N/M台 + 平均枚 ---
    results, order = {}, []
    head = lines[:sig_i] if sig_i else lines
    for i, l in enumerate(head):
        dm = DAIS.match(l)
        if not dm:
            continue
        name, seen = '', 0
        for j in range(i - 1, -1, -1):
            c = head[j].strip()
            if not c:
                continue
            seen += 1
            if seen > 3:
                break
            c = re.sub(r'^[・･]\s*', '', c)
            if c and not DAIS.match(c) and not AVG.search(c) and len(c) <= 30 and '。' not in c and not re.search(ARROW, c):
                name = c; break
        if not name:
            continue
        am = AVG.search(l) or (AVG.search(head[i+1]) if i+1 < len(head) else None)
        k = norm(name)
        if k in results:
            continue
        results[k] = {'machine': name, 'plus': int(dm.group(1)), 'total': int(dm.group(2)),
                      'avg': int(am.group(1).replace(',', '')) if am else None}
        order.append(k)

    # --- 連想セクション: 矢印の有無だけで見出し/連鎖を判定（・の付き方が記事ごとに揺れるため） ---
    assoc, cur, unknown = [], None, []
    tail = lines[sig_i+1:] if sig_i else []
    # 記事ごとに「・」の意味が反転する（連想行に付く記事と見出しに付く記事がある）。
    # ただし見出し・連鎖の両方に「・」が付く記事もある（この場合「・」に意味は無い）。
    # 「・」が連鎖の意味を持つと判定してよいのは、見出し側が「・」無しで存在するときだけ。
    # そうでなければ矢印の有無だけで判定する（＝ bullet_is_chain のまま False にしておく）。
    _tail_bullets = [x for x in tail if re.match(r'^[・･]', x)]
    _tail_nonbullets = [x.strip() for x in tail if x.strip() and not re.match(r'^[・･]', x)]
    bullet_is_chain = bool(_tail_nonbullets) and any(re.search(ARROW, x) for x in _tail_bullets)
    _strip = lambda x: re.sub(r'^[・･]\s*', '', x).strip()
    _rest = [_strip(x) for x in tail]
    cur_has = False        # いまの見出しに連鎖が1つでも付いたか
    for i, l0 in enumerate(tail):
        is_bullet = bool(re.match(r'^[・･]', l0))
        l = _rest[i]
        if not l:
            continue
        nxt = next((x for x in _rest[i+1:] if x), '')
        # 見出しも連鎖も全部「・」付きの記事で、矢印なしの1語の示唆が見出しの直後に来るとき
        # （「・アナザー末尾④」「・画像４品」「・SAO2」「・種子島→…」）。
        # 見出しにまだ連鎖が無く、次の行も矢印なし（＝この行の下に連鎖がぶら下がらない）なら、
        # この行は見出しではなく示唆ワード。全系の機種名そのものの行は見出しとして扱う
        single = (not bullet_is_chain and cur and not cur_has and not re.search(ARROW, l)
                  and len(l) <= 30 and '。' not in l and nxt and not re.search(ARROW, nxt)
                  and norm(l) not in results)
        if single or (bullet_is_chain and is_bullet and not re.search(ARROW, l) and len(l) <= 30):
            # 矢印なしの示唆ワード単独行（機種に直結）
            if cur:
                assoc.append({'machine': cur, 'matched': norm(cur) in results,
                              'keyword': l, 'chain': [l], 'raw': l0})
                cur_has = True
            continue
        if re.search(ARROW, l):
            # 行頭がいきなり矢印で始まる記事がある（「→2日連続パンチョ」など）。
            # 分解すると先頭が空になり1要素だけ残るので、単独の示唆ワードとして拾う。
            chain = [c.strip() for c in re.split(ARROW, l) if c.strip()]
            if not chain or len(l) > 200:
                continue
            if len(chain) < 2 and not re.match(r'^\s*' + ARROW, l):
                continue
            k = norm(cur) if cur else None
            rec = {'machine': cur, 'matched': bool(k and k in results),
                   'keyword': chain[0], 'chain': chain, 'raw': l}
            (assoc if cur else unknown).append(rec)
            if cur: cur_has = True
        elif len(l) <= 30 and '。' not in l:
            cur, cur_has = l, False
        elif '。' in l and len(l) > 30:
            cur, cur_has = None, False  # 解説文に入ったら区切る

    # 差枚実績を機種名で突き合わせて補完
    for a in assoc:
        r = results.get(norm(a['machine'])) if a['machine'] else None
        a['result'] = {k: r[k] for k in ('plus', 'total', 'avg')} if r else None

    flat = title + ' ' + ' '.join(lines)
    events = [n for n, pat in IRREGULAR if re.search(pat, flat)]

    return {'events': events, 'articleUrl': 'https://sloslo-blog.hatenablog.com/entry/' + ent.replace('-', '/', 3).replace('-', '/'),
            'articleDate': article_date, 'targetDate': DATE_OVERRIDE.get(ent, target), 'postDate': post_date,
            'tenchou': tenchou, 'tweetUrl': tweet_url, 'title': title.split(' - ')[0],
            'results': [results[k] for k in order], 'assoc': assoc, 'unassigned': unknown}



def add_manual(raw, store_dir):
    """data/manual_days.json の日（ブログに記事が無い日）を raw に足す。足した件数を返す。
       既にある日（articleUrl が同じ）は中身を置き換えるので、手で直したら次の実行で反映される"""
    import json as _j, os as _o
    p = _o.path.join(store_dir, 'data', 'manual_days.json')
    if not _o.path.exists(p): return 0
    n = 0
    for d in _j.load(open(p, encoding='utf-8')).get('days', []):
        url = 'manual:' + d['targetDate']
        res = {norm(r['machine']): r for r in d.get('results', [])}
        a = {'events': d.get('events', []), 'articleUrl': url, 'articleDate': d['targetDate'],
             'targetDate': d['targetDate'], 'postDate': d.get('postDate'),
             'tenchou': d.get('tenchou', ''), 'tweetUrl': d.get('tweetUrl'),
             'title': d.get('note', '手入力'), 'results': d.get('results', []),
             'assoc': [{'machine': m, 'matched': norm(m) in res, 'keyword': ch[0], 'chain': ch,
                        'raw': '→'.join(ch),
                        'result': ({k: res[norm(m)][k] for k in ('plus', 'total', 'avg')}
                                   if norm(m) in res else None)} for m, ch in d.get('assoc', [])],
             'unassigned': [], 'units': d.get('units', {}), 'manual': True}
        raw[:] = [x for x in raw if x['articleUrl'] != url] + [a]
        n += 1
    return n
