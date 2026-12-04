/**
 * Stripe との通信と、「この人は有料会員か」の判定。
 *
 * 正本は Stripe。D1 の subscriptions はその写しで、Webhook などのたびに
 * Stripe から取り直して上書きする（通知の順番が前後しても壊れないように）。
 */

export const TRIAL_DAYS = 7;
const ACCESS = ['active', 'trialing'];
// 期限を過ぎても写しが更新されていなければ、通知の取りこぼしとみなして取り直すまでの猶予
const STALE_MS = 24 * 3600 * 1000;

export const stripeKey = (env) => (env.STRIPE_SECRET_KEY || '').trim();
export const stripeMode = (env) => (/^(sk|rk)_live_/.test(stripeKey(env)) ? 'live' : 'test');
export const priceId = (env, plan) => ((plan === 'year'
  ? env.STRIPE_PRICE_YEARLY : env.STRIPE_PRICE_MONTHLY) || '').trim();
export const billingReady = (env) =>
  !!(stripeKey(env) && priceId(env, 'month') && priceId(env, 'year'));

/** {a:{b:1}, c:[2]} → a[b]=1&c[0]=2 */
function form(obj, prefix, out = new URLSearchParams()) {
  for (const [k, v] of Object.entries(obj)) {
    if (v === undefined || v === null) continue;
    const key = prefix ? `${prefix}[${k}]` : k;
    if (typeof v === 'object') form(v, key, out);
    else out.append(key, String(v));
  }
  return out;
}

export async function stripe(env, method, path, params) {
  let url = `https://api.stripe.com/v1/${path}`;
  const init = { method, headers: { authorization: `Bearer ${stripeKey(env)}` } };
  if (params) {
    if (method === 'GET') url += `?${form(params)}`;
    else {
      init.headers['content-type'] = 'application/x-www-form-urlencoded';
      init.body = form(params).toString();
    }
  }
  const res = await fetch(url, init);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const e = new Error(`stripe ${res.status} ${path}: ${(body.error && body.error.message) || ''}`);
    e.status = res.status;
    throw e;
  }
  return body;
}

export const getRow = (env, userId) => env.DB.prepare(
  `SELECT * FROM subscriptions WHERE user_id = ? AND mode = ?`
).bind(userId, stripeMode(env)).first();

const iso = (sec) => (sec ? new Date(sec * 1000).toISOString() : null);

export async function emailHash(email) {
  const data = new TextEncoder().encode(`matsuwaru-trial:${String(email).toLowerCase()}`);
  const d = await crypto.subtle.digest('SHA-256', data);
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

export async function trialAvailable(env, user) {
  const row = await env.DB.prepare(
    `SELECT 1 AS n FROM used_trials WHERE email_hash = ? AND mode = ?`
  ).bind(await emailHash(user.email), stripeMode(env)).first();
  return !row;
}

/** その顧客の契約を Stripe から取り直して、写しを上書きする */
export async function syncCustomer(env, customerId) {
  const mode = stripeMode(env);
  const row = await env.DB.prepare(
    `SELECT s.user_id AS user_id, u.email AS email
       FROM subscriptions s JOIN users u ON u.id = s.user_id
      WHERE s.customer_id = ? AND s.mode = ?`
  ).bind(customerId, mode).first();
  if (!row) return null;   // このサイトが作った顧客ではない（または退会済み）

  const list = await stripe(env, 'GET', 'subscriptions', {
    customer: customerId, status: 'all', limit: 20,
  });
  const subs = list.data || [];
  // 使える契約を最優先し、同じ条件なら新しいもの
  const rank = (s) => (ACCESS.includes(s.status) ? 2 : s.status === 'canceled' ? 0 : 1);
  subs.sort((a, b) => rank(b) - rank(a) || b.created - a.created);
  const s = subs[0];

  const item = s && s.items && s.items.data && s.items.data[0];
  const end = s ? (s.current_period_end || (item && item.current_period_end)) : null;
  const cancelAt = s ? (s.cancel_at || (s.cancel_at_period_end ? end : null)) : null;
  const interval = item && item.price && item.price.recurring && item.price.recurring.interval;

  await env.DB.prepare(
    `UPDATE subscriptions SET subscription_id = ?, status = ?, plan = ?,
       current_period_end = ?, cancel_at = ?, updated_at = ?
     WHERE user_id = ? AND mode = ?`
  ).bind(
    s ? s.id : null, s ? s.status : null, interval || null,
    iso(end), iso(cancelAt), new Date().toISOString(), row.user_id, mode,
  ).run();

  if (subs.some((x) => x.trial_start)) {
    await env.DB.prepare(
      `INSERT OR IGNORE INTO used_trials (email_hash, mode, used_at) VALUES (?,?,?)`
    ).bind(await emailHash(row.email), mode, new Date().toISOString()).run();
  }
  return getRow(env, row.user_id);
}

/** いま有料の中身を見せてよい契約の写しを返す。なければ null */
export async function activeSubscription(env, userId) {
  let row = await getRow(env, userId);
  if (!row || !ACCESS.includes(row.status)) return null;
  const end = Date.parse(row.current_period_end || '');
  if (end && end + STALE_MS < Date.now()) {
    try { row = await syncCustomer(env, row.customer_id); }
    catch (e) { console.error(e.message); return null; }
  }
  return row && ACCESS.includes(row.status) ? row : null;
}

/** 別のサイトからの POST を受け付けない（Cookie の SameSite=Lax に加えた念のため） */
export function sameOrigin(request) {
  const o = request.headers.get('origin');
  return !o || o === new URL(request.url).origin;
}

/** Stripe-Signature の検証。https://docs.stripe.com/webhooks#verify-manually */
export async function verifySignature(payload, header, secret, now = Date.now()) {
  let t = null; const sigs = [];
  for (const part of String(header || '').split(',')) {
    const [k, v] = part.split('=');
    if (k === 't') t = v;
    if (k === 'v1' && v) sigs.push(v);
  }
  if (!t || !sigs.length || Math.abs(now / 1000 - Number(t)) > 300) return false;
  const key = await crypto.subtle.importKey(
    'raw', new TextEncoder().encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const mac = await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(`${t}.${payload}`));
  const want = [...new Uint8Array(mac)].map((b) => b.toString(16).padStart(2, '0')).join('');
  return sigs.some((s) => {
    if (s.length !== want.length) return false;
    let diff = 0;
    for (let i = 0; i < s.length; i++) diff |= s.charCodeAt(i) ^ want.charCodeAt(i);
    return diff === 0;
  });
}
