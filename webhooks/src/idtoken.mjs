// Week 11: Google ID token for calls to the private Ops agent service on Cloud Run.
// Read from the metadata server as the service account this receiver runs as; cached until
// 5 minutes before it expires. Sent as X-Serverless-Authorization: Cloud Run checks and strips it,
// so the HMAC headers reach the Ops agent as before. With no audience set (laptop) there is no header.

const METADATA = 'http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity';
const REFRESH_MS = 5 * 60 * 1000;

export function makeIdTokenHeader(audience, fetchImpl = fetch, now = () => Date.now()) {
  let cached = null; // { token, expMs }
  return async function idTokenHeader() {
    if (!audience) return {};
    if (!cached || cached.expMs - REFRESH_MS < now()) {
      const res = await fetchImpl(`${METADATA}?audience=${encodeURIComponent(audience)}&format=full`, {
        headers: { 'Metadata-Flavor': 'Google' },
        signal: AbortSignal.timeout(5_000),
      });
      if (!res.ok) throw new Error(`ID token: HTTP ${res.status}`);
      const token = (await res.text()).trim();
      const payload = JSON.parse(Buffer.from(token.split('.')[1] ?? '', 'base64url').toString('utf8'));
      cached = { token, expMs: payload.exp * 1000 };
    }
    return { 'X-Serverless-Authorization': `Bearer ${cached.token}` };
  };
}
