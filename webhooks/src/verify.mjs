// HMAC-SHA256 over "<timestamp>.<raw body>", the Ops agent's scheme (its api/signing.py).
// Header X-Signature: sha256=<hex>. Calls more than 5 minutes old or ahead are refused (replay).

import { createHmac, timingSafeEqual } from 'node:crypto';

export const MAX_AGE_S = 300;

export function sign(secret, timestamp, body) {
  const mac = createHmac('sha256', secret);
  mac.update(`${timestamp}.`);
  mac.update(body);
  return `sha256=${mac.digest('hex')}`;
}

/** Why the call is refused, or null when the signature is good and fresh. body is a Buffer. */
export function verify(secret, timestamp, signature, body, nowS = Date.now() / 1000) {
  if (!timestamp || !signature) return 'missing signature headers';
  if (!/^\d{1,12}$/.test(timestamp)) return 'bad timestamp';
  if (Math.abs(nowS - Number(timestamp)) > MAX_AGE_S) return 'timestamp too old or too far ahead';
  const want = Buffer.from(sign(secret, timestamp, body));
  const got = Buffer.from(signature);
  if (got.length !== want.length || !timingSafeEqual(got, want)) return 'bad signature';
  return null;
}
