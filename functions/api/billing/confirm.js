/** 申し込み画面から戻ってきた直後に、Webhook を待たず契約を取り直す */
import { json, currentUser } from '../_auth.js';
import { getRow, syncCustomer, sameOrigin } from '../_billing.js';

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: '不正な送信元です' }, 403);
  if (!env.DB) return json({ ok: false }, 503);
  const user = await currentUser(request, env.DB);
  if (!user) return json({ ok: false, error: 'ログインしてください' }, 401);
  const row = await getRow(env, user.id);
  if (row) {
    try { await syncCustomer(env, row.customer_id); }
    catch (e) { console.error(e.message); return json({ ok: false }, 502); }
  }
  return json({ ok: true });
}
