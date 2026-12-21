"""IT-01 연계 통합 검사 (wiki/2_설계/IT-001.md). 주문은 반드시 HTTP로 보내고 DB와 화면까지 본다.

기대값: 응답·행 수는 검사기준.csv IT-01, 화면 여섯 열의 ID별 값은 승인된 시안 wiki/2_설계/UI-001.html.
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

루트 = Path(__file__).resolve().parent.parent
DB_정의 = 루트 / "wiki" / "2_설계" / "DB-001.sql"
표본 = 루트 / "raw" / "연계" / "주문4건.json"
시험DB_폴더 = 루트 / "실행" / "시험"

# UI-001.html 23~26행(시안)의 여섯 열: 주문번호, 주문상태, 주문금액, 할인율, 할인금액, 정산금액
화면_기대값 = [
    ["O1001", "완료", "100,000", "0%", "0", "100,000"],
    ["O1002", "완료", "150,000", "10%", "15,000", "135,000"],
    ["O1003", "취소", "90,000", "5%", "0", "0"],
    ["O1004", "완료", "1,005", "10%", "101", "904"],
]


def 빈_포트():
    """IT-001 — 8765와 겹치지 않도록 운영체제가 정한 빈 포트를 쓴다."""
    with closing(socket.socket()) as 소켓:
        소켓.bind(("127.0.0.1", 0))
        return 소켓.getsockname()[1]


def 요청(url, 본문=None):
    """IT-001 — HTTP 요청을 보내 (응답 코드, 본문 문자열)을 돌려준다. 4xx·5xx도 예외 없이 돌려준다."""
    데이터 = None if 본문 is None else 본문.encode("utf-8")
    머리 = {} if 본문 is None else {"Content-Type": "application/json; charset=utf-8"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=데이터, headers=머리), timeout=5) as 응답:
            return 응답.status, 응답.read().decode("utf-8")
    except urllib.error.HTTPError as 오류:
        return 오류.code, 오류.read().decode("utf-8", "replace")


def 화면_행(html):
    """IT-001 — GET / 본문의 tbody에서 행마다 여섯 칸의 글자를 꺼낸다."""
    몸통 = re.search(r"<tbody>(.*?)</tbody>", html, re.S)
    if not 몸통:
        return []
    return [
        [re.sub(r"<[^>]+>", "", 칸).strip() for 칸 in re.findall(r"<td[^>]*>(.*?)</td>", 행, re.S)]
        for 행 in re.findall(r"<tr>(.*?)</tr>", 몸통.group(1), re.S)
    ]


class 연계시험(unittest.TestCase):
    def setUp(self):
        # 시험마다 새 DB와 새 서버 프로세스를 쓴다. 기존 DB 파일은 지우거나 다시 쓰지 않는다.
        시험DB_폴더.mkdir(parents=True, exist_ok=True)
        self.폴더 = Path(tempfile.mkdtemp(prefix="it01-", dir=시험DB_폴더))
        self.DB경로 = self.폴더 / "시험.sqlite3"
        with closing(sqlite3.connect(self.DB경로)) as 연결:
            연결.executescript(DB_정의.read_text(encoding="utf-8"))

        self.주소 = f"http://127.0.0.1:{빈_포트()}"
        self.출력 = open(self.폴더 / "서버.log", "w", encoding="utf-8")
        self.서버 = subprocess.Popen(
            [sys.executable, "-m", "src.서버", "--port", self.주소.rsplit(":", 1)[1], "--db", str(self.DB경로)],
            cwd=루트, stdout=self.출력, stderr=subprocess.STDOUT,
        )
        self.addCleanup(self.서버_중단)
        self.기동_대기()

    def 서버_중단(self):
        self.서버.terminate()
        self.서버.wait(timeout=10)
        self.출력.close()

    def 기동_대기(self):
        끝 = time.monotonic() + 15
        while time.monotonic() < 끝:
            if self.서버.poll() is not None:
                self.fail(f"서버가 종료됨 (코드 {self.서버.returncode}). 로그: {self.폴더 / '서버.log'}")
            try:
                요청(self.주소 + "/")
                return
            except OSError:
                time.sleep(0.2)
        self.fail("서버가 15초 안에 응답하지 않음")

    def 행수(self):
        with closing(sqlite3.connect(self.DB경로)) as 연결:
            return tuple(연결.execute(f"SELECT COUNT(*) FROM {표}").fetchone()[0] for 표 in ("TB_ORDER", "TB_SETTLEMENT"))

    def test_IT_01_네_주문을_HTTP로_한_건씩_보내면_DB와_화면에_도착한다(self):
        """IT-01 — 주문4건.json을 POST /api/orders로 한 건씩 전송 후 GET / 조회."""
        주문들 = json.loads(표본.read_text(encoding="utf-8"))
        self.assertEqual(self.행수(), (0, 0), "전송 전 (TB_ORDER, TB_SETTLEMENT)")

        응답들 = [요청(self.주소 + "/api/orders", json.dumps(주문, ensure_ascii=False)) for 주문 in 주문들]

        self.assertEqual([코드 for 코드, _ in 응답들], [201] * 4, "응답 코드 (O1001~O1004)")
        self.assertEqual(self.행수(), (4, 4), "전송 후 (TB_ORDER, TB_SETTLEMENT)")

        코드, html = 요청(self.주소 + "/")
        self.assertEqual(코드, 200, "GET / 응답 코드")
        self.assertEqual(화면_행(html), 화면_기대값, "화면 여섯 열")


class 오류연계시험(unittest.TestCase):
    """IT-02·IT-03 — 시험마다 새 DB와 함께 시험 폴더 안의 오류 로그를 쓰는 격리된 서버로 검사한다."""

    서버_중단 = 연계시험.서버_중단
    기동_대기 = 연계시험.기동_대기
    행수 = 연계시험.행수

    def setUp(self):
        시험DB_폴더.mkdir(parents=True, exist_ok=True)
        self.폴더 = Path(tempfile.mkdtemp(prefix="it0203-", dir=시험DB_폴더))
        self.DB경로 = self.폴더 / "시험.sqlite3"
        self.오류로그 = self.폴더 / "연계오류.log"
        with closing(sqlite3.connect(self.DB경로)) as 연결:
            연결.executescript(DB_정의.read_text(encoding="utf-8"))

        self.주소 = f"http://127.0.0.1:{빈_포트()}"
        self.출력 = open(self.폴더 / "서버.log", "w", encoding="utf-8")
        self.서버 = subprocess.Popen(
            [sys.executable, "-m", "src.서버", "--port", self.주소.rsplit(":", 1)[1],
             "--db", str(self.DB경로), "--log", str(self.오류로그)],
            cwd=루트, stdout=self.출력, stderr=subprocess.STDOUT,
        )
        self.addCleanup(self.서버_중단)
        self.기동_대기()

    def 전송(self, 본문):
        """본문이 문자열이면 그대로, 아니면 JSON으로 바꿔 POST /api/orders로 보낸다."""
        글 = 본문 if isinstance(본문, str) else json.dumps(본문, ensure_ascii=False)
        return 요청(self.주소 + "/api/orders", 글)

    def 표본_4건_전송(self):
        """IT-001 전제 'IT-01 뒤의 DB' — 표본 4건을 HTTP로 보내 둔다."""
        코드들 = [self.전송(주문)[0] for 주문 in json.loads(표본.read_text(encoding="utf-8"))]
        self.assertEqual(코드들, [201] * 4, "전제: 표본 4건 전송")
        self.assertEqual(self.행수(), (4, 4), "전제: (TB_ORDER, TB_SETTLEMENT)")

    def 저장값(self, 주문번호):
        with closing(sqlite3.connect(self.DB경로)) as 연결:
            return 연결.execute(
                "SELECT o.amount, o.discount_bps, o.status, o.received_at, s.discount_amount, s.net_amount, s.settled_at "
                "FROM TB_ORDER AS o JOIN TB_SETTLEMENT AS s ON s.order_id = o.order_id WHERE o.order_id = ?",
                (주문번호,),
            ).fetchone()

    def 로그줄(self):
        if not self.오류로그.exists():
            return []
        return self.오류로그.read_text(encoding="utf-8").splitlines()

    def test_IT_02_같은_주문번호를_다시_보내면_409이고_기존_금액을_보존한다(self):
        """IT-02 — O1004를 한 번 더 POST (같은 내용, 그리고 금액만 바꾼 내용)."""
        self.표본_4건_전송()
        O1004 = next(주문 for 주문 in json.loads(표본.read_text(encoding="utf-8")) if 주문["order_id"] == "O1004")
        전 = self.저장값("O1004")
        self.assertEqual((전[0], 전[5]), (1005, 904), "재전송 전 원금·정산액")

        for 본문 in (O1004, {**O1004, "amount": 2000}):
            with self.subTest(amount=본문["amount"]):
                코드, _ = self.전송(본문)
                self.assertEqual(코드, 409, "응답 코드")
                self.assertEqual(self.행수(), (4, 4), "행 수 변동 없음")
                self.assertEqual(self.저장값("O1004"), 전, "기존 원금 1005·정산액 904와 저장 시각 유지")

        self.assertEqual(self.로그줄(), [], "409는 오류 로그에 남기지 않음 (Q-008 임시)")

    def test_IT_03_오류_입력은_400이고_저장하지_않으며_사유를_기록한다(self):
        """IT-03 — 음수(오류주문.json), 필드 누락, 잘못된 날짜·상태, 잘못된 JSON."""
        self.표본_4건_전송()
        정상 = {"order_id": "O1006", "order_date": "2026-11-05", "amount": 1000, "discount_bps": 0, "status": "COMPLETED"}
        경우들 = [
            ("음수 (오류주문.json)", (루트 / "raw" / "연계" / "오류주문.json").read_text(encoding="utf-8"), "amount"),
            ("필드 누락", {키: 값 for 키, 값 in 정상.items() if 키 != "status"}, "status"),
            ("잘못된 날짜", {**정상, "order_date": "2026-02-30"}, "order_date"),
            ("잘못된 상태", {**정상, "status": "SHIPPED"}, "status"),
            ("잘못된 JSON", '{"order_id": "O1006", "amount": ', "JSON"),
        ]

        for 이름, 본문, 사유_단어 in 경우들:
            with self.subTest(이름):
                코드, 응답 = self.전송(본문)
                self.assertEqual(코드, 400, "응답 코드")
                self.assertIn(사유_단어, 응답, "응답 본문의 사유")
                self.assertEqual(self.행수(), (4, 4), "두 테이블 모두 4행 유지")

        줄들 = self.로그줄()
        self.assertEqual(len(줄들), len(경우들), "오류 로그: 400 한 건에 한 줄")
        for 줄, (이름, _, 사유_단어) in zip(줄들, 경우들):
            with self.subTest(로그=이름):
                self.assertEqual(줄.split("\t")[1], "400", "로그의 응답 코드")
                self.assertIn(사유_단어, 줄.split("\t")[3], "로그의 사유")

    def test_IT_03_주문번호_30자는_201_31자는_400이다(self):
        """IT-03 — order_id 길이 경계, 별도 빈 DB."""
        self.assertEqual(self.행수(), (0, 0), "빈 DB")
        기본 = {"order_date": "2026-11-05", "amount": 1000, "discount_bps": 0, "status": "COMPLETED"}
        서른 = "O" + "3" * 29
        서른하나 = "O" + "3" * 30
        self.assertEqual((len(서른), len(서른하나)), (30, 31))

        self.assertEqual(self.전송({"order_id": 서른, **기본})[0], 201, "30자 응답 코드")
        self.assertIsNotNone(self.저장값(서른), "30자 주문번호가 자르지 않고 그대로 저장됨")
        self.assertEqual(self.전송({"order_id": 서른하나, **기본})[0], 400, "31자 응답 코드")
        self.assertEqual(self.행수(), (1, 1), "31자는 저장하지 않음")
        self.assertEqual(len(self.로그줄()), 1, "31자 거부가 오류 로그에 한 줄")
        self.assertIn("order_id", self.로그줄()[0], "로그의 사유")


if __name__ == "__main__":
    unittest.main()
