#!/usr/bin/env python3
"""Fetch Tencent Meeting cloud recording transcripts directly via API and export to TXT."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

# Support direct execution (`python3 scripts/fetch_transcript.py`) and package/module import.
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from export_transcript import MAX_SAFE_INT, build_transcript, write_exclusive_utf8  # noqa: E402

DEFAULT_AUTH_PATH = Path.home() / ".cache" / "tencent-meeting-transcript" / "auth.json"
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def get_default_auth_path() -> Path:
    return DEFAULT_AUTH_PATH


def parse_share_url(raw_url: str) -> Dict[str, str]:
    parsed = urllib.parse.urlsplit(raw_url)
    _require(bool(parsed.scheme) and bool(parsed.netloc), "分享链接格式无效。")
    params = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)
    share_id = (params.get("id") or params.get("sharing_id") or [""])[0]
    recording_id = (params.get("recording_id") or [""])[0]
    lang = (params.get("lang") or ["zh"])[0]
    _require(bool(share_id), "分享链接缺少 id 参数。")
    origin = f"{parsed.scheme}://{parsed.netloc}"
    return {
        "origin": origin,
        "id": share_id,
        "recording_id": recording_id,
        "lang": lang,
    }


def load_auth(auth_path: Path = DEFAULT_AUTH_PATH) -> Optional[Dict[str, Any]]:
    path = Path(auth_path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def save_auth(
    cookie: Optional[str],
    headers: Optional[Dict[str, str]] = None,
    auth_path: Path = DEFAULT_AUTH_PATH,
) -> Path:
    _require(isinstance(cookie, str) and len(cookie.strip()) > 0, "Cookie 不能为空。")
    path = Path(auth_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass

    payload = {
        "cookie": cookie.strip(),
        "headers": headers or {},
        "updatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
    finally:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return path


def _build_request_headers(
    auth: Optional[Dict[str, Any]],
    share_origin: str = "https://meeting.tencent.com",
) -> Dict[str, str]:
    headers: Dict[str, str] = {
        "accept": "application/json, text/plain, */*",
        "user-agent": DEFAULT_UA,
        "referer": f"{share_origin}/",
    }
    if auth and isinstance(auth.get("headers"), dict):
        headers.update(auth["headers"])
    if auth and auth.get("cookie"):
        headers["cookie"] = auth["cookie"]
    return headers


def _default_http_get(url: str, headers: Dict[str, str]) -> Tuple[int, str]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status = getattr(resp, "status", resp.getcode())
            body = resp.read().decode("utf-8", errors="replace")
            return status, body
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace") if err.fp else ""
        return err.code, body


def _resolve_recording_id(
    origin: str,
    share_id: str,
    headers: Dict[str, str],
    http_get: Callable[[str, Dict[str, str]], Tuple[int, str]] = _default_http_get,
) -> str:
    query = urllib.parse.urlencode({"id": share_id})
    detail_url = f"{origin}/wemeet-cloudrecording-webapi/v1/recordings/common-record-info?{query}"
    status, body = http_get(detail_url, headers)
    if status in (401, 403):
        raise RuntimeError(f"认证失败（HTTP {status}），请重新登录后更新本地 Cookie 缓存。")
    if 200 <= status < 300:
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            candidates = [
                data.get("recording_id"),
                (data.get("data") or {}).get("recording_id") if isinstance(data.get("data"), dict) else None,
                (data.get("recording_info") or {}).get("recording_id")
                if isinstance(data.get("recording_info"), dict)
                else None,
            ]
            recordings = data.get("recordings")
            if isinstance(recordings, list) and recordings and isinstance(recordings[0], dict):
                candidates.append(recordings[0].get("recording_id"))
            for rec_id in candidates:
                if rec_id:
                    return str(rec_id)
    return ""


def fetch_minutes_pages(
    share_url: str,
    auth: Optional[Dict[str, Any]],
    recording_id: str = "",
    lang: str = "",
    limit: int = 50,
    http_get: Optional[Callable[[str, Dict[str, str]], Tuple[int, str]]] = None,
) -> List[Dict[str, Any]]:
    _require(bool(auth and auth.get("cookie")), "缺少有效 Cookie，请先通过 --save-auth 或 --cookie 提供。")
    parsed = parse_share_url(share_url)
    headers = _build_request_headers(auth, parsed["origin"])
    resolved_lang = lang or parsed["lang"] or "zh"
    resolved_recording_id = recording_id or parsed["recording_id"]

    fetcher = http_get or _default_http_get
    if not resolved_recording_id and http_get is None:
        resolved_recording_id = _resolve_recording_id(
            origin=parsed["origin"],
            share_id=parsed["id"],
            headers=headers,
            http_get=fetcher,
        )

    pages: List[Dict[str, Any]] = []
    start_pid = 0
    while True:
        params: Dict[str, str] = {
            "id": parsed["id"],
            "lang": resolved_lang,
            "limit": str(limit),
            "start_pid": str(start_pid),
        }
        if resolved_recording_id:
            params["recording_id"] = resolved_recording_id

        api_url = (
            f"{parsed['origin']}/wemeet-cloudrecording-webapi/v1/minutes/detail"
            f"?{urllib.parse.urlencode(params)}"
        )
        status, body = fetcher(api_url, headers)
        if status in (401, 403):
            raise RuntimeError(f"转写接口鉴权失败（HTTP {status}），请更新本地 Cookie 缓存。")
        if not (200 <= status < 300):
            raise RuntimeError(f"转写接口请求失败：HTTP {status}")

        data = json.loads(body)
        code = data.get("code") if isinstance(data, dict) else None
        if code in (401, 403, 10001):
            raise RuntimeError(f"转写接口返回未登录/无权限（code={code}），请重新登录更新 Cookie。")
        _require(code == 0, f"转写接口返回错误：code={code}")

        minutes = data.get("minutes") if isinstance(data, dict) else None
        paragraphs = minutes.get("paragraphs") if isinstance(minutes, dict) else None
        _require(isinstance(paragraphs, list), "转写响应缺少 minutes.paragraphs。")

        pages.append(
            {
                "code": code,
                "more": bool(data.get("more")),
                "minutes": {
                    "paragraphs": [
                        {
                            "pid": p.get("pid"),
                            "start_time": p.get("start_time"),
                            "end_time": p.get("end_time"),
                            "speaker": {
                                "user_name": (p.get("speaker") or {}).get("user_name")
                                if isinstance(p.get("speaker"), dict)
                                else None
                            },
                            "sentences": [
                                {
                                    "words": [
                                        {"text": w.get("text")}
                                        for w in (s.get("words") or [])
                                    ]
                                }
                                for s in (p.get("sentences") or [])
                            ],
                        }
                        for p in paragraphs
                    ]
                },
            }
        )

        if not data.get("more"):
            break
        _require(len(paragraphs) > 0, "more 为 true 但本页段落为空，无法继续翻页。")
        try:
            last_pid = int(paragraphs[-1].get("pid"))
        except (TypeError, ValueError):
            last_pid = -1
        _require(start_pid <= last_pid <= MAX_SAFE_INT, "无法推进分页游标 start_pid。")
        start_pid = last_pid + 1

    return pages


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fetch_transcript.py",
        description="Fetch Tencent Meeting transcript via API and export to UTF-8 TXT.",
    )
    parser.add_argument("-u", "--url", help="Tencent Meeting share URL.")
    parser.add_argument("-o", "--output", help="Output UTF-8 TXT file path.")
    parser.add_argument("-c", "--cookie", help="Cookie header string.")
    parser.add_argument("--auth-file", help="Path to auth cache JSON file.")
    parser.add_argument("--save-auth", action="store_true", help="Save --cookie to local auth cache.")
    parser.add_argument("--recording-id", default="", help="Optional recording_id override.")
    parser.add_argument("--lang", default="", help="Optional transcript language (default: zh).")
    parser.add_argument("--limit", type=int, default=50, help="Page size per API call (default: 50).")
    parser.add_argument("--save-pages", help="Optional path to save raw fetched pages JSON.")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    auth_path = Path(os.path.abspath(args.auth_file)) if args.auth_file else DEFAULT_AUTH_PATH

    if args.save_auth:
        saved_path = save_auth(cookie=args.cookie, auth_path=auth_path)
        print(json.dumps({"savedAuth": str(saved_path)}, ensure_ascii=False, indent=2))
        if not args.url:
            return 0

    _require(bool(args.url) and bool(args.output), "请指定 --url 分享链接与 --output 输出路径。")
    auth = {"cookie": args.cookie, "headers": {}} if args.cookie else load_auth(auth_path)
    _require(
        bool(auth and auth.get("cookie")),
        f"未找到本地认证缓存（{auth_path}），请先登录并传入 --save-auth --cookie。",
    )

    pages = fetch_minutes_pages(
        share_url=args.url,
        auth=auth,
        recording_id=args.recording_id,
        lang=args.lang,
        limit=args.limit,
    )

    if args.save_pages:
        Path(os.path.abspath(args.save_pages)).write_text(
            json.dumps(pages, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    result = build_transcript(pages)
    output = Path(os.path.abspath(args.output))
    write_exclusive_utf8(output, result["text"])

    payload = {"output": str(output), **result["report"]}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except FileExistsError:
        print("拉取导出失败：目标文件已存在，未覆盖。", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"拉取导出失败：{exc}", file=sys.stderr)
        sys.exit(1)
