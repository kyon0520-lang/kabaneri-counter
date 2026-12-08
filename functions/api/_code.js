/**
 * メールに付ける6桁コード。ホーム画面のアプリはメールのリンクが Safari で開いてしまうので、
 * 同じメールのコードを手で入れてログインできるようにする。
 */
export const CODE_ATTEMPTS = 5;        // 1つのコードを試せる回数
export const CODE_DAILY_FAILS = 20;    // 同じアドレスで1日に間違えられる回数

export function newCode() {
  const a = new Uint32Array(1);
  // 偏りが出ないよう、100万の倍数からはみ出た値は引き直す
  do { crypto.getRandomValues(a); } while (a[0] >= 4294000000);
  return String(a[0] % 1000000).padStart(6, '0');
}

export async function hashCode(token, code) {
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(`${token}:${code}`));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, '0')).join('');
}
