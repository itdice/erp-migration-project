"""로컬 조회 화면과 OMS 주문 수신 서버.

실행: python -m src.서버 [--port 8765] [--db 실행/erp.sqlite3] [--log 실행/연계오류.log]
"""
import argparse
import json
import logging
import re
import sqlite3
import threading
from contextlib import closing
from datetime import date, datetime
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from src.저장 import save_order
from src.조회 import query_orders

DEFAULT_DB = Path(__file__).resolve().parent.parent / "실행" / "erp.sqlite3"
DEFAULT_ERROR_LOG = Path(__file__).resolve().parent.parent / "실행" / "연계오류.log"
REQUIRED_FIELDS = ("order_id", "order_date", "amount", "discount_bps", "status")
STATUS_LABELS = {"COMPLETED": "완료", "CANCELLED": "취소"}
# 조회 표에만 쓴다. 조회 선택지는 STATUS_LABELS 그대로다 (CR-001, SPEC-002 v2).
TABLE_STATUS_LABELS = {**STATUS_LABELS, "CANCELLED": "취소(정산 제외)"}

PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><title>UI-001 주문정산관리</title>
<style>
body{{font-family:"Malgun Gothic",sans-serif;margin:24px;color:#1f2937;background:#fff}}
h1{{font-size:20px;margin:0 0 16px}}
form{{display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-bottom:8px;font-size:13px}}
label{{display:flex;flex-direction:column;gap:4px}} input,select,button{{font:inherit;padding:4px 8px}}
table{{border-collapse:collapse;width:100%;font-size:14px}} th,td{{border:1px solid #d1d5db;padding:6px 10px}}
th{{background:#f3f4f6}} .num{{text-align:right;font-variant-numeric:tabular-nums}} .txt{{text-align:left}}
tfoot td{{font-weight:bold;background:#f9fafb}}
</style></head><body>
<h1>주문정산관리</h1>
<form method="get" action="/">
<label>주문일(부터)<input type="date" name="from" value="{start_date}"></label>
<label>주문일(까지)<input type="date" name="to" value="{end_date}"></label>
<label>주문상태<select name="status">{options}</select></label>
<button type="submit">조회</button>
</form>
{body}
</body></html>
"""


def is_valid_period(start_date, end_date):
    """UI-001 · MAP-001 / SPEC-001 — 날짜가 YYYY-MM-DD가 아니거나 시작일이 종료일보다 뒤면 False."""
    for value in (start_date, end_date):
        if value:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                return False
            try:
                date.fromisoformat(value)
            except ValueError:
                return False
    return not (start_date and end_date and start_date > end_date)


def format_rate(bps):
    """UI-001 · MAP-001 / SPEC-001 — bps를 정수 백분율로 표시한다. 소수는 반올림(Q-007)."""
    return f"{(bps + 50) // 100}%"


def render_table(result):
    """UI-001 · MAP-001 / SPEC-001 · SPEC-002 — 일곱 열과 합계 행을 그린다. 주문일 열은 모의 결정(Q-009)."""
    rows_html = "".join(
        "<tr>"
        f'<td class="txt">{escape(row["order_id"])}</td>'
        f'<td class="txt">{escape(row["order_date"])}</td>'
        f'<td class="txt">{escape(TABLE_STATUS_LABELS.get(row["status"], row["status"]))}</td>'
        f'<td class="num">{row["amount"]:,}</td>'
        f'<td class="num">{format_rate(row["discount_bps"])}</td>'
        f'<td class="num">{row["discount_amount"]:,}</td>'
        f'<td class="num">{row["net_amount"]:,}</td>'
        "</tr>\n"
        for row in result["rows"]
    )
    if not result["rows"]:
        rows_html = '<tr><td class="txt" colspan="7">조회된 주문이 없습니다.</td></tr>\n'

    total = result["total"]
    return (
        "<table><thead><tr><th>주문번호</th><th>주문일</th><th>주문상태</th><th>주문금액(원)</th><th>할인율</th>"
        "<th>할인금액(원)</th><th>정산금액(원)</th></tr></thead>\n"
        f"<tbody>\n{rows_html}</tbody>\n"
        f'<tfoot><tr><td class="txt" colspan="3">합계 ({total["count"]}건)</td>'
        f'<td class="num">{total["amount"]:,}</td><td></td>'
        f'<td class="num">{total["discount_amount"]:,}</td>'
        f'<td class="num">{total["net_amount"]:,}</td></tr></tfoot></table>'
    )


def render_page(start_date, end_date, status, body):
    """UI-001 · MAP-001 / SPEC-001 · SPEC-002 — 조회 조건을 유지한 전체 화면을 만든다."""
    options = "".join(
        f'<option value="{value}"{" selected" if value == status else ""}>{name}</option>'
        for value, name in [("", "전체"), *STATUS_LABELS.items()]
    )
    return PAGE_TEMPLATE.format(start_date=escape(start_date), end_date=escape(end_date), options=options, body=body)


def validate(body):
    """SPEC-003 / IF-001 / M-03 안건 2 — 형식·값·길이를 검사해 400 사유 목록을 돌려준다. 빈 목록이면 통과.

    IF-001 처리 순서 1(형식)과 2(길이)다. 정수 필드에 참거짓·소수·문자열이 오면 형식 오류다.
    정의에 없는 추가 필드는 무시한다(임시 모의 결정, 5-06 승인).
    """
    if not isinstance(body, dict):
        return ["JSON 객체가 아님"]

    missing = [field for field in REQUIRED_FIELDS if field not in body]
    reasons = [f"필드 누락: {field}" for field in missing]

    def is_int(value):
        return isinstance(value, int) and not isinstance(value, bool)

    if "order_date" not in missing:
        value = body["order_date"]
        try:
            valid = isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) and date.fromisoformat(value)
        except ValueError:
            valid = False
        if not valid:
            reasons.append("order_date: YYYY-MM-DD 형식의 유효한 날짜가 아님")
    if "amount" not in missing:
        if not is_int(body["amount"]):
            reasons.append("amount: 정수가 아님")
        elif body["amount"] < 0:
            reasons.append("amount: 0 이상이어야 함")
    if "discount_bps" not in missing:
        if not is_int(body["discount_bps"]):
            reasons.append("discount_bps: 정수가 아님")
        elif not 0 <= body["discount_bps"] <= 10000:
            reasons.append("discount_bps: 0~10000이어야 함")
    if "status" not in missing and body["status"] not in ("COMPLETED", "CANCELLED"):
        reasons.append("status: COMPLETED 또는 CANCELLED가 아님")
    if "order_id" not in missing:
        value = body["order_id"]
        if not isinstance(value, str):
            reasons.append("order_id: 문자열이 아님")
        elif not 1 <= len(value) <= 30:
            reasons.append(f"order_id: 1~30자여야 함 (현재 {len(value)}자)")
        elif any(ch.isspace() for ch in value):
            reasons.append("order_id: 공백이 있음")
    return reasons


def order_exists(db_path, order_id):
    """SPEC-003 / IF-001 / M-03 안건 2 — IF-001 처리 순서 3, 같은 order_id가 TB_ORDER에 있는지 본다."""
    with closing(sqlite3.connect(db_path)) as conn:
        return conn.execute("SELECT 1 FROM TB_ORDER WHERE order_id = ?", (order_id,)).fetchone() is not None


class Handler(BaseHTTPRequestHandler):
    """UI-001 · MAP-001 · IF-001 / SPEC-001 · SPEC-002 · SPEC-003 — GET / 화면과 POST /api/orders 수신을 처리한다."""

    def do_POST(self):
        """SPEC-003 / IF-001 / 승인 11 — 400·415·500은 로그에 남기고 409는 기존 값을 보존한다."""
        if urlsplit(self.path).path != "/api/orders":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        if self.headers.get_content_type() != "application/json":
            reasons = ["Content-Type은 application/json이어야 합니다"]
            self.record_error(None, reasons, HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            self.send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"errors": reasons})
            return

        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b""
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self.record_error(None, ["잘못된 JSON"])
            self.send_json(HTTPStatus.BAD_REQUEST, {"errors": ["잘못된 JSON"]})
            return

        reasons = validate(body)
        if reasons:
            order_id = body.get("order_id") if isinstance(body, dict) else None
            self.record_error(order_id, reasons)
            self.send_json(HTTPStatus.BAD_REQUEST, {"errors": reasons})
            return

        order = {field: body[field] for field in REQUIRED_FIELDS}
        duplicate = {"errors": ["중복 주문번호"]}
        try:
            if order_exists(self.server.db_path, order["order_id"]):
                self.send_json(HTTPStatus.CONFLICT, duplicate)
                return
            save_order(self.server.db_path, order)
        except sqlite3.IntegrityError:
            # 판정과 저장 사이에 같은 주문번호가 먼저 저장된 경우만 409다(IF-001). 그 밖의 제약 위반은 저장 실패다.
            try:
                if order_exists(self.server.db_path, order["order_id"]):
                    self.send_json(HTTPStatus.CONFLICT, duplicate)
                    return
            except sqlite3.Error:
                pass
            self.storage_failure(order["order_id"], "제약 위반")
            return
        except Exception as error:
            self.storage_failure(order["order_id"], type(error).__name__)
            return

        self.send_json(HTTPStatus.CREATED, {"order_id": order["order_id"]})

    def storage_failure(self, order_id, reason):
        """SPEC-003 / IF-001 / 승인 11 Q-010 — 저장 실패 유형만 연계 로그에 남긴다."""
        logging.exception("주문 저장 실패")
        self.record_error(order_id, ["저장 실패", reason], HTTPStatus.INTERNAL_SERVER_ERROR)
        self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"errors": ["저장 실패"]})

    def record_error(self, order_id, reasons, status=HTTPStatus.BAD_REQUEST):
        """SPEC-003 / IF-001 / 승인 11 — 요청 본문 없이 시각·응답 코드·주문번호·사유를 기록한다."""
        line = "\t".join([
            datetime.now().astimezone().isoformat(timespec="seconds"),
            str(status.value),
            json.dumps(order_id, ensure_ascii=False) if order_id is not None else "-",
            json.dumps(reasons, ensure_ascii=False),
        ])
        try:
            with self.server.log_lock:
                log_path = Path(self.server.error_log_path)
                log_path.parent.mkdir(parents=True, exist_ok=True)
                with open(log_path, "a", encoding="utf-8") as file:
                    file.write(line + "\n")
        except OSError:
            logging.exception("연계 오류 로그 쓰기 실패")

    def send_json(self, status_code, content):
        """SPEC-003 / IF-001 — 응답 본문을 UTF-8 JSON으로 보낸다."""
        data = json.dumps(content, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        """UI-001 · MAP-001 / SPEC-001 · SPEC-002 — 조회 화면을 돌려준다."""
        url = urlsplit(self.path)
        if url.path != "/":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        params = parse_qs(url.query)
        start_date, end_date, status = (params.get(name, [""])[0] for name in ("from", "to", "status"))

        if not is_valid_period(start_date, end_date):
            status_code, body = HTTPStatus.BAD_REQUEST, "<p>조회 기간을 확인해 주세요.</p>"
        else:
            try:
                result = query_orders(self.server.db_path, start_date or None, end_date or None, status or None)
                status_code, body = HTTPStatus.OK, render_table(result)
            except Exception:
                logging.exception("조회 실패")  # 내부 내용은 화면에 보이지 않고 로그에만 남긴다.
                status_code, body = HTTPStatus.INTERNAL_SERVER_ERROR, "<p>조회하지 못했습니다.</p>"

        content = render_page(start_date, end_date, status, body).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def make_server(db_path, port, error_log_path=DEFAULT_ERROR_LOG):
    """UI-001 · MAP-001 · IF-001 / SPEC-001 · SPEC-003 — 이 컴퓨터(127.0.0.1)에서만 접속되는 서버를 만든다."""
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.db_path = db_path
    server.error_log_path = error_log_path
    server.log_lock = threading.Lock()
    return server


def main():
    """UI-001 · MAP-001 · IF-001 / SPEC-001 · SPEC-003 — 포트·DB 파일·오류 로그를 인수로 받아 서버를 기동한다."""
    parser = argparse.ArgumentParser(description="주문정산 조회 화면과 주문 수신 (로컬 전용)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--log", default=str(DEFAULT_ERROR_LOG), help="400·415·500 연계 오류 로그 파일")
    args = parser.parse_args()

    with make_server(args.db, args.port, args.log) as server:
        print(f"http://127.0.0.1:{args.port}/  (DB: {args.db}, 오류 로그: {args.log})", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
