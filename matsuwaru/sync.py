# -*- coding: utf-8 -*-
"""毎朝の更新。raw.json を正本にして、未取得の記事だけを取得・追記する。
   異常時は終了コード1で落とす（GitHub Actions の失敗通知を出すため）。"""
import urllib.request, re, os, sys, json, time, subprocess
from datetime import date, timedelta, datetime, timezone
from lib import parse_html, add_manual

import sys, os, json as _json
import os as _os
_ROOT = _os.path.dirname(_os.path.abspath(__file__))
STORE = sys.argv[1] if len(sys.argv) > 1 else 'toho'
_cfg = [s for s in _json.load(open(_ROOT + '/stores.json', encoding='utf-8'))['stores'] if s['id'] == STORE]
if not _cfg: raise SystemExit('stores.json に店舗 "%s" がありません' % STORE)
CONF = _cfg[0]

# WordPress REST API から取る店舗は sync_wp.py が担当する。
# GitHub Actions は stores.json の全店舗を sync.py でまわすので、ここで振り分ける
if CONF.get('source') == 'wp':
    _r = subprocess.run([sys.executable, _os.path.join(_ROOT, 'sync_wp.py'), STORE])
    sys.exit(_r.returncode)

B = _os.path.join(_ROOT, STORE)
CACHE = _os.path.join(_ROOT, 'cache', STORE)
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) matsuwaru-checker/personal'}
SINCE = CONF['since']        # 示唆の癖が変わる区切り（stores.json）
BLOG = CONF['blogUrl'].rstrip('/')
MAX_GAP = 2                   # ブログは毎日更新。これ以上空いたら異常

def get(u, tries=3):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read().decode('utf-8', 'replace')
        except Exception as e:
            # 無い記事（404）は何度やっても無い。それ以外は少し待ってやり直す
            if i == tries - 1 or getattr(e, 'code', None) == 404: raise
            time.sleep(5 * (i + 1))

# 起きた問題は health.py（通知する側）へ渡す
PROBLEMS = []
def report():
    p = os.environ.get('MATSUWARU_REPORT')
    if not p: return
    d = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    d[STORE] = PROBLEMS
    json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False)

def die(msg):
    print('::error::' + msg); PROBLEMS.append(msg); report(); sys.exit(1)

raw = json.load(open(B + '/raw.json', encoding='utf-8')) if os.path.exists(B + '/raw.json') else []
have = {a['articleUrl'] for a in raw}

# --- 1) 記事URLを集める。サイトマップと新着フィードの両方を見る（片方の形が変わっても拾える） ---
urls, why = set(), []
try:
    idx = get(BLOG + '/sitemap.xml')
    maps = [m.replace('&amp;', '&') for m in re.findall(r'<loc>(.*?)</loc>', idx) if 'periodical' in m][:2]
    for m in maps:
        urls |= {u for u in re.findall(r'<loc>(.*?)</loc>', get(m)) if '/entry/' in u}
        time.sleep(0.5)
except Exception as e:
    why.append('サイトマップ: %s' % e)
try:
    urls |= set(re.findall(r'href="(%s/entry/[0-9/]+)"' % re.escape(BLOG), get(BLOG + '/feed')))
except Exception as e:
    why.append('新着フィード: %s' % e)
urls = sorted(u for u in urls if u.split('/entry/')[1][:10].replace('/', '-') >= SINCE)
if not urls:
    die('記事の一覧が取れなかった（ブログの停止か書式の変更）。%s' % ' / '.join(why))

# --- 2) 未取得の記事だけ取得して解析 ---
# 1記事の解析失敗（書式変更など）で以降の記事まで止まると、直ってもその1記事に
# 引っかかり続けて更新全体が長期間止まる（原因調査までサイトが古いまま）。
# 失敗した記事はスキップして残りは取り込み、最後にまとめて失敗として終了する
# （通知は出す。失敗した記事はhaveに入らないので、直せば次回取り込まれる）。
new = [u for u in urls if u not in have]
print('[%s] 既存 %d件 / 新着 %d件' % (STORE, len(raw), len(new)))

def fetch(u):
    ent = u.split('/entry/')[1].replace('/', '-')
    src = get(u)
    # 全再構築（parse.py）できるようキャッシュにも残す
    try:
        os.makedirs(CACHE, exist_ok=True)
        open(os.path.join(CACHE, ent + '.html'), 'w', encoding='utf-8').write(src)
    except Exception:
        pass
    return parse_html(src, ent)

def size(a):
    return (len(a['assoc']), len(a['results']), len(a.get('listed', [])))

added, errors = [], []
for u in new:
    try:
        a = fetch(u)
        if not a['assoc'] and len(a['listed']) < 2:
            raise ValueError('機種が1件も取れなかった（記事の書式が変わった可能性）')
    except Exception as e:
        print('::error::記事の解析に失敗 %s: %s' % (u, e))
        PROBLEMS.append('記事を読み取れませんでした: %s（%s）' % (u, e))
        errors.append(u)
        continue
    if not a['assoc']:
        # 結果の一覧は読めたので機種は載せる。示唆が欠けていることは知らせる
        PROBLEMS.append('示唆の解説が読み取れませんでした（機種だけ取り込み済み）: %s' % u)
    added.append(a); raw.append(a)
    print('  追加: %s  連想%d件 / 全系%d機種 / 一覧%d件' % (a['targetDate'], len(a['assoc']), len(a['results']), len(a['listed'])))
    time.sleep(1.0)

# 公開後に書き足し・訂正される記事があるので、直近2本は読み直す。
# 示唆が読めていない1週間以内の記事も、解析を直したら入るように読み直す
week_ago = (datetime.now(timezone(timedelta(hours=9))).date() - timedelta(days=7)).isoformat()
posted = sorted((a for a in raw if a['articleUrl'].startswith('http')), key=lambda a: a['articleUrl'])
again = [a for a in posted[-2:] if a not in added]
again += [a for a in posted[:-2] if not a['assoc'] and a['articleDate'] >= week_ago]
for old in again:
    try:
        a = fetch(old['articleUrl'])
    except Exception as e:
        print('  読み直せませんでした %s: %s' % (old['articleUrl'], e))
        continue
    # 減る向きの変化は取り込まない（ブログ側の一時的な不調で消さないため）
    if a != old and all(n >= o for n, o in zip(size(a), size(old))):
        raw[raw.index(old)] = a
        print('  読み直して更新: %s' % a['targetDate'])
    time.sleep(1.0)

# ブログに記事が無い日の手入力分（data/manual_days.json）
add_manual(raw, B)
raw.sort(key=lambda a: a['articleDate'])
json.dump(raw, open(B + '/raw.json', 'w'), ensure_ascii=False, indent=1)

# --- 3) 鮮度チェック：最新記事が古すぎたら異常 ---
latest = max(a['articleDate'] for a in raw)
y, m, d = map(int, latest.split('-'))
# 実行環境はUTCなので、日本時間の「今日」で比べる
# （9時JST＝0時UTCだと、UTCの日付が前日になり判定がずれるため）
today_jst = datetime.now(timezone(timedelta(hours=9))).date()
gap = (today_jst - date(y, m, d)).days
if gap > MAX_GAP:
    die('最新記事が%d日前(%s)。ブログの更新停止か取得失敗の可能性' % (gap, latest))

# --- 4) データ生成 → 名寄せ ---
for sc in ('build.py', 'finalize.py', 'lineup.py', 'events.py'):
    r = subprocess.run([sys.executable, os.path.join(_ROOT, sc), STORE], capture_output=True, text=True)
    if r.returncode:
        print(r.stdout); print(r.stderr)
        if sc == 'lineup.py':
            # 設置機種ページが落ちていても、その日の記録は前回の設置機種で反映する
            PROBLEMS.append('設置機種ページを読み取れませんでした（前回の内容を使っています）')
            continue
        die('%s が失敗: %s' % (sc, (r.stderr.strip().split('\n') or [''])[-1]))
    print(r.stdout.strip().split('\n')[-1])
print('OK  最新記事: %s (%d日前)' % (latest, gap))
report()

# 解析に失敗した記事があれば、取り込めた分はコミットさせつつ最後に失敗扱いにする
# （GitHub Actions の失敗通知を出すため。直せば次回そのURLだけ取り込まれる）
if errors:
    print('::error::%d件の記事で解析に失敗（上のエラーを参照）。取り込めた分は反映済み' % len(errors))
    sys.exit(1)
