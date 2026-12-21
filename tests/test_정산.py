"""UT-01·UT-02 정산 계산 단위 검사 (wiki/2_설계/UT-001.md). 기대값은 검사기준.csv 그대로다."""
import unittest

from src.정산 import 정산


class 정산시험(unittest.TestCase):
    def test_UT_01_완료주문_할인액_101원_정산액_904원(self):
        """UT-01 — O1004: amount 1005, discount_bps 1000, COMPLETED."""
        결과 = 정산(1005, 1000, "COMPLETED")

        self.assertEqual(결과["net_amount"], 904, "정산액")
        self.assertEqual(결과["discount_amount"], 101, "할인액")

    def test_UT_02_취소주문_원금_상태_보존_할인_정산_0원(self):
        """UT-02 — O1003: amount 90000, discount_bps 500, CANCELLED."""
        주문 = {"order_id": "O1003", "amount": 90000, "discount_bps": 500, "status": "CANCELLED"}
        입력_원본 = dict(주문)

        결과 = 정산(주문["amount"], 주문["discount_bps"], 주문["status"])

        self.assertEqual(주문, 입력_원본, "저장 입력이 바뀌지 않아야 한다")
        self.assertEqual(
            결과,
            {"amount": 90000, "status": "CANCELLED", "discount_amount": 0, "net_amount": 0},
            "원금·상태 보존, 할인·정산 0원",
        )


if __name__ == "__main__":
    unittest.main()
