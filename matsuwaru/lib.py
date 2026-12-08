# -*- coding: utf-8 -*-
"""記事HTMLの解析（parse.py / sync.py から共用）"""
import re, html, os, unicodedata, json
from datetime import date, timedelta

# ブログ側の日付の書き間違いを直す（記事ID → 正しい対象日）。date_overrides.json に手で書く
_ovp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'date_overrides.json')
DATE_OVERRIDE = {k: v for k, v in json.load(open(_ovp, encoding='utf-8')).items()
                 if not k.startswith('_')} if os.path.exists(_ovp) else {}

# 埋め込みポストの始まりと終わりの目印。本文の行にこれを挟んでおき、
# 「店長ポストより前（結果の一覧）」と「後ろ（示唆の解説）」を分ける手がかりにする
TW_START, TW_END = '\x00TWSTART', '\x00TWEND'

def _body(s):
    m = re.search(r'<div class="entry-content[^"]*">(.*?)</div>\s*<(?:footer|div class="entry-footer)', s, re.S)
    if m: return m.group(1)
    # ブログのひな型が変わって終わりの形が違うとき。本文の始まりから記事の終わりまでを読む
    m = re.search(r'<div[^>]*class="[^"]*entry-content[^"]*"[^>]*>(.*?)(?=<footer|</article>|<div[^>]*class="[^"]*entry-footer)', s, re.S)
    return m.group(1) if m else ''

def parts(s):
    """(タイトル, ポストURL, 本文の行, 埋め込みポストの始まりの行番号, 終わりの行番号)"""
    b = _body(s)
    tw = re.findall(r'https://(?:twitter|x)\.com/[A-Za-z0-9_]+/status/\d+', b)
    b = re.sub(r'<script.*?</script>', '', b, flags=re.S)
    b = re.sub(r'<blockquote[^>]*twitter-(?:tweet|video)[^>]*>(.*?)</blockquote>',
               lambda m: '\n' + TW_START + '\n' + m.group(1) + '\n' + TW_END + '\n', b, flags=re.S)
    b = re.sub(r'<br\s*/?>', '\n', b)
    b = re.sub(r'</(p|div|li|h\d|tr|table|blockquote)>', '\n', b)
    b = html.unescape(re.sub(r'<[^>]+>', '', b))
    b = re.sub(r'[ \t　]+', ' ', b)
    lines, start, end = [], None, None
    for l in b.split('\n'):
        l = l.strip()
        if l == TW_START:
            if start is None: start = len(lines)
        elif l == TW_END:
            if end is None: end = len(lines)
        else:
            lines.append(l)
    title = re.search(r'<title>(.*?)</title>', s, re.S)
    return (title.group(1) if title else ''), (tw[0] if tw else None), lines, start, end

def totext(s):
    return parts(s)[:3]

# 不定期イベントの検出。記事タイトルと本文から拾う
IRREGULAR = [
    ('あかまる取材', r'あかまる取材|あかまる来店|アカマル取材'),
    ('ダンち',      r'ダンち|ダンチ'),
    ('エグち',      r'エグち|エグチ'),
    ('やばたにえん', r'やばたにえん'),
    ('東京大戦',    r'東京大戦'),
]

ARROW = '(?:[→➡👉⇒⇨➔➜➞⟶⇢]|->|=>)'
DAIS  = re.compile(r'^([+\-]?\d+)/(\d+)台')
AVG   = re.compile(r'平均\s*([+\-]?[\d,]+)\s*枚')

def norm(s):
    s = unicodedata.normalize('NFKC', s)
    return re.sub(r'[\s　]+', '', s)

_MONTHS = {m: i + 1 for i, m in enumerate(
    ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'])}

# 埋め込みポストの署名行「— 名前 (@id) 日付」。日付の書き方は X 側の都合で変わる
SIGNATURE = re.compile(r'^[—―\-–]\s*(.+?)\s*\((@\w+)\)\s*(.*)$')

def sig_date(rest, near):
    """署名行の日付を YYYY-MM-DD にする。読めなければ None。near は年が無いときに補う日付"""
    r = unicodedata.normalize('NFKC', rest)
    y = mo = d = None
    m = re.search(r'(\d{4})\s*[年/.\-]\s*(\d{1,2})\s*[月/.\-]\s*(\d{1,2})', r)
    if m:
        y, mo, d = map(int, m.groups())
    if mo is None:
        m = re.search(r'\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?!\d)(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?', r)   # December 6, 2026 / Dec 6
        if m and m.group(1)[:3].lower() in _MONTHS:
            mo, d, y = _MONTHS[m.group(1)[:3].lower()], int(m.group(2)), int(m.group(3) or near[:4])
    if mo is None:
        m = re.search(r'\b(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})', r)                          # 6 December 2026
        if m and m.group(2)[:3].lower() in _MONTHS:
            d, mo, y = int(m.group(1)), _MONTHS[m.group(2)[:3].lower()], int(m.group(3))
    if mo is None:
        m = re.search(r'(\d{1,2})月(\d{1,2})日', r)
        if m: mo, d, y = int(m.group(1)), int(m.group(2)), int(near[:4])
    try:
        return date(y, mo, d).isoformat() if mo else None
    except (ValueError, TypeError):
        return None

def target_date(title, article_date, post_date):
    """全台系が行われた日。ふだんはタイトルの「N月N日」。記事は翌朝に出るので、
       タイトルが読めない・書き間違いのときは「記事の前日」を使う"""
    art = date(*map(int, article_date.split('-')))
    prev = (art - timedelta(days=1)).isoformat()
    next_of_post = (date(*map(int, post_date.split('-'))) + timedelta(days=1)).isoformat() if post_date else None
    m = re.search(r'(\d{1,2})\s*[月/]\s*(\d{1,2})', unicodedata.normalize('NFKC', title))
    got = None
    if m:
        mo, d = int(m.group(1)), int(m.group(2))
        try:
            got = date(art.year - 1 if (mo == 12 and art.month == 1) else art.year, mo, d).isoformat()
        except ValueError:
            got = None
    if got is None: return prev
    # タイトルだけが食い違い、ポストの翌日と記事の前日が一致しているなら、タイトルの書き間違い
    if got != prev and next_of_post == prev: return prev
    return got

# 結果の一覧（店長ポストより前にある機種名の並び）。ここは「その日の全系」そのものなので、
# 示唆の解説が無い機種や、解説の書き方が崩れた日でも、機種を取りこぼさないための2つ目の出どころにする
_LIST_NG = re.compile(r'台|枚|末尾|番台|ポスト|こちら|総差|勝率|全系|ここから|[→➡👉⇒▶↓？?]')
_COLOR = re.compile(r'[（(](青|赤|黄|緑|紫|ピンク|白|黒|オレンジ|水色)[）)]')
_MINUS = re.compile(r'^(?:差枚)?[▶︎️\s]*[-−－]\s*[\d,]+\s*枚')
# 一覧の形をしていても「おすすめの紹介」で、結果ではない並び（④のつく日のポスターの4機種など）
_INTRO = re.compile(r'上記は.*(定番|おすすめ|狙)|ポスターが示唆')

def listed_names(head):
    out = []
    rows = [l for l in head if l]
    skip = set()
    for i, l in enumerate(rows):
        if not _INTRO.search(l): continue
        step = -1 if l.startswith('上記') else 1       # 「上記は」は前の並び、それ以外は後ろの並び
        j = i + step
        while 0 <= j < len(rows) and '。' not in rows[j]:
            skip.add(j); j += step
    for i, l in enumerate(rows):
        if i in skip: continue
        s = re.sub(r'^[・･]\s*', '', l).strip()
        if (not s or len(s) > 40 or '。' in s or _LIST_NG.search(s) or _COLOR.search(s)
                or not re.search(r'[0-9A-Za-zぁ-んァ-ヶ一-龠ｦ-ﾟ]', s)):
            continue
        if i + 1 < len(rows) and _MINUS.match(rows[i + 1]):   # 1台の機種がマイナスで終わった行は全系に数えない
            continue
        for p in re.split(r'[、,]', s):
            p = p.strip()
            if p and p not in out: out.append(p)
    return out


def parse_html(src, ent):
    """src=記事HTML, ent='YYYY-MM-DD-HHMMSS'"""
    title, tweet_url, lines, tw_start, tw_end = parts(src)
    article_date = '-'.join(ent.split('-')[:3])

    # 店長ポストの投稿者・投稿日（引用の署名行）。日付が読めない書き方でも、署名行の位置は使う
    tenchou, post_date, sig_i = None, None, None
    for i, l in enumerate(lines):
        mm = SIGNATURE.match(l)
        if mm:
            tenchou, post_date, sig_i = mm.group(2), sig_date(mm.group(3), article_date), i
            break
    # 署名行が無い（埋め込みの形が変わった）ときは、埋め込みの終わり → 画像リンクの行 の順で区切る
    if sig_i is None and tw_end:
        sig_i = tw_end - 1
    if sig_i is None:
        sig_i = next((i for i, l in enumerate(lines) if 'pic.twitter.com/' in l or 'pic.x.com/' in l), None)
    target = target_date(title.split(' - ')[0], article_date, post_date)

    before = tw_start if tw_start is not None else sig_i
    listed = listed_names(lines[:before]) if before else []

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
    _listed = {norm(x) for x in listed}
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
        # 一覧に載っている機種の見出しの直後に、一覧に無い単独の言葉が来たら示唆ワード
        # （10/16「・見える子 → ・視界 → ・カレー→…」。「視界」が機種の見出しになり、見える子が抜けていた）
        if not single and not bullet_is_chain and cur and not cur_has and not re.search(ARROW, l):
            single = (norm(cur) in _listed and norm(l) not in _listed and norm(l) not in results
                      and len(l) <= 30 and '。' not in l and nxt != '')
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
            'results': [results[k] for k in order], 'assoc': assoc, 'unassigned': unknown,
            'listed': listed}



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
