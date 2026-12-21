# -*- coding: utf-8 -*-
"""wiki/1_분석/검사기준.csv를 Obsidian에서 읽는 검사기준.md로 옮긴다.

실행: .venv\\Scripts\\python.exe tools\\검사기준보기.py
원본은 csv다. md는 고치지 말고 csv를 고친 뒤 다시 실행한다.
"""
import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "wiki" / "1_분석" / "검사기준.csv"
TARGET = SOURCE.with_suffix(".md")


def requirement_links(value):
    links = []
    for req_id in (part.strip() for part in value.split(",")):
        pages = sorted((ROOT / "wiki" / "요구사항").glob(f"{req_id}_*.md"))
        links.append(f"[{req_id}](../요구사항/{pages[0].name})" if pages else req_id)
    return ", ".join(links)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    with open(SOURCE, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    out = ["# 검사기준", "",
           "> 보기용 문서다. 원본은 [검사기준.csv](검사기준.csv)이며, csv를 고친 뒤 `tools/검사기준보기.py`로 다시 만든다.",
           "", "| 검사 | 유형 | 대상 요구 |", "|---|---|---|"]
    for row in rows:
        out.append(f"| [{row['검사ID']}](#{row['검사ID']}) | {row['유형']} | {requirement_links(row['대상요구'])} |")
    for row in rows:
        out += ["", f"## {row['검사ID']}", "",
                f"유형: {row['유형']} · 대상: {requirement_links(row['대상요구'])}", "",
                f"- **입력:** {row['입력']}",
                f"- **기대값:** {row['기대값']}",
                f"- **확인방법:** {row['확인방법']}"]
        if row["비고"]:
            out.append(f"- **비고:** {row['비고']}")
    TARGET.write_bytes(("\n".join(out) + "\n").encode("utf-8"))
    print(f"{TARGET.relative_to(ROOT).as_posix()} ({len(rows)}건)")


if __name__ == "__main__":
    main()
