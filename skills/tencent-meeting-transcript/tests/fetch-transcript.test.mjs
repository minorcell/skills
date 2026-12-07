import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm, stat } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import {
  fetchMinutesPages,
  loadAuth,
  parseShareUrl,
  saveAuth,
} from '../scripts/fetch-transcript.mjs';

test('parseShareUrl 提取 origin、id、lang 和可选 recording_id', () => {
  const parsed = parseShareUrl(
    'https://meeting.tencent.com/meeting-record/shares?id=aec6c95b-005b-438e-bd18-d1f596693405&record_type=2'
  );
  assert.equal(parsed.origin, 'https://meeting.tencent.com');
  assert.equal(parsed.id, 'aec6c95b-005b-438e-bd18-d1f596693405');
  assert.equal(parsed.lang, 'zh');
  assert.equal(parsed.recordingId, '');
});

test('saveAuth 与 loadAuth 支持本地持久化及 0600 权限', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'tencent-auth-test-'));
  const authPath = join(dir, 'auth.json');
  try {
    await saveAuth({ cookie: 'wemeet_uid=123; session=abc', authPath });
    const info = await stat(authPath);
    assert.equal(info.mode & 0o777, 0o600);
    const loaded = await loadAuth(authPath);
    assert.equal(loaded.cookie, 'wemeet_uid=123; session=abc');
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test('fetchMinutesPages 自动按 start_pid 分页直到 more=false', async () => {
  const calls = [];
  const mockFetch = async url => {
    calls.push(url);
    const u = new URL(url);
    const startPid = Number(u.searchParams.get('start_pid'));
    if (startPid === 0) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          code: 0,
          more: true,
          minutes: {
            paragraphs: [
              {
                pid: '0',
                start_time: 1000,
                end_time: 2000,
                speaker: { user_name: '甲' },
                sentences: [{ words: [{ text: '第一段。' }] }],
              },
            ],
          },
        }),
      };
    }
    return {
      ok: true,
      status: 200,
      json: async () => ({
        code: 0,
        more: false,
        minutes: {
          paragraphs: [
            {
              pid: '1',
              start_time: 2500,
              end_time: 3500,
              speaker: { user_name: '乙' },
              sentences: [{ words: [{ text: '第二段。' }] }],
            },
          ],
        },
      }),
    };
  };

  const pages = await fetchMinutesPages({
    shareUrl: 'https://meeting.tencent.com/meeting-record/shares?id=test-id&recording_id=rec-1',
    auth: { cookie: 'sid=test' },
    fetchImpl: mockFetch,
  });

  assert.equal(calls.length, 2);
  assert.match(calls[0], /start_pid=0/);
  assert.match(calls[1], /start_pid=1/);
  assert.equal(pages.length, 2);
  assert.equal(pages[1].more, false);
});
