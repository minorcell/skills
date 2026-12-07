#!/usr/bin/env node
import { realpathSync } from 'node:fs';
import { readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

function requireValue(condition, message) {
  if (!condition) throw new Error(message);
}

export function formatTimestamp(milliseconds) {
  requireValue(Number.isSafeInteger(milliseconds) && milliseconds >= 0,
    '时间戳必须是非负整数毫秒。');
  const seconds = Math.floor(milliseconds / 1000);
  return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map(value => String(value).padStart(2, '0')).join(':');
}

function normalizeParagraph(paragraph) {
  const rawPid = paragraph?.pid;
  requireValue((typeof rawPid === 'string' && /^\d+$/.test(rawPid)) ||
    (typeof rawPid === 'number' && Number.isSafeInteger(rawPid) && rawPid >= 0),
  '段落缺少有效的数字 pid，无法证明完整性。');
  const pid = Number(rawPid);
  requireValue(Number.isSafeInteger(pid), '段落 pid 超出安全整数范围。');
  const start = paragraph.start_time;
  const end = paragraph.end_time;
  formatTimestamp(start);
  formatTimestamp(end);
  requireValue(end >= start, `段落 ${pid} 的结束时间早于开始时间。`);
  requireValue(Array.isArray(paragraph.sentences), `段落 ${pid} 缺少 sentences。`);
  const text = paragraph.sentences.map(sentence => {
    requireValue(Array.isArray(sentence?.words), `段落 ${pid} 的句子缺少 words。`);
    return sentence.words.map(word => {
      requireValue(typeof word?.text === 'string', `段落 ${pid} 的词缺少 text。`);
      return word.text;
    }).join('');
  }).join('');
  const name = paragraph.speaker?.user_name;
  requireValue(name === undefined || name === null || typeof name === 'string',
    `段落 ${pid} 的发言人名称类型无效。`);
  const speaker = name || '未知发言人';
  requireValue(!/[\r\n]/.test(speaker), `段落 ${pid} 的发言人名称含换行。`);
  return { pid, start, end, speaker, text };
}

export function buildTranscript(pages) {
  requireValue(Array.isArray(pages) && pages.length > 0, '至少需要一个转写响应。');
  const paragraphs = new Map();
  let duplicateCount = 0;
  for (const [pageIndex, page] of pages.entries()) {
    requireValue(page?.code === 0, `第 ${pageIndex + 1} 页转写接口未成功。`);
    requireValue(typeof page.more === 'boolean', `第 ${pageIndex + 1} 页缺少 more 标记。`);
    requireValue(Array.isArray(page.minutes?.paragraphs),
      `第 ${pageIndex + 1} 页缺少 minutes.paragraphs。`);
    for (const raw of page.minutes.paragraphs) {
      const paragraph = normalizeParagraph(raw);
      const previous = paragraphs.get(paragraph.pid);
      if (previous) {
        requireValue(JSON.stringify(previous) === JSON.stringify(paragraph),
          `段落 ${paragraph.pid} 在不同响应中内容冲突，请重新核对来源。`);
        duplicateCount += 1;
      } else {
        paragraphs.set(paragraph.pid, paragraph);
      }
    }
  }
  requireValue(pages.at(-1).more === false, '分页尚未结束，最后一页必须为 more: false。');
  const ordered = [...paragraphs.values()].sort((a, b) => a.pid - b.pid);
  requireValue(ordered.length > 0, '该响应没有转写段落。');
  for (const [index, paragraph] of ordered.entries()) {
    requireValue(paragraph.pid === index, `转写不完整：缺少从 0 开始的连续段落 ${index}。`);
  }
  requireValue(ordered.some(paragraph => paragraph.text.length > 0), '该响应没有转写文字。');
  const text = ordered.map(p => `${p.speaker}(${formatTimestamp(p.start)}): ${p.text}`)
    .join('\n\n') + '\n';
  return {
    text,
    report: {
      pages: pages.length,
      paragraphs: ordered.length,
      duplicateParagraphs: duplicateCount,
      firstStart: formatTimestamp(ordered[0].start),
      lastStart: formatTimestamp(ordered.at(-1).start),
      lastEnd: formatTimestamp(ordered.at(-1).end),
      speakers: [...new Set(ordered.map(p => p.speaker))],
      characters: text.length,
    },
  };
}

export async function main(args = process.argv.slice(2)) {
  const { values } = parseArgs({
    args,
    options: {
      input: { type: 'string', multiple: true, short: 'i' },
      output: { type: 'string', short: 'o' },
      help: { type: 'boolean', short: 'h' },
    },
    allowPositionals: false,
  });
  if (values.help) {
    console.log('Usage: node export-transcript.mjs --input pages.json [--input next.json] --output transcript.txt');
    return;
  }
  requireValue(values.input?.length > 0 && values.output,
    '请指定 --input 响应文件和 --output TXT 路径。');
  const pages = [];
  for (const input of values.input) {
    const data = JSON.parse((await readFile(input, 'utf8')).replace(/^\uFEFF/, ''));
    pages.push(...(Array.isArray(data) ? data : [data]));
  }
  const { text, report } = buildTranscript(pages);
  const output = resolve(values.output);
  await writeFile(output, text, { encoding: 'utf8', flag: 'wx' });
  requireValue(await readFile(output, 'utf8') === text, '导出文件回读校验失败。');
  console.log(JSON.stringify({ output, ...report }, null, 2));
}

if (typeof process !== 'undefined' && process.argv[1] &&
    import.meta.url === pathToFileURL(realpathSync(resolve(process.argv[1]))).href) {
  main().catch(error => {
    // 不输出原始输入，避免把会议内容或认证字段带入日志。
    const message = error instanceof SyntaxError ? '输入文件不是有效 JSON。'
      : error.code === 'EEXIST' ? '目标文件已存在，未覆盖。'
      : error.message;
    console.error(`导出失败：${message}`);
    process.exitCode = 1;
  });
}
