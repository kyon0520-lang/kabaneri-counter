/**
 * メールのリンクを踏んだときの受け口。
 * トークンを1回だけ使わせ、セッションのCookieを付けてアプリへ戻す。
 */
import { readCookie } from '../_auth.js';
import {
  findOrCreateUser, linkIdentity, startSession, redirect, shortCookie, PENDING_COOKIE,
} from '../_login.js';

function back(origin, status, next) {
  // 戻り先はここでもう一度確かめる。リンクの中身は書き換えられうるので、
  // 同じサイトのパス以外はカウンターに戻す（外への踏み台にしない）
  const safe = typeof next === 'string' && /^\/[A-Za-z0-9/_\-.]*$/.test(next)
    ? next : '/kabaneri-unato/';
  return `${origin}${safe}?login=${status}`;
}

export async function onRequestGet({ request, env }) {
  const url = new URL(request.url);
  const origin = url.origin;
  if (!env.DB) return Response.redirect(back(origin, 'error', ''), 302);

  const token = url.searchParams.get('t') || '';
  const next = url.searchParams.get('next') || '';
  const db = env.DB;

  const row = await db.prepare(
    `SELECT email, expires_at, used_at FROM login_tokens WHERE token = ?`
  ).bind(token).first();

  if (!row) return Response.redirect(back(origin, 'invalid', next), 302);
  if (row.used_at) return Response.redirect(back(origin, 'used', next), 302);
  if (Date.parse(row.expires_at) < Date.now()) {
    return Response.redirect(back(origin, 'expired', next), 302);
  }

  const now = new Date().toISOString();
  await db.prepare(`UPDATE login_tokens SET used_at = ? WHERE token = ?`).bind(now, token).run();

  // 初めてのアドレスならここで登録になる。
  // 保存と提供の同意は、登録する時点で得ている前提（画面側でまとめて示す）
  const userId = await findOrCreateUser(db, row.email);

  // X でメールが取れなかった人は、ここで X のアカウントを結び付ける。
  // 始めたのと同じブラウザ（Cookie がある）に限る。メールのリンクだけで結び付けると、
  // 他人のアドレスを入力して送りつけ、押させて乗っ取る手が使えてしまう
  const pending = readCookie(request, PENDING_COOKIE);
  const cookies = [];
  if (pending) {
    const p = await db.prepare(
      `SELECT provider, subject, label, expires_at FROM pending_identities WHERE token = ?`
    ).bind(pending).first();
    if (p && Date.parse(p.expires_at) > Date.now()) {
      await linkIdentity(db, p.provider, p.subject, userId, p.label);
    }
    await db.prepare(`DELETE FROM pending_identities WHERE token = ?`).bind(pending).run();
    cookies.push(shortCookie(PENDING_COOKIE, '', 0));
  }
  cookies.push(await startSession(db, userId));

  return redirect(back(origin, 'ok', next), cookies);
}
