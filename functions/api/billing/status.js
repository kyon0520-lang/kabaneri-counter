/** 会員ページの表示に必要なことを1回で返す */
import { json, currentUser } from '../_auth.js';
import { billingReady, getRow, activeSubscription, trialAvailable, TRIAL_DAYS } from '../_billing.js';
import { availableProviders } from '../_oauth.js';

export async function onRequestGet({ request, env }) {
  const base = { ok: true, providers: availableProviders(env), billing: billingReady(env), trialDays: TRIAL_DAYS };
  const noStore = { 'cache-control': 'no-store' };
  if (!env.DB) return json({ ...base, user: null }, 200, noStore);
  const user = await currentUser(request, env.DB);
  if (!user) return json({ ...base, user: null }, 200, noStore);

  const member = !!(await activeSubscription(env, user.id));
  const row = await getRow(env, user.id);
  const { results } = await env.DB.prepare(
    `SELECT provider, label FROM identities WHERE user_id = ? ORDER BY provider`
  ).bind(user.id).all();

  let passkeys = 0;
  try {
    const p = await env.DB.prepare(
      `SELECT COUNT(*) AS n FROM passkeys WHERE user_id = ? AND rp_id = ?`
    ).bind(user.id, new URL(request.url).hostname).first();
    passkeys = p.n;
  } catch (e) { console.error(e.message); }

  return json({
    ...base,
    passkeys,
    user: { email: user.email, identities: results || [] },
    member,
    trial: await trialAvailable(env, user),
    subscription: row && row.status ? {
      status: row.status,
      periodEnd: row.current_period_end, cancelAt: row.cancel_at,
    } : null,
  }, 200, noStore);
}
