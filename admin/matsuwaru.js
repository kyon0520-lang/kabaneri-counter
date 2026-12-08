// まつわる「機種名の確認待ち」の画面（minnanoslot.com/admin/matsuwaru）。保存は /api/admin/matsuwaru
const app = document.querySelector('#app');
const msg = document.querySelector('#msg');

function el(tag, props = {}, ...children) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...children);
  return e;
}
function say(text) { msg.textContent = text; msg.hidden = !text; }

async function api(body) {
  const r = await fetch('/api/admin/matsuwaru', {
    method: body ? 'POST' : 'GET', credentials: 'same-origin',
    headers: { 'x-admin': '1', ...(body ? { 'content-type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const j = await r.json().catch(() => ({ ok: false, error: `サーバーの応答が読めませんでした（${r.status}）` }));
  if (!j.ok) throw Object.assign(new Error(j.error || '失敗しました'), { need: j.need });
  return j;
}

function login(text) {
  const mail = el('input', { type: 'email', placeholder: '管理者のメールアドレス', autocomplete: 'email' });
  const go = el('button', { className: 'pri', textContent: 'ログインのリンクを送る' });
  go.onclick = async () => {
    if (!mail.value.trim()) return;
    go.disabled = true;
    const r = await fetch('/api/auth/request', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ email: mail.value.trim(), next: '/admin/matsuwaru' }),
    }).then((x) => x.json()).catch(() => ({ ok: false }));
    say(r.ok ? 'メールを送りました。届いたボタンを押すと、この画面に戻ります。' : (r.error || '送れませんでした'));
    go.disabled = false;
  };
  say(text);
  app.replaceChildren(el('div', { className: 'card' }, mail, go));
}

async function decide(body, label) {
  document.querySelectorAll('button').forEach((b) => { b.disabled = true; });
  try {
    await api(body);
    await draw();
    say(`${label} 2〜3分でサイトに反映されます。`);
  } catch (e) {
    say(e.message);
    document.querySelectorAll('button').forEach((b) => { b.disabled = false; });
  }
}

function card(p, slots) {
  const why = { unmatched: '設置機種に当てはまりません', listed: '記事の一覧にある知らない名前です', 'two-slots': '作品番号の違う2台に当てはまっています' }[p.why] || '';
  const box = el('div', { className: 'card' },
    el('div', { className: 'name', textContent: p.name }),
    el('div', { className: 'sub', textContent: `${p.dates.join('・')}　${why}` }));
  const add = (label, body, cls) => {
    const b = el('button', { textContent: label, className: cls || '' });
    b.onclick = () => decide({ name: p.name, ...body }, `「${p.name}」を決めました。`);
    box.append(b);
  };
  for (const c of p.candidates) {
    add(`「${c.label}」と同じ（${c.units}台）`, { action: c.kind, target: c.target }, 'pri');
  }
  const sel = el('select', {}, el('option', { value: '', textContent: 'ほかの設置機種から選ぶ…' }),
    ...slots.map((s, i) => el('option', { value: String(i), textContent: `${s.label}（${s.units}台）` })));
  sel.onchange = () => {
    const s = slots[Number(sel.value)];
    if (!s) return;
    const body = s.owner ? { action: 'same', target: s.owner } : { action: 'slot', target: s.official };
    decide({ name: p.name, ...body }, `「${p.name}」を「${s.label}」にしました。`);
  };
  box.append(sel);
  add('撤去された機種（このままでよい）', { action: 'ignore' });
  add('機種の名前ではない', { action: 'notmachine' });
  return box;
}

async function draw() {
  let d;
  try { d = await api(); } catch (e) {
    if (e.need) return login(e.message);
    say(e.message); app.replaceChildren(); return undefined;
  }
  const nodes = d.pending.length
    ? d.pending.map((p) => card(p, d.slots))
    : [el('div', { className: 'card', textContent: '確認待ちはありません。' })];
  if (d.decided.length) {
    nodes.push(el('h2', { textContent: '決めた内容' }));
    const words = { ignore: '撤去された機種', notmachine: '機種の名前ではない' };
    for (const x of d.decided) {
      const undo = el('button', { className: 'sm', textContent: '取り消す' });
      undo.onclick = () => decide({ name: x.name, action: 'undo' }, `「${x.name}」の決定を取り消しました。`);
      nodes.push(el('div', { className: 'sub' }, `${x.name} → ${x.target || words[x.action]}`, undo));
    }
  }
  app.replaceChildren(...nodes);
  return undefined;
}

draw();
