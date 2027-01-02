# -*- coding: utf-8 -*-
"""イベント傾向と今月の実施状況を集計して data/events.json を作る。
   日付はすべて「対象日（実際に全台系が行われた日）」で扱う。
   記事の公開日は翌日、示唆のポストは前日なので、混同すると1日ずれる。"""
import sys, os, json as _json
import os as _os
from datetime import date, timedelta, datetime, timezone
import collections, statistics, re
import unicodedata as _ud

_ROOT = _os.path.dirname(_os.path.abspath(__file__))
STORE = sys.argv[1] if len(sys.argv) > 1 else 'toho'
sys.path.insert(0, _ROOT)
from names import sequel, slot_numbers, sequel_ok, load_decisions
import difflib
B = _os.path.join(_ROOT, STORE)

raw = _json.load(open(B + '/raw.json', encoding='utf-8'))
# finalize.py が確定した名寄せ表。decisions.json だけだと
# 「番長ゼロ→番長ZERO」のような自動統合分が反映されない
canon = _json.load(open(B + '/data/canon.json', encoding='utf-8'))
# 機種と判定された名前だけを集計する。末尾⑥・アナザー末尾・設置台数などは
# 機種ではないので、検索側と同じ判定（finalize.py）の結果を使って外す
MACHINES = set(_json.load(open(B + '/data/machines.json', encoding='utf-8')))

# 現行ラインナップ（店舗公式の設置機種ページ）。撤去済みを「まだ来ていない」から外す
LINEUP, INSTALLED, UNITS = None, None, {}
UHIST = {}   # 日付 → {機種: その日の台数}
_lp = B + '/data/lineup.json'
if _os.path.exists(_lp):
    LINEUP = _json.load(open(_lp, encoding='utf-8'))
    _rj = _json.load(open(B + '/data/readings.json', encoding='utf-8'))
    _read = _rj['readings']
    _adj = _rj.get('ラインナップ照合', {})
    _out = set(_adj.get('対象外', []))     # 現行にないと分かっている機種
    _only = _adj.get('限定', {})           # 照合にこの名前だけを使う機種
    _ng = _adj.get('除外語', {})           # この語を含む設置機種には当てない（アイム↔ネオアイム）
    # 管理画面で決めた結果。slot＝この設置機種のこと、ignore＝対応しなくてよい
    DECIDED = load_decisions(B)
    for _x in DECIDED:
        if _x['action'] == 'slot': _only[_x['name']] = [_x['target']]
    IGNORED = {_x['name'] for _x in DECIDED if _x['action'] in ('ignore', 'notmachine')}
    import unicodedata as _ud
    def _n(x):
        return re.sub(r'[\s\u3000/／・~〜\-!！?？:：\.]', '', _ud.normalize('NFKC', x).lower())
    _hall = [(_n(nm), u, nm) for nm, u in LINEUP['slots']]
    _used = set()          # どの設置機種に当たったか（当たらなかったものが新台）
    _owner = {}            # 設置機種 → 当てた機種
    _byname = set()        # 機種名そのもの（または限定の指定）で当たった機種。読みで当たったものと区別する
    _hits = {}             # 機種 → 当たった設置機種の一覧
    def _match(m):
        """(設置しているか, 台数) を返す"""
        if m in _out: return False, 0
        # まず機種名そのもので当てる。読みは補助で、長いものから試す。
        # （真打吉宗 の読み「ヨシムネ」が別機種の「ヨシムネS」に先に当たっていた。
        #   set の並びは実行ごとに変わるため、順番は必ず決め打ちにすること）
        cand = _only[m] if m in _only else (
            [m] + sorted(dict.fromkeys(_read.get(m, [])), key=lambda x: (-len(x), x)))
        for k in dict.fromkeys(cand):
            if len(_n(k)) < 2: continue
            ng = [_n(x) for x in _ng.get(m, [])]
            hit = [(u, raw) for h, u, raw in _hall
                   if _n(k) in h and not any(g in h for g in ng)]
            if hit:
                _used.update(raw for _, raw in hit)
                for _, raw in hit: _owner.setdefault(raw, m)
                _hits[m] = [raw for _, raw in hit]
                if k == m or m in _only: _byname.add(m)
                return True, sum(u for u, _ in hit)
        return False, 0
    _mt = {m: _match(m) for m in MACHINES}
    INSTALLED = {m for m, (ok, _) in _mt.items() if ok}
    UNITS = {m: u for m, (ok, u) in _mt.items() if ok}
    # どの機種にも当たらなかった設置機種＝ブログの記録に一度も出てこない機種。
    # 入替直後の新台がここに入る。公式の表記から頭のS/Lと末尾の型番を落として名前にする
    def _disp(nm):
        # P-WORLD は別名を / で連ねている。照合には全部使うが、表示は先頭だけ
        # 「L/Vivy/A5」のように頭のS/Lだけが区切られている表記は、その次を名前とみなす
        ps = [x.strip() for x in nm.split('/')]
        t = ps[1] if len(ps) > 1 and re.fullmatch(r'[SLPＳＬ]?B?', ps[0]) else ps[0]
        t = re.sub(r'^[SLPＳＬ]\s*', '', t)
        # 数字のあとにも英字が続く型番（ゼーガペインETRND06G）。カナ・漢字の直後にあるときだけ落とす
        t = re.sub(r'(?<=[^\x00-\x7f])[A-Z]{2,}\d+[A-Z]*$', '', t)
        # 英字だけの機種名（Vivy など）は型番と区別できないので、消えてしまうときは落とさない
        return re.sub(r'\s*[A-Za-z]+\d*$', '', t).strip(' /／・') or t.strip(' /／・')
    # 公式の表記が長い機種は、ホールでの呼び名で見せる（ラインナップ照合の「表示名」）
    _alias = {k: v for k, v in _adj.get('表示名', {}).items() if not k.startswith('_')}
# フロアごとに別枠で動く機種（data/floors.json）。集計は別機種のままだが、
# 「選ばれた機種」の並びだけは displayMerge の指定で1つにまとめて見せる。
DISPMERGE = {}
_flp = B + '/data/floors.json'
if _os.path.exists(_flp):
    for _m, _c in _json.load(open(_flp, encoding='utf-8'))['split'].items():
        if _c.get('displayMerge'):
            for _f in _c['floors']:
                DISPMERGE['%s(%s)' % (_m, _f)] = _m

def merge_top(rows, n):
    """top の行をフロアまたぎで1本にまとめる。回数はその日群で
       どちらかのフロアが選ばれた日数（重複して数えない）にしたいので、
       日数は呼び出し側で数え直した値を渡す"""
    if not DISPMERGE:
        return rows
    out, seen = [], {}
    for r in rows:
        k = DISPMERGE.get(r[0])
        if not k:
            out.append(r); continue
        if k in seen:
            i = seen[k]
            out[i][3] = max(out[i][3], r[3])   # 台数は大きいほうを代表に
            continue
        seen[k] = len(out)
        out.append([k, r[1], r[2], r[3]])
    return out

fixes = _json.load(open(B + '/data/event_fixes.json', encoding='utf-8')) if os.path.exists(B + '/data/event_fixes.json') else {}
DROP = {(x[0], x[1]) for x in fixes.get('除外', [])}
ADD  = [(x[0], x[1]) for x in fixes.get('追加', [])]

# 「モンキーV（青）」「防振り ※1台稼働停止中」のような但し書き付きの表記があり、
# そのままだと機種として拾えず台数を取りこぼす。落としてから名寄せし直す。
_ANN = re.compile(r'[（(][^）)]*[）)]|【[^】]*】|※.*$')
COLOR_TAG = re.compile(r'[（(](青|赤|黄|緑|紫|ピンク|白|黒|オレンジ|水色)[）)]')
def _clean(x):
    # finalize.py の clean() と同じ正規化。全角のＡなどを吸収する
    x = _ud.normalize('NFKC', x)
    x = re.sub(r'[（(].*?[）)]|【.*?】', '', x)
    for a, b in [('Ⅴ', 'V'), ('Ⅲ', 'III'), ('Ⅱ', 'II'), ('Ⅵ', 'VI')]: x = x.replace(a, b)
    return re.sub(r'[！!、,\s　]+$', '', x).strip()
def cn(m):
    c = canon.get(m, m)
    if c in MACHINES: return c
    s = _ANN.sub('', m).strip()
    if s in canon: return canon[s]
    t = _clean(m)
    return canon.get(t, canon.get(s, s))
def d2(s):
    y, m, dd = map(int, s.split('-')); return date(y, m, dd)

# 結果欄には載っているが、その日の全系ではない組み合わせ（イレギュラーな記載など）。
# data/result_exclude.json に手で書く。連想（assoc）にも載っていれば、そちらは対象外
_rxp = B + '/data/result_exclude.json'
RESULT_EXCLUDE = collections.defaultdict(set)
RESULT_ADD = collections.defaultdict(set)   # 逆に、記事の見出しからは拾えないが全系だった機種（add）
if os.path.exists(_rxp):
    _rx = _json.load(open(_rxp, encoding='utf-8'))
    for _d, _m in _rx.get('exclude', []):
        RESULT_EXCLUDE[_d].add(_m)
    for _d, _m in _rx.get('add', []):
        RESULT_ADD[_d].add(_m)

# --- 同じ機種の別表記をまとめる ---
# ブログが同じ機種を「南国育ち」と「南国育ちSP」のように書き分けると、別の機種として数えられ、
# 片方で実施しても、もう片方が「今月未実施」に残っていた。
# どちらも同じ設置機種の枠1つだけに当たり、片方の名前がもう片方の頭から始まるなら同じ機種とみなし、
# 記録の多いほうの名前にまとめる。後ろに付く部分に数字（2・Ⅱ など）があるものは続編なのでまとめない
# （からくり／からくり2、ヴヴヴ／ヴヴヴ2）。頭に付く「ネオ」「真打」なども別機種なので対象外。
SAME, AUTO_MERGED = {}, []
if LINEUP:
    _rc = collections.Counter()
    for _a in raw:
        for _x in _a['assoc'] + _a['results']:
            if _x.get('machine'): _rc[cn(_x['machine'])] += 1
    _byslot = collections.defaultdict(list)
    for _m, _hs in _hits.items():
        if len(_hs) == 1: _byslot[_hs[0]].append(_m)
    _SEQ = re.compile(r'[0-9ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]|II|IV|VI')
    for _slot, _ms in sorted(_byslot.items()):
        for _a in sorted(_ms, key=len):
            for _b in _ms:
                na, nb = _n(_a), _n(_b)
                if _a == _b or len(na) < 2 or not nb.startswith(na) or _SEQ.search(_ud.normalize('NFKC', _b)[len(_a):]):
                    continue
                if _a in SAME or _b in SAME: continue
                keep, drop = (_a, _b) if _rc[_a] >= _rc[_b] else (_b, _a)
                SAME[drop] = keep
                INSTALLED.discard(drop); UNITS.pop(drop, None)
                AUTO_MERGED.append([drop, keep])
                print('   別表記をまとめる：%s → %s（%s）' % (drop, keep, _slot))
    if SAME:
        _cn0 = cn
        def cn(m):
            c = _cn0(m)
            return SAME.get(c, c)

# 記事の「全系の一覧」にだけあった機種（finalize.py が data/listed.json に出す）
_lsp = B + '/data/listed.json'
LISTED = _json.load(open(_lsp, encoding='utf-8')) if _os.path.exists(_lsp) else {'add': [], 'unknown': {}}
LISTED_ADD = collections.defaultdict(set)
for _d, _m in LISTED['add']: LISTED_ADD[_d].add(_m)

# --- 対象日ごとの全系機種 ---
days = {}
for a in raw:
    t = a.get('targetDate')
    if not t: continue
    # 台数付きの結果セクションと、連想の見出しの両方から拾う。
    # 連想にしか出てこない機種があり、結果だけだと取りこぼす。
    # 「かぐや様（ピンク）」のような色付きは、その日の機種イベントの対象台を示す
    # 一覧表であって全台系の結果ではない。台数は使うが、全系機種としては数えない。
    ms = {cn(r['machine']) for r in a['results'] if not COLOR_TAG.search(r['machine'])}
    ms -= RESULT_EXCLUDE.get(t, set())
    ms |= RESULT_ADD.get(t, set())
    ms |= {cn(x['machine']) for x in a['assoc'] if x['machine']}
    ms |= {cn(m) for m in LISTED_ADD.get(t, ())}
    ms = {m for m in ms if m in MACHINES}
    if not ms: continue
    days[t] = sorted(ms)
    # その日の台数（入れ替えで変わるので、現在の設置台数ではなく実施当日の値を使う）
    # 「（1096-1104番台）」のように番台の範囲で書かれた結果は並びの台数なので、機種の台数には使わない
    # （10/9 の⑨台並び。ハッピー7台を含む9台が「ジャグラーシリーズ」として載っていた）
    _row = lambda s: re.search(r'\d+\s*[-‐－〜~]\s*\d+[^）)]*番台', s)
    u = {}
    for r in a['results']:
        m = cn(r['machine'])
        if m in MACHINES and r.get('total') and not _row(r['machine']): u[m] = r['total']
    for x in a['assoc']:
        if not x.get('machine') or _row(x['machine']): continue
        m = cn(x['machine']); res = x.get('result') or {}
        if m in MACHINES and res.get('total'): u.setdefault(m, res['total'])
    # 手入力の日（data/manual_days.json）は台数だけを units で持てる
    for m, n in (a.get('units') or {}).items():
        if cn(m) in MACHINES: u[cn(m)] = n
    UHIST[t] = u
# 記事から機種を読み取れない「全機種全台」の日（data/all_machine_days.json）。
# 書いてある機種をその日の全系にし、台数もその日のものを使う
_ap = B + '/data/all_machine_days.json'
if os.path.exists(_ap):
    for _t, _v in _json.load(open(_ap, encoding='utf-8'))['days'].items():
        _u = {cn(m): n for m, n in _v['units'].items() if cn(m) in MACHINES}
        days[_t] = sorted(set(days.get(_t, [])) | set(_u))
        UHIST[_t] = {**UHIST.get(_t, {}), **_u}
alldays = sorted(days)

# --- 略称の自動対応づけ ---
# ブログは略称（東リベ・まほあこ・ゴジエヴァ2）、公式の設置機種ページは正式名
# （東京リベンジャーズ・魔法少女にあこがれて・ゴジラ対エヴァンゲリオン2）で書くため、
# readings.json に読みを足すまで「全系になっていない機種」に残ってしまっていた。
# 最近全系になった機種は設置されているはずなので、どの設置機種にも当たっていなければ、
# 略称の文字が正式名に順番どおり含まれる設置機種（漢字はかな読みでも見る）と対応づける。
# 候補が1対1に決まるときだけ当てる。複数あって決められないものは何もしない。
# 当たった枠が読み違いで別の機種に取られている場合（エヴァBTの読み「エヴァンゲリオン」が
# ゴジエヴァ2の枠に当たっていた）は、持ち主が名前ではなく読みで当たっていて、
# しかも長く全系になっていない（＝撤去済みの可能性が高い）ときに限って付け替える。
# 略称が英字の頭文字（GGO＝ガンゲイル・オンライン）だと文字では当てられないので、
# その機種の示唆の連鎖（SAOシリーズ→ガンゲイル・オンライン）に出てくる言葉も正式名と照らし合わせる。
# それでも当たらない機種は UNMATCHED に残し、集計の出力に出す（読みを足す候補）。
AUTO_PAIRS, UNMATCHED = [], []
RECENT_DAYS, STALE_DAYS = 60, 120
if LINEUP:
    try:
        import pykakasi as _pk
        _kk = _pk.kakasi()
        _hira = lambda s: ''.join(x['hira'] for x in _kk.convert(s))
    except ImportError:
        _hira = None
    def _kn(s):
        s = _n(s)
        return ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in s)
    def _subseq(a, b):
        it = iter(b)
        return len(a) >= 2 and a[0] == b[:1] and all(c in it for c in a)
    def _common(a, b):
        # いちばん長い共通部分の長さ（モンハンサンブレイク ↔ MHRサンブレイク の「サンブレイク」）
        return max((k for i in range(len(a)) for k in range(len(a) - i, 0, -1) if a[i:i + k] in b), default=0)
    def _abbr(m, slot):
        if not sequel_ok(m, slot): return False       # 新鬼武者2 を 新鬼武者3 に当てない
        # 「スマスロ東京リベンジャーズ」の頭の「スマスロ」は略称に入らないので落とす
        full = re.sub(r'^(スマスロ|パチスロ)\s*', '', _disp(slot))
        a, b = _kn(m), _kn(full)
        if _subseq(a, b): return True
        # 呼び方が違うだけで、名前の大部分が同じもの
        if _common(a, b) >= max(4, (len(a) + 1) // 2): return True
        return bool(_hira) and _subseq(_kn(_hira(m)), _kn(_hira(full)))
    _lastseen = {}
    for _d in alldays:
        for _m in days[_d]: _lastseen[_m] = _d
    _ref = d2(LINEUP['fetched'])
    _age = lambda m: (_ref - d2(_lastseen[m])).days if m in _lastseen else 10 ** 6
    _slotu = dict((nm, u) for nm, u in LINEUP['slots'])
    _need = [m for m in MACHINES if m not in INSTALLED and _age(m) <= RECENT_DAYS]
    # 空いている枠と、読みで当たったまま長く全系になっていない機種の枠
    _free = [nm for nm, _ in LINEUP['slots'] if nm not in _used or (
        _owner.get(nm) not in _byname and _age(_owner.get(nm)) > STALE_DAYS)]
    # 示唆の連鎖に出てきた言葉（機種ごと）
    _words = collections.defaultdict(set)
    for _a in raw:
        for _x in _a['assoc']:
            if _x.get('machine'):
                _words[cn(_x['machine'])].update(_kn(w) for w in _x.get('chain') or [])
    def _bychain(m, slot):
        if not sequel_ok(m, slot): return False
        full = _kn(re.sub(r'^(スマスロ|パチスロ)\s*', '', _disp(slot)))
        return len(full) >= 3 and any(len(w) >= 3 and (w in full or full in w) for w in _words.get(m, ()))
    _cand = {m: [nm for nm in _free if _abbr(m, nm) or _bychain(m, nm)] for m in _need}
    _rev = collections.defaultdict(list)
    for m, ss in _cand.items():
        for nm in ss: _rev[nm].append(m)
    for m in sorted(_need):
        ss = _cand[m]
        if len(ss) != 1 or len(_rev[ss[0]]) != 1: continue
        nm = ss[0]
        old = _owner.get(nm) if nm in _used else None
        if old:
            UNITS[old] -= _slotu[nm]
            if UNITS[old] <= 0:
                UNITS.pop(old); INSTALLED.discard(old)
        INSTALLED.add(m); UNITS[m] = UNITS.get(m, 0) + _slotu[nm]
        _used.add(nm); _owner[nm] = m
        AUTO_PAIRS.append([m, nm] + ([old] if old else []))
        print('   略称の自動対応：%s ＝ %s%s' % (m, nm, '（%s から付け替え）' % old if old else ''))
    # --- 撤去済みと「確認待ち」を分ける ---
    # 設置機種の移り変わり（data/lineup_history.json）を見て、記録の日にあった機種に当たれば撤去済み。
    # 当たらないものだけが「確認待ち」＝書き間違い・新しい呼び名の疑いで、管理画面で決める
    _hp = B + '/data/lineup_history.json'
    HIST = _json.load(open(_hp, encoding='utf-8'))['slots'] if _os.path.exists(_hp) else {}
    _gone = [(nm, v) for nm, v in HIST.items() if nm not in _slotu]
    def _gone_match(m):
        seen = _lastseen.get(m)
        if not seen: return None
        # 撤去は記録の後。公式ページの取得は週1回なので、少し前までを許す
        alive = [nm for nm, v in _gone if (d2(seen) - d2(v[1])).days <= 8]
        keys = _only.get(m) or [m] + _read.get(m, [])
        ng = [_n(x) for x in _ng.get(m, [])]
        for nm in alive:
            h = _n(nm)
            if any(len(_n(k)) >= 2 and _n(k) in h for k in keys) and not any(g in h for g in ng) \
                    and sequel_ok(m, nm):
                return nm
        for nm in alive:
            if _abbr(m, nm): return nm
        return None
    REMOVED = {}
    for m in _need:
        if m in INSTALLED: continue
        g = _gone_match(m)
        if g: REMOVED[m] = g

    def _sim(a, b):
        a, b = _kn(a), _kn(b)
        r = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
        if _hira:
            r = max(r, difflib.SequenceMatcher(None, _kn(_hira(a)), _kn(_hira(b)), autojunk=False).ratio())
        return max(r, min(1.0, _common(a, b) / max(len(a), 1) * 0.8))
    def _label(nm):
        return _alias.get(_disp(nm), _disp(nm))
    def _candidates(name):
        """似ている順に最大3件。記録がある機種なら「その機種と同じ」、無ければ「この設置機種のこと」"""
        scored = []
        for nm, u in LINEUP['slots']:
            owner = _owner.get(nm)
            s = max(_sim(name, re.sub(r'^(スマスロ|パチスロ)\s*', '', _disp(nm))),
                    _sim(name, owner) if owner else 0)
            if s >= 0.5 and owner != name:
                scored.append((s, nm, owner, u))
        scored.sort(key=lambda x: (-x[0], x[1]))
        out, seen = [], set()
        for s, nm, owner, u in scored:
            key = owner or nm
            if key in seen: continue
            seen.add(key)
            out.append({'kind': 'same' if owner else 'slot', 'target': owner or nm,
                        'label': owner or _label(nm), 'official': nm, 'units': u})
            if len(out) == 3: break
        return out

    PENDING = []
    def _pend(name, dates, why):
        if re.search(r'シリーズ|機種】?$|番台', name): return          # 機種ではなく、まとめた呼び方
        if name in IGNORED or any(p['name'] == name for p in PENDING): return
        PENDING.append({'name': name, 'why': why, 'dates': sorted(set(dates), reverse=True)[:5],
                        'candidates': _candidates(name)})
    _datesof = lambda m: [d for d in alldays if m in days[d]]
    for m in sorted(_need):
        if m not in INSTALLED and m not in REMOVED:
            _pend(m, _datesof(m), 'unmatched')
    # 一覧にだけ出てきた、知らない名前
    for m, ds in sorted(LISTED.get('unknown', {}).items()):
        if (_ref - d2(max(ds))).days <= RECENT_DAYS and not (_lastseen.get(m)):
            _lastseen[m] = max(ds)
            if not _gone_match(m): _pend(m, ds, 'listed')
            del _lastseen[m]
    # 1つの名前が、作品番号の違う2つの設置機種に当たっている（続編の新台が旧作の名前に吸われる）
    for m in sorted(_need):
        hs = _hits.get(m, [])
        if len(hs) > 1 and m not in _only and len({frozenset(slot_numbers(h)) for h in hs}) > 1:
            _pend(m, _datesof(m), 'two-slots')
    PENDING.sort(key=lambda p: (p['dates'][0] if p['dates'] else ''), reverse=True)
    UNMATCHED = [[p['name'], p['dates'][0], [c['label'] for c in p['candidates']]] for p in PENDING]
    for p in PENDING:
        print('   確認待ち：%s（最終 %s）候補 %s' % (
            p['name'], p['dates'][0], '、'.join(c['label'] for c in p['candidates']) or 'なし'))
    if REMOVED:
        print('   撤去済みと判定：%s' % '、'.join(sorted(REMOVED)))
    # 管理画面（/admin/matsuwaru）が読む一覧
    _json.dump({
        'lineup': LINEUP['fetched'], 'pending': PENDING,
        'machines': sorted(INSTALLED),
        'slots': [{'official': nm, 'label': _label(nm), 'owner': _owner.get(nm) if nm in _used else None,
                   'units': u} for nm, u in LINEUP['slots']],
        'removed': sorted(REMOVED),
    }, open(B + '/data/matching.json', 'w'), ensure_ascii=False, indent=1)
    NEVER = [[_alias.get(_disp(nm), _disp(nm)), u] for nm, u in LINEUP['slots'] if nm not in _used]

# 台数が載っていない日は、その機種の直近の記録で埋める（入れ替えは月曜なので近い日ほど確か）
_seen = collections.defaultdict(list)
for _t in alldays:
    for _m, _u in UHIST.get(_t, {}).items(): _seen[_m].append((_t, _u))
# 台数の出どころは2つ。ブログの各記事（その日の実測）と、マルハン公式の設置機種ページ
# （取得日つき）。ブログに台数が載らない日があるので、日付がいちばん近いほうを使う。
# 直近の日なら公式のほうが確か、古い日ならその頃のブログ記録のほうが確か。
LINEUP_DATE = LINEUP['fetched'] if LINEUP else None

def units_on(d, m):
    v = UHIST.get(d, {}).get(m)
    if v: return v
    cand = list(_seen.get(m, ()))
    cu = UNITS.get(m)
    if cu and LINEUP_DATE: cand.append((LINEUP_DATE, cu))
    if not cand: return cu
    return min(cand, key=lambda x: abs((d2(x[0]) - d2(d)).days))[1]

# --- 不定期イベント（対象日ベース。誤検出は event_fixes.json で直す） ---
irr = collections.defaultdict(list)
for a in raw:
    t = a.get('targetDate')
    if not t: continue
    for e in a.get('events', []):
        if (t, e) not in DROP: irr[e].append(t)
for t, e in ADD:
    if t not in irr[e]: irr[e].append(t)
for e in irr: irr[e] = sorted(set(irr[e]))

# --- 全体の出現率（比較の基準） ---
tot = len(days)
base = collections.Counter()
for ms in days.values():
    for m in ms: base[m] += 1

def profile(dates, label):
    """その日付群でよく来る機種を、回数の多い順に返す"""
    ds = [d for d in dates if d in days]
    n = len(ds)
    if not n: return None
    c = collections.Counter()
    for d in ds:
        for m in days[d]: c[m] += 1
    rows = []
    for m, k in c.items():
        # その日群でいちばん多かった台数。台数帯で絞り込むときの代表値にする
        us = collections.Counter(u for u in (units_on(d, m) for d in ds if m in days[d]) if u)
        rows.append([m, k, round(100 * k / n), us.most_common(1)[0][0] if us else 0])
    # 最後に機種名を入れて、全部同じときも順番が動かないようにする
    rows.sort(key=lambda r: (-r[1], -UNITS.get(r[0], 0), -base[r[0]], r[0]))
    if DISPMERGE:
        # 合算後の回数は「どちらかのフロアが選ばれた日数」。単純な足し算だと
        # 両フロア実施の日を2回数えてしまう
        cnt = collections.Counter()
        for d in ds:
            for k in {DISPMERGE.get(m, m) for m in days[d]}:
                cnt[k] += 1
        rows = merge_top(rows, n)
        for r in rows:
            r[1] = cnt.get(r[0], r[1])
            r[2] = round(100 * r[1] / n)
        rows.sort(key=lambda r: (-r[1], -UNITS.get(r[0], 0), -base.get(r[0], 0), r[0]))
    # 上位3位までをチップに出し、残りは一覧のシートで見せるので全件返す
    return {'label': label, 'days': n, 'small': n < 3, 'top': rows}

# --- 定義ファイルに従ってイベントを組み立てる（表示順もこの順） ---
DEFS = _json.load(open(B + '/data/event_defs.json', encoding='utf-8'))

def lastday(d):
    return (d2(d) + timedelta(days=1)).day == 1

# 店長ポストで判明した、日付ルールと食い違うイベント（data/schedule.json）。
# ここに載っている日は日付からの自動判定を捨てて、書かれたkeyだけをその日のイベントとする。
_sp = B + '/data/schedule.json'
SCHED = {}
if os.path.exists(_sp):
    SCHED = {d: set(v) for d, v in _json.load(open(_sp, encoding='utf-8')).items()
             if not d.startswith('_')}

def rule_dates(mt):
    """日付ルールだけで出した該当日（不定期イベントによる置き換えは考えない）"""
    if 'digit' in mt:
        return [d for d in alldays if int(d[-2:]) % 10 in mt['digit']]
    if 'day' in mt:
        return [d for d in alldays if int(d[-2:]) in mt['day']]
    if mt.get('monthend'):
        return [d for d in alldays if lastday(d)]
    if 'weekday' in mt:      # 0=月 … 5=土 6=日
        return [d for d in alldays if date(*map(int, d.split('-'))).weekday() in mt['weekday']]
    if mt.get('monthday'):   # 月と日が同じ日（1/1・2/2…）＝ 月日ゾロ目
        return [d for d in alldays if int(d[5:7]) == int(d[8:10])]
    return []

_rule_dates = rule_dates
def rule_dates(mt):
    ds = set(_rule_dates(mt))
    # 定例日から外れた開催もこのイベントに合流させる（やばたにえんの23日以外など）
    if mt.get('irregularAlso'):
        ds |= set(irr.get(mt['irregularAlso'], [])) & set(alldays)
    return sorted(ds)

# 不定期イベントの日は定例イベントが走っていない（上乗せではなく置き換え）ので、
# その日を定例イベントの母数から外す。
# ただし「やばたにえん＝23日」のように定例としても組んであるものは、
# その定例の日に当たる分は置き換えではないため除外に数えない（scheduled で指定）。
IRR_DATES = {}      # イベントkey → 置き換えが起きた日
_replaced = set()   # 置き換えが起きた日の集合
for _g, _items in DEFS.items():
    if _g.startswith('_'): continue
    for _it in _items:
        if 'irregular' not in _it['match']: continue
        _ds = [d for d in irr.get(_it['match']['irregular'], []) if d in alldays]
        _sch = _it.get('scheduled')
        if _sch:
            _sd = set()
            for _g2, _i2 in DEFS.items():
                if _g2.startswith('_'): continue
                for _x in _i2:
                    if _x['key'] == _sch: _sd = set(rule_dates(_x['match']))
            _ds = [d for d in _ds if d not in _sd]
        IRR_DATES[_it['key']] = sorted(_ds)
        _replaced |= set(_ds)

# グループの優先順位（先にあるほど強い）。上位グループのイベントがある日は
# 下位グループのイベントは走っていないので、その日を母数から外す。
# 例：23日は21-27WEEK（やばたにえん）なので3のつく日には数えない。
PRIO = DEFS.get('_優先順位') or ['不定期イベント', '特別な日', '◯のつく日']
_claimed = {}
for _g in PRIO:
    _ds = set()
    for _it in DEFS.get(_g, []):
        _ds |= (set(IRR_DATES.get(_it['key'], [])) if 'irregular' in _it['match']
                else set(rule_dates(_it['match'])))
    _claimed[_g] = _ds

def outranked(group):
    # _優先順位 に載っていない群は「重なる軸」（土曜日・日曜日など、
    # 他のイベントと同じ日に併存する）。母数を削らず、他の母数も削らない。
    if group not in PRIO:
        return set()
    up = set()
    for g in PRIO:
        if g == group: break
        up |= _claimed.get(g, set())
    return up

def match_dates(mt, key, group):
    if 'irregular' in mt:
        ds = list(IRR_DATES.get(key, []))
    else:
        ds = [d for d in rule_dates(mt) if d not in outranked(group)]
    # 店長ポストで判明した日は、その日に指定されたイベントだけを残す／足す
    ds = [d for d in ds if key in SCHED.get(d, {key})]
    ds += [d for d, ks in SCHED.items() if key in ks and d in alldays and d not in ds]
    return sorted(set(ds))

events = []
upcoming = []   # 予定（schedule.json）はあるが、まだ実績のない新イベント
for group, items in DEFS.items():
    if group.startswith('_'): continue
    for it in items:
        ds = match_dates(it['match'], it['key'], group)
        # since：新設イベント用。この日以降の開催だけを本体にする（九尾の日は9/19が初回）
        if it.get('since'):
            ds = [d for d in ds if d >= it['since']]
        p = profile(ds, it['label'])
        if not p:
            if any(it['key'] in ks for ks in SCHED.values()):
                upcoming.append({'key': it['key'], 'g': group, 'label': it['label'],
                                 'sub': it.get('sub', ''), 'match': it['match'],
                                 'days': 0, 'top': []})
            continue
        p.update({'g': group, 'key': it['key'], 'sub': it.get('sub', ''),
                  'match': it['match']})
        p['dates'] = ds
        if it.get('altView'):
            p['_altViewDef'] = it['altView']
        events.append(p)
print('   不定期による置き換え %d日' % len(_claimed.get('不定期イベント', ())))

# --- 今月の実施状況 ---
today = datetime.now(timezone(timedelta(hours=9))).date()
ym = today.strftime('%Y-%m')
donec = collections.Counter()
for d, ms in days.items():
    if d.startswith(ym):
        for m in ms: donec[m] += 1
last, gaps = {}, {}
for m in base:
    ds = sorted(d for d in alldays if m in days[d])
    last[m] = ds[-1]
    if len(ds) >= 4:
        g = [(d2(ds[i+1]) - d2(ds[i])).days for i in range(len(ds)-1)]
        gaps[m] = (round(statistics.mean(g), 1), round(statistics.pstdev(g), 1))
notyet = []
for m, n in base.most_common():
    if donec.get(m): continue
    if INSTALLED is not None and m not in INSTALLED: continue   # 撤去済みは出さない
    # 実績が3回以下だと間隔の平均は出せないが、未実施であることは変わらないので出す
    avg, sd = gaps.get(m, (None, None))
    # 末尾は現在の設置台数（今月未実施を台数帯で絞り込むため）
    notyet.append([m, avg, sd, (today - d2(last[m])).days, last[m], n, UNITS.get(m, 0)])
# 日付ごとの全系機種（新しい日付が先、機種は現在の設置台数が多い順）。
# 横に添える台数は「現在」ではなく、その日実際に何台だったか（units_on）
bydate = sorted((d for d in alldays if d.startswith(ym)), reverse=True)
# 台数の後ろに添える注記（data/unit_notes.json）。あれば3つめの要素として載せる
_unp = B + '/data/unit_notes.json'
UNIT_NOTES = ({k: v for k, v in _json.load(open(_unp, encoding='utf-8')).items() if not k.startswith('_')}
              if os.path.exists(_unp) else {})
def _bydate_row(d):
    ms = sorted(days[d], key=lambda m: (-UNITS.get(m, 0), m))
    nt = UNIT_NOTES.get(d, {})
    return [d, [[m, units_on(d, m)] + ([nt[m]] if m in nt else []) for m in ms]]
thismonth = {
    'month': ym,
    'lineup': ({'fetched': LINEUP['fetched'], 'machines': len(LINEUP['slots']),
                'installed': len(INSTALLED), 'autoPairs': AUTO_PAIRS, 'autoMerged': AUTO_MERGED, 'unmatched': UNMATCHED} if LINEUP else None),
    # 今月の記録で、まだどの機種か決まっていない名前 [名前, 日付, いちばん近い候補]
    'checking': [[p['name'], p['dates'][0], p['candidates'][0]['label'] if p['candidates'] else '']
                 for p in (PENDING if LINEUP else []) if p['dates'] and p['dates'][0].startswith(ym)],
    'done': [[m, n, last[m]] for m, n in donec.most_common()],
    'notYet': notyet,
    'never': (NEVER if LINEUP else []),
    'byDate': [_bydate_row(d) for d in bydate],
}

# --- 台数の傾向（多=20台以上／中=10〜19台／小=9台以下） ---
# 台数は現在の設置台数。撤去済みで台数が分からない機種は母数から外す。
def size_profile(dates):
    """「その日に○台数の機種が1つでも選ばれたか」を開催日ごとに数える。
    ユーザーは日付で「この日は多台数が来ないな」と読むので、延べ機種数ではなく日数で出す。"""
    c = collections.Counter(); us = []; picked = 0; n = 0
    for d in dates:
        ms = days.get(d, ())
        if not ms: continue
        n += 1; picked += len(ms)
        seen = set()
        for m in ms:
            u = units_on(d, m)
            if u is None: continue
            seen.add('big' if u >= 20 else ('mid' if u >= 10 else ('small' if u >= 4 else 'tiny')))
            us.append(u)
        for b in seen: c[b] += 1
    if not n or not us: return None
    return {'n': n,
            'big': round(100 * c['big'] / n), 'mid': round(100 * c['mid'] / n),
            'small': round(100 * c['small'] / n), 'tiny': round(100 * c['tiny'] / n),
            'bigN': c['big'], 'midN': c['mid'], 'smallN': c['small'], 'tinyN': c['tiny'],
            'avg': round(sum(us) / len(us), 1),
            'perDay': round(picked / n, 1)}

# 系統（data/machine_groups.json）。その系統の機種が1つでも選ばれた日を数える
_gp = B + '/data/machine_groups.json'
GROUPS = {}
if os.path.exists(_gp):
    GROUPS = {k: set(v) for k, v in _json.load(open(_gp, encoding='utf-8')).items()
              if not k.startswith('_')}

# 種別（ノーマルAタイプ／AT機）。系統と違い「1機種でも入ったか」ではほぼ毎日両方入って
# 差が出ないので、その日に選ばれた機種のうち何割がノーマルかで見る。
_tp = B + '/data/machine_types.json'
NORMAL = set(_json.load(open(_tp, encoding='utf-8'))['ノーマル']) if os.path.exists(_tp) else set()

def norm_share(dates):
    n = sum(len(days.get(d, ())) for d in dates)
    if not n: return None
    k = sum(1 for d in dates for m in days.get(d, ()) if m in NORMAL)
    return {'k': k, 'n': n, 'pct': round(100 * k / n)}

# バラエティ機種＝1台構成。台数は日によって変わるので、その日に1台だった機種で数える。
def variety_share(dates):
    n = sum(len(days.get(d, ())) for d in dates)
    if not n: return None
    k = sum(1 for d in dates for m in days.get(d, ()) if units_on(d, m) == 1)
    return {'k': k, 'n': n, 'pct': round(100 * k / n)}

# 手書きのリード文・結論（data/event_lead.json）。末尾のように、全台系の機種データには
# 出てこない性格を持つ日のためのもの。
_ld = B + '/data/event_lead.json'
LEAD = {k: v for k, v in (_json.load(open(_ld, encoding='utf-8')).items()
                          if os.path.exists(_ld) else []) if not k.startswith('_')}

# 看板機種（data/event_signature.json）。そのイベントで名指しされている機種が
# 実際に入っているか。顔ぶれが途中で変わったイベントは since 以降だけで数える。
_sg = B + '/data/event_signature.json'
SIG = {k: v for k, v in (_json.load(open(_sg, encoding='utf-8')).items()
                         if os.path.exists(_sg) else []) if not k.startswith('_')}

def signature(key, dates):
    cfg = SIG.get(key)
    if not cfg: return None
    ms = set(cfg['machines'])
    ds = [d for d in dates if days.get(d) and (not cfg.get('since') or d >= cfg['since'])]
    if not ds: return None
    hit = [d for d in ds if set(days[d]) & ms]
    cnt = collections.Counter()
    for d in ds:
        for m in set(days[d]) & ms: cnt[m] += 1
    return {'k': len(hit), 'n': len(ds), 'label': cfg['label'],
            'since': cfg.get('sinceNote', ''),
            'top': cnt.most_common(4),
            'miss': [d for d in ds if d not in hit]}

# 小台数（4〜9台）のジャグラー。島単位で狙える形なので、割合で見ると日ごとの差が出る。
JUGGLER = set(GROUPS.get('ジャグラー', ()))
def smalljug_share(dates):
    """開催のうち、小台数（4〜9台）のジャグラーが入った回数"""
    ds = [d for d in dates if days.get(d)]
    if not ds: return None
    k = 0; who = collections.Counter()
    for d in ds:
        hit = [m for m in days[d]
               if m in JUGGLER and 4 <= (units_on(d, m) or 0) <= 9]
        if hit: k += 1
        for m in hit: who[m] += 1
    return {'k': k, 'n': len(ds), 'pct': round(100 * k / len(ds)),
            'top': who.most_common(2)}

def three_share(dates):
    """開催のうち、ちょうど3台構成の機種が入った回数。3台並びの日に効く"""
    ds = [d for d in dates if days.get(d)]
    if not ds: return None
    k = 0; who = collections.Counter()
    for d in ds:
        hit = [m for m in days[d] if units_on(d, m) == 3]
        if hit: k += 1
        for m in hit: who[m] += 1
    return {'k': k, 'n': len(ds), 'pct': round(100 * k / len(ds)),
            'top': who.most_common(3)}

def ten_share(dates):
    """10台以上（多台数＋中台数）が入った回数。片方ずつだと少なく見えるが、
    合わせると「大きめの島がひとつ入る日」として読めることがある"""
    ds = [d for d in dates if days.get(d)]
    if not ds: return None
    k = big = mid = both = one = 0
    for d in ds:
        us = [units_on(d, m) or 0 for m in days[d]]
        b = any(u >= 20 for u in us); m = any(10 <= u < 20 for u in us)
        c = sum(1 for u in us if u >= 10)
        if b: big += 1
        if m: mid += 1
        if b and m: both += 1
        if b or m: k += 1
        if c == 1: one += 1          # 大きい島がひとつだけの日
    return {'k': k, 'n': len(ds), 'big': big, 'mid': mid, 'both': both, 'one': one}

def group_main(dates):
    """系統ごとの「中身」。その系統が入った日のうち、どの機種が何日を占めるか。
    手書きの文中に {山佐} と書くと「（SBJ）」のように差し込むために使う。"""
    out = {}
    for g, mem in GROUPS.items():
        gk = 0; who = collections.Counter()
        for d in dates:
            hit = mem & set(days.get(d, ()))
            if hit: gk += 1
            for m in hit: who[m] += 1
        if not gk: continue
        # 同数のときの選び方を決め打ちにする。most_common は同数だと集合の
        # 並び順で決まってしまい、同じデータでも実行のたびに答えが変わっていた。
        # 日数が同じなら、いま設置台数の多いほうを代表にする（それも同じなら機種名順）
        m = min(who, key=lambda x: (-who[x], -UNITS.get(x, 0), x))
        out[g] = [m, who[m], gk]
    return out

def group_counts(dates):
    c = collections.Counter()
    for d in dates:
        ms = set(days.get(d, ()))
        for g, mem in GROUPS.items():
            if ms & mem: c[g] += 1
    return [[g, n] for g, n in c.most_common()]

# --- 数字まつわり ---------------------------------------------------
# この店は「まつわる」で機種を決める。日付の数字は機種名だけでなく設置台数にも掛かる。
# 例：7のつく日の「アイム 7台」「七つ魔」。台数は末尾一致も見る（17台・27台）。
# 数字の言い換え。ローマ数字は前後に英字が来ないときだけ数として扱う
# （「ToLOVEる」のVや「ストⅥ」のVを5と誤認しないため）。
NUMWORD = {0: ['0', 'ゼロ', 'ZERO', '〇', '零'], 1: ['1', '一', 'ワン'],
           2: ['2', '二', 'ツー'], 3: ['3', '三', 'スリー'],
           4: ['4', '四', 'フォー'], 5: ['5', '五', 'ファイブ'],
           6: ['6', '六', 'シックス'], 7: ['7', '七', 'セブン'],
           8: ['8', '八', 'エイト'], 9: ['9', '九', 'ナイン']}
ROMAN = {5: 'V', 8: 'VIII', 2: 'II', 3: 'III', 6: 'VI', 4: 'IV', 7: 'VII', 9: 'IX'}
def _nu(x): return _ud.normalize('NFKC', x).upper()
_ROMAN_RE = {d: re.compile(r'(?<![A-Z])' + r + r'(?![A-Z])') for d, r in ROMAN.items()}

# 機種名＋読み・別名。まつわりは正式名称にも掛かる（エウレカ＝エウレカセブン＝7）。
# 型番やリール径は数えたくないので、readings.json の「まつわり除外読み」で外す。
_RJ = _json.load(open(B + '/data/readings.json', encoding='utf-8'))
NUM_SKIP = set(_RJ.get('まつわり除外読み', []))
ALIAS = {m: [m] + [r for r in _RJ['readings'].get(m, []) if r not in NUM_SKIP]
         for m in MACHINES}

NUM_FIX = {k: v for k, v in _RJ.get('まつわり数字', {}).items() if not k.startswith('_')}
# その日にだけ通じるまつわり。1日の東京大戦のファンキー（犬→ワン）のように、
# 店の言い伝えとしてその日にだけ掛かるものはイベント単位で持つ
NUM_EVENT = {k: v for k, v in _RJ.get('イベント限定まつわり', {}).items()
             if not k.startswith('_')}

def name_digits(m, dg, aliases, xfix=None):
    """機種名・読みのどれかに、その数字が入っているか"""
    if xfix and m in xfix: return dg in xfix[m]  # そのイベントだけの決めごとが最優先
    if m in NUM_FIX: return dg in NUM_FIX[m]   # 手で決めたものが最優先
    for nm in aliases:
        t = _nu(nm)
        if any(_nu(w) in t for w in NUMWORD[dg]): return True
        if dg in _ROMAN_RE and _ROMAN_RE[dg].search(t): return True
    return False

def event_digit(mt):
    """そのイベントが「何の数字の日」か。決まらないものは None"""
    if 'digit' in mt and len(mt['digit']) == 1: return mt['digit'][0]
    if 'day' in mt:
        ds = {d % 10 for d in mt['day']}
        if len(ds) == 1: return ds.pop()
    return None

def numtie(dates, dg, xfix=None):
    if dg is None: return None
    hit_days = 0; who = collections.Counter(); why = collections.defaultdict(set)
    for d in dates:
        found = False
        for m in days.get(d, ()):
            u = units_on(d, m)
            # 名前でも台数でも掛かる機種がある（北斗転生2＝北斗七星の7かつ7台）。
            # どちらか片方で止めず、両方を理由として残す。
            why_ = []
            if name_digits(m, dg, ALIAS.get(m, [m]), xfix): why_.append('名前')
            if u is not None and u % 10 == dg: why_.append('%d台' % u)
            if why_:
                found = True; who[m] += 1; why[m] |= set(why_)
        if found: hit_days += 1
    if not hit_days: return None
    return {'digit': dg, 'days': hit_days,
            'top': [[m, '・'.join(sorted(why[m], key=lambda x: 0 if x == '名前' else 1)), k]
                    for m, k in who.most_common(4)]}

def numtie_own(dates):
    """月日ゾロ目のように、日付ごとに数字が違うイベント用のまつわり集計。
    numtieは全開催で同じ数字（7のつく日＝常に7）を前提にしているが、
    こちらは日付ごとに「その日自身の数字」（8/8なら8）で判定する。"""
    hit_days = 0; who = collections.Counter(); why = collections.defaultdict(set)
    for d in dates:
        dg = int(d[8:10]) % 10
        found = False
        for m in days.get(d, ()):
            u = units_on(d, m)
            why_ = []
            if name_digits(m, dg, ALIAS.get(m, [m])): why_.append('名前')
            if u is not None and u % 10 == dg: why_.append('%d台' % u)
            if why_:
                found = True; who[m] += 1; why[m] |= set(why_)
        if found: hit_days += 1
    if not hit_days: return None
    return {'days': hit_days,
            'top': [[m, '・'.join(sorted(why[m], key=lambda x: 0 if x == '名前' else 1)), k]
                    for m, k in who.most_common(4)]}

# イベントの「傾向」を組み立てるのに要る統計一式。日付群さえ渡せば、母イベントでも
# その部分集合（altViewなど）でも同じやり方で出せるようにまとめてある
def build_stats(dates, key, match):
    st = {}
    st['size'] = size_profile(dates)
    st['numTie'] = numtie(dates, event_digit(match), NUM_EVENT.get(key))
    if st['numTie'] is None and event_digit(match) is None:
        st['ownNumTie'] = numtie_own(dates)
    st['norm'] = norm_share(dates)
    st['vari'] = variety_share(dates)
    st['sjug'] = smalljug_share(dates)
    st['three'] = three_share(dates)
    st['ten'] = ten_share(dates)
    st['sig'] = signature(key, dates)
    st['groups'] = group_counts(dates)
    st['gmain'] = group_main(dates)
    # 多台数が入った日と、その機種（何がその1回を作ったのかを見せる）
    bl, bigdays = {}, set()
    for d in dates:
        for m in days.get(d, ()):
            u = units_on(d, m)
            if not u or u < 20: continue
            bigdays.add(d)
            cur = bl.get(m)
            bl[m] = [m, max(u, cur[1]) if cur else u, (cur[2] + 1) if cur else 1]
    st['bigList'] = sorted(bl.values(), key=lambda x: -x[1])[:4]
    # 中台数が入らなかった日が、多台数を選んだ日と一致するか
    nomid = [d for d in dates
             if not any((units_on(d, m) or 0) >= 10 and (units_on(d, m) or 0) < 20
                        for m in days.get(d, ()))]
    st['midFills'] = bool(nomid) and all(d in bigdays for d in nomid)
    return st

for p in events:
    # 「日付ごとに見る」シート用。新しい日付が先。thisMonthのbyDateと同じ行の形にする
    p['byDate'] = [_bydate_row(d) for d in sorted(p['dates'], reverse=True)]
    p.update(build_stats(p['dates'], p['key'], p['match']))
    if LEAD.get(p['key']): p['lead'] = LEAD[p['key']]
    # altView：定義に日付の絞り込みが指定されていれば、その日だけの部分集合を
    # 別枠（例：旧9の日）として、母イベントと同じ統計一式（top・byDate・傾向）で持たせる。
    # 手書きのlead（母イベント全体向けの文章）はこの部分集合には合わないので引き継がない
    avd = p.pop('_altViewDef', None)
    if avd and avd.get('digit') is not None: p.pop('lead', None)   # 手書きleadは旧9の日向けの文章
    if avd:
        aday = avd.get('day')
        if avd.get('digit') is not None:
            # 旧イベント：末尾がその数字の日のうち、新イベント開始より前（上位イベントの日は除く）
            adates = [d for d in alldays if int(d[-2:]) % 10 == avd['digit']
                      and d < avd['before'] and d not in outranked('◯のつく日')]
        else:
            adates = [d for d in p['dates'] if aday is None or int(d[-2:]) == aday]
        aprof = profile(adates, avd.get('label', ''))
        if aprof:
            av = {'label': avd.get('label', ''), 'days': aprof['days'], 'small': aprof['small'],
                  'top': aprof['top'],
                  'byDate': [_bydate_row(d) for d in sorted(adates, reverse=True)]}
            av.update(build_stats(adates, p['key'], p['match']))
            p['altView'] = av

# イベント概要（data/event_notes.json に key → 文章。無ければ空）
_np = B + '/data/event_notes.json'
NOTES = {k: v for k, v in (_json.load(open(_np, encoding='utf-8')).items()
                           if os.path.exists(_np) else []) if not k.startswith('_')}
for p in events:
    if NOTES.get(p['key']): p['note'] = NOTES[p['key']]

SIZE_ALL = size_profile(alldays)
GROUPS_ALL = group_counts(alldays)
THREE_ALL = three_share(alldays)

out = {'generated': today.isoformat(), 'totalDays': tot,
       'since': min(alldays) if alldays else None,
       'sizeAll': SIZE_ALL,
       'groupsAll': GROUPS_ALL,
       'normAll': norm_share(alldays),
       'variAll': variety_share(alldays),
       'jug': sorted(JUGGLER),
       'sjugAll': smalljug_share(alldays),
       'threeAll': THREE_ALL,
       'tenAll': ten_share(alldays),
       'events': events, 'upcoming': upcoming, 'thisMonth': thismonth,
       'schedule': {d: sorted(ks) for d, ks in SCHED.items()}}
_json.dump(out, open(B + '/data/events.json', 'w'), ensure_ascii=False, separators=(',', ':'))

# ===== トップページの「今日の傾向」カード用に、小さいファイルを別に出す =====
# events.json は71KBあり、検索ページの初期表示に乗せたくない。
# カードが必要なのは「日付の判定」「短い傾向文」「上位3機種」だけなので、それだけ抜く。

BAND_NAME = {'big': '多台数', 'mid': '中台数', 'small': '小台数'}
DIFF_MIN = 8      # 全体との差がこれ未満の軸は、傾向として書かない（誤差の範囲なので）

def fill_main(txt, p):
    """手書き文の {山佐} を「（SBJ）」に差し替える。events.html の fillMain と同じ判定。
       その系統が入った日の半分以上をひとつの機種が占めるときだけ出す。"""
    def rep(mm):
        v = (p.get('gmain') or {}).get(mm.group(1))
        return '（%s）' % v[0] if v and v[2] and v[1] / v[2] >= 0.5 else ''
    return re.sub(r'\{([^}]+)\}', rep, str(txt)).strip()

def card_say(p):
    """カードに出す短い傾向文。手書きがあればそれを使う。
       無ければ実績から「大都が13/14回。中台数が軸」の形で組み立てる。"""
    hw = (LEAD.get(p['key']) or {}).get('lead')
    if hw: return fill_main(hw, p)
    n = p['days']
    if not n: return None
    # ① 系統。全体より DIFF_MIN 以上多いもののうち、いちばん離れているもの
    # 全体より離れているだけでなく、その日の半分以上で起きていること。
    # 珍しい系統は母数が小さいぶん差が大きく出るが、「3/12回」を狙い目とは書けない
    gbase = dict(GROUPS_ALL)
    best = None
    for g, k in p.get('groups', []):
        rate = 100 * k / n
        diff = rate - 100 * gbase.get(g, 0) / tot
        if diff >= DIFF_MIN and rate >= 50 and (best is None or diff > best[0]):
            best = (diff, g, k)
    gpart = '%sが%d/%d回' % (best[1], best[2], n) if best else None
    # ② 台数帯。同じ基準で
    sz = p.get('size')
    spart = None
    if sz and SIZE_ALL:
        bb = None
        for b in ('big', 'mid', 'small'):
            diff = sz[b] - SIZE_ALL[b]
            if diff >= DIFF_MIN and (bb is None or diff > bb[0]):
                bb = (diff, BAND_NAME[b])
        if bb: spart = '%sが軸' % bb[1]
    # 台数帯を先に出したいイベントは event_lead.json に "sizeFirst": true と書く
    order = (gpart, spart) if not (LEAD.get(p['key']) or {}).get('sizeFirst') else (spart, gpart)
    parts = [x for x in order if x]
    # ③ どちらも無ければ3台構成を見る
    if not parts and p.get('three') and THREE_ALL:
        t = p['three']
        if t['pct'] - THREE_ALL['pct'] >= DIFF_MIN:
            parts.append('3台構成が%d/%d回' % (t['k'], t['n']))
    # ④ それも無ければ顔ぶれで代える（傾向が無い日は、無いと分かるほうがよい）
    if not parts:
        nm = [r[0] for r in p['top'][:2]]
        return '・'.join(nm) + 'が中心' if nm else None
    return '。'.join(parts)

cards = []
for p in events:
    cards.append({'key': p['key'], 'g': p['g'], 'label': p['label'], 'sub': p.get('sub') or '',
                  'match': p['match'], 'days': p['days'],
                  'say': card_say(p),
                  'top': [[r[0], r[1]] for r in p['top'][:3]],
                  'all': len(p['top'])})
for p in upcoming:
    cards.append({'key': p['key'], 'g': p['g'], 'label': p['label'], 'sub': p['sub'],
                  'match': p['match'], 'days': 0,
                  'say': '初開催のため、データはまだありません', 'top': [], 'all': 0})
lead_out = {'generated': today.isoformat(), 'events': cards,
            'schedule': {d: sorted(ks) for d, ks in SCHED.items()}}
_json.dump(lead_out, open(B + '/data/lead.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print('イベント集計: 対象%d日 / イベント%d件 / 今月実施%d機種・未実施%d機種 (%.0fKB)' % (
    tot, len(events), len(thismonth['done']), len(notyet),
    os.path.getsize(B + '/data/events.json') / 1024))
for p in events:
    tail = ('  ' + '・'.join(x[5:] for x in p['dates'])) if p.get('dates') else ''
    print('   [%s] %-18s %2d日%s' % (p['g'][:4], p['label'] + (' ' + p['sub'] if p['sub'] else ''), p['days'], tail))
