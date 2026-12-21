"""주문과 정산 결과 조회."""
import sqlite3
from contextlib import closing
from pathlib import Path


def query_orders(db_path, start_date=None, end_date=None, status=None):
    """UI-001 · MAP-001 / SPEC-001 · SPEC-002

    주문일 범위(양 끝 포함)와 주문상태로 조회해 주문번호 오름차순의 행과 합계를 돌려준다.
    조건이 None이면 적용하지 않는다. 저장한 할인금액·정산금액을 그대로 쓰며 다시 계산하지 않는다.
    DB는 읽기 전용으로 열어, 파일이 없으면 만들지 않고 sqlite3 예외를 올린다.
    """
    readonly_uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(readonly_uri, uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        rows = [
            dict(row)
            for row in conn.execute(
                "SELECT o.order_id, o.order_date, o.status, o.amount, o.discount_bps, s.discount_amount, s.net_amount "
                "FROM TB_ORDER AS o JOIN TB_SETTLEMENT AS s ON s.order_id = o.order_id "
                "WHERE (:start_date IS NULL OR o.order_date >= :start_date) "
                "AND (:end_date IS NULL OR o.order_date <= :end_date) "
                "AND (:status IS NULL OR o.status = :status) "
                "ORDER BY o.order_id",
                {"start_date": start_date, "end_date": end_date, "status": status},
            )
        ]

    # 취소 주문의 원금은 주문금액 합계에 들어가고, 할인·정산은 저장값이 0이다 (M-02 안건 1).
    total = {column: sum(row[column] for row in rows) for column in ("amount", "discount_amount", "net_amount")}
    total["count"] = len(rows)
    return {"rows": rows, "total": total}
