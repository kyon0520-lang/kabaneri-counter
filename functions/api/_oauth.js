/** Google と X のログイン。どちらも OAuth 2.0 の認可コード＋PKCE */

export const PROVIDERS = {
  google: {
    name: 'Google',
    authorize: 'https://accounts.google.com/o/oauth2/v2/auth',
    token: 'https://oauth2.googleapis.com/token',
    scope: 'openid email',
    id: (env) => (env.GOOGLE_CLIENT_ID || '').trim(),
    secret: (env) => (env.GOOGLE_CLIENT_SECRET || '').trim(),
    extra: { prompt: 'select_account' },
    basicAuth: false,
    async profile(accessToken) {
      const p = await getJson('https://openidconnect.googleapis.com/v1/userinfo', accessToken);
      return {
        subject: String(p.sub || ''),
        email: p.email_verified === true || p.email_verified === 'true' ? p.email : null,
        label: p.email || null,
      };
    },
  },
  x: {
    name: 'X',
    authorize: 'https://x.com/i/oauth2/authorize',
    token: 'https://api.x.com/2/oauth2/token',
    // users.email は tweet.read と users.read を一緒に求める必要がある
    scope: 'users.read tweet.read users.email',
    id: (env) => (env.X_CLIENT_ID || '').trim(),
    secret: (env) => (env.X_CLIENT_SECRET || '').trim(),
    extra: {},
    basicAuth: true,
    async profile(accessToken) {
      const p = (await getJson('https://api.x.com/2/users/me?user.fields=confirmed_email', accessToken)).data || {};
      return {
        subject: String(p.id || ''),
        email: p.confirmed_email || null,
        label: p.username ? `@${p.username}` : null,
      };
    },
  },
};

async function getJson(url, token) {
  const res = await fetch(url, { headers: { authorization: `Bearer ${token}` } });
  if (!res.ok) throw new Error(`profile ${res.status}`);
  return res.json();
}

export const provider = (env, key) => {
  const p = Object.prototype.hasOwnProperty.call(PROVIDERS, key) ? PROVIDERS[key] : null;
  return p && p.id(env) && p.secret(env) ? p : null;
};

export const availableProviders = (env) => Object.keys(PROVIDERS).filter((k) => provider(env, k));

export const redirectUri = (request, key) =>
  `${new URL(request.url).origin}/api/auth/oauth/${key}/callback`;

export async function challenge(verifier) {
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
  return btoa(String.fromCharCode(...new Uint8Array(d)))
    .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export async function exchange(env, p, code, verifier, redirect) {
  const body = new URLSearchParams({
    grant_type: 'authorization_code', code, redirect_uri: redirect,
    code_verifier: verifier, client_id: p.id(env),
  });
  const headers = { 'content-type': 'application/x-www-form-urlencoded' };
  if (p.basicAuth) headers.authorization = `Basic ${btoa(`${p.id(env)}:${p.secret(env)}`)}`;
  else body.set('client_secret', p.secret(env));
  const res = await fetch(p.token, { method: 'POST', headers, body: body.toString() });
  const t = await res.json().catch(() => ({}));
  if (!res.ok || !t.access_token) throw new Error(`token ${res.status} ${t.error || ''}`);
  return t.access_token;
}
