# -*- coding: utf-8 -*-
"""raw/원본/ 문서를 processed/ Markdown과 원문위치표.csv로 변환한다 (문서/문서변환명세.md).

실행: .venv\\Scripts\\python.exe tools\\원본변환.py
raw/는 읽기만 한다. 명세에 없는 요소를 만나면 아무것도 쓰지 않고 멈춘다.
PyMuPDF의 find_tables()는 쓰지 않는다(명세 3절).
"""
import csv
import io
import pathlib
import re
import sys

import docx
import openpyxl
import pymupdf
from docx.oxml.ns import qn

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "raw" / "원본"
OUT = ROOT / "processed"
COLUMNS = ["파일", "위치", "ID", "문장", "변환위치"]

SENTENCE_END = re.compile(r"(?<=[.?])\s+")
PDF_TITLE_ID = re.compile(r"^(RFP-\d{2}|P-\d{2}|업무 \d{2})")
MEETING_TAG = re.compile(r"^(\[(?:배경|의견|논의|결정|결정자)\])")


class Unsupported(Exception):
    """명세에 없는 요소."""


class Document:
    """변환본의 줄과 위치표 행을 함께 쌓는다."""

    def __init__(self, source):
        self.name = source.relative_to(SRC).as_posix()
        self.target = pathlib.Path(self.name).with_suffix(".md").as_posix()
        self.lines = [f"<!-- 원본: raw/원본/{self.name} -->", ""]
        self.rows = []

    def add(self, line):
        """한 줄을 더하고 그 줄 번호를 돌려준다."""
        self.lines.append(line)
        return len(self.lines)

    def blank(self):
        if self.lines[-1] != "":
            self.lines.append("")

    def record(self, position, source_id, text, line):
        """글 한 단위를 문장으로 나눠 위치표에 적는다."""
        for sentence in SENTENCE_END.split(text.strip()):
            if sentence:
                self.rows.append([self.name, position, source_id, sentence,
                                  f"processed/{self.target}:L{line}"])

    def text(self):
        return "\n".join(self.lines).rstrip("\n") + "\n"


def cell_markdown(value):
    return str(value).replace("|", "\\|").replace("\n", "<br>")


def convert_pdf(source):
    out = Document(source)
    with pymupdf.open(source) as pdf:
        source_id = "없음"
        for number, page in enumerate(pdf, 1):
            if page.get_images() or list(page.annots()):
                raise Unsupported(f"{out.name} {number}쪽: 이미지 또는 주석")
            blocks = page.get_text("blocks", sort=True)
            if not blocks:
                raise Unsupported(f"{out.name} {number}쪽: 글자층 없음")
            out.blank()
            out.add(f"## p{number}")
            out.blank()
            body_index = 0
            margin = "> "
            for block in blocks:
                text = " ".join(part.strip() for part in block[4].split("\n") if part.strip())
                if not text:
                    continue
                top, bottom = block[1], block[3]
                if bottom < 70:
                    position, block_id, prefix = f"p{number}/머리말", "없음", margin
                elif top > page.rect.height - 70:
                    position, block_id, prefix = f"p{number}/꼬리말", "없음", margin
                else:
                    body_index += 1
                    title = PDF_TITLE_ID.match(text)
                    if title:
                        source_id = title.group(1)
                    position, block_id = f"p{number}/블록{body_index}", source_id
                    if title:
                        prefix = "#### "
                    else:
                        prefix = "### " if number == 1 and body_index == 1 else ""
                out.record(position, block_id, text, out.add(prefix + text))
                out.blank()
    return out


def convert_xlsx(source):
    out = Document(source)
    book = openpyxl.load_workbook(source)
    for sheet in book:
        cells = [c for row in sheet.iter_rows() for c in row if c.value is not None]
        problems = [
            sheet.sheet_state != "visible",
            bool(sheet.merged_cells.ranges),
            any(c.data_type == "f" or c.comment for c in cells),
            any(d.hidden for d in sheet.row_dimensions.values()),
            any(d.hidden for d in sheet.column_dimensions.values()),
            bool(sheet._images or sheet._charts),
        ]
        if any(problems):
            raise Unsupported(f"{out.name} 시트 {sheet.title}: 숨김·병합·수식·메모·그림")
        out.blank()
        out.add(f"## {sheet.title}")
        out.blank()
        header_written = False
        for row in sheet.iter_rows():
            if all(c.value is None for c in row):
                continue
            values = ["" if c.value is None else cell_markdown(c.value) for c in row]
            label = str(row[0].row) if header_written else "행"
            line = out.add(f"| {label} | " + " | ".join(values) + " |")
            if not header_written:
                out.add("|---" * (len(row) + 1) + "|")
                header_written = True
            first = row[0].value
            source_id = str(first) if first and re.match(r"^RFP-\d{2}$", str(first)) else "없음"
            for cell in row:
                if cell.value is not None:
                    out.record(f"{sheet.title}!{cell.coordinate}", source_id, str(cell.value), line)
    return out


def convert_docx(source):
    out = Document(source)
    document = docx.Document(source)
    body = document.element.body
    for tag in ["w:ins", "w:del", "w:commentReference", "w:footnoteReference", "w:txbxContent",
                "w:numPr", "w:sdt", "w:drawing", "w:gridSpan", "w:vMerge"]:
        if body.findall(".//" + qn(tag)):
            raise Unsupported(f"{out.name}: {tag}")
    for section in document.sections:
        if any(p.text.strip() for p in section.header.paragraphs + section.footer.paragraphs):
            raise Unsupported(f"{out.name}: 머리말·꼬리말")

    meeting = next((row.cells[1].text.strip() for t in document.tables for row in t.rows
                    if row.cells[0].text.strip() == "회의 ID"), None)
    if not meeting:
        raise Unsupported(f"{out.name}: 회의 ID 없음")

    area, source_id = "머리", meeting
    paragraph_number = table_number = 0
    for element in body.iterchildren():
        if element.tag == qn("w:p"):
            paragraph_number += 1
            paragraph = docx.text.paragraph.Paragraph(element, document)
            text = paragraph.text
            if not text.strip():
                continue
            style = paragraph.style.name
            agenda = re.match(r"^안건 (\d+)", text) if style == "Heading 2" else None
            if agenda:
                area = f"안건{agenda.group(1)}"
                source_id = f"{meeting} 안건{agenda.group(1)}"
            elif text.startswith("※"):
                area, source_id = "끝말", meeting
            position = f"{area}/P{paragraph_number}"
            tag = MEETING_TAG.match(text)
            if tag:  # 이어지는 태그 문단은 한 목록으로 붙인다
                if not out.lines[-1].startswith("- "):
                    out.blank()
                line = out.add(f"- **{tag.group(1)}**{text[tag.end():]}")
            else:
                prefix = {"Heading 1": "# ", "Heading 2": "## "}.get(style, "> ")
                out.blank()
                line = out.add(prefix + text)
                out.blank()
            out.record(position, source_id, text, line)
        elif element.tag == qn("w:tbl"):
            table_number += 1
            table = docx.table.Table(element, document)
            if table._element.findall(".//" + qn("w:tc") + "//" + qn("w:tbl")):
                raise Unsupported(f"{out.name}: 중첩 표")
            width = len(table.columns)
            out.blank()
            for row_number, row in enumerate(table.rows, 1):
                line = out.add("| " + " | ".join(cell_markdown(c.text) for c in row.cells) + " |")
                if row_number == 1:
                    out.add("|---" * width + "|")
                for column_number, cell in enumerate(row.cells, 1):
                    out.record(f"표{table_number}/R{row_number}C{column_number}", source_id, cell.text, line)
            out.blank()
        elif element.tag != qn("w:sectPr"):
            raise Unsupported(f"{out.name}: {element.tag}")
    return out


def convert_markdown(source):
    out = Document(source)
    original = source.read_bytes().decode("utf-8-sig")
    title = re.search(r"CR-\d{3}", original)
    source_id = title.group(0) if title else "없음"
    header_lines = len(out.lines)
    for number, line in enumerate(original.splitlines(), 1):
        stripped = line.strip()
        if not stripped or re.match(r"^\|[\s:|-]+\|$", stripped):
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            units = [cell.strip() for cell in stripped[1:-1].split("|")]
        else:
            units = [stripped]
        for unit in units:
            out.record(f"L{number}", source_id, unit, header_lines + number)
    out.raw_body = original
    return out


CONVERTERS = {".pdf": convert_pdf, ".xlsx": convert_xlsx, ".docx": convert_docx, ".md": convert_markdown}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sources = sorted((p for p in SRC.rglob("*") if p.is_file()), key=lambda p: p.relative_to(SRC).as_posix())
    unknown = [p.name for p in sources if p.suffix.lower() not in CONVERTERS]
    if unknown:
        print("중단: 명세에 없는 형식", unknown)
        return 1
    try:
        documents = [CONVERTERS[p.suffix.lower()](p) for p in sources]
    except Unsupported as error:
        print("중단: 명세에 없는 요소 -", error)
        return 1

    for document in documents:
        target = OUT / document.target
        target.parent.mkdir(parents=True, exist_ok=True)
        if hasattr(document, "raw_body"):  # Markdown은 원본 내용을 그대로 옮긴다
            content = "\n".join(document.lines) + "\n" + document.raw_body
        else:
            content = document.text()
        target.write_bytes(content.encode("utf-8"))
        print(f"{document.name} -> processed/{document.target} ({len(document.rows)}행)")

    table = io.StringIO()
    writer = csv.writer(table)
    writer.writerow(COLUMNS)
    for document in documents:
        writer.writerows(document.rows)
    (OUT / "원문위치표.csv").write_bytes(table.getvalue().encode("utf-8-sig"))
    print(f"변환본 {len(documents)}개, 위치표 {sum(len(d.rows) for d in documents)}행")
    return 0


if __name__ == "__main__":
    sys.exit(main())
