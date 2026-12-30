# -*- coding: utf-8 -*-
"""機種名の照合で共通に使う部品。"""
import re, os, json, unicodedata

_ROMAN = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6, 'VII': 7, 'VIII': 8, 'IX': 9, 'X': 10}
_JP = r'ぁ-んァ-ヶー一-龠々！!・'

def sequel(name):
    """記録の名前の「何作目か」。末尾の数字・ローマ数字（新鬼武者2→2、モンキーV→5）。無ければ None"""
    s = unicodedata.normalize('NFKC', name)
    s = re.sub(r'[（(].*?[）)]|【.*?】|※.*$', '', s).strip()
    m = re.search(r'(\d+)(?:nd|rd|th|st)?$', s)
    if m: return int(m.group(1))
    m = re.search(r'(?<![A-Za-z])([IVX]+)$', s)
    return _ROMAN.get(m.group(1)) if m else None

def slot_numbers(official):
    """公式の表記にある作品番号。型番（PA7・A3・XB）の数字は数えないよう、
       日本語か「RE:」の直後に来るものだけを拾う"""
    s = unicodedata.normalize('NFKC', official)
    out = {int(x) for x in re.findall(r'(?:(?<=[%s])|(?<=RE:)|(?<=[%s] ))(\d+)' % (_JP, _JP), s)}
    for x in re.findall(r'(?:(?<=[%s])|(?<=[%s] ))([IVX]+)' % (_JP, _JP), s):
        # 後ろに型番がくっつく（VIKK・VIIIEA）。先頭から読める分だけを数にする
        if x in _ROMAN: out.add(_ROMAN[x])
    return out

def sequel_ok(name, official):
    """名前に作品番号があるのに、公式の表記にその番号が無ければ別の機種"""
    n = sequel(name)
    return n is None or n in slot_numbers(official)


def load_decisions(store_dir):
    """管理画面で決めた結果（data/name_decisions.json）"""
    p = os.path.join(store_dir, 'data', 'name_decisions.json')
    if not os.path.exists(p): return []
    return json.load(open(p, encoding='utf-8')).get('decisions', [])
