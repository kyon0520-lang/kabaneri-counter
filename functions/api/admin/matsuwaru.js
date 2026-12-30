/**
 * まつわるの「機種名の確認待ち」。ログインと権限の確認は _middleware.js が済ませている。
 *
 * GET  … 確認待ちの一覧（matching.json）と、これまでに決めた内容を返す
 * POST … { name, action: 'same'|'slot'|'ignore'|'notmachine', target } を決める／{ name, action: 'undo' } で取り消す
 *
 * 決めた内容は name_decisions.json へのコミットになり、GitHub Actions（matsuwaru-daily.yml）が作り直して公開する。
 */
import { json } from '../_auth.js';
import { readFiles, refSha, commitFiles, mainBranch } from './_github.js';

const STORE = 'toho';
const MATCHING = `matsuwaru/${STORE}/data/matching.json`;
const DECISIONS = `matsuwaru/${STORE}/data/name_decisions.json`;
const MACHINES = `matsuwaru/${STORE}/data/machines.json`;

async function load(env) {
  const head = await refSha(env, mainBranch(env));
  const files = await readFiles(env, head, [MATCHING, DECISIONS, MACHINES]);
  if (!files[MATCHING] || !files[DECISIONS]) return null;
  return {
    matching: JSON.parse(files[MATCHING].text),
    file: JSON.parse(files[DECISIONS].text),
    sha: files[DECISIONS].sha,
    machines: files[MACHINES] ? JSON.parse(files[MACHINES].text) : [],
  };
}

export async function onRequestGet({ env }) {
  const d = await load(env);
  if (!d) return json({ ok: false, error: '確認待ちのファイルがまだありません' }, 404);
  const done = new Set(d.file.decisions.map((x) => x.name));
  return json({
    ok: true,
    lineup: d.matching.lineup,
    pending: d.matching.pending.filter((p) => !done.has(p.name)),
    slots: d.matching.slots,
    decided: d.file.decisions.slice(-20).reverse(),
  });
}

export async function onRequestPost({ request, env, data }) {
  let b;
  try { b = await request.json(); } catch (e) { return json({ ok: false, error: '形式が不正です' }, 400); }
  const { name, action, target } = b || {};
  const d = await load(env);
  if (!d) return json({ ok: false, error: '確認待ちのファイルがまだありません' }, 404);

  const list = d.file.decisions.filter((x) => x.name !== name);
  if (action === 'undo') {
    if (list.length === d.file.decisions.length) return json({ ok: false, error: '取り消す内容がありません' }, 400);
  } else {
    if (!d.matching.pending.some((p) => p.name === name)) {
      return json({ ok: false, error: 'この名前は確認待ちにありません。読み込み直してください' }, 409);
    }
    const entry = { name, action, at: new Date().toISOString().slice(0, 10) };
    if (action === 'same') {
      if (target === name || !d.machines.includes(target)) return json({ ok: false, error: '機種の指定が不正です' }, 400);
      entry.target = target;
    } else if (action === 'slot') {
      if (!d.matching.slots.some((s) => s.official === target)) return json({ ok: false, error: '設置機種の指定が不正です' }, 400);
      entry.target = target;
    } else if (action !== 'ignore' && action !== 'notmachine') {
      return json({ ok: false, error: '決め方が不正です' }, 400);
    }
    list.push(entry);
  }

  const text = JSON.stringify({ ...d.file, decisions: list }, null, 1) + '\n';
  const message = `まつわる: 機種名「${String(name).slice(0, 60)}」の扱いを${action === 'undo' ? '取り消す' : '決める'}\n\n管理画面から（${data.admin.email.replace(/@.*/, '')}）`;
  await commitFiles(env, mainBranch(env), [{ path: DECISIONS, text, sha: d.sha }], message);
  return json({ ok: true });
}
