/**
 * アカウントと記録をすべて消す。
 *
 * 苦情を苦情のまま終わらせないための装置なので、迷わせない場所に置くこと。
 * 消したものは戻せないので、画面側で必ず一度確認を取る。
 */
import { json, currentUser, cookieHeader } from '../_auth.js';
import { stripe, stripeKey, stripeMode, getRow, syncCustomer, sameOrigin } from '../_billing.js';

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: '不正な送信元です' }, 403);
  if (!env.DB) return json({ ok: false, error: 'サーバー側の設定が未完了です' }, 503);

  const user = await currentUser(request, env.DB);
  if (!user) return json({ ok: false, error: 'ログインしていません' }, 401);

  const db = env.DB;
  // 先に契約を止める。止められないまま消すと、本人が解約できないのに請求が続く
  const hasBilling = await db.prepare(
    `SELECT 1 AS n FROM sqlite_master WHERE type = 'table' AND name = 'subscriptions'`
  ).first();
  if (hasBilling) {
    try {
      const { results: subs } = await db.prepare(
        `SELECT mode, customer_id FROM subscriptions WHERE user_id = ?`
      ).bind(user.id).all();
      // 試用URLと本番はDBが同じ。もう一方の環境の契約は、ここの鍵では解約できない
      const other = await db.prepare(
        `SELECT 1 AS n FROM subscriptions WHERE user_id = ? AND mode <> ?
           AND status IN ('active','trialing','past_due','unpaid','paused')`
      ).bind(user.id, stripeMode(env)).first();
      if (other) throw new Error('subscription in other mode');
      if ((subs || []).length && stripeKey(env)) {
        const row = await getRow(env, user.id);
        if (row) {
          await syncCustomer(env, row.customer_id);
          const list = await stripe(env, 'GET', 'subscriptions', { customer: row.customer_id, limit: 20 });
          for (const s of list.data || []) await stripe(env, 'DELETE', `subscriptions/${s.id}`);
        }
      } else if ((subs || []).length) {
        throw new Error('no stripe key');
      }
    } catch (e) {
      console.error(e.message);
      return json({ ok: false, error: '契約を解約できなかったため、削除を中止しました。時間をおいてお試しください' }, 502);
    }
    await db.prepare(`DELETE FROM subscriptions WHERE user_id = ?`).bind(user.id).run();
    await db.prepare(`DELETE FROM identities WHERE user_id = ?`).bind(user.id).run();
  }

  // 集計に混ぜた分も含めて、その人の記録は全部消す。
  // cz_points は records への外部キーだが、D1では明示的に消すほうが確実
  const { results } = await db.prepare(
    `SELECT id FROM records WHERE user_id = ?`
  ).bind(user.id).all();
  const ids = (results || []).map((r) => r.id);

  if (ids.length) {
    const marks = ids.map(() => '?').join(',');
    await db.prepare(`DELETE FROM cz_points WHERE record_id IN (${marks})`).bind(...ids).run();
    await db.prepare(`DELETE FROM records WHERE user_id = ?`).bind(user.id).run();
  }
  for (const [table, where] of [
    ['passkeys', 'user_id = ?'],
    ['login_codes', 'email = (SELECT email FROM users WHERE id = ?)'],
  ]) {
    const has = await db.prepare(`SELECT 1 AS n FROM sqlite_master WHERE type = 'table' AND name = ?`).bind(table).first();
    if (has) await db.prepare(`DELETE FROM ${table} WHERE ${where}`).bind(user.id).run();
  }
  await db.prepare(`DELETE FROM sessions WHERE user_id = ?`).bind(user.id).run();
  await db.prepare(`DELETE FROM login_tokens WHERE email = (SELECT email FROM users WHERE id = ?)`)
    .bind(user.id).run();
  await db.prepare(`DELETE FROM users WHERE id = ?`).bind(user.id).run();

  return json({ ok: true, deleted: ids.length }, 200, { 'set-cookie': cookieHeader('', 0) });
}
