/** 支払い方法の変更・解約・領収書は、Stripe のカスタマーポータルに任せる */
import { json, currentUser } from '../_auth.js';
import { stripe, getRow, sameOrigin } from '../_billing.js';

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: '不正な送信元です' }, 403);
  if (!env.DB) return json({ ok: false, error: 'サーバー側の設定が未完了です' }, 503);
  const user = await currentUser(request, env.DB);
  if (!user) return json({ ok: false, error: 'ログインしてください' }, 401);
  const row = await getRow(env, user.id);
  if (!row) return json({ ok: false, error: '契約がありません' }, 404);
  try {
    const s = await stripe(env, 'POST', 'billing_portal/sessions', {
      customer: row.customer_id,
      return_url: `${new URL(request.url).origin}/matsuwaru/member`,
    });
    return json({ ok: true, url: s.url });
  } catch (e) {
    console.error(e.message);
    return json({ ok: false, error: '管理画面を開けませんでした。時間をおいてお試しください' }, 502);
  }
}
