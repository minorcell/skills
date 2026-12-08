import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from export_transcript import build_transcript  # noqa: E402


def make_paragraph(pid, text="原文。", start=None):
    if start is None:
        start = pid * 1000
    return {
        "pid": str(pid),
        "start_time": start,
        "end_time": start + 900,
        "speaker": {"user_name": "发言人甲"},
        "sentences": [{"words": [{"text": text}]}],
    }


def make_page(paragraphs, more=False):
    return {"code": 0, "more": more, "minutes": {"paragraphs": paragraphs}}


class ExportTranscriptTest(unittest.TestCase):
    def test_merge_overlapping_pages_and_preserve_text(self):
        first = make_paragraph(0, "中文 English", 80953)
        first["sentences"].append({"words": [{"text": "，"}, {"text": "不要润色。"}]})
        last = make_paragraph(1, "结束。", 4049912)
        last["end_time"] = 4054072

        result = build_transcript([make_page([first, last], True), make_page([last])])
        self.assertEqual(
            result["text"],
            "发言人甲(00:01:20): 中文 English，不要润色。\n\n发言人甲(01:07:29): 结束。\n",
        )
        self.assertEqual(result["report"]["paragraphs"], 2)
        self.assertEqual(result["report"]["duplicateParagraphs"], 1)
        self.assertEqual(result["report"]["lastStart"], "01:07:29")
        self.assertEqual(result["report"]["lastEnd"], "01:07:34")

    def test_reject_missing_pages_gaps_unfinished_and_conflicts(self):
        with self.assertRaisesRegex(ValueError, "段落 0"):
            build_transcript([make_page([make_paragraph(1)])])
        with self.assertRaisesRegex(ValueError, "段落 1"):
            build_transcript([make_page([make_paragraph(0), make_paragraph(2)])])
        with self.assertRaisesRegex(ValueError, "分页尚未结束"):
            build_transcript([make_page([make_paragraph(0)], True)])
        with self.assertRaisesRegex(ValueError, "内容冲突"):
            build_transcript([
                make_page([make_paragraph(0)], True),
                make_page([make_paragraph(0, "不同版本。")]),
            ])

    def test_reject_api_error_invalid_structure_empty_and_bad_timestamps(self):
        with self.assertRaisesRegex(ValueError, "未成功"):
            build_transcript([{**make_page([]), "code": 401}])
        with self.assertRaisesRegex(ValueError, "more"):
            build_transcript([{"code": 0, "minutes": {"paragraphs": []}}])
        with self.assertRaisesRegex(ValueError, "没有转写段落"):
            build_transcript([make_page([])])
        with self.assertRaisesRegex(ValueError, "没有转写文字"):
            build_transcript([make_page([make_paragraph(0, "")])])
        with self.assertRaisesRegex(ValueError, "时间戳"):
            build_transcript([make_page([make_paragraph(0, "原文。", -1)])])

        bad = make_paragraph(0)
        del bad["sentences"][0]["words"][0]["text"]
        with self.assertRaisesRegex(ValueError, "缺少 text"):
            build_transcript([make_page([bad])])

    def test_do_not_leak_internal_speaker_ids(self):
        unknown = make_paragraph(0)
        unknown["speaker"] = {
            "user_id": "synthetic-internal-user",
            "user_key": "synthetic-secret",
        }
        self.assertEqual(
            build_transcript([make_page([unknown])])["text"],
            "未知发言人(00:00:00): 原文。\n",
        )

    def test_cli_bom_multi_input_readback_and_no_overwrite(self):
        script = str(SCRIPTS_DIR / "export_transcript.py")
        with tempfile.TemporaryDirectory(prefix="meeting-transcript-test-") as tmpdir:
            base = Path(tmpdir)
            input1 = base / "first.json"
            input2 = base / "last.json"
            output = base / "result.txt"

            input1.write_text(
                "\ufeff" + json.dumps(make_page([make_paragraph(0)], True), ensure_ascii=False),
                encoding="utf-8",
            )
            input2.write_text(
                json.dumps(
                    [make_page([make_paragraph(0), make_paragraph(1, "第二段。")])],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            args = [sys.executable, script, "--input", str(input1), "--input", str(input2), "--output", str(output)]
            success = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(success.returncode, 0, success.stderr)
            self.assertEqual(json.loads(success.stdout)["paragraphs"], 2)

            saved = output.read_text(encoding="utf-8")
            self.assertEqual(saved, "发言人甲(00:00:00): 原文。\n\n发言人甲(00:00:01): 第二段。\n")

            repeated = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(repeated.returncode, 1)
            self.assertRegex(repeated.stderr, "未覆盖")
            self.assertEqual(output.read_text(encoding="utf-8"), saved)

            input1.write_text(json.dumps(make_page([make_paragraph(1)]), ensure_ascii=False), encoding="utf-8")
            invalid_output = base / "incomplete.txt"
            failure = subprocess.run(
                [sys.executable, script, "--input", str(input1), "--output", str(invalid_output)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(failure.returncode, 1)
            self.assertFalse(invalid_output.exists())


if __name__ == "__main__":
    unittest.main()
