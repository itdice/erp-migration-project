"""로컬 조회 화면 서버.

실행: python -m src.서버 [--port 8765] [--db 실행/erp.sqlite3]
"""
import argparse
import logging
import re
from datetime import date
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from src.조회 import 조회

기본_DB = Path(__file__).resolve().parent.parent / "실행" / "erp.sqlite3"
상태표시 = {"COMPLETED": "완료", "CANCELLED": "취소"}

틀 = """<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><title>UI-001 주문정산관리</title>
<style>
body{{font-family:"Malgun Gothic",sans-serif;margin:24px;color:#1f2937;background:#fff}}
h1{{font-size:20px;margin:0 0 16px}}
form{{display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-bottom:8px;font-size:13px}}
label{{display:flex;flex-direction:column;gap:4px}} input,select,button{{font:inherit;padding:4px 8px}}
.pending{{font-size:12px;color:#92400e;background:#fef3c7;padding:4px 8px;display:inline-block;margin-bottom:12px}}
table{{border-collapse:collapse;width:100%;font-size:14px}} th,td{{border:1px solid #d1d5db;padding:6px 10px}}
th{{background:#f3f4f6}} .num{{text-align:right;font-variant-numeric:tabular-nums}} .txt{{text-align:left}}
tfoot td{{font-weight:bold;background:#f9fafb}}
</style></head><body>
<h1>주문정산관리</h1>
<form method="get" action="/">
<label>주문일(부터)<input type="date" name="from" value="{시작일}"></label>
<label>주문일(까지)<input type="date" name="to" value="{종료일}"></label>
<label>주문상태<select name="status">{선택지}</select></label>
<button type="submit">조회</button>
</form>
<div class="pending">임시 결정(Q-005): 조회 조건(주문일 범위·주문상태)은 고객 확인 전</div>
{본문}
</body></html>
"""


def 기간확인(시작일, 종료일):
    """UI-001 · MAP-001 / SPEC-001 — 날짜가 YYYY-MM-DD가 아니거나 시작일이 종료일보다 뒤면 False."""
    for 값 in (시작일, 종료일):
        if 값:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", 값):
                return False
            try:
                date.fromisoformat(값)
            except ValueError:
                return False
    return not (시작일 and 종료일 and 시작일 > 종료일)


def 할인율표시(bps):
    """UI-001 · MAP-001 / SPEC-001 — bps를 정수 백분율로 표시한다. 소수는 반올림(임시, Q-007)."""
    return f"{(bps + 50) // 100}%"


def 표(결과):
    """UI-001 · MAP-001 / SPEC-001 · SPEC-002 — 여섯 열과 합계 행을 그린다."""
    행들 = "".join(
        "<tr>"
        f'<td class="txt">{escape(행["order_id"])}</td>'
        f'<td class="txt">{escape(상태표시.get(행["status"], 행["status"]))}</td>'
        f'<td class="num">{행["amount"]:,}</td>'
        f'<td class="num">{할인율표시(행["discount_bps"])}</td>'
        f'<td class="num">{행["discount_amount"]:,}</td>'
        f'<td class="num">{행["net_amount"]:,}</td>'
        "</tr>\n"
        for 행 in 결과["rows"]
    )
    if not 결과["rows"]:
        행들 = '<tr><td class="txt" colspan="6">조회된 주문이 없습니다.</td></tr>\n'

    합계 = 결과["total"]
    return (
        "<table><thead><tr><th>주문번호</th><th>주문상태</th><th>주문금액(원)</th><th>할인율</th>"
        "<th>할인금액(원)</th><th>정산금액(원)</th></tr></thead>\n"
        f"<tbody>\n{행들}</tbody>\n"
        f'<tfoot><tr><td class="txt" colspan="2">합계 ({합계["count"]}건)</td>'
        f'<td class="num">{합계["amount"]:,}</td><td></td>'
        f'<td class="num">{합계["discount_amount"]:,}</td>'
        f'<td class="num">{합계["net_amount"]:,}</td></tr></tfoot></table>'
    )


def 화면(시작일, 종료일, 상태, 본문):
    """UI-001 · MAP-001 / SPEC-001 · SPEC-002 — 조회 조건을 유지한 전체 화면을 만든다."""
    선택지 = "".join(
        f'<option value="{값}"{" selected" if 값 == 상태 else ""}>{이름}</option>'
        for 값, 이름 in [("", "전체"), *상태표시.items()]
    )
    return 틀.format(시작일=escape(시작일), 종료일=escape(종료일), 선택지=선택지, 본문=본문)


class 처리기(BaseHTTPRequestHandler):
    """UI-001 · MAP-001 / SPEC-001 · SPEC-002 — GET / 만 처리한다. POST는 아직 없다."""

    def do_GET(self):
        """UI-001 · MAP-001 / SPEC-001 · SPEC-002 — 조회 화면을 돌려준다."""
        주소 = urlsplit(self.path)
        if 주소.path != "/":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        조건 = parse_qs(주소.query)
        시작일, 종료일, 상태 = (조건.get(이름, [""])[0] for 이름 in ("from", "to", "status"))

        if not 기간확인(시작일, 종료일):
            응답코드, 본문 = HTTPStatus.BAD_REQUEST, "<p>조회 기간을 확인해 주세요.</p>"
        else:
            try:
                결과 = 조회(self.server.DB경로, 시작일 or None, 종료일 or None, 상태 or None)
                응답코드, 본문 = HTTPStatus.OK, 표(결과)
            except Exception:
                logging.exception("조회 실패")  # 내부 내용은 화면에 보이지 않고 로그에만 남긴다.
                응답코드, 본문 = HTTPStatus.INTERNAL_SERVER_ERROR, "<p>조회하지 못했습니다.</p>"

        내용 = 화면(시작일, 종료일, 상태, 본문).encode("utf-8")
        self.send_response(응답코드)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(내용)))
        self.end_headers()
        self.wfile.write(내용)


def 서버만들기(DB경로, port):
    """UI-001 · MAP-001 / SPEC-001 — 이 컴퓨터(127.0.0.1)에서만 접속되는 서버를 만든다."""
    서버 = ThreadingHTTPServer(("127.0.0.1", port), 처리기)
    서버.DB경로 = DB경로
    return 서버


def main():
    """UI-001 · MAP-001 / SPEC-001 — 포트와 DB 파일을 인수로 받아 서버를 기동한다."""
    인수해석 = argparse.ArgumentParser(description="주문정산 조회 화면 (로컬 전용)")
    인수해석.add_argument("--port", type=int, default=8765)
    인수해석.add_argument("--db", default=str(기본_DB))
    인수 = 인수해석.parse_args()

    with 서버만들기(인수.db, 인수.port) as 서버:
        print(f"http://127.0.0.1:{인수.port}/  (DB: {인수.db})", flush=True)
        try:
            서버.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
