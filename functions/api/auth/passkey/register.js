/** ログイン中の会員にパスキーを1つ足す */
import { json, currentUser } from '../../_auth.js';
import { sameOrigin } from '../../_billing.js';
import { checkResponse, credentialId, importKey, rpId, ALGS } from '../../_passkey.js';

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: '不正な送信元です' }, 403);
  if (!env.DB) return json({ ok: false, error: 'サーバー側の設定が未完了です' }, 503);
  const user = await currentUser(request, env.DB);
  if (!user) return json({ ok: false, error: 'ログインしてください' }, 401);
  const b = await request.json().catch(() => ({}));
  try {
    const r = await checkResponse(request, env.DB, 'register', b.clientDataJSON, b.authenticatorData);
    if (r.userId !== user.id) throw new Error('user mismatch');
    if (!ALGS[String(b.alg)]) throw new Error('alg');
    await importKey(b.publicKey, b.alg);   // 読めない鍵は保存しない
    await env.DB.prepare(
      `INSERT INTO passkeys (id, user_id, rp_id, public_key, alg, created_at) VALUES (?,?,?,?,?,?)`
    ).bind(credentialId(r.authData), user.id, rpId(request), b.publicKey, Number(b.alg), new Date().toISOString()).run();
  } catch (e) {
    console.error('passkey register', e.message);
    return json({ ok: false, error: '登録できませんでした。もう一度お試しください' }, 400);
  }
  return json({ ok: true });
}
