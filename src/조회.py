"""주문과 정산 결과 조회."""
import sqlite3
from contextlib import closing
from pathlib import Path


def 조회(DB경로, 시작일=None, 종료일=None, 상태=None):
    """UI-001 · MAP-001 / SPEC-001 · SPEC-002

    주문일 범위(양 끝 포함)와 주문상태로 조회해 주문번호 오름차순의 행과 합계를 돌려준다.
    조건이 None이면 적용하지 않는다. 저장한 할인금액·정산금액을 그대로 쓰며 다시 계산하지 않는다.
    DB는 읽기 전용으로 열어, 파일이 없으면 만들지 않고 sqlite3 예외를 올린다.
    """
    읽기전용_주소 = Path(DB경로).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(읽기전용_주소, uri=True)) as 연결:
        연결.row_factory = sqlite3.Row
        행목록 = [
            dict(행)
            for 행 in 연결.execute(
                "SELECT o.order_id, o.status, o.amount, o.discount_bps, s.discount_amount, s.net_amount "
                "FROM TB_ORDER AS o JOIN TB_SETTLEMENT AS s ON s.order_id = o.order_id "
                "WHERE (:시작일 IS NULL OR o.order_date >= :시작일) "
                "AND (:종료일 IS NULL OR o.order_date <= :종료일) "
                "AND (:상태 IS NULL OR o.status = :상태) "
                "ORDER BY o.order_id",
                {"시작일": 시작일, "종료일": 종료일, "상태": 상태},
            )
        ]

    # 취소 주문의 원금은 주문금액 합계에 들어가고, 할인·정산은 저장값이 0이다 (M-02 안건 1).
    합계 = {열: sum(행[열] for 행 in 행목록) for 열 in ("amount", "discount_amount", "net_amount")}
    합계["count"] = len(행목록)
    return {"rows": 행목록, "total": 합계}
