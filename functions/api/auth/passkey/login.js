/** パスキーでログインする */
import { json } from '../../_auth.js';
import { sameOrigin } from '../../_billing.js';
import { startSession } from '../../_login.js';
import { checkResponse, importKey, verifyAssertion, rpId } from '../../_passkey.js';

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: '不正な送信元です' }, 403);
  if (!env.DB) return json({ ok: false, error: 'サーバー側の設定が未完了です' }, 503);
  const b = await request.json().catch(() => ({}));
  try {
    const key = await env.DB.prepare(
      `SELECT p.id AS id, p.user_id AS user_id, p.public_key AS public_key, p.alg AS alg
         FROM passkeys p JOIN users u ON u.id = p.user_id
        WHERE p.id = ? AND p.rp_id = ?`
    ).bind(String(b.id || ''), rpId(request)).first();
    if (!key) return json({ ok: false, error: 'このパスキーは登録されていません。メールでログインしてください' }, 400);
    const r = await checkResponse(request, env.DB, 'login', b.clientDataJSON, b.authenticatorData);
    const ok = await verifyAssertion(key, await importKey(key.public_key, key.alg), r.authData, r.clientData, b.signature);
    if (!ok) throw new Error('signature');
    await env.DB.prepare(`UPDATE passkeys SET last_used_at = ? WHERE id = ?`).bind(new Date().toISOString(), key.id).run();
    return json({ ok: true }, 200, { 'set-cookie': await startSession(env.DB, key.user_id), 'cache-control': 'no-store' });
  } catch (e) {
    console.error('passkey login', e.message);
    return json({ ok: false, error: 'ログインできませんでした。もう一度お試しください' }, 400);
  }
}
