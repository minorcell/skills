#!/usr/bin/env node
import { realpathSync } from 'node:fs';
import { chmod, mkdir, readFile, writeFile } from 'node:fs/promises';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';
import { buildTranscript } from './export-transcript.mjs';

const DEFAULT_AUTH_PATH = join(homedir(), '.cache', 'tencent-meeting-transcript', 'auth.json');
const DEFAULT_UA =
  'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';

function requireValue(condition, message) {
  if (!condition) throw new Error(message);
}

export function getDefaultAuthPath() {
  return DEFAULT_AUTH_PATH;
}

export function parseShareUrl(rawUrl) {
  const url = new URL(rawUrl);
  const id = url.searchParams.get('id') || url.searchParams.get('sharing_id') || '';
  const recordingId = url.searchParams.get('recording_id') || '';
  const lang = url.searchParams.get('lang') || 'zh';
  requireValue(Boolean(id), '分享链接缺少 id 参数。');
  return { origin: url.origin, id, recordingId, lang };
}

export async function loadAuth(authPath = DEFAULT_AUTH_PATH) {
  try {
    const raw = await readFile(authPath, 'utf8');
    return JSON.parse(raw);
  } catch (error) {
    if (error.code === 'ENOENT') return null;
    throw error;
  }
}

export async function saveAuth({ cookie, headers = {}, authPath = DEFAULT_AUTH_PATH }) {
  requireValue(typeof cookie === 'string' && cookie.trim().length > 0, 'Cookie 不能为空。');
  await mkdir(dirname(authPath), { recursive: true, mode: 0o700 });
  const payload = {
    cookie: cookie.trim(),
    headers,
    updatedAt: new Date().toISOString(),
  };
  await writeFile(authPath, JSON.stringify(payload, null, 2) + '\n', { encoding: 'utf8', mode: 0o600 });
  await chmod(authPath, 0o600);
  return authPath;
}

function buildRequestHeaders(auth, shareOrigin = 'https://meeting.tencent.com') {
  const headers = {
    accept: 'application/json, text/plain, */*',
    'user-agent': DEFAULT_UA,
    referer: `${shareOrigin}/`,
    ...(auth?.headers || {}),
  };
  if (auth?.cookie) {
    headers.cookie = auth.cookie;
  }
  return headers;
}

async function resolveRecordingId({ origin, id, headers }) {
  const detailUrl = `${origin}/wemeet-cloudrecording-webapi/v1/recordings/common-record-info?id=${encodeURIComponent(id)}`;
  const res = await fetch(detailUrl, { headers });
  if (res.status === 401 || res.status === 403) {
    throw new Error(`认证失败（HTTP ${res.status}），请重新登录后更新本地 Cookie 缓存。`);
  }
  if (res.ok) {
    const data = await res.json().catch(() => null);
    const recId =
      data?.recording_id ||
      data?.data?.recording_id ||
      data?.recording_info?.recording_id ||
      data?.recordings?.[0]?.recording_id;
    if (recId) return String(recId);
  }
  return '';
}

export async function fetchMinutesPages({
  shareUrl,
  auth,
  recordingId: explicitRecordingId = '',
  lang: explicitLang = '',
  limit = 50,
  fetchImpl = fetch,
}) {
  requireValue(auth?.cookie, '缺少有效 Cookie，请先通过 --save-auth 或 --cookie 提供。');
  const parsed = parseShareUrl(shareUrl);
  const headers = buildRequestHeaders(auth, parsed.origin);
  const lang = explicitLang || parsed.lang || 'zh';
  let recordingId = explicitRecordingId || parsed.recordingId;
  if (!recordingId && fetchImpl === fetch) {
    recordingId = await resolveRecordingId({ origin: parsed.origin, id: parsed.id, headers });
  }

  const pages = [];
  let startPid = 0;
  while (true) {
    const params = new URLSearchParams({
      id: parsed.id,
      lang,
      limit: String(limit),
      start_pid: String(startPid),
    });
    if (recordingId) {
      params.set('recording_id', recordingId);
    }
    const apiUrl = `${parsed.origin}/wemeet-cloudrecording-webapi/v1/minutes/detail?${params}`;
    const res = await fetchImpl(apiUrl, { headers });
    if (res.status === 401 || res.status === 403) {
      throw new Error(`转写接口鉴权失败（HTTP ${res.status}），请更新本地 Cookie 缓存。`);
    }
    if (!res.ok) {
      throw new Error(`转写接口请求失败：HTTP ${res.status}`);
    }
    const data = await res.json();
    if (data?.code === 401 || data?.code === 403 || data?.code === 10001) {
      throw new Error(`转写接口返回未登录/无权限（code=${data.code}），请重新登录更新 Cookie。`);
    }
    requireValue(data?.code === 0, `转写接口返回错误：code=${data?.code}`);
    const paragraphs = data?.minutes?.paragraphs;
    requireValue(Array.isArray(paragraphs), '转写响应缺少 minutes.paragraphs。');
    pages.push({
      code: data.code,
      more: Boolean(data.more),
      minutes: {
        paragraphs: paragraphs.map(p => ({
          pid: p.pid,
          start_time: p.start_time,
          end_time: p.end_time,
          speaker: { user_name: p.speaker?.user_name },
          sentences: (p.sentences || []).map(s => ({
            words: (s.words || []).map(w => ({ text: w.text })),
          })),
        })),
      },
    });
    if (!data.more) break;
    requireValue(paragraphs.length > 0, 'more 为 true 但本页段落为空，无法继续翻页。');
    const lastPid = Number(paragraphs.at(-1).pid);
    requireValue(Number.isSafeInteger(lastPid) && lastPid >= startPid, '无法推进分页游标 start_pid。');
    startPid = lastPid + 1;
  }
  return pages;
}

export async function main(args = process.argv.slice(2)) {
  const { values } = parseArgs({
    args,
    options: {
      url: { type: 'string', short: 'u' },
      output: { type: 'string', short: 'o' },
      cookie: { type: 'string', short: 'c' },
      'auth-file': { type: 'string' },
      'save-auth': { type: 'boolean' },
      'recording-id': { type: 'string' },
      lang: { type: 'string' },
      limit: { type: 'string' },
      'save-pages': { type: 'string' },
      help: { type: 'boolean', short: 'h' },
    },
    allowPositionals: false,
  });

  if (values.help) {
    console.log(
      'Usage:\n' +
        '  Save cookie: node fetch-transcript.mjs --save-auth --cookie "..."\n' +
        '  Fetch & export: node fetch-transcript.mjs --url "<share_url>" --output "<out.txt>" [--cookie "..."]'
    );
    return;
  }

  const authPath = values['auth-file'] ? resolve(values['auth-file']) : DEFAULT_AUTH_PATH;

  if (values['save-auth']) {
    const savedPath = await saveAuth({ cookie: values.cookie, authPath });
    console.log(JSON.stringify({ savedAuth: savedPath }, null, 2));
    if (!values.url) return;
  }

  requireValue(values.url && values.output, '请指定 --url 分享链接与 --output 输出路径。');
  const auth = values.cookie
    ? { cookie: values.cookie, headers: {} }
    : await loadAuth(authPath);
  requireValue(auth?.cookie, `未找到本地认证缓存（${authPath}），请先登录并传入 --save-auth --cookie。`);

  const limit = values.limit ? Number(values.limit) : 50;
  const pages = await fetchMinutesPages({
    shareUrl: values.url,
    auth,
    recordingId: values['recording-id'] || '',
    lang: values.lang || '',
    limit,
  });

  if (values['save-pages']) {
    await writeFile(resolve(values['save-pages']), JSON.stringify(pages, null, 2), 'utf8');
  }

  const { text, report } = buildTranscript(pages);
  const output = resolve(values.output);
  await writeFile(output, text, { encoding: 'utf8', flag: 'wx' });
  requireValue((await readFile(output, 'utf8')) === text, '导出文件回读校验失败。');
  console.log(JSON.stringify({ output, ...report }, null, 2));
}

if (
  typeof process !== 'undefined' &&
  process.argv[1] &&
  import.meta.url === pathToFileURL(realpathSync(resolve(process.argv[1]))).href
) {
  main().catch(error => {
    const message = error.code === 'EEXIST' ? '目标文件已存在，未覆盖。' : error.message;
    console.error(`拉取导出失败：${message}`);
    process.exitCode = 1;
  });
}
