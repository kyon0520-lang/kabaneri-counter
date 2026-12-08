/**
 * ログイン用のリンクをメールで送る。
 *
 * 「そのアドレスは登録されていません」とは返さない。返すと、
 * どのアドレスが登録済みかを外から調べられてしまうため、
 * 登録済みでも未登録でも同じ応答にする（未登録なら初回登録を兼ねる）。
 */
import {
  json, normalizeEmail, randomToken, LOGIN_TTL_MIN, addMinutes,
} from '../_auth.js';
import { newCode, hashCode } from '../_code.js';

const SUBJECT = 'みんなのスロット ログイン';

function mailHtml(link, code) {
  return `<div style="font-family:-apple-system,BlinkMacSystemFont,'Hiragino Sans',sans-serif;line-height:1.9;color:#16283f">
  <p>下のボタンを押すと、みんなのスロットにログインします。</p>
  <p style="margin:24px 0">
    <a href="${link}" style="background:#2f6bd8;color:#fff;text-decoration:none;
       border-radius:10px;padding:14px 22px;font-weight:700;display:inline-block">ログインする</a>
  </p>
  ${code ? `<p>ホーム画面のアプリで使うときは、この6桁のコードを入力してください。</p>
  <p style="font-size:28px;font-weight:700;letter-spacing:6px;margin:8px 0 20px">${code}</p>` : ''}
  <p style="font-size:13px;color:#667">このリンクは${LOGIN_TTL_MIN}分で使えなくなります。1回だけ使えます。</p>
  <p style="font-size:13px;color:#667">心当たりがない場合は、このメールを捨ててください。押さなければ何も起きません。</p>
</div>`;
}

async function sendMail(env, to, link, code) {
  // 貼り付けのときに改行や空白が混ざることがある。そのままヘッダーに入れると
  // 不正な値になって fetch が例外を投げ、502 のまま原因が分からなくなる
  const key = (env.RESEND_API_KEY || '').trim();
  const from = (env.MAIL_FROM || 'みんなのスロット <login@send.minnanoslot.com>').trim();
  if (!key) return { sent: false, reason: 'no-key' };

  let res;
  try {
    res = await fetch('https://api.resend.com/emails', {
      method: 'POST',
      headers: {
        authorization: `Bearer ${key}`,
        'content-type': 'application/json',
      },
      body: JSON.stringify({
        from, to: [to], subject: SUBJECT,
        html: mailHtml(link, code),
        text: `みんなのスロットにログインします。\n${link}\n\n${code ? `6桁のコード: ${code}\n\n` : ''}このリンクは${LOGIN_TTL_MIN}分で使えなくなります。`,
      }),
    });
  } catch (e) {
    // 落ちたままにすると、利用者には素の502が見える。理由を残して普通に返す
    return { sent: false, reason: 'fetch-failed', detail: String(e && e.message || e) };
  }

  if (!res.ok) {
    let detail = '';
    try { detail = await res.text(); } catch (e) {}
    return { sent: false, reason: `resend-${res.status}`, detail };
  }
  return { sent: true };
}

export async function onRequestPost({ request, env }) {
  if (!env.DB) return json({ ok: false, error: 'サーバー側の設定が未完了です' }, 503);

  let body;
  try { body = await request.json(); } catch (e) { return json({ ok: false, error: '形式が不正です' }, 400); }

  const email = normalizeEmail(body && body.email);
  if (!email) return json({ ok: false, error: 'メールアドレスの形式が正しくありません' }, 400);

  const db = env.DB;

  // 同じアドレスへ立て続けに送らない。踏み台にされるのを防ぐ
  const recent = await db.prepare(
    `SELECT COUNT(*) AS n FROM login_tokens WHERE email = ? AND created_at > ?`
  ).bind(email, new Date(Date.now() - 10 * 60 * 1000).toISOString()).first();
  if (recent && recent.n >= 3) {
    return json({ ok: false, error: '送信が続いています。少し待ってからお試しください' }, 429);
  }

  const token = randomToken(32);
  await db.prepare(
    `INSERT INTO login_tokens (token, email, created_at, expires_at) VALUES (?,?,?,?)`
  ).bind(token, email, new Date().toISOString(), addMinutes(LOGIN_TTL_MIN)).run();

  // コードの保存に失敗しても（テーブルが無いなど）、リンクでのログインは送る
  let code = newCode();
  try {
    await db.prepare(
      `INSERT INTO login_codes (token, email, code_hash, created_at, expires_at) VALUES (?,?,?,?,?)`
    ).bind(token, email, await hashCode(token, code), new Date().toISOString(), addMinutes(LOGIN_TTL_MIN)).run();
  } catch (e) {
    console.error('login code', e.message);
    code = '';
  }

  const origin = new URL(request.url).origin;
  // 戻り先。外のサイトへ飛ばされないよう、同じサイトのパスだけ受け付ける
  const next = typeof body.next === 'string' && /^\/[A-Za-z0-9/_\-.]*$/.test(body.next)
    ? body.next : '';
  const link = `${origin}/api/auth/verify?t=${token}`
    + (next ? `&next=${encodeURIComponent(next)}` : '');

  const r = await sendMail(env, email, link, code);

  // メール基盤を用意する前でも通しで試せるようにする。
  // DEV_LOGIN を明示的に立てたときだけ、リンクをそのまま返す。
  // 立てたままだと誰でも他人になりすませるので、本番では絶対に設定しない
  if (!r.sent && env.DEV_LOGIN === '1') {
    // 設定を詰めている間だけ、送れなかった理由も返す。
    // DEV_LOGIN を外せば一緒に出なくなる
    return json({
      ok: true, sent: false, devLink: link,
      note: 'DEV_LOGIN が有効です', reason: r.reason, detail: r.detail,
    });
  }
  if (!r.sent) {
    return json({
      ok: false, error: 'メールを送れませんでした。時間をおいてお試しください',
      reason: r.reason,
    });
  }
  return json({ ok: true, sent: true });
}
