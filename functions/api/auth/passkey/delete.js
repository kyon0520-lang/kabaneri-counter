/** 登録したパスキーをすべて外す（端末をなくしたときのため） */
import { json, currentUser } from '../../_auth.js';
import { sameOrigin } from '../../_billing.js';

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: '不正な送信元です' }, 403);
  if (!env.DB) return json({ ok: false, error: 'サーバー側の設定が未完了です' }, 503);
  const user = await currentUser(request, env.DB);
  if (!user) return json({ ok: false, error: 'ログインしてください' }, 401);
  await env.DB.prepare(`DELETE FROM passkeys WHERE user_id = ?`).bind(user.id).run();
  return json({ ok: true });
}
