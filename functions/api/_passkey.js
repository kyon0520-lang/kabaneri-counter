/**
 * パスキー（WebAuthn）の確認。ライブラリを使わず、必要な範囲だけを確かめる。
 * 公開鍵はブラウザの getPublicKey()（SPKI形式）で受け取るので、CBOR は読まない。
 */
export const ALGS = {
  '-7': { name: 'ECDSA', namedCurve: 'P-256' },
  '-257': { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' },
};

export const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)))
  .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

export function unb64u(s) {
  const t = atob(String(s || '').replace(/-/g, '+').replace(/_/g, '/'));
  return Uint8Array.from(t, (c) => c.charCodeAt(0));
}

const sha256 = async (bytes) => new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);

export const rpId = (request) => new URL(request.url).hostname;

export async function newChallenge(db, kind, userId) {
  const a = new Uint8Array(32);
  crypto.getRandomValues(a);
  const challenge = b64u(a);
  await db.prepare(`DELETE FROM passkey_challenges WHERE expires_at < ?`).bind(new Date().toISOString()).run();
  await db.prepare(
    `INSERT INTO passkey_challenges (challenge, kind, user_id, expires_at) VALUES (?,?,?,?)`
  ).bind(challenge, kind, userId, new Date(Date.now() + 5 * 60 * 1000).toISOString()).run();
  return challenge;
}

/** clientDataJSON と authenticatorData を確かめる。だめなら例外 */
export async function checkResponse(request, db, kind, clientDataB64, authDataB64) {
  const clientData = unb64u(clientDataB64);
  const c = JSON.parse(new TextDecoder().decode(clientData));
  if (c.type !== (kind === 'register' ? 'webauthn.create' : 'webauthn.get')) throw new Error('type');
  if (c.origin !== new URL(request.url).origin) throw new Error('origin');

  const ch = await db.prepare(
    `SELECT user_id, expires_at FROM passkey_challenges WHERE challenge = ? AND kind = ?`
  ).bind(String(c.challenge), kind).first();
  if (!ch || Date.parse(ch.expires_at) < Date.now()) throw new Error('challenge');
  await db.prepare(`DELETE FROM passkey_challenges WHERE challenge = ?`).bind(c.challenge).run();

  const authData = unb64u(authDataB64);
  if (authData.length < 37) throw new Error('authData');
  if (!same(authData.slice(0, 32), await sha256(new TextEncoder().encode(rpId(request))))) throw new Error('rpId');
  const flags = authData[32];
  if (!(flags & 0x01) || !(flags & 0x04)) throw new Error('user not verified');   // UP と UV
  return { clientData, authData, userId: ch.user_id };
}

/** 登録時の authenticatorData から credential id を取り出す */
export function credentialId(authData) {
  if (!(authData[32] & 0x40) || authData.length < 55) throw new Error('no credential');
  const len = (authData[53] << 8) | authData[54];
  if (!len || authData.length < 55 + len) throw new Error('bad credential');
  return b64u(authData.slice(55, 55 + len));
}

/** ES256 の署名は DER で来るが、WebCrypto は r と s を並べた64バイトを求める */
function derToRaw(der) {
  const out = new Uint8Array(64);
  let i = 2;
  for (const at of [0, 32]) {
    if (der[i] !== 0x02) throw new Error('signature');
    const len = der[i + 1];
    let v = der.slice(i + 2, i + 2 + len);
    while (v.length > 32 && v[0] === 0) v = v.slice(1);
    if (v.length > 32) throw new Error('signature');
    out.set(v, at + 32 - v.length);
    i += 2 + len;
  }
  return out;
}

export const importKey = (spkiB64, alg) =>
  crypto.subtle.importKey('spki', unb64u(spkiB64), ALGS[String(alg)], false, ['verify']);

export async function verifyAssertion(key, publicKey, authData, clientData, signatureB64) {
  const hash = await sha256(clientData);
  const data = new Uint8Array(authData.length + hash.length);
  data.set(authData); data.set(hash, authData.length);
  const ec = String(key.alg) === '-7';
  const sig = unb64u(signatureB64);
  return crypto.subtle.verify(
    ec ? { name: 'ECDSA', hash: 'SHA-256' } : { name: 'RSASSA-PKCS1-v1_5' },
    publicKey, ec ? derToRaw(sig) : sig, data);
}
