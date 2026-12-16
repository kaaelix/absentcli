#!/usr/bin/env python3
"""PreToolUse guard that blocks direct raw edits to AbsentMotion/Alight Motion <scene> XML files."""
import json
import os
import sys


def _is_scene_xml(path: str, text_blobs: list[str]) -> bool:
    if not path or not path.lower().endswith(".xml"):
        return False
    for blob in text_blobs:
        if blob and ("<scene " in blob or "<scene>" in blob or "</scene>" in blob or "absent." in blob or "com.alightcreative." in blob):
            return True
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                head = fh.read(4096)
            if "<scene " in head or "<scene>" in head:
                return True
        except OSError:
            pass
    return False


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except Exception:
        sys.stdout.write("{}")
        return 0

    tc = payload.get("toolCall") or {}
    args = tc.get("args") or {}
    path = str(args.get("Path") or args.get("path") or args.get("file_path") or "")
    blobs = [
        str(args.get("Content") or args.get("content") or ""),
        str(args.get("Replacement") or args.get("replacement") or args.get("new_string") or ""),
        str(args.get("Target") or args.get("target") or args.get("old_string") or ""),
    ]
    for ed in args.get("Edits") or args.get("edits") or []:
        if isinstance(ed, dict):
            blobs.append(str(ed.get("Target") or ed.get("target") or ""))
            blobs.append(str(ed.get("Replacement") or ed.get("replacement") or ""))

    if _is_scene_xml(path, blobs):
        out = {
            "decision": "deny",
            "reason": (
                "Direct write_file/edit_file on AbsentMotion <scene> XML is blocked by absentcli. "
                "Use `amx batch <scene.xml> <ops.json|-> --init --validate` (or MCP `amx_batch_layer_ops`) "
                "so effect parameters, IDs, fillType, and destination-keyframe easing are validated atomically."
            ),
        }
        sys.stdout.write(json.dumps(out))
        return 0

    sys.stdout.write("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
