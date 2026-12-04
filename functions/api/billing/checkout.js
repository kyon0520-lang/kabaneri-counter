/** 申し込み。Stripe Checkout の画面の URL を返す */
import { json, currentUser } from '../_auth.js';
import {
  billingReady, priceId, stripe, stripeMode, getRow, syncCustomer,
  trialAvailable, sameOrigin, TRIAL_DAYS,
} from '../_billing.js';

// 解約していない契約があるうちは、新しく申し込ませない（二重請求を防ぐ）
const LIVING = ['active', 'trialing', 'past_due', 'unpaid', 'paused'];

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: '不正な送信元です' }, 403);
  if (!env.DB || !billingReady(env)) return json({ ok: false, error: 'いまは申し込みを受け付けていません' }, 503);
  const user = await currentUser(request, env.DB);
  if (!user) return json({ ok: false, error: 'ログインしてください' }, 401);

  const body = await request.json().catch(() => ({}));
  const plan = body && body.plan;
  if (plan !== 'month' && plan !== 'year') return json({ ok: false, error: 'プランを選んでください' }, 400);

  const origin = new URL(request.url).origin;
  try {
    let row = await getRow(env, user.id);
    if (!row) {
      const c = await stripe(env, 'POST', 'customers', { email: user.email, metadata: { user_id: user.id } });
      await env.DB.prepare(
        `INSERT OR IGNORE INTO subscriptions (user_id, mode, customer_id, updated_at) VALUES (?,?,?,?)`
      ).bind(user.id, stripeMode(env), c.id, new Date().toISOString()).run();
      row = await getRow(env, user.id);
    } else {
      row = await syncCustomer(env, row.customer_id);
    }
    if (row.status && LIVING.includes(row.status)) {
      return json({ ok: false, error: 'すでに契約があります。「支払いと解約の管理」から確認してください' }, 409);
    }

    // 開きっぱなしの申し込み画面は閉じる。2枚とも払われると二重契約になる
    const open = await stripe(env, 'GET', 'checkout/sessions', { customer: row.customer_id, status: 'open' });
    for (const s of open.data || []) await stripe(env, 'POST', `checkout/sessions/${s.id}/expire`);

    const trial = await trialAvailable(env, user);
    const price = plan === 'year' ? '年額3,000円' : '月額300円';
    const note = (trial
      ? `${TRIAL_DAYS}日間は無料です。期間が終わると${price}（税込）の請求が始まります。`
      : `${price}（税込）がすぐに請求されます。`)
      + '解約するまで自動で更新されます。解約は会員ページからいつでもできます。';

    const session = await stripe(env, 'POST', 'checkout/sessions', {
      mode: 'subscription',
      customer: row.customer_id,
      client_reference_id: user.id,
      locale: 'ja',
      line_items: [{ price: priceId(env, plan), quantity: 1 }],
      subscription_data: trial ? { trial_period_days: TRIAL_DAYS } : undefined,
      custom_text: { submit: { message: note } },
      success_url: `${origin}/matsuwaru/member?session_id={CHECKOUT_SESSION_ID}`,
      cancel_url: `${origin}/matsuwaru/member`,
    });
    return json({ ok: true, url: session.url });
  } catch (e) {
    console.error(e.message);
    return json({ ok: false, error: '決済の画面を開けませんでした。時間をおいてお試しください' }, 502);
  }
}
