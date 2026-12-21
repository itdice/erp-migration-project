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

from src.저장 import 저장
from src.조회 import 조회

기본_DB = Path(__file__).resolve().parent.parent / "실행" / "erp.sqlite3"
기본_오류로그 = Path(__file__).resolve().parent.parent / "실행" / "연계오류.log"
필수필드 = ("order_id", "order_date", "amount", "discount_bps", "status")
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


def 검증(본문):
    """SPEC-003 / IF-001 / M-03 안건 2 — 형식·값·길이를 검사해 400 사유 목록을 돌려준다. 빈 목록이면 통과.

    IF-001 처리 순서 1(형식)과 2(길이)다. 정수 필드에 참거짓·소수·문자열이 오면 형식 오류다.
    정의에 없는 추가 필드는 무시한다(임시 모의 결정, 5-06 승인).
    """
    if not isinstance(본문, dict):
        return ["JSON 객체가 아님"]

    누락 = [필드 for 필드 in 필수필드 if 필드 not in 본문]
    사유 = [f"필드 누락: {필드}" for 필드 in 누락]

    def 정수(값):
        return isinstance(값, int) and not isinstance(값, bool)

    if "order_date" not in 누락:
        값 = 본문["order_date"]
        try:
            유효 = isinstance(값, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", 값) and date.fromisoformat(값)
        except ValueError:
            유효 = False
        if not 유효:
            사유.append("order_date: YYYY-MM-DD 형식의 유효한 날짜가 아님")
    if "amount" not in 누락:
        if not 정수(본문["amount"]):
            사유.append("amount: 정수가 아님")
        elif 본문["amount"] < 0:
            사유.append("amount: 0 이상이어야 함")
    if "discount_bps" not in 누락:
        if not 정수(본문["discount_bps"]):
            사유.append("discount_bps: 정수가 아님")
        elif not 0 <= 본문["discount_bps"] <= 10000:
            사유.append("discount_bps: 0~10000이어야 함")
    if "status" not in 누락 and 본문["status"] not in ("COMPLETED", "CANCELLED"):
        사유.append("status: COMPLETED 또는 CANCELLED가 아님")
    if "order_id" not in 누락:
        값 = 본문["order_id"]
        if not isinstance(값, str):
            사유.append("order_id: 문자열이 아님")
        elif not 1 <= len(값) <= 30:
            사유.append(f"order_id: 1~30자여야 함 (현재 {len(값)}자)")
        elif any(글자.isspace() for 글자 in 값):
            사유.append("order_id: 공백이 있음")
    return 사유


def 이미_있음(DB경로, 주문번호):
    """SPEC-003 / IF-001 / M-03 안건 2 — IF-001 처리 순서 3, 같은 order_id가 TB_ORDER에 있는지 본다."""
    with closing(sqlite3.connect(DB경로)) as 연결:
        return 연결.execute("SELECT 1 FROM TB_ORDER WHERE order_id = ?", (주문번호,)).fetchone() is not None


class 처리기(BaseHTTPRequestHandler):
    """UI-001 · MAP-001 · IF-001 / SPEC-001 · SPEC-002 · SPEC-003 — GET / 화면과 POST /api/orders 수신을 처리한다."""

    def do_POST(self):
        """SPEC-003 / IF-001 / M-03 안건 2 — POST /api/orders: 검증 → 중복 판정 → 저장 → 201·409·400 응답.

        400은 사유를 오류 로그에 남기고, 409는 남기지 않는다(Q-008 임시). 중복이 아닌 저장 실패는
        500으로 응답하고 두 테이블 모두 저장하지 않는다(임시 모의 결정, 5-06 승인).
        """
        if urlsplit(self.path).path != "/api/orders":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        길이 = int(self.headers.get("Content-Length") or 0)
        원문 = self.rfile.read(길이) if 길이 > 0 else b""
        try:
            본문 = json.loads(원문.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self.오류기록(None, ["잘못된 JSON"])
            self.JSON응답(HTTPStatus.BAD_REQUEST, {"errors": ["잘못된 JSON"]})
            return

        사유 = 검증(본문)
        if 사유:
            주문번호 = 본문.get("order_id") if isinstance(본문, dict) else None
            self.오류기록(주문번호, 사유)
            self.JSON응답(HTTPStatus.BAD_REQUEST, {"errors": 사유})
            return

        주문 = {필드: 본문[필드] for 필드 in 필수필드}
        중복 = {"errors": ["중복 주문번호"]}
        try:
            if 이미_있음(self.server.DB경로, 주문["order_id"]):
                self.JSON응답(HTTPStatus.CONFLICT, 중복)
                return
            저장(self.server.DB경로, 주문)
        except sqlite3.IntegrityError:
            # 판정과 저장 사이에 같은 주문번호가 먼저 저장된 경우만 409다(IF-001). 그 밖의 제약 위반은 저장 실패다.
            try:
                if 이미_있음(self.server.DB경로, 주문["order_id"]):
                    self.JSON응답(HTTPStatus.CONFLICT, 중복)
                    return
            except sqlite3.Error:
                pass
            logging.exception("주문 저장 실패 (제약 위반)")
            self.JSON응답(HTTPStatus.INTERNAL_SERVER_ERROR, {"errors": ["저장 실패"]})
            return
        except Exception:
            logging.exception("주문 저장 실패")  # 내부 내용은 응답에 보이지 않고 로그에만 남긴다.
            self.JSON응답(HTTPStatus.INTERNAL_SERVER_ERROR, {"errors": ["저장 실패"]})
            return

        self.JSON응답(HTTPStatus.CREATED, {"order_id": 주문["order_id"]})

    def 오류기록(self, 주문번호, 사유):
        """SPEC-003 / IF-001 / M-03 안건 2 — 400 한 건을 한 줄로 남긴다: 수신 시각, 응답 코드, order_id, 사유. 요청 본문은 남기지 않는다."""
        줄 = "\t".join([
            datetime.now().astimezone().isoformat(timespec="seconds"),
            "400",
            json.dumps(주문번호, ensure_ascii=False) if 주문번호 is not None else "-",
            json.dumps(사유, ensure_ascii=False),
        ])
        with self.server.로그잠금:
            경로 = Path(self.server.오류로그경로)
            경로.parent.mkdir(parents=True, exist_ok=True)
            with open(경로, "a", encoding="utf-8") as 파일:
                파일.write(줄 + "\n")

    def JSON응답(self, 응답코드, 내용):
        """SPEC-003 / IF-001 — 응답 본문을 UTF-8 JSON으로 보낸다."""
        데이터 = json.dumps(내용, ensure_ascii=False).encode("utf-8")
        self.send_response(응답코드)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(데이터)))
        self.end_headers()
        self.wfile.write(데이터)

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


def 서버만들기(DB경로, port, 오류로그경로=기본_오류로그):
    """UI-001 · MAP-001 · IF-001 / SPEC-001 · SPEC-003 — 이 컴퓨터(127.0.0.1)에서만 접속되는 서버를 만든다."""
    서버 = ThreadingHTTPServer(("127.0.0.1", port), 처리기)
    서버.DB경로 = DB경로
    서버.오류로그경로 = 오류로그경로
    서버.로그잠금 = threading.Lock()
    return 서버


def main():
    """UI-001 · MAP-001 · IF-001 / SPEC-001 · SPEC-003 — 포트·DB 파일·오류 로그를 인수로 받아 서버를 기동한다."""
    인수해석 = argparse.ArgumentParser(description="주문정산 조회 화면과 주문 수신 (로컬 전용)")
    인수해석.add_argument("--port", type=int, default=8765)
    인수해석.add_argument("--db", default=str(기본_DB))
    인수해석.add_argument("--log", default=str(기본_오류로그), help="400 연계 오류 로그 파일")
    인수 = 인수해석.parse_args()

    with 서버만들기(인수.db, 인수.port, 인수.log) as 서버:
        print(f"http://127.0.0.1:{인수.port}/  (DB: {인수.db}, 오류 로그: {인수.log})", flush=True)
        try:
            서버.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
