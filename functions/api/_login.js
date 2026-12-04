/** メール・Google・X のどの方法でも使う、会員の作成とセッション開始 */
import { newId, randomToken, addDays, cookieHeader, SESSION_DAYS, CONSENT_VERSION } from './_auth.js';

export const PENDING_COOKIE = 'ms_pending';   // X でメールが取れなかった人
export const OAUTH_COOKIE = 'ms_oauth';       // 行って戻るまでの控え

export function shortCookie(name, value, maxAgeSec) {
  return `${name}=${value}; Path=/api/auth; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAgeSec}`;
}

/** 戻り先は同じサイトのパスだけ */
export const safeNext = (v) => (typeof v === 'string' && /^\/[A-Za-z0-9/_\-.]*$/.test(v) ? v : '');

export async function findOrCreateUser(db, email) {
  const addr = String(email).trim().toLowerCase();
  const found = await db.prepare(`SELECT id FROM users WHERE email = ?`).bind(addr).first();
  if (found) return found.id;
  const id = newId('u_');
  const now = new Date().toISOString();
  await db.prepare(
    `INSERT INTO users (id, email, created_at, consent_at, consent_version) VALUES (?,?,?,?,?)`
  ).bind(id, addr, now, now, CONSENT_VERSION).run();
  return id;
}

export async function linkIdentity(db, provider, subject, userId, label) {
  await db.prepare(
    `INSERT OR IGNORE INTO identities (provider, subject, user_id, label, created_at) VALUES (?,?,?,?,?)`
  ).bind(provider, subject, userId, label, new Date().toISOString()).run();
}

/** セッションを作り、その Cookie の値を返す */
export async function startSession(db, userId) {
  const token = randomToken(32);
  await db.prepare(
    `INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?,?,?,?)`
  ).bind(token, userId, new Date().toISOString(), addDays(SESSION_DAYS)).run();
  return cookieHeader(token, SESSION_DAYS * 24 * 3600);
}

export function redirect(location, cookies = []) {
  const headers = new Headers({ location, 'cache-control': 'no-store' });
  for (const c of cookies) headers.append('set-cookie', c);
  return new Response(null, { status: 302, headers });
}
