#!/usr/bin/env python3
"""Merge, validate, and export Tencent Meeting transcript pages to UTF-8 TXT."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

MAX_SAFE_INT = (1 << 53) - 1


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _is_non_negative_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_SAFE_INT


def format_timestamp(milliseconds: Any) -> str:
    _require(_is_non_negative_int(milliseconds), "时间戳必须是非负整数毫秒。")
    seconds = milliseconds // 1000
    hours = seconds // 3600
    minutes = (seconds // 60) % 60
    secs = seconds % 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _normalize_paragraph(paragraph: Any) -> Dict[str, Any]:
    _require(isinstance(paragraph, dict), "段落结构无效。")
    raw_pid = paragraph.get("pid")
    is_valid_str_pid = isinstance(raw_pid, str) and bool(re.fullmatch(r"\d+", raw_pid))
    is_valid_int_pid = _is_non_negative_int(raw_pid)
    _require(is_valid_str_pid or is_valid_int_pid, "段落缺少有效的数字 pid，无法证明完整性。")

    pid = int(raw_pid)
    _require(pid <= MAX_SAFE_INT, "段落 pid 超出安全整数范围。")

    start = paragraph.get("start_time")
    end = paragraph.get("end_time")
    format_timestamp(start)
    format_timestamp(end)
    _require(end >= start, f"段落 {pid} 的结束时间早于开始时间。")

    sentences = paragraph.get("sentences")
    _require(isinstance(sentences, list), f"段落 {pid} 缺少 sentences。")

    sentence_texts: List[str] = []
    for sentence in sentences:
        words = sentence.get("words") if isinstance(sentence, dict) else None
        _require(isinstance(words, list), f"段落 {pid} 的句子缺少 words。")
        word_texts: List[str] = []
        for word in words:
            text = word.get("text") if isinstance(word, dict) else None
            _require(isinstance(text, str), f"段落 {pid} 的词缺少 text。")
            word_texts.append(text)
        sentence_texts.append("".join(word_texts))
    full_text = "".join(sentence_texts)

    speaker_obj = paragraph.get("speaker")
    name = speaker_obj.get("user_name") if isinstance(speaker_obj, dict) else None
    _require(name is None or isinstance(name, str), f"段落 {pid} 的发言人名称类型无效。")
    speaker = name or "未知发言人"
    _require(not re.search(r"[\r\n]", speaker), f"段落 {pid} 的发言人名称含换行。")

    return {
        "pid": pid,
        "start": start,
        "end": end,
        "speaker": speaker,
        "text": full_text,
    }


def build_transcript(pages: Sequence[Any]) -> Dict[str, Any]:
    _require(isinstance(pages, list) and len(pages) > 0, "至少需要一个转写响应。")
    paragraphs: Dict[int, Dict[str, Any]] = {}
    duplicate_count = 0

    for page_index, page in enumerate(pages):
        _require(isinstance(page, dict) and page.get("code") == 0, f"第 {page_index + 1} 页转写接口未成功。")
        _require(isinstance(page.get("more"), bool), f"第 {page_index + 1} 页缺少 more 标记。")
        minutes = page.get("minutes")
        raw_paragraphs = minutes.get("paragraphs") if isinstance(minutes, dict) else None
        _require(isinstance(raw_paragraphs, list), f"第 {page_index + 1} 页缺少 minutes.paragraphs。")

        for raw in raw_paragraphs:
            paragraph = _normalize_paragraph(raw)
            previous = paragraphs.get(paragraph["pid"])
            if previous is not None:
                _require(
                    previous == paragraph,
                    f"段落 {paragraph['pid']} 在不同响应中内容冲突，请重新核对来源。",
                )
                duplicate_count += 1
            else:
                paragraphs[paragraph["pid"]] = paragraph

    _require(pages[-1].get("more") is False, "分页尚未结束，最后一页必须为 more: false。")
    ordered = sorted(paragraphs.values(), key=lambda p: p["pid"])
    _require(len(ordered) > 0, "该响应没有转写段落。")

    for index, paragraph in enumerate(ordered):
        _require(paragraph["pid"] == index, f"转写不完整：缺少从 0 开始的连续段落 {index}。")

    _require(any(len(p["text"]) > 0 for p in ordered), "该响应没有转写文字。")

    text = "\n\n".join(
        f"{p['speaker']}({format_timestamp(p['start'])}): {p['text']}" for p in ordered
    ) + "\n"

    speakers: List[str] = []
    seen_speakers = set()
    for p in ordered:
        if p["speaker"] not in seen_speakers:
            seen_speakers.add(p["speaker"])
            speakers.append(p["speaker"])

    return {
        "text": text,
        "report": {
            "pages": len(pages),
            "paragraphs": len(ordered),
            "duplicateParagraphs": duplicate_count,
            "firstStart": format_timestamp(ordered[0]["start"]),
            "lastStart": format_timestamp(ordered[-1]["start"]),
            "lastEnd": format_timestamp(ordered[-1]["end"]),
            "speakers": speakers,
            "characters": len(text),
        },
    }


def write_exclusive_utf8(output_path: Path, text: str) -> None:
    """Write UTF-8 text without overwriting an existing file, then read back to verify."""
    with open(output_path, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    saved = output_path.read_text(encoding="utf-8")
    _require(saved == text, "导出文件回读校验失败。")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="export_transcript.py",
        description="Merge Tencent Meeting transcript JSON pages into a UTF-8 TXT file.",
    )
    parser.add_argument(
        "-i",
        "--input",
        action="append",
        dest="inputs",
        help="Input transcript JSON file (repeatable).",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Output UTF-8 TXT file path.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    _require(bool(args.inputs) and bool(args.output), "请指定 --input 响应文件和 --output TXT 路径。")

    pages: List[Any] = []
    for input_path in args.inputs:
        raw_text = Path(input_path).read_text(encoding="utf-8-sig")
        data = json.loads(raw_text)
        if isinstance(data, list):
            pages.extend(data)
        else:
            pages.append(data)

    result = build_transcript(pages)
    output = Path(os.path.abspath(args.output))
    write_exclusive_utf8(output, result["text"])

    payload = {"output": str(output), **result["report"]}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except json.JSONDecodeError:
        print("导出失败：输入文件不是有效 JSON。", file=sys.stderr)
        sys.exit(1)
    except FileExistsError:
        print("导出失败：目标文件已存在，未覆盖。", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        # 不输出原始输入，避免把会议内容或认证字段带入日志。
        print(f"导出失败：{exc}", file=sys.stderr)
        sys.exit(1)
