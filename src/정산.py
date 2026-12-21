"""주문 정산 계산."""
from decimal import ROUND_HALF_UP, Decimal


def settle(amount, discount_bps, status):
    """SPEC-001 / M-01 안건 1 · SPEC-002 / M-02 안건 1

    완료: 할인액을 먼저 원 단위로 반올림(0.5원 이상 올림)한 뒤 원금에서 뺀다.
    취소: 원금과 상태를 보존하고 할인액과 정산액은 0원이다.
    """
    if status == "CANCELLED":
        return {"amount": amount, "status": status, "discount_amount": 0, "net_amount": 0}

    raw_discount = Decimal(amount) * Decimal(discount_bps) / Decimal(10000)
    discount = int(raw_discount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    return {
        "amount": amount,
        "status": status,
        "discount_amount": discount,
        "net_amount": amount - discount,
    }
