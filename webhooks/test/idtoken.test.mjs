import { test } from 'node:test';
import assert from 'node:assert/strict';
import { makeIdTokenHeader } from '../src/idtoken.mjs';

const jwtWithExp = (expSeconds) =>
  `h.${Buffer.from(JSON.stringify({ exp: expSeconds })).toString('base64url')}.s`;

function fakeMetadata(tokens) {
  const calls = [];
  const fetchImpl = async (url, opts) => {
    calls.push({ url, flavor: opts.headers['Metadata-Flavor'] });
    return { ok: true, status: 200, text: async () => tokens.shift() };
  };
  return { calls, fetchImpl };
}

test('no audience (laptop): no header and no metadata call', async () => {
  const { calls, fetchImpl } = fakeMetadata([]);
  assert.deepEqual(await makeIdTokenHeader('', fetchImpl)(), {});
  assert.equal(calls.length, 0);
});

test('token from the metadata server, cached while fresh', async () => {
  const now = 1_000_000_000_000;
  const token = jwtWithExp(now / 1000 + 3600);
  const { calls, fetchImpl } = fakeMetadata([token]);
  const header = makeIdTokenHeader('https://ops-api.example', fetchImpl, () => now);
  assert.deepEqual(await header(), { 'X-Serverless-Authorization': `Bearer ${token}` });
  await header();
  assert.equal(calls.length, 1);
  assert.equal(calls[0].flavor, 'Google');
  assert.match(calls[0].url, /audience=https%3A%2F%2Fops-api\.example/);
});

test('refetched when under 5 minutes are left', async () => {
  const now = 1_000_000_000_000;
  const old = jwtWithExp(now / 1000 + 60);
  const fresh = jwtWithExp(now / 1000 + 3600);
  const { calls, fetchImpl } = fakeMetadata([old, fresh]);
  const header = makeIdTokenHeader('https://ops-api.example', fetchImpl, () => now);
  await header();
  assert.deepEqual(await header(), { 'X-Serverless-Authorization': `Bearer ${fresh}` });
  assert.equal(calls.length, 2);
});

test('metadata error is thrown, not sent as a bad header', async () => {
  const fetchImpl = async () => ({ ok: false, status: 404, text: async () => '' });
  await assert.rejects(makeIdTokenHeader('https://ops-api.example', fetchImpl)(), /ID token: HTTP 404/);
});
