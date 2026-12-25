import test from 'node:test';
import assert from 'node:assert/strict';
import { getAuthErrorMessage } from '../src/api/apiError.ts';

test('timeouts and network failures offer actionable bilingual recovery', () => {
  assert.match(getAuthErrorMessage({code:'ECONNABORTED'},'fallback','en'), /did not respond in time/);
  assert.match(getAuthErrorMessage({code:'ERR_NETWORK'},'fallback','bn'), /সার্ভার/);
  assert.match(getAuthErrorMessage({response:{status:504}},'fallback','en'), /try signing in before creating another account/);
});

test('auth and validation errors retain server details', () => {
  assert.equal(getAuthErrorMessage({response:{status:401,data:{detail:'Invalid username or password'}}},'fallback','en'),'Invalid username or password');
  assert.equal(getAuthErrorMessage({response:{status:422,data:{detail:[{loc:['body','email'],msg:'Invalid email'}]}}},'fallback','en'),'email: Invalid email');
  assert.equal(getAuthErrorMessage({response:{status:503,data:{detail:'Google sign-in is unavailable.'}}},'fallback','en'),'Google sign-in is unavailable.');
});
