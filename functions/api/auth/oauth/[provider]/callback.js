/** Google / X から戻ってきたところ */
import { currentUser, readCookie, randomToken, addMinutes } from '../../../_auth.js';
import { provider, redirectUri, exchange } from '../../../_oauth.js';
import {
  redirect, shortCookie, safeNext, findOrCreateUser, linkIdentity, startSession,
  OAUTH_COOKIE, PENDING_COOKIE,
} from '../../../_login.js';

export async function onRequestGet({ request, env, params }) {
  const url = new URL(request.url);
  const key = params.provider;
  const clear = shortCookie(OAUTH_COOKIE, '', 0);
  let keep = null;
  try { keep = JSON.parse(atob(readCookie(request, OAUTH_COOKIE) || '')); } catch (e) {}
  const next = safeNext(keep && keep.n);
  const back = (status, cookies = []) => redirect(
    `${url.origin}/matsuwaru/member?login=${status}${next ? `&next=${encodeURIComponent(next)}` : ''}`,
    [clear, ...cookies]);

  const p = provider(env, key);
  if (!p || !env.DB) return back('unavailable');
  const code = url.searchParams.get('code');
  // state が Cookie の控えと合わなければ、このブラウザが始めたログインではない
  if (!keep || keep.p !== key || keep.s !== url.searchParams.get('state') || !code) return back('cancel');

  let who;
  try {
    const token = await exchange(env, p, code, keep.v, redirectUri(request, key));
    who = await p.profile(token);
    if (!who.subject) throw new Error('no subject');
  } catch (e) {
    console.error(key, e.message);
    return back('error');
  }

  const db = env.DB;
  const known = await db.prepare(
    `SELECT user_id FROM identities WHERE provider = ? AND subject = ?`
  ).bind(key, who.subject).first();

  if (keep.l) {                               // ログイン方法の追加
    const me = await currentUser(request, db);
    if (!me) return back('cancel');
    if (known && known.user_id !== me.id) return back('taken');
    await linkIdentity(db, key, who.subject, me.id, who.label);
    return back('linked');
  }

  let userId = known && known.user_id;
  if (!userId) {
    if (!who.email) {                         // メールを確認してもらうまで会員は作らない
      const pending = randomToken(32);
      await db.prepare(
        `INSERT INTO pending_identities (token, provider, subject, label, created_at, expires_at)
         VALUES (?,?,?,?,?,?)`
      ).bind(pending, key, who.subject, who.label, new Date().toISOString(), addMinutes(60)).run();
      return back('needemail', [shortCookie(PENDING_COOKIE, pending, 3600)]);
    }
    userId = await findOrCreateUser(db, who.email);
    await linkIdentity(db, key, who.subject, userId, who.label);
  }
  const session = await startSession(db, userId);
  return redirect(`${url.origin}${next || '/matsuwaru/member'}`, [clear, session]);
}
