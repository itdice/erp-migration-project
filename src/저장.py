"""주문과 정산 결과 저장."""
import sqlite3
from contextlib import closing
from datetime import datetime

from src.정산 import 정산


def _지금():
    """SPEC-003 / M-03 안건 2 — 수신·정산 시각은 ERP가 만든다(시간대를 포함한 ISO 8601)."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def 저장(DB경로, 주문):
    """SPEC-003 · DB-001·PGM-001 / M-03 안건 2

    정산을 계산해 주문과 정산 결과를 한 트랜잭션으로 저장한다.
    중복 주문번호(sqlite3.IntegrityError)와 저장 실패는 전체를 롤백하고 예외를 그대로 올린다.
    테이블(DB-001)은 이미 있어야 하며, 입력 검증은 앞 단계 책임이다.
    """
    수신시각 = _지금()
    결과 = 정산(주문["amount"], 주문["discount_bps"], 주문["status"])

    with closing(sqlite3.connect(DB경로)) as 연결:
        연결.execute("PRAGMA foreign_keys = ON")
        with 연결:  # 블록이 끝나면 COMMIT, 예외가 나면 ROLLBACK
            연결.execute(
                "INSERT INTO TB_ORDER (order_id, order_date, amount, discount_bps, status, received_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    주문["order_id"],
                    주문["order_date"],
                    주문["amount"],
                    주문["discount_bps"],
                    주문["status"],
                    수신시각,
                ),
            )
            연결.execute(
                "INSERT INTO TB_SETTLEMENT (order_id, discount_amount, net_amount, settled_at) "
                "VALUES (?, ?, ?, ?)",
                (주문["order_id"], 결과["discount_amount"], 결과["net_amount"], _지금()),
            )
