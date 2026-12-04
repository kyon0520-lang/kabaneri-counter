/**
 * まつわるチェッカーを会員だけに見せる。
 *
 * env.MATSUWARU_PAYWALL が 'on' のときだけ働く（それまでは今までどおり全員に見える）。
 * 見せてよいものを並べ、残りはすべて会員の確認を通す。新しいファイルが増えても漏れないように。
 *
 * functions/matsuwaru/ ではなくルートの _middleware から呼ぶのは、
 * /%6Datsuwaru/ のような書き方でも確実にここを通すため。
 */
import { currentUser } from './_auth.js';
import { activeSubscription } from './_billing.js';

// 画面では使わない元データと作業ファイル。会員制の有無にかかわらず配らない
const INTERNAL = /^\/matsuwaru\/(.*\/)?(src|_old|cache)\/|\.(py|pyc|md)$|\/(raw\.json|stores\.json|date_overrides\.json|requirements\.txt|\.[^/]+)$/;

// 会員でなくても必要なもの：店舗一覧、会員ページ、ホーム画面アイコンと PWA の部品
const OPEN = /^\/matsuwaru(\/|\/index(\.html)?|\/member(\.html)?)?$|^\/matsuwaru\/[a-z0-9-]+\/([a-z0-9-]+\.png|manifest\.webmanifest|sw\.js)$/;

export function normalizePath(pathname) {
  let p = pathname;
  try { p = decodeURIComponent(p); } catch (e) {}
  const out = [];
  for (const seg of p.replace(/\\/g, '/').split('/')) {
    if (seg === '..') out.pop();
    else if (seg !== '.' && seg !== '') out.push(seg);
  }
  const joined = `/${out.join('/')}`;
  return (p.endsWith('/') && joined !== '/' ? `${joined}/` : joined).toLowerCase();
}

const text = (body, status) => new Response(body, {
  status, headers: { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' },
});

const ACCOUNT_LINK = '<p style="text-align:center;margin:0;padding:18px 20px 28px;font-size:12.5px">'
  + '<a href="/matsuwaru/member" style="color:#93aac4">会員ページ（支払い・解約・ログアウト）</a></p>';

export async function guardMatsuwaru(context) {
  const { request, env } = context;
  const url = new URL(request.url);
  const path = normalizePath(url.pathname);
  if (path !== '/matsuwaru' && !path.startsWith('/matsuwaru/')) return context.next();
  if (INTERNAL.test(path)) return text('Not found', 404);
  if (env.MATSUWARU_PAYWALL !== 'on' || OPEN.test(path)) return context.next();

  const isData = /\/data(\/|$)/.test(path) || /\.(json|txt|csv)$/.test(path);
  if (!env.DB) return text('準備中です', 503);

  let allowed = false;
  try {
    const user = await currentUser(request, env.DB);
    allowed = !!(user && await activeSubscription(env, user.id));
  } catch (e) {
    console.error(e.message);
    return text('会員の確認ができませんでした。時間をおいて開き直してください', 503);
  }

  if (!allowed) {
    if (isData) return text('会員限定です', 401);
    const next = /^\/[a-z0-9/_\-.]*$/.test(path) ? `?next=${encodeURIComponent(path)}` : '';
    return new Response(null, {
      status: 302, headers: { location: `${url.origin}/matsuwaru/member${next}`, 'cache-control': 'no-store' },
    });
  }

  // 304 が返ると下の書き換えができないので、条件付きの取得はやめる
  const headers = new Headers(request.headers);
  headers.delete('if-none-match');
  headers.delete('if-modified-since');
  const res = await context.next(new Request(request, { headers }));
  const out = new Headers(res.headers);
  out.set('cache-control', 'private, no-store');
  out.delete('etag');

  if (!(out.get('content-type') || '').includes('text/html') || res.status !== 200) {
    return new Response(res.body, { status: res.status, headers: out });
  }
  // 会員の画面には広告を出さず、会員ページへの道を足す
  const html = (await res.text())
    .replace(/<script[^>]*pagead2\.googlesyndication\.com[^>]*><\/script>\s*/g, '')
    .replace('</body>', `${ACCOUNT_LINK}</body>`);
  out.delete('content-length');
  return new Response(html, { status: 200, headers: out });
}
