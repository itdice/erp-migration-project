"""PreToolUse Hook — 프로젝트의 raw/ 아래 파일에 대한 Edit·Write를 거부한다 (CLAUDE.md 7: raw/는 읽기 전용).

표준입력으로 Claude Code의 Hook JSON을 받고, 거부할 때만 표준출력에 판정 JSON을 쓴다.
보호 대상은 이 스크립트가 있는 프로젝트(tools/의 상위 폴더)의 raw/다.
Edit·Write 도구만 검사하므로 셸이나 외부 편집기를 통한 쓰기는 막지 않는다(실수 방지 장치).
판정할 수 없는 입력은 거부한다.
"""
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROTECTED_DIR = "raw"
CHECKED_TOOLS = ("Edit", "Write")


def normalize(path, base):
    """6-04 — 절대 경로로 펴고 대소문자, 구분자, .., 끝의 점·공백, 긴 경로 접두어의 차이를 없앤다."""
    for prefix in ("\\\\?\\", "//?/"):
        if path.startswith(prefix):
            path = path[len(prefix):]
    if os.name == "nt":
        path = re.sub(r"^/([A-Za-z])/", r"\1:/", path)  # Git Bash 표기 /c/... → c:/...
        parts = re.split(r"([\\/])", path)
        path = "".join(part if part in (".", "..") else part.rstrip(" .") for part in parts)
    return os.path.normcase(os.path.realpath(os.path.abspath(os.path.join(base, path))))


def decide(data):
    """6-04 — 거부해야 하면 사유 문자열, 허용이면 None을 돌려준다."""
    if data.get("tool_name") not in CHECKED_TOOLS:
        return None
    file_path = (data.get("tool_input") or {}).get("file_path")
    if not isinstance(file_path, str) or not file_path:
        return "경로를 알 수 없어 거부합니다."
    protected = normalize(PROTECTED_DIR, str(PROJECT_ROOT))
    target = normalize(file_path, data.get("cwd") or str(PROJECT_ROOT))
    if target == protected or target.startswith(protected + os.sep):
        return f"raw/는 지급 원본이라 수정할 수 없습니다: {file_path}"
    return None


def write_log(data, reason):
    """6-04 — 판정 한 건을 실행/경로검사.log에 남긴다. 기록에 실패해도 판정은 바꾸지 않는다."""
    try:
        log_path = PROJECT_ROOT / "실행" / "경로검사.log"
        log_path.parent.mkdir(exist_ok=True)
        entry = {
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),
            "decision": "deny" if reason else "allow",
            "tool": data.get("tool_name"),
            "file_path": (data.get("tool_input") or {}).get("file_path"),
        }
        with open(log_path, "a", encoding="utf-8") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def main():
    """6-04 — 표준입출력을 UTF-8로 고정하고 Hook 입력을 판정한다."""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    data = {}
    try:
        data = json.load(sys.stdin)
        reason = decide(data)
    except Exception as error:
        reason = f"Hook 입력을 판정할 수 없어 거부합니다 ({type(error).__name__})."
    write_log(data if isinstance(data, dict) else {}, reason)
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
