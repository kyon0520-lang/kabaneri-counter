/**
 * Stripe からの通知。中身は信用の材料にせず、「この顧客に何かあった」という
 * 合図として使い、契約は Stripe から取り直す。失敗したら 500 を返して再送してもらう。
 */
import { json } from '../_auth.js';
import { verifySignature, syncCustomer } from '../_billing.js';

export async function onRequestPost({ request, env }) {
  const secret = (env.STRIPE_WEBHOOK_SECRET || '').trim();
  if (!env.DB || !secret) return json({ ok: false }, 503);
  const payload = await request.text();
  if (!(await verifySignature(payload, request.headers.get('stripe-signature'), secret))) {
    return json({ ok: false, error: 'bad signature' }, 400);
  }
  let event;
  try { event = JSON.parse(payload); } catch (e) { return json({ ok: false }, 400); }

  const type = String(event.type || '');
  const obj = (event.data && event.data.object) || {};
  const customer = typeof obj.customer === 'string' ? obj.customer : obj.customer && obj.customer.id;
  if (customer && /^(checkout\.session\.|customer\.subscription\.|invoice\.)/.test(type)) {
    try { await syncCustomer(env, customer); }
    catch (e) { console.error(e.message); return json({ ok: false }, 500); }
  }
  return json({ ok: true });
}
