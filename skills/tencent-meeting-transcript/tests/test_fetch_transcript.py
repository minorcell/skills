import json
import os
import stat
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from fetch_transcript import (  # noqa: E402
    fetch_minutes_pages,
    load_auth,
    parse_share_url,
    save_auth,
)


class FetchTranscriptTest(unittest.TestCase):
    def test_parse_share_url(self):
        parsed = parse_share_url(
            "https://meeting.tencent.com/meeting-record/shares?id=aec6c95b-005b-438e-bd18-d1f596693405&record_type=2"
        )
        self.assertEqual(parsed["origin"], "https://meeting.tencent.com")
        self.assertEqual(parsed["id"], "aec6c95b-005b-438e-bd18-d1f596693405")
        self.assertEqual(parsed["lang"], "zh")
        self.assertEqual(parsed["recording_id"], "")

    def test_save_and_load_auth_with_0600_permissions(self):
        with tempfile.TemporaryDirectory(prefix="tencent-auth-test-") as tmpdir:
            auth_path = Path(tmpdir) / "auth.json"
            save_auth(cookie="wemeet_uid=123; session=abc", auth_path=auth_path)
            if os.name != "nt":
                mode = stat.S_IMODE(auth_path.stat().st_mode)
                self.assertEqual(mode, 0o600)
            loaded = load_auth(auth_path)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["cookie"], "wemeet_uid=123; session=abc")

    def test_fetch_minutes_pages_paginates_until_more_false(self):
        calls = []

        def mock_http_get(url, headers):
            calls.append(url)
            params = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            start_pid = int(params["start_pid"][0])
            if start_pid == 0:
                payload = {
                    "code": 0,
                    "more": True,
                    "minutes": {
                        "paragraphs": [
                            {
                                "pid": "0",
                                "start_time": 1000,
                                "end_time": 2000,
                                "speaker": {"user_name": "甲"},
                                "sentences": [{"words": [{"text": "第一段。"}]}],
                            }
                        ]
                    },
                }
            else:
                payload = {
                    "code": 0,
                    "more": False,
                    "minutes": {
                        "paragraphs": [
                            {
                                "pid": "1",
                                "start_time": 2500,
                                "end_time": 3500,
                                "speaker": {"user_name": "乙"},
                                "sentences": [{"words": [{"text": "第二段。"}]}],
                            }
                        ]
                    },
                }
            return 200, json.dumps(payload, ensure_ascii=False)

        pages = fetch_minutes_pages(
            share_url="https://meeting.tencent.com/meeting-record/shares?id=test-id&recording_id=rec-1",
            auth={"cookie": "sid=test"},
            http_get=mock_http_get,
        )

        self.assertEqual(len(calls), 2)
        self.assertRegex(calls[0], r"start_pid=0")
        self.assertRegex(calls[1], r"start_pid=1")
        self.assertEqual(len(pages), 2)
        self.assertFalse(pages[1]["more"])


if __name__ == "__main__":
    unittest.main()
