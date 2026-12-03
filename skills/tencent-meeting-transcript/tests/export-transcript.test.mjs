import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, readFile, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { buildTranscript } from '../scripts/export-transcript.mjs';

function paragraph(pid, text = '原文。', start = pid * 1000) {
  return {
    pid: String(pid), start_time: start, end_time: start + 900,
    speaker: { user_name: '发言人甲' },
    sentences: [{ words: [{ text }] }],
  };
}
const page = (paragraphs, more = false) => ({ code: 0, more, minutes: { paragraphs } });

test('合并重叠分页，保持词和句子原文，区分末段开始与结束', () => {
  const first = paragraph(0, '中文 English', 80953);
  first.sentences.push({ words: [{ text: '，' }, { text: '不要润色。' }] });
  const last = paragraph(1, '结束。', 4049912);
  last.end_time = 4054072;
  const result = buildTranscript([page([first, last], true), page([last])]);
  assert.equal(result.text, '发言人甲(00:01:20): 中文 English，不要润色。\n\n发言人甲(01:07:29): 结束。\n');
  assert.equal(result.report.paragraphs, 2);
  assert.equal(result.report.duplicateParagraphs, 1);
  assert.equal(result.report.lastStart, '01:07:29');
  assert.equal(result.report.lastEnd, '01:07:34');
});

test('拒绝缺首页、缺中间段、未完成分页和冲突重复段', () => {
  assert.throws(() => buildTranscript([page([paragraph(1)])]), /段落 0/);
  assert.throws(() => buildTranscript([page([paragraph(0), paragraph(2)])]), /段落 1/);
  assert.throws(() => buildTranscript([page([paragraph(0)], true)]), /分页尚未结束/);
  assert.throws(() => buildTranscript([
    page([paragraph(0)], true), page([paragraph(0, '不同版本。')]),
  ]), /内容冲突/);
});

test('拒绝接口失败、错误结构、空转写和无效时间', () => {
  assert.throws(() => buildTranscript([{ ...page([]), code: 401 }]), /未成功/);
  assert.throws(() => buildTranscript([{ code: 0, minutes: { paragraphs: [] } }]), /more/);
  assert.throws(() => buildTranscript([page([])]), /没有转写段落/);
  assert.throws(() => buildTranscript([page([paragraph(0, '')])]), /没有转写文字/);
  assert.throws(() => buildTranscript([page([paragraph(0, '原文。', -1)])]), /时间戳/);
  const bad = paragraph(0);
  delete bad.sentences[0].words[0].text;
  assert.throws(() => buildTranscript([page([bad])]), /缺少 text/);
});

test('不把内部账户标识当作发言人或导出到文本', () => {
  const unknown = paragraph(0);
  unknown.speaker = { user_id: 'synthetic-internal-user', user_key: 'synthetic-secret' };
  assert.equal(buildTranscript([page([unknown])]).text, '未知发言人(00:00:00): 原文。\n');
});

test('CLI 支持 BOM、多输入文件、UTF-8 回读，并拒绝覆盖已有文件', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'meeting-transcript-test-'));
  try {
    const input1 = join(directory, 'first.json');
    const input2 = join(directory, 'last.json');
    const output = join(directory, 'result.txt');
    const script = fileURLToPath(new URL('../scripts/export-transcript.mjs', import.meta.url));
    await writeFile(input1, '\uFEFF' + JSON.stringify(page([paragraph(0)], true)), 'utf8');
    await writeFile(input2, JSON.stringify([page([paragraph(0), paragraph(1, '第二段。')])]), 'utf8');
    const args = [script, '--input', input1, '--input', input2, '--output', output];
    const success = spawnSync(process.execPath, args, { encoding: 'utf8' });
    assert.equal(success.status, 0, success.stderr);
    assert.equal(JSON.parse(success.stdout).paragraphs, 2);
    const saved = await readFile(output, 'utf8');
    assert.equal(saved, '发言人甲(00:00:00): 原文。\n\n发言人甲(00:00:01): 第二段。\n');
    const repeated = spawnSync(process.execPath, args, { encoding: 'utf8' });
    assert.equal(repeated.status, 1);
    assert.match(repeated.stderr, /未覆盖/);
    assert.equal(await readFile(output, 'utf8'), saved);

    await writeFile(input1, JSON.stringify(page([paragraph(1)])), 'utf8');
    const invalidOutput = join(directory, 'incomplete.txt');
    const failure = spawnSync(process.execPath,
      [script, '--input', input1, '--output', invalidOutput], { encoding: 'utf8' });
    assert.equal(failure.status, 1);
    await assert.rejects(readFile(invalidOutput), { code: 'ENOENT' });
  } finally {
    assert.equal(dirname(resolve(directory)), resolve(tmpdir()));
    assert.ok(basename(directory).startsWith('meeting-transcript-test-'));
    await rm(directory, { recursive: true, force: true });
  }
});
