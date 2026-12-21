"""주문과 정산 결과 저장."""
import sqlite3
from contextlib import closing
from datetime import datetime

from src.정산 import settle


def _now():
    """SPEC-003 / M-03 안건 2 — 수신·정산 시각은 ERP가 만든다(시간대를 포함한 ISO 8601)."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def save_order(db_path, order):
    """SPEC-003 · DB-001·PGM-001 / M-03 안건 2

    정산을 계산해 주문과 정산 결과를 한 트랜잭션으로 저장한다.
    중복 주문번호(sqlite3.IntegrityError)와 저장 실패는 전체를 롤백하고 예외를 그대로 올린다.
    테이블(DB-001)은 이미 있어야 하며, 입력 검증은 앞 단계 책임이다.
    """
    received_at = _now()
    result = settle(order["amount"], order["discount_bps"], order["status"])

    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:  # 블록이 끝나면 COMMIT, 예외가 나면 ROLLBACK
            conn.execute(
                "INSERT INTO TB_ORDER (order_id, order_date, amount, discount_bps, status, received_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    order["order_id"],
                    order["order_date"],
                    order["amount"],
                    order["discount_bps"],
                    order["status"],
                    received_at,
                ),
            )
            conn.execute(
                "INSERT INTO TB_SETTLEMENT (order_id, discount_amount, net_amount, settled_at) "
                "VALUES (?, ?, ?, ?)",
                (order["order_id"], result["discount_amount"], result["net_amount"], _now()),
            )
