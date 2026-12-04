/** Google / X のログイン画面へ送り出す。?link=1 は、ログイン中の会員に方法を追加する */
import { randomToken } from '../../../_auth.js';
import { provider, redirectUri, challenge } from '../../../_oauth.js';
import { redirect, shortCookie, safeNext, OAUTH_COOKIE } from '../../../_login.js';

export async function onRequestGet({ request, env, params }) {
  const url = new URL(request.url);
  const p = provider(env, params.provider);
  if (!p || !env.DB) return redirect(`${url.origin}/matsuwaru/member?login=unavailable`);

  const state = randomToken(16);
  const verifier = randomToken(32);
  const keep = btoa(JSON.stringify({
    p: params.provider, s: state, v: verifier,
    n: safeNext(url.searchParams.get('next')), l: url.searchParams.get('link') === '1',
  }));
  const q = new URLSearchParams({
    response_type: 'code', client_id: p.id(env),
    redirect_uri: redirectUri(request, params.provider), scope: p.scope, state,
    code_challenge: await challenge(verifier), code_challenge_method: 'S256', ...p.extra,
  });
  return redirect(`${p.authorize}?${q}`, [shortCookie(OAUTH_COOKIE, keep, 600)]);
}
