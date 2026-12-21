"""UT-01·UT-02 정산 계산 단위 검사 (wiki/2_설계/UT-001.md). 기대값은 검사기준.csv 그대로다."""
import unittest

from src.정산 import settle


class SettlementTest(unittest.TestCase):
    def test_UT_01_completed_order_discount_101_net_904(self):
        """UT-01 — O1004: amount 1005, discount_bps 1000, COMPLETED."""
        result = settle(1005, 1000, "COMPLETED")

        self.assertEqual(result["net_amount"], 904, "정산액")
        self.assertEqual(result["discount_amount"], 101, "할인액")

    def test_UT_02_cancelled_order_keeps_amount_and_status_with_zero_settlement(self):
        """UT-02 — O1003: amount 90000, discount_bps 500, CANCELLED."""
        order = {"order_id": "O1003", "amount": 90000, "discount_bps": 500, "status": "CANCELLED"}
        original_input = dict(order)

        result = settle(order["amount"], order["discount_bps"], order["status"])

        self.assertEqual(order, original_input, "저장 입력이 바뀌지 않아야 한다")
        self.assertEqual(
            result,
            {"amount": 90000, "status": "CANCELLED", "discount_amount": 0, "net_amount": 0},
            "원금·상태 보존, 할인·정산 0원",
        )


if __name__ == "__main__":
    unittest.main()
