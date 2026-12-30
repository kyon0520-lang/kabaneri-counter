# -*- coding: utf-8 -*-
import json, re, csv, collections, unicodedata
from datetime import date
import sys, os, json as _json
import os as _os
_ROOT = _os.path.dirname(_os.path.abspath(__file__))
STORE = sys.argv[1] if len(sys.argv) > 1 else 'toho'
sys.path.insert(0, _ROOT)
from names import load_decisions
_cfg = [s for s in _json.load(open(_ROOT + '/stores.json', encoding='utf-8'))['stores'] if s['id'] == STORE]
if not _cfg: raise SystemExit('stores.json に店舗 "%s" がありません' % STORE)
CONF = _cfg[0]
B = _os.path.join(_ROOT, STORE)
CACHE = _os.path.join(_ROOT, 'cache', STORE)
raw=json.load(open(B+'/raw.json')); recs=json.load(open(B+'/data/records.json'))  # build.py の出力（名寄せ前）
dec=json.load(open(B+'/data/decisions.json'))
cnt=collections.Counter(r['machine'] for r in recs)

def clean(s):
    # 【1台稼働停止】のような但し書きも落とす（結果欄に付くことがある）
    s=unicodedata.normalize('NFKC',s); s=re.sub(r'[（(].*?[）)]|【.*?】|※.*$','',s)
    for a,b in [('Ⅴ','V'),('Ⅲ','III'),('Ⅱ','II'),('Ⅵ','VI')]: s=s.replace(a,b)
    return re.sub(r'[！!、,\s　]+$','',s).strip()
def d2(s):
    y,m,dd=map(int,s.split('-')); return date(y,m,dd)

NON=re.compile(r'末尾|設置機種|減台|増台|バラエティ|にまつわる|記念|誕生日|周年|年目|日目|全系\d|画像の|回想|担当責任者|背景|山佐の日')
# 管理画面で決めた結果。same＝この記録と同じ機種、notmachine＝機種ではない
DECIDED = load_decisions(B)
NOT_MACHINE = {x['name'] for x in DECIDED if x['action'] == 'notmachine'}
DUP={'カバネリ海門決戦、Sカバネリ':['カバネリ海門','Sカバネリ'],
     'アイム・東リベ':['アイム','東リベ'],
     'キンハナ、ドラハナ、スタハナ、ニューキンハナ':['キンハナ','ドラハナ','スタハナ','ニューキンハナ'],
     'このすばシリーズ':['Sこのすば','Aこのすば'],
     # ここから下は kabuki の連想見出しで複数機種が並記されているもの
     'ﾈｵｱｲﾑｼﾞｬｸﾞﾗｰEX＆ｳﾙﾄﾗﾐﾗｸﾙｼﾞｬｸﾞﾗｰ':['ネオアイム','ウルトラミラジャグ'],
     '北斗の拳・カバネリ・このすば':['スマスロ北斗の拳','カバネリ','このすば'],
     'かぐや様・Lゴッドイーター・からくりサーカス':['かぐや様','ゴッドイーター','からくりサーカス'],
     'ﾆｭｰｷﾝｸﾞﾊﾅﾊﾅ・ｷﾝｸﾞﾊﾅﾊﾅ-30':['ニューキングハナハナ','キンハナ'],
     '異世界カルテット・このすば':['異世界かるてっと','このすば'],
     'ヴヴヴ・ヴヴヴ2':['初代ヴァルヴレイヴ','ヴァルヴレイヴ2'],
     'ゴッドイーター、SBJ':['ゴッドイーター','SBJ']}
# 私の判断で寄せた分（ユーザー確認済み）
AUTO=[['マイジャグV','マイジャグ','マイジャグⅤ','マイジャグラーV'],
      ['ファンキー2','ファンキージャグラー','ファンキージャグラー2','ファンキー２'],
      ['ウルミラ','ウルミラジャグラー','ウルトラミラクルジャグラー','ウルトラミラクル','ミラクル'],
      ['戦国乙女4','戦国乙女','乙女','乙女4'],['炎炎2','L炎炎2'],
      ['七つ魔','七つ魔剣','七つま','ななつま'],['いせかる','いせかるBT','異世界かるてっと'],
      ['アイム','Sアイム','アイムジャグラー','アイムEX'],['ネオアイム','ネオアイムEX','ネオアイムジャグラーEX','Sネオアイム'],
      ['かぐや様','かぐや'],['超電磁砲2','超電磁砲'],['ヨルムンガンド','スマスロヨルムンガンド'],
      ['銀河英雄伝説','銀河英雄伝'],['DMC5','DMC','デビルメイクライ','デビルメイクライ5'],
      ['ミスタージャグラー','ミスター'],['ハッピー','ハッピーVⅢ','ハッピージャグラー'],
      ['からくり','からくりサーカス'],['北斗','スマスロ北斗'],['北斗転生2','北斗転生'],
      ['グランベルム','回胴式遊技機 グランベルム'],['ToLOVEる','ToLOVEるトランス'],
      ['モンハンライズ','モンハン'],['アバサー','Sアバサー'],['鏡','スマスロ鏡','L鏡'],['喰霊零','喰霊'],
      ['アレックス','アレックスBT'],['ゴージャグ3','ゴージャグ'],['サンダーV','サンダー'],
      ['Lハナビ','スマスロハナビ'],['モンキーV','モンキーⅤ'],['シェイク','シェイクBT'],
      ['不二子','不二子BT'],['新鬼武者3','L新鬼武者3','新鬼3'],['番長ZERO','番長ゼロ','番長ＺＥＲＯ'],
      ['番長4','L押忍!番長4','押忍!番長4'],
      ['化物語','L化物語','化物語（池袋店合同）'],['バンドリ','バンドリ！'],
      ['リオエース2','リオエース'],['Lディスク','ディスク2'],['ひぐらし','ひぐらし祭2'],
      ['ヴヴヴ'],['ヴヴヴ2'],['戦国乙女5'],['L炎炎'],['SAOⅡ'],['ギアスC.C.','ギアスCC','ギアス','コードギアス'],
      ['アニマルドッチ','アニマルスロットドッチ','ドッチ'],
      ['バイオRE:2','バイオRE2'],['東リベ','東リべ'],['スタハナ','スターハナハナ'],
      ['絆2天膳','バジ絆2天膳','天膳'],['ジャグラーガールズ','ジャグガ','ガールズ'],
      ['沖ドキゴージャス','沖ドキ！ゴージャス'],['レビュースタァ','レヴュスタァ'],
      ['マギレコ','スマスロ マギアレコード 魔法少女まどか☆マギカ外伝'],['キンハナ','Sキンハナ','キングハナハナ‐30'],
      ['ニューキンハナ','Lキンハナ'],['エウレカ','エウレカA','Sエウレカ','エウレカセブン'],
      ['いざ番長','いざ番'],['リゼロ2','リゼロ','リゼロ2nd','Re:ゼロ'],
      ['Sこのすば','このすば'],['Sカバネリ','カバネリ','Sカバネリ（※1台稼働停止）'],
      ['カバネリ海門','Lカバネリ','カバネリ海門決戦'],
      # ここから下は結果欄にしか出てこない表記。連想の見出しに出ないので、
      # 書いておかないと機種として拾えず、その日の全系から抜け落ちる
      ['レビュースタァ','レヴュスタ','レヴュースタァライト'],
      ['ウルミラ','ミラクルジャグラー'],
      ['ハッピー','ハッピージャグラーVⅢ','ハッピージャグラーVIII'],
      ['ミスタージャグラー','ミスジャグ'],
      ['バイオRE:2','バイオRE'],
      ['サンダーV','サンダーBT'],
      ['ドラハナ','ドラゴンハナハナ～閃光～ 30','ドラゴンハナハナ'],
      ['ゴッドイーター','スマスロ ゴッドイーター リザレクション'],
      ['いざ番長','いざ！番長'],
      ['ヴヴヴ2','Lパチスロ 革命機ヴァルヴレイヴ2'],
      ['カバネリ海門','スマスロ 甲鉄城のカバネリ 海門決戦'],
      ['からくり','パチスロ からくりサーカス'],
      ['カイジ','回胴黙示録カイジ 狂宴'],
      ['アズレン','アズールレーン']]

canon={}
for g in AUTO:
    for m in g:
        # 見出しに出ていない表記でも登録しておく（結果欄にしか出ない表記があり、
        # そこから台数を引くときに名寄せが効かないため）
        canon[m]=g[0]
for m,c in dec.get('merge',{}).items():      # ユーザー決定を最優先で上書き
    canon[m]=c
for x in DECIDED:
    if x['action'] == 'same': canon[x['name']] = x['target']
for m in cnt:
    if m in DUP or NON.search(m): continue
    canon.setdefault(m, clean(m) if clean(m) in cnt else m)

# 名寄せの連鎖を解決する（A→B→C のように多段になっている場合、最終形まで辿る）
for m in list(canon):
    cur, seen = canon[m], {m}
    while cur in canon and canon[cur] != cur and cur not in seen:
        seen.add(cur); cur = canon[cur]
    canon[m] = cur

out=[]
for r in recs:
    m=r['machine']
    if m in DUP:
        for t in DUP[m]:
            x=dict(r); x['machine']=canon.get(t,t); x['category']='機種'; x['note']='並記見出しを分割'; out.append(x)
        continue
    x=dict(r)
    if NON.search(m) or m in NOT_MACHINE or canon.get(m, m) in NOT_MACHINE:
        # 機種以外の見出しにも名寄せを適用する（全角/半角の揺れなど）
        x['category']='末尾・設置・記念日など'; x['machine']=canon.get(m, clean(m) if clean(m) in cnt else m)
    else:
        x['category']='機種'; x['machine']=canon.get(m,m)
    out.append(x)

# 結果欄には載っているが、その日は連想（示唆の文章）が一度も無い機種がいる
# （他の機種の話しかしていない日など）。events.py の全系集計は結果欄も見るので
# 拾えているが、ここ（検索用データ）は連想からしか作っていなかったため、
# そういう機種はその日の実績として検索に一切出てこなかった
# （例: ゾロ目の日ミリオンゴッドが検索に出ない）。
# 示唆の文章が無いので、入口の語（chain）は機種名そのものにする。
_sum = re.compile(r'総差枚|勝率')
_col = re.compile(r'[（(](青|赤|黄|緑|紫|ピンク|白|黒|オレンジ|水色)[）)]')
# その日の全系ではないと分かっている組み合わせ（イレギュラーな記載など）
_rxp = B + '/data/result_exclude.json'
_resultExclude = set()
if os.path.exists(_rxp):
    _resultExclude = {tuple(x) for x in json.load(open(_rxp, encoding='utf-8')).get('exclude', [])}
_have = {(r['targetDate'], r['machine']) for r in out if r['category'] == '機種'}
_resultOnly = 0
for a in raw:
    t = a.get('targetDate')
    if not t: continue
    for r in a.get('results', ()):
        m = r['machine']
        if _sum.search(m) or _col.search(m): continue
        c = canon.get(m) or canon.get(clean(m)) or clean(m)
        if not c or NON.search(c) or c in DUP or c in NOT_MACHINE or (t, c) in _have or (t, c) in _resultExclude: continue
        _have.add((t, c)); _resultOnly += 1
        out.append({'targetDate': t, 'postDate': a['postDate'], 'machine': c,
                     'category': '機種', 'keyword': c, 'chain': [c],
                     'result': {k: v for k, v in r.items() if k != 'machine'},
                     'articleUrl': a['articleUrl'], 'tweetUrl': a['tweetUrl']})
if _resultOnly: print('結果欄のみ（連想なし）で拾った機種: %d件' % _resultOnly)

# 記事の「全系の一覧」にだけある機種。示唆の解説が無い・書き方が崩れた日でも落とさない。
# 知っている機種名だけを足し、知らない名前は確認待ちに回す（勝手に機種を作らない）
_known = {r['machine'] for r in out if r['category'] == '機種'} | set(canon.values())
_listedAdd, _unknown = [], {}
LIST_FROM = '2026-09-01'    # これより前の日は、過去の集計を変えないために一覧を使わない
for a in raw:
    t = a.get('targetDate')
    if not t or t < LIST_FROM: continue
    ok, ng = [], []
    for m in a.get('listed', ()):
        if _sum.search(m) or _col.search(m) or m in DUP: continue
        c = canon.get(m) or canon.get(clean(m)) or clean(m)
        if not c or NON.search(c) or NON.search(m) or c in NOT_MACHINE or m in NOT_MACHINE: continue
        if re.search(r'シリーズ|機種|(.)\1{3}', m): continue     # まとめた呼び方・意味のない連打
        (ok if c in _known else ng).append((m, c))
    for m, c in ok:
        if (t, c) in _have or (t, c) in _resultExclude: continue
        _have.add((t, c)); _listedAdd.append([t, c])
        out.append({'targetDate': t, 'postDate': a['postDate'], 'machine': c,
                    'category': '機種', 'keyword': c, 'chain': [c], 'result': None,
                    'articleUrl': a['articleUrl'], 'tweetUrl': a['tweetUrl']})
    # 知っている機種と並んでいる、文章らしくない短い言葉だけを「知らない機種名かもしれない」とする
    if ok:
        for m, c in ng:
            if len(m) <= 20 and not re.search(r'[！!wｗ。…」]$|^[「【]', m):
                _unknown.setdefault(c, []).append(t)
json.dump({'add': _listedAdd, 'unknown': _unknown}, open(B + '/data/listed.json', 'w'),
          ensure_ascii=False, indent=1)
if _listedAdd: print('全系の一覧だけで拾った機種: %d件' % len(_listedAdd))

# 確定した名寄せ表を書き出す。events.py など他の集計が同じ基準を使えるようにするため
json.dump(canon, open(B + '/data/canon.json', 'w'), ensure_ascii=False, indent=1)

# --- 手動修正の適用（data/corrections.json） ---
_cpath = B + '/data/corrections.json'
if os.path.exists(_cpath):
    _corr = json.load(open(_cpath, encoding='utf-8')).get('records', [])
    _applied = 0
    for c in _corr:
        m, st = c['match'], c['set']
        for r in out:
            if r['targetDate'] == m['date'] and '→'.join(r['chain']) == m['raw']:
                if 'machine' in st: r['machine'] = st['machine']
                if 'chain' in st: r['chain'] = st['chain']
                if 'category' in st: r['category'] = st['category']
                if 'kind' in st: r['kind'] = st['kind']
                r['corrected'] = c.get('note', '')
                _applied += 1
    _miss = len(_corr) - _applied
    print('手動修正: %d件を適用%s' % (_applied, '（%d件は対象が見つからず未適用）' % _miss if _miss else ''))

for i,x in enumerate(out): x['id']='%s-%03d'%(x['targetDate'],i)

json.dump(out,open(B+'/data/matsuwaru.json','w'),ensure_ascii=False,indent=1)
with open(B+'/data/matsuwaru.csv','w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f); w.writerow(['対象日','ポスト日','区分','機種','示唆ワード','連想経路','プラス台数','設置台数','平均差枚','記事URL','ポストURL'])
    for r in sorted(out,key=lambda x:(x['targetDate'],x['machine'])):
        res=r.get('result') or {}
        w.writerow([r['targetDate'],r['postDate'],r['category'],r['machine'],r['keyword'],'→'.join(r['chain']),
                    res.get('plus',''),res.get('total',''),res.get('avg',''),r['articleUrl'],r['tweetUrl'] or ''])
mm=[r for r in out if r['category']=='機種']
print('レコード %d件（うち機種 %d件 / その他示唆 %d件）'%(len(out),len(mm),len(out)-len(mm)))
print('機種数: %d種（見出し231種から名寄せ）'%len(set(r['machine'] for r in mm)))
print('示唆ワード ユニーク: %d語'%len(set(r['keyword'] for r in mm)))
top=collections.Counter(r['machine'] for r in mm).most_common(8)
print('件数上位:', ', '.join('%s(%d)'%(m,c) for m,c in top))

# 機種と判定した名前の一覧。events.py が同じ基準で絞れるようにする。
# 結果欄にしか出ない機種も、上ですでに out に足してあるのでここに含まれる。
_names = {r['machine'] for r in out if r['category'] == '機種'}
json.dump(sorted(_names), open(B + '/data/machines.json', 'w'), ensure_ascii=False, indent=1)

# --- 検索用の軽量インデックス（ページが読むのはこれ） ---
arts, ai = [], {}
for r in sorted(out, key=lambda x: x['targetDate']):
    k = r['articleUrl']
    if k not in ai:
        ai[k] = len(arts); arts.append([r['targetDate'], k, r['tweetUrl'] or ''])
mi, mnames = {}, []
for r in out:
    if r['machine'] not in mi:
        mi[r['machine']] = len(mnames); mnames.append(r['machine'])
def _n(x): return re.sub(r'[\s\u3000]+','',unicodedata.normalize('NFKC',x or '')).lower()
_alias = {_n(k): v for k, v in canon.items()}
# 示唆の出どころで分類（0=本文のことば 1=画像 2=日付・記念日 3=投稿時刻 4=来店・イベント）
_KIND = [
    (3, r'\d{1,2}[:：]\d{2}|\d+分(投稿|ポスト)|投稿時間|ポスト時間|分投稿|分ポスト'),
    (2, r'^\d{1,2}/\d{1,2}|^\d{1,2}月\d{1,2}日|の日$|記念日|誕生日|キャラ誕|BD$|周年|の記念'),
    (4, r'来店|感謝祭|ファン感|イベント|取材'),
    (1, r'（画像）|\(画像\)|画像|写真|枚目'),
]
def kind(rec):
    if 'kind' in rec: return rec['kind']      # corrections.json による上書き
    head = rec['chain'][0] if rec['chain'] else ''
    for k, p in _KIND:
        if re.search(p, head): return k
    return 0

rows, trimmed = [], 0
for r in out:
    res = r.get('result') or {}
    ch = list(r['chain'])
    # 連想の終点が機種名そのもの（旧表記含む）なら、表示側で機種名を足すので落とす
    while len(ch) > 1 and (_n(ch[-1]) == _n(r['machine']) or _alias.get(_n(ch[-1])) == r['machine']):
        ch.pop(); trimmed += 1
    rows.append([ai[r['articleUrl']], mi[r['machine']], ch,
                 res.get('plus'), res.get('total'), res.get('avg'),
                 0 if r['category'] == '機種' else 1,
                 kind(r)])
# 機種名の読み・別名（検索用）
_rd = {}
_rpath = B + '/data/readings.json'
if os.path.exists(_rpath):
    _rd = json.load(open(_rpath, encoding='utf-8')).get('readings', {})
    _unknown = [m for m in _rd if m not in mi]
    if _unknown: print('  読みの対象が見つからない機種: ' + ', '.join(_unknown))
readings = [_rd.get(m, []) for m in mnames]

# 連想の言葉と機種名に、検索用のひらがな読みを付ける（「人参」を「にんじん」でも引くため）。
# 表示は元の言葉のまま。読みが違うときは readings.json の「語の読み」に書けばそちらが勝つ
sys.path.insert(0, _ROOT)
import kana
_manual = json.load(open(_rpath, encoding='utf-8')).get('語の読み', {}) if os.path.exists(_rpath) else {}
treads = kana.build(B, sorted({t for r in rows for t in r[2]} | set(mnames)), _manual)

idx = {'generated': __import__('datetime').date.today().isoformat(),
       'machines': mnames, 'readings': readings, 'treads': treads,
       'articles': arts, 'recs': rows}
json.dump(idx, open(B + '/data/index.json', 'w'), ensure_ascii=False, separators=(',', ':'))
import collections as _c
_kc = _c.Counter(r[7] for r in rows)
_kn = {0:'本文', 1:'画像', 2:'日付・記念日', 3:'投稿時刻', 4:'来店・イベント'}
print('検索インデックス: %d件 / %.0fKB（終点の重複を%d件整理）' % (len(rows), os.path.getsize(B + '/data/index.json')/1024, trimmed))
print('  内訳: ' + ' / '.join('%s%d' % (_kn[k], _kc[k]) for k in sorted(_kc)))
