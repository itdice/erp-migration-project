"""UT-03 저장 단위 검사 (wiki/2_설계/UT-001.md). 중복은 기존 행 유지, 저장 실패 시 TB_ORDER에도 행이 남지 않는다."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from src.저장 import 저장

루트 = Path(__file__).resolve().parent.parent
DB_정의 = 루트 / "wiki" / "2_설계" / "DB-001.sql"
시험DB_폴더 = 루트 / "실행" / "시험"

O1004 = {"order_id": "O1004", "order_date": "2026-11-04", "amount": 1005, "discount_bps": 1000, "status": "COMPLETED"}


class 저장시험(unittest.TestCase):
    def setUp(self):
        # 시험마다 새 DB를 만든다. 기존 파일은 지우거나 다시 쓰지 않는다.
        시험DB_폴더.mkdir(parents=True, exist_ok=True)
        self.DB경로 = Path(tempfile.mkdtemp(prefix="ut03-", dir=시험DB_폴더)) / "시험.sqlite3"
        self.SQL_실행(DB_정의.read_text(encoding="utf-8"))

    def SQL_실행(self, sql):
        with closing(sqlite3.connect(self.DB경로)) as 연결:
            연결.executescript(sql)

    def 행(self):
        with closing(sqlite3.connect(self.DB경로)) as 연결:
            주문행 = 연결.execute(
                "SELECT order_id, order_date, amount, discount_bps, status, received_at FROM TB_ORDER ORDER BY order_id"
            ).fetchall()
            정산행 = 연결.execute(
                "SELECT order_id, discount_amount, net_amount, settled_at FROM TB_SETTLEMENT ORDER BY order_id"
            ).fetchall()
        return 주문행, 정산행

    def 행수(self):
        주문행, 정산행 = self.행()
        return len(주문행), len(정산행)

    def test_UT_03_중복_주문번호는_기존_행을_유지한다(self):
        """UT-03 — 같은 order_id 2회 저장."""
        self.assertEqual(self.행수(), (0, 0), "저장 전 (TB_ORDER, TB_SETTLEMENT)")

        저장(self.DB경로, dict(O1004))

        self.assertEqual(self.행수(), (1, 1), "첫 저장 후 (TB_ORDER, TB_SETTLEMENT)")
        주문행, 정산행 = self.행()
        self.assertEqual(주문행[0][:5], ("O1004", "2026-11-04", 1005, 1000, "COMPLETED"))
        self.assertEqual(정산행[0][:3], ("O1004", 101, 904))
        self.assertTrue(주문행[0][5], "수신 시각")
        self.assertTrue(정산행[0][3], "정산 시각")

        with self.assertRaises(sqlite3.IntegrityError):
            저장(self.DB경로, {**O1004, "amount": 2000})

        self.assertEqual(self.행(), (주문행, 정산행), "중복 저장 뒤에도 기존 행과 값 유지")

    def test_UT_03_정산_저장이_실패하면_주문도_남지_않는다(self):
        """UT-03 — 정산 저장 중 강제 실패."""
        self.SQL_실행(
            "CREATE TRIGGER 정산저장_강제실패 BEFORE INSERT ON TB_SETTLEMENT "
            "BEGIN SELECT RAISE(ABORT, '강제 실패'); END;"
        )
        self.assertEqual(self.행수(), (0, 0), "저장 전 (TB_ORDER, TB_SETTLEMENT)")

        with self.assertRaisesRegex(sqlite3.DatabaseError, "강제 실패"):
            저장(self.DB경로, dict(O1004))

        self.assertEqual(self.행수(), (0, 0), "실패 후 (TB_ORDER, TB_SETTLEMENT)")


if __name__ == "__main__":
    unittest.main()
