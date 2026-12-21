"""IT-01 연계 통합 검사 (wiki/2_설계/IT-001.md). 주문은 반드시 HTTP로 보내고 DB와 화면까지 본다.

기대값: 응답·행 수는 검사기준.csv IT-01, 화면 일곱 열의 ID별 값은 승인된 시안 wiki/2_설계/UI-001.html.
"""
import json
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_SCHEMA = ROOT / "wiki" / "2_설계" / "DB-001.sql"
SAMPLE_ORDERS = ROOT / "raw" / "연계" / "주문4건.json"
TEST_DB_DIR = ROOT / "실행" / "시험"

# UI-001.html 23~26행(시안)의 일곱 열: 주문번호, 주문일(Q-009 모의 승인), 주문상태, 주문금액, 할인율, 할인금액, 정산금액
EXPECTED_ROWS = [
    ["O1001", "2026-11-01", "완료", "100,000", "0%", "0", "100,000"],
    ["O1002", "2026-11-02", "완료", "150,000", "10%", "15,000", "135,000"],
    ["O1003", "2026-11-03", "취소(정산 제외)", "90,000", "5%", "0", "0"],  # CR-001, 승인 10
    ["O1004", "2026-11-04", "완료", "1,005", "10%", "101", "904"],
]


def free_port():
    """IT-001 — 8765와 겹치지 않도록 운영체제가 정한 빈 포트를 쓴다."""
    with closing(socket.socket()) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def http_request(url, body=None):
    """IT-001 — HTTP 요청을 보내 (응답 코드, 본문 문자열)을 돌려준다. 4xx·5xx도 예외 없이 돌려준다."""
    data = None if body is None else body.encode("utf-8")
    headers = {} if body is None else {"Content-Type": "application/json; charset=utf-8"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=5) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")


def screen_rows(html):
    """IT-001 — GET / 본문의 tbody에서 행마다 일곱 칸의 글자를 꺼낸다."""
    tbody = re.search(r"<tbody>(.*?)</tbody>", html, re.S)
    if not tbody:
        return []
    return [
        [re.sub(r"<[^>]+>", "", cell).strip() for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        for row in re.findall(r"<tr>(.*?)</tr>", tbody.group(1), re.S)
    ]


class OrderIntakeTest(unittest.TestCase):
    def setUp(self):
        # 시험마다 새 DB와 새 서버 프로세스를 쓴다. 기존 DB 파일은 지우거나 다시 쓰지 않는다.
        TEST_DB_DIR.mkdir(parents=True, exist_ok=True)
        self.work_dir = Path(tempfile.mkdtemp(prefix="it01-", dir=TEST_DB_DIR))
        self.db_path = self.work_dir / "시험.sqlite3"
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.executescript(DB_SCHEMA.read_text(encoding="utf-8"))

        self.base_url = f"http://127.0.0.1:{free_port()}"
        self.log_file = open(self.work_dir / "서버.log", "w", encoding="utf-8")
        self.server = subprocess.Popen(
            [sys.executable, "-m", "src.서버", "--port", self.base_url.rsplit(":", 1)[1], "--db", str(self.db_path)],
            cwd=ROOT, stdout=self.log_file, stderr=subprocess.STDOUT,
        )
        self.addCleanup(self.stop_server)
        self.wait_for_server()

    def stop_server(self):
        self.server.terminate()
        self.server.wait(timeout=10)
        self.log_file.close()

    def wait_for_server(self):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.server.poll() is not None:
                self.fail(f"서버가 종료됨 (코드 {self.server.returncode}). 로그: {self.work_dir / '서버.log'}")
            try:
                http_request(self.base_url + "/")
                return
            except OSError:
                time.sleep(0.2)
        self.fail("서버가 15초 안에 응답하지 않음")

    def row_counts(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            return tuple(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("TB_ORDER", "TB_SETTLEMENT"))

    def test_IT_01_four_orders_over_http_reach_db_and_screen(self):
        """IT-01 — 주문4건.json을 POST /api/orders로 한 건씩 전송 후 GET / 조회."""
        orders = json.loads(SAMPLE_ORDERS.read_text(encoding="utf-8"))
        self.assertEqual(self.row_counts(), (0, 0), "전송 전 (TB_ORDER, TB_SETTLEMENT)")

        responses = [http_request(self.base_url + "/api/orders", json.dumps(order, ensure_ascii=False)) for order in orders]

        self.assertEqual([code for code, _ in responses], [201] * 4, "응답 코드 (O1001~O1004)")
        self.assertEqual(self.row_counts(), (4, 4), "전송 후 (TB_ORDER, TB_SETTLEMENT)")

        code, html = http_request(self.base_url + "/")
        self.assertEqual(code, 200, "GET / 응답 코드")
        self.assertEqual(screen_rows(html), EXPECTED_ROWS, "화면 일곱 열")


class OrderErrorTest(unittest.TestCase):
    """IT-02·IT-03 — 시험마다 새 DB와 함께 시험 폴더 안의 오류 로그를 쓰는 격리된 서버로 검사한다."""

    stop_server = OrderIntakeTest.stop_server
    wait_for_server = OrderIntakeTest.wait_for_server
    row_counts = OrderIntakeTest.row_counts

    def setUp(self):
        TEST_DB_DIR.mkdir(parents=True, exist_ok=True)
        self.work_dir = Path(tempfile.mkdtemp(prefix="it0203-", dir=TEST_DB_DIR))
        self.db_path = self.work_dir / "시험.sqlite3"
        self.error_log = self.work_dir / "연계오류.log"
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.executescript(DB_SCHEMA.read_text(encoding="utf-8"))

        self.base_url = f"http://127.0.0.1:{free_port()}"
        self.log_file = open(self.work_dir / "서버.log", "w", encoding="utf-8")
        self.server = subprocess.Popen(
            [sys.executable, "-m", "src.서버", "--port", self.base_url.rsplit(":", 1)[1],
             "--db", str(self.db_path), "--log", str(self.error_log)],
            cwd=ROOT, stdout=self.log_file, stderr=subprocess.STDOUT,
        )
        self.addCleanup(self.stop_server)
        self.wait_for_server()

    def post(self, body):
        """본문이 문자열이면 그대로, 아니면 JSON으로 바꿔 POST /api/orders로 보낸다."""
        text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        return http_request(self.base_url + "/api/orders", text)

    def post_sample_orders(self):
        """IT-001 전제 'IT-01 뒤의 DB' — 표본 4건을 HTTP로 보내 둔다."""
        codes = [self.post(order)[0] for order in json.loads(SAMPLE_ORDERS.read_text(encoding="utf-8"))]
        self.assertEqual(codes, [201] * 4, "전제: 표본 4건 전송")
        self.assertEqual(self.row_counts(), (4, 4), "전제: (TB_ORDER, TB_SETTLEMENT)")

    def stored_row(self, order_id):
        with closing(sqlite3.connect(self.db_path)) as conn:
            return conn.execute(
                "SELECT o.amount, o.discount_bps, o.status, o.received_at, s.discount_amount, s.net_amount, s.settled_at "
                "FROM TB_ORDER AS o JOIN TB_SETTLEMENT AS s ON s.order_id = o.order_id WHERE o.order_id = ?",
                (order_id,),
            ).fetchone()

    def log_lines(self):
        if not self.error_log.exists():
            return []
        return self.error_log.read_text(encoding="utf-8").splitlines()


    def test_IT_01_round_display_keep_bps(self):
        """승인 11 Q-005·007·009 — 표시와 계산을 분리한다."""
        order = dict(json.loads(SAMPLE_ORDERS.read_text(encoding="utf-8"))[0],
                     amount=10000, discount_bps=550)
        self.assertEqual(self.post(order)[0], 201)
        code, html = http_request(self.base_url + "/")
        self.assertEqual(code, 200)
        self.assertEqual(screen_rows(html)[0][4:], ["6%", "550", "9,450"])
        self.assertEqual(self.stored_row(order["order_id"])[1], 550)
        self.assertFalse("임시 결정" in html, "임시 안내가 남아 있음")

    def test_IT_03_media_type(self):
        """승인 11 Q-013 — 누락·불일치는 저장 없이 415를 기록한다."""
        from http.client import HTTPConnection
        order = json.loads(SAMPLE_ORDERS.read_text(encoding="utf-8"))[0]
        for i, media in enumerate(("text/plain", None), 1):
            with self.subTest(media=media):
                order["order_id"] = f"TYPE-{i}"
                headers = {"Content-Type": media} if media else {}
                with closing(HTTPConnection(self.base_url.split("//")[1], timeout=5)) as conn:
                    conn.request("POST", "/api/orders", json.dumps(order), headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 415)
                    self.assertIn("Content-Type", response.read().decode())
                self.assertEqual(self.row_counts(), (0, 0))
                self.assertEqual(len(self.log_lines()), i)
                self.assertEqual(self.log_lines()[-1].split("\t")[1:3], ["415", "-"])
                self.assertIn("Content-Type", self.log_lines()[-1])
        request = urllib.request.Request(self.base_url + "/api/orders",
                                         json.dumps(order).encode(),
                                         {"Content-Type": "Application/JSON; charset=UTF-8"})
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 201)

    def test_IT_03_storage_error_log(self):
        """승인 11 Q-010 — 두 저장 실패 경로에서 500 로그와 롤백을 확인한다."""
        order = json.loads(SAMPLE_ORDERS.read_text(encoding="utf-8"))[0]
        with closing(sqlite3.connect(self.db_path)) as db:
            db.execute("CREATE TRIGGER reject BEFORE INSERT ON TB_SETTLEMENT "
                       "BEGIN SELECT RAISE(ABORT, 'private_detail'); END")
        for i, reason in enumerate(("제약 위반", "OperationalError"), 1):
            with self.subTest(reason=reason):
                if i == 2:
                    with closing(sqlite3.connect(self.db_path)) as db:
                        db.execute("ALTER TABLE TB_SETTLEMENT RENAME COLUMN settled_at TO calculated_at")
                code, body = self.post(order)
                self.assertEqual(code, 500)
                self.assertEqual(json.loads(body), {"errors": ["저장 실패"]})
                self.assertEqual(self.row_counts(), (0, 0))
                self.assertEqual(len(self.log_lines()), i)
                line = self.log_lines()[-1]
                self.assertEqual(line.split("\t")[1:3], ["500", json.dumps(order["order_id"])])
                self.assertIn(reason, line)
                self.assertNotIn("private_detail", line)
                self.assertNotIn("discount_bps", line)

    def test_IT_02_duplicate_order_returns_409_and_keeps_amount(self):
        """IT-02 — O1004를 한 번 더 POST (같은 내용, 그리고 금액만 바꾼 내용)."""
        self.post_sample_orders()
        O1004 = next(order for order in json.loads(SAMPLE_ORDERS.read_text(encoding="utf-8")) if order["order_id"] == "O1004")
        before = self.stored_row("O1004")
        self.assertEqual((before[0], before[5]), (1005, 904), "재전송 전 원금·정산액")

        for body in (O1004, {**O1004, "amount": 2000}):
            with self.subTest(amount=body["amount"]):
                code, _ = self.post(body)
                self.assertEqual(code, 409, "응답 코드")
                self.assertEqual(self.row_counts(), (4, 4), "행 수 변동 없음")
                self.assertEqual(self.stored_row("O1004"), before, "기존 원금 1005·정산액 904와 저장 시각 유지")

        self.assertEqual(self.log_lines(), [], "409는 오류 로그에 남기지 않음 (Q-008 모의 승인)")

    def test_IT_03_invalid_input_returns_400_is_not_saved_and_is_logged(self):
        """IT-03 — 음수(오류주문.json), 필드 누락, 잘못된 날짜·상태, 잘못된 JSON."""
        self.post_sample_orders()
        valid_order = {"order_id": "O1006", "order_date": "2026-11-05", "amount": 1000, "discount_bps": 0, "status": "COMPLETED"}
        cases = [
            ("음수 (오류주문.json)", (ROOT / "raw" / "연계" / "오류주문.json").read_text(encoding="utf-8"), "amount"),
            ("필드 누락", {key: value for key, value in valid_order.items() if key != "status"}, "status"),
            ("잘못된 날짜", {**valid_order, "order_date": "2026-02-30"}, "order_date"),
            ("잘못된 상태", {**valid_order, "status": "SHIPPED"}, "status"),
            ("잘못된 JSON", '{"order_id": "O1006", "amount": ', "JSON"),
        ]

        for name, body, reason_word in cases:
            with self.subTest(name):
                code, response = self.post(body)
                self.assertEqual(code, 400, "응답 코드")
                self.assertIn(reason_word, response, "응답 본문의 사유")
                self.assertEqual(self.row_counts(), (4, 4), "두 테이블 모두 4행 유지")

        lines = self.log_lines()
        self.assertEqual(len(lines), len(cases), "오류 로그: 400 한 건에 한 줄")
        for line, (name, _, reason_word) in zip(lines, cases):
            with self.subTest(log=name):
                self.assertEqual(line.split("\t")[1], "400", "로그의 응답 코드")
                self.assertIn(reason_word, line.split("\t")[3], "로그의 사유")

    def test_IT_03_order_id_of_30_chars_is_201_and_31_chars_is_400(self):
        """IT-03 — order_id 길이 경계, 별도 빈 DB."""
        self.assertEqual(self.row_counts(), (0, 0), "빈 DB")
        base_order = {"order_date": "2026-11-05", "amount": 1000, "discount_bps": 0, "status": "COMPLETED"}
        id_30 = "O" + "3" * 29
        id_31 = "O" + "3" * 30
        self.assertEqual((len(id_30), len(id_31)), (30, 31))

        self.assertEqual(self.post({"order_id": id_30, **base_order})[0], 201, "30자 응답 코드")
        self.assertIsNotNone(self.stored_row(id_30), "30자 주문번호가 자르지 않고 그대로 저장됨")
        self.assertEqual(self.post({"order_id": id_31, **base_order})[0], 400, "31자 응답 코드")
        self.assertEqual(self.row_counts(), (1, 1), "31자는 저장하지 않음")
        self.assertEqual(len(self.log_lines()), 1, "31자 거부가 오류 로그에 한 줄")
        self.assertIn("order_id", self.log_lines()[0], "로그의 사유")


def screen_totals(html):
    """IT-001 — GET / 본문의 합계(tfoot) 행에서 칸의 글자를 꺼낸다."""
    tfoot = re.search(r"<tfoot>(.*?)</tfoot>", html, re.S)
    if not tfoot:
        return []
    return [re.sub(r"<[^>]+>", "", cell).strip() for cell in re.findall(r"<td[^>]*>(.*?)</td>", tfoot.group(1), re.S)]


# 조회 조건(query), 나와야 할 주문번호, 합계 행(건수 · 주문금액 · 할인율 칸 · 할인금액 · 정산금액).
# 전체·완료·취소·11-03 하루·빈 기간은 검사기준 MT-01의 값이고, 나머지는 표본 4건(UI-001.html)의 값을 더한 것이다.
QUERY_CASES = [
    ("전체", "", ["O1001", "O1002", "O1003", "O1004"], ["합계 (4건)", "341,005", "", "15,101", "235,904"]),
    ("완료", "?status=COMPLETED", ["O1001", "O1002", "O1004"], ["합계 (3건)", "251,005", "", "15,101", "235,904"]),
    ("취소", "?status=CANCELLED", ["O1003"], ["합계 (1건)", "90,000", "", "0", "0"]),
    ("11-03 하루", "?from=2026-11-03&to=2026-11-03", ["O1003"], ["합계 (1건)", "90,000", "", "0", "0"]),
    ("11-02~11-03", "?from=2026-11-02&to=2026-11-03", ["O1002", "O1003"], ["합계 (2건)", "240,000", "", "15,000", "135,000"]),
    ("시작일만", "?from=2026-11-04", ["O1004"], ["합계 (1건)", "1,005", "", "101", "904"]),
    ("종료일만", "?to=2026-11-01", ["O1001"], ["합계 (1건)", "100,000", "", "0", "100,000"]),
    ("기간과 상태", "?from=2026-11-01&to=2026-11-03&status=COMPLETED", ["O1001", "O1002"], ["합계 (2건)", "250,000", "", "15,000", "235,000"]),
    ("빈 기간", "?from=2026-09-30&to=2026-10-01", [], ["합계 (0건)", "0", "", "0", "0"]),
]


class ScreenQueryTest(unittest.TestCase):
    """IT-01 보조 — 조회 조건과 합계 행. 검사기준 7건 밖의 확인이며 MT-01(사람의 관찰)을 대신하지 않는다."""

    setUp = OrderErrorTest.setUp
    stop_server = OrderErrorTest.stop_server
    wait_for_server = OrderErrorTest.wait_for_server
    row_counts = OrderErrorTest.row_counts
    post = OrderErrorTest.post
    post_sample_orders = OrderErrorTest.post_sample_orders

    def get_screen(self, query):
        status, html = http_request(self.base_url + "/" + query)
        self.assertEqual(status, 200, "GET 응답 코드")
        return html

    def test_IT_01_supplement_date_range_and_status_filter_rows(self):
        """IT-01 보조 — 주문일 범위(양 끝 포함)와 주문상태로 거른 행 (RFP-01)."""
        self.post_sample_orders()
        for name, query, order_ids, _ in QUERY_CASES:
            with self.subTest(name):
                rows = screen_rows(self.get_screen(query))
                expected = order_ids or ["조회된 주문이 없습니다."]
                self.assertEqual([row[0] for row in rows], expected, "나온 주문")

        status, html = http_request(self.base_url + "/?from=2026-11-03&to=2026-11-01")
        self.assertEqual(status, 400, "시작일이 종료일보다 뒤")
        self.assertIn("조회 기간을 확인해 주세요.", html)

    def test_IT_01_supplement_total_row_keeps_cancelled_amount_and_zero_settlement(self):
        """IT-01 보조 — 합계 행: 주문금액에 취소 원금 포함, 할인·정산은 0원 반영 (M-02 안건 1)."""
        self.post_sample_orders()
        for name, query, _, totals in QUERY_CASES:
            with self.subTest(name):
                self.assertEqual(screen_totals(self.get_screen(query)), totals, "합계 행")


if __name__ == "__main__":
    unittest.main()
