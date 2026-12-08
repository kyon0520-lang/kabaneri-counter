/** 6桁コードでのログイン。使えるのは、そのアドレスに最後に送ったコードだけ */
import { json, normalizeEmail } from '../_auth.js';
import { sameOrigin } from '../_billing.js';
import { findOrCreateUser, startSession } from '../_login.js';
import { hashCode, CODE_ATTEMPTS, CODE_DAILY_FAILS } from '../_code.js';

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: '不正な送信元です' }, 403);
  if (!env.DB) return json({ ok: false, error: 'サーバー側の設定が未完了です' }, 503);
  const body = await request.json().catch(() => ({}));
  const email = normalizeEmail(body && body.email);
  // 全角で入力されても通す
  const code = String((body && body.code) || '').normalize('NFKC').replace(/\D/g, '');
  if (!email || code.length !== 6) return json({ ok: false, error: '6桁のコードを入力してください' }, 400);

  const db = env.DB;
  const day = new Date(Date.now() - 24 * 3600 * 1000).toISOString();
  const fails = await db.prepare(
    `SELECT COALESCE(SUM(attempts), 0) AS n FROM login_codes WHERE email = ? AND created_at > ?`
  ).bind(email, day).first();
  if (fails.n >= CODE_DAILY_FAILS) {
    return json({ ok: false, error: '間違いが続いたため、今はコードを使えません。メールのリンクを使ってください' }, 429);
  }

  const row = await db.prepare(
    `SELECT token, code_hash, expires_at, attempts, used_at FROM login_codes
      WHERE email = ? ORDER BY created_at DESC, rowid DESC LIMIT 1`
  ).bind(email).first();
  if (!row || row.used_at || Date.parse(row.expires_at) < Date.now() || row.attempts >= CODE_ATTEMPTS) {
    return json({ ok: false, error: 'このコードは使えません。もう一度メールを送ってください' }, 400);
  }
  if (row.code_hash !== await hashCode(row.token, code)) {
    await db.prepare(`UPDATE login_codes SET attempts = attempts + 1 WHERE token = ?`).bind(row.token).run();
    return json({ ok: false, error: 'コードが違います' }, 400);
  }

  const now = new Date().toISOString();
  await db.prepare(`UPDATE login_codes SET used_at = ? WHERE token = ?`).bind(now, row.token).run();
  await db.prepare(`UPDATE login_tokens SET used_at = ? WHERE token = ?`).bind(now, row.token).run();
  const userId = await findOrCreateUser(db, email);
  return json({ ok: true }, 200, { 'set-cookie': await startSession(db, userId), 'cache-control': 'no-store' });
}
