/** パスキーの登録・ログインを始めるための値を渡す */
import { json, currentUser } from '../../_auth.js';
import { sameOrigin } from '../../_billing.js';
import { newChallenge, rpId, b64u } from '../../_passkey.js';

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: '不正な送信元です' }, 403);
  if (!env.DB) return json({ ok: false, error: 'サーバー側の設定が未完了です' }, 503);
  const body = await request.json().catch(() => ({}));
  const noStore = { 'cache-control': 'no-store' };

  if (body.kind !== 'register') {
    const challenge = await newChallenge(env.DB, 'login', null);
    return json({ ok: true, options: { challenge, rpId: rpId(request), userVerification: 'required' } }, 200, noStore);
  }

  const user = await currentUser(request, env.DB);
  if (!user) return json({ ok: false, error: 'ログインしてください' }, 401);
  const { results } = await env.DB.prepare(
    `SELECT id FROM passkeys WHERE user_id = ? AND rp_id = ?`
  ).bind(user.id, rpId(request)).all();
  return json({ ok: true, options: {
    challenge: await newChallenge(env.DB, 'register', user.id),
    rp: { id: rpId(request), name: 'みんなのスロット' },
    user: { id: b64u(new TextEncoder().encode(user.id)), name: user.email, displayName: user.email },
    pubKeyCredParams: [{ type: 'public-key', alg: -7 }, { type: 'public-key', alg: -257 }],
    excludeCredentials: (results || []).map((r) => ({ type: 'public-key', id: r.id })),
    authenticatorSelection: { residentKey: 'required', userVerification: 'required' },
    attestation: 'none',
  } }, 200, noStore);
}
