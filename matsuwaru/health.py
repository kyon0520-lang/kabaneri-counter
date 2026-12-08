# -*- coding: utf-8 -*-
"""取り込みの結果を点検して、問題と確認待ちを status/matsuwaru.json にまとめる。
   このファイルは会員でなくても読める場所に置き、見張り（Cloudflare Worker）が本番のものを確かめる。
   --notify を付けると、GitHub の Issue で持ち主に知らせる（GitHub からメールが届く）。"""
import json, os, sys, hashlib, statistics, subprocess
from datetime import datetime, timezone, timedelta, date

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, '..', 'status', 'matsuwaru.json')
ADMIN_URL = 'https://minnanoslot.com/admin/matsuwaru'
LABEL = 'matsuwaru-alert'
OWNER = os.environ.get('GITHUB_REPOSITORY_OWNER', '')
LATE_HOUR = 13        # この時刻（日本時間）を過ぎて今日の記事が入っていなければ知らせる


def check_store(sid, now, sync_problems):
    B = os.path.join(ROOT, sid)
    load = lambda p: json.load(open(os.path.join(B, p), encoding='utf-8'))
    raw = load('raw.json')
    ev = load('data/events.json')
    posted = sorted((a for a in raw if a.get('targetDate')), key=lambda a: a['targetDate'])
    latest = posted[-1]
    problems = list(sync_problems)

    today = now.date()
    last_article = max(a['articleDate'] for a in raw)
    behind = (today - date.fromisoformat(last_article)).days
    if behind >= 2 or (behind == 1 and now.hour >= LATE_HOUR):
        problems.append('今日の記事がまだ取り込めていません（最後は %s の記事）' % last_article)

    # その日の全系の機種数。ふだんより極端に少ない日は、読み落としを疑う
    counts = {r[0]: len(r[1]) for r in ev['thisMonth']['byDate']}
    def heads(a):
        return len({x['machine'] for x in a['assoc'] if x.get('machine')})
    usual = statistics.median(heads(a) for a in posted[-15:-1])
    got = counts.get(latest['targetDate'], heads(latest))
    if got == 0 or heads(latest) == 0:
        problems.append('%s の記事はあるのに、取り込めた内容が0件です' % latest['targetDate'])
    elif got < max(2, usual / 3):
        problems.append('%s の機種が %d件しかありません（ふだんは%d件前後）。記事を確認してください'
                        % (latest['targetDate'], got, usual))

    lu = ev['thisMonth'].get('lineup') or {}
    if lu and (today - date.fromisoformat(lu['fetched'])).days > 9:
        problems.append('設置機種が %s から更新できていません' % lu['fetched'])

    mp = os.path.join(B, 'data', 'matching.json')
    pending = load('data/matching.json')['pending'] if os.path.exists(mp) else []
    # 画面が読むデータの指紋。本番がこれと違えば、デプロイがまだ（deploy.sh が確かめる）
    h = hashlib.sha1()
    for f in ('data/events.json', 'data/index.json'):
        h.update(open(os.path.join(B, f), 'rb').read())
    return {'latestArticle': last_article, 'latestDay': latest['targetDate'], 'machines': got,
            'data': h.hexdigest()[:12], 'problems': problems, 'sync': sync_problems,
            'pending': [{'name': p['name'], 'date': p['dates'][0] if p['dates'] else None,
                         'candidates': [c['label'] for c in p['candidates']]} for p in pending]}


def build(now, report, failed, deploy_failed=False):
    # 取り込みをしない回（19時・管理画面からの作り直し）は、前回の取り込みの問題を引き継ぐ
    try:
        prev = json.load(open(OUT, encoding='utf-8'))['stores']
    except Exception:
        prev = {}
    for sid, v in prev.items():
        report.setdefault(sid, v.get('sync', []))
    stores = json.load(open(os.path.join(ROOT, 'stores.json'), encoding='utf-8'))['stores']
    out = {}
    for s in stores:
        if s.get('paused'): continue
        try:
            out[s['id']] = check_store(s['id'], now, report.get(s['id'], []))
        except Exception as e:
            out[s['id']] = {'problems': report.get(s['id'], []) + ['点検に失敗しました: %s' % e], 'pending': []}
    run = []
    if deploy_failed:
        run.append('本番への反映（デプロイ）に失敗しました。次の回でもう一度出します')
    elif failed and not any(v['problems'] for v in out.values()):
        run.append('更新の処理が途中で失敗しました')
    if run:
        out['_run'] = {'problems': run, 'pending': []}
    return out


def message(stores):
    lines = []
    for sid, v in stores.items():
        if v['problems']:
            lines.append('### 取り込みの問題（%s）' % sid)
            lines += ['- ' + p for p in v['problems']]
        if v['pending']:
            lines.append('### 機種名の確認待ち（%s）' % sid)
            lines += ['- **%s**（%s）　候補: %s' % (p['name'], p['date'], '、'.join(p['candidates']) or 'なし')
                      for p in v['pending']]
            lines.append('\n[ここを開いて決める](%s)' % ADMIN_URL)
    return '\n'.join(lines)


def signature(stores):
    # 同じ内容を1日に何度も知らせない。内容が変わったときだけ知らせる
    key = [[sid, v['problems'], [p['name'] for p in v['pending']]] for sid, v in sorted(stores.items())]
    return hashlib.sha1(json.dumps(key, ensure_ascii=False).encode()).hexdigest()[:12]


def gh(*args):
    return subprocess.run(['gh'] + list(args), capture_output=True, text=True, check=True).stdout


def notify(stores, run_url):
    body = message(stores)
    subprocess.run(['gh', 'label', 'create', LABEL, '--color', 'd93f0b', '--force'], capture_output=True)
    open_ = json.loads(gh('issue', 'list', '--label', LABEL, '--state', 'open', '--json', 'number,body', '--limit', '1'))
    if not body:
        if open_:
            gh('issue', 'close', str(open_[0]['number']), '--comment', '解決しました。確認待ちも問題もありません。')
        return
    mark = '<!-- sig:%s -->' % signature(stores)
    text = '%s%s\n\n%s\n%s' % ('@%s\n\n' % OWNER if OWNER else '', body, '実行の記録: ' + run_url if run_url else '', mark)
    if not open_:
        gh('issue', 'create', '--label', LABEL, '--title', 'まつわる: 確認してください', '--body', text)
    elif mark not in open_[0]['body']:
        n = str(open_[0]['number'])
        gh('issue', 'comment', n, '--body', text)
        gh('issue', 'edit', n, '--body', text)


def main():
    now = datetime.now(timezone(timedelta(hours=9)))
    rp = os.environ.get('MATSUWARU_REPORT')
    report = json.load(open(rp, encoding='utf-8')) if rp and os.path.exists(rp) else {}
    stores = build(now, report, os.environ.get('JOB_FAILED') == 'true',
                   os.environ.get('DEPLOY_FAILED') == 'true')
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({'stores': stores}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(message(stores) or '問題も確認待ちもありません')
    if '--notify' in sys.argv:
        notify(stores, os.environ.get('RUN_URL', ''))


if __name__ == '__main__':
    main()
