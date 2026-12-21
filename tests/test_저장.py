"""UT-03 저장 단위 검사 (wiki/2_설계/UT-001.md). 중복은 기존 행 유지, 저장 실패 시 TB_ORDER에도 행이 남지 않는다."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from src.저장 import save_order

ROOT = Path(__file__).resolve().parent.parent
DB_SCHEMA = ROOT / "wiki" / "2_설계" / "DB-001.sql"
TEST_DB_DIR = ROOT / "실행" / "시험"

O1004 = {"order_id": "O1004", "order_date": "2026-11-04", "amount": 1005, "discount_bps": 1000, "status": "COMPLETED"}


class SaveOrderTest(unittest.TestCase):
    def setUp(self):
        # 시험마다 새 DB를 만든다. 기존 파일은 지우거나 다시 쓰지 않는다.
        TEST_DB_DIR.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(tempfile.mkdtemp(prefix="ut03-", dir=TEST_DB_DIR)) / "시험.sqlite3"
        self.run_sql(DB_SCHEMA.read_text(encoding="utf-8"))

    def run_sql(self, sql):
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.executescript(sql)

    def fetch_rows(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            order_rows = conn.execute(
                "SELECT order_id, order_date, amount, discount_bps, status, received_at FROM TB_ORDER ORDER BY order_id"
            ).fetchall()
            settlement_rows = conn.execute(
                "SELECT order_id, discount_amount, net_amount, settled_at FROM TB_SETTLEMENT ORDER BY order_id"
            ).fetchall()
        return order_rows, settlement_rows

    def row_counts(self):
        order_rows, settlement_rows = self.fetch_rows()
        return len(order_rows), len(settlement_rows)

    def test_UT_03_duplicate_order_id_keeps_existing_rows(self):
        """UT-03 — 같은 order_id 2회 저장."""
        self.assertEqual(self.row_counts(), (0, 0), "저장 전 (TB_ORDER, TB_SETTLEMENT)")

        save_order(self.db_path, dict(O1004))

        self.assertEqual(self.row_counts(), (1, 1), "첫 저장 후 (TB_ORDER, TB_SETTLEMENT)")
        order_rows, settlement_rows = self.fetch_rows()
        self.assertEqual(order_rows[0][:5], ("O1004", "2026-11-04", 1005, 1000, "COMPLETED"))
        self.assertEqual(settlement_rows[0][:3], ("O1004", 101, 904))
        self.assertTrue(order_rows[0][5], "수신 시각")
        self.assertTrue(settlement_rows[0][3], "정산 시각")

        with self.assertRaises(sqlite3.IntegrityError):
            save_order(self.db_path, {**O1004, "amount": 2000})

        self.assertEqual(self.fetch_rows(), (order_rows, settlement_rows), "중복 저장 뒤에도 기존 행과 값 유지")

    def test_UT_03_settlement_failure_leaves_no_order(self):
        """UT-03 — 정산 저장 중 강제 실패."""
        self.run_sql(
            "CREATE TRIGGER 정산저장_강제실패 BEFORE INSERT ON TB_SETTLEMENT "
            "BEGIN SELECT RAISE(ABORT, '강제 실패'); END;"
        )
        self.assertEqual(self.row_counts(), (0, 0), "저장 전 (TB_ORDER, TB_SETTLEMENT)")

        with self.assertRaisesRegex(sqlite3.DatabaseError, "강제 실패"):
            save_order(self.db_path, dict(O1004))

        self.assertEqual(self.row_counts(), (0, 0), "실패 후 (TB_ORDER, TB_SETTLEMENT)")


if __name__ == "__main__":
    unittest.main()
