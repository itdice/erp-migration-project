# -*- coding: utf-8 -*-
"""wiki/1_분석/질의대장.csv를 Obsidian에서 읽는 질의대장.md로 옮긴다.

실행: .venv\\Scripts\\python.exe tools\\질의대장보기.py
원본은 csv다. md는 고치지 말고 csv를 고친 뒤 다시 실행한다.
"""
import csv
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "wiki" / "1_분석" / "질의대장.csv"
TARGET = SOURCE.with_suffix(".md")
QUOTE = re.compile(r"([^ ;]+\.(?:pdf|xlsx|docx|md)) (\S+) “([^”]*)”")


def requirement_link(req_id):
    pages = sorted((ROOT / "wiki" / "요구사항").glob(f"{req_id}_*.md"))
    return f"[{req_id}](../요구사항/{pages[0].name})" if pages else req_id


def source_link(name):
    """변환본이 있으면 변환본, 없으면 raw/의 원본으로 연결한다."""
    stem = name.rsplit(".", 1)[0]
    if (ROOT / "processed" / f"{stem}.md").exists():
        return f"[{stem}](../../processed/{stem}.md)"
    found = sorted((ROOT / "raw").rglob(name))
    return f"[{stem}](../../{found[0].relative_to(ROOT).as_posix()})" if found else stem


def basis_link(basis):
    """'M-02 안건1/P8'을 회의록 변환본 링크로 바꾼다."""
    def link(found):
        pages = sorted((ROOT / "processed" / "회의록").glob(f"{found.group(1)}_*.md"))
        return f"[{found.group(0)}](../../processed/회의록/{pages[0].name})" if pages else found.group(0)
    return re.sub(r"(M-\d{2}) 안건\d+/P\d+", link, basis)


def evidence(source):
    """출처 칸의 [원문]·[빠진 문서]·[영향]을 목록으로 바꾼다. 형식이 다르면 그대로 둔다."""
    parts = re.fullmatch(r"\[원문\] (.*) / \[빠진 문서\] (.*) / \[영향\] (.*)", source)
    if not parts:
        return [f"- {source}"]
    lines = []
    for name, position, sentence in QUOTE.findall(parts.group(1)):
        lines.append(f"- {source_link(name)} `{position}` “{sentence}”")
    if not lines:
        lines.append(f"- {parts.group(1)}")
    return lines + ["", f"**빠진 문서:** {parts.group(2)}", "", f"**영향:** {parts.group(3)}"]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    with open(SOURCE, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    out = ["# 질의대장", "",
           "> 보기용 문서다. 원본은 [질의대장.csv](질의대장.csv)이며, csv를 고친 뒤 `tools/질의대장보기.py`로 다시 만든다.",
           "", "| 질의 | 요구 | 상태 | 질문 |", "|---|---|---|---|"]
    for row in rows:
        out.append(f"| [{row['질의ID']}](#{row['질의ID']}) | {requirement_link(row['요구ID'])} | {row['상태']} "
                   f"| {row['질문'].replace('|', chr(92) + '|')} |")
    for row in rows:
        out += ["", f"## {row['질의ID']}", "",
                f"요구: {requirement_link(row['요구ID'])} · 상태: **{row['상태']}**", "",
                "### 질문", "", row["질문"], "",
                "### 근거", "", *evidence(row["출처"]), "",
                "### 답변", "", row["답변"] or "(답변 전)"]
        extra = [f"- {key}: {basis_link(row[key]) if key == '결정근거' else row[key]}" for key in ("결정근거", "결정자", "결정일", "담당자", "기한") if row[key]]
        if extra:
            out += ["", *extra]
    TARGET.write_bytes(("\n".join(out) + "\n").encode("utf-8"))
    print(f"{TARGET.relative_to(ROOT).as_posix()} ({len(rows)}건)")


if __name__ == "__main__":
    main()
