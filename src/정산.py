"""주문 정산 계산."""
from decimal import ROUND_HALF_UP, Decimal


def 정산(금액, 할인율_bps, 상태):
    """SPEC-001 / M-01 안건 1 · SPEC-002 / M-02 안건 1

    완료: 할인액을 먼저 원 단위로 반올림(0.5원 이상 올림)한 뒤 원금에서 뺀다.
    취소: 원금과 상태를 보존하고 할인액과 정산액은 0원이다.
    """
    if 상태 == "CANCELLED":
        return {"amount": 금액, "status": 상태, "discount_amount": 0, "net_amount": 0}

    할인액_원미만_포함 = Decimal(금액) * Decimal(할인율_bps) / Decimal(10000)
    할인액 = int(할인액_원미만_포함.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    return {
        "amount": 금액,
        "status": 상태,
        "discount_amount": 할인액,
        "net_amount": 금액 - 할인액,
    }
