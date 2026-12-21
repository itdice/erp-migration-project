-- 근거: SPEC-001, SPEC-002, SPEC-003 / M-01 안건 1·2, M-02 안건 1, M-03 안건 1·2
-- DB-001 주문과 정산 결과. 설계 파일이며 실행하지 않았다.
-- 외래키는 연결마다 PRAGMA foreign_keys = ON 을 켜야 강제된다.

CREATE TABLE TB_ORDER (
    order_id     VARCHAR(30) NOT NULL PRIMARY KEY            -- SPEC-003 ④ (중복 금지, 최대 30자, 공백 없음)
                 CHECK (length(order_id) BETWEEN 1 AND 30
                        AND instr(order_id, ' ') = 0
                        AND instr(order_id, char(9)) = 0
                        AND instr(order_id, char(10)) = 0
                        AND instr(order_id, char(13)) = 0),
    order_date   TEXT    NOT NULL                             -- SPEC-003 ④ (유효한 YYYY-MM-DD)
                 CHECK (date(order_date) IS order_date),
    amount       INTEGER NOT NULL                             -- SPEC-001 ④, SPEC-002 ④ (원금, 0 이상 정수 원)
                 CHECK (typeof(amount) = 'integer' AND amount >= 0),
    discount_bps INTEGER NOT NULL                             -- SPEC-001 ④ (0~10000)
                 CHECK (typeof(discount_bps) = 'integer' AND discount_bps BETWEEN 0 AND 10000),
    status       TEXT    NOT NULL                             -- SPEC-002 ④ (취소 상태 보존)
                 CHECK (status IN ('COMPLETED', 'CANCELLED')),
    received_at  TEXT    NOT NULL                             -- SPEC-003 ④ (ERP가 생성, DB 기본값 없음)
);

CREATE TABLE TB_SETTLEMENT (
    order_id        VARCHAR(30) NOT NULL PRIMARY KEY          -- SPEC-003 ④ (주문당 정산 1행)
                    REFERENCES TB_ORDER (order_id),
    discount_amount INTEGER NOT NULL                          -- SPEC-001 ④, SPEC-002 ④ (취소는 0)
                    CHECK (typeof(discount_amount) = 'integer' AND discount_amount >= 0),
    net_amount      INTEGER NOT NULL                          -- SPEC-001 ④, SPEC-002 ④ (취소는 0)
                    CHECK (typeof(net_amount) = 'integer' AND net_amount >= 0),
    settled_at      TEXT    NOT NULL                          -- SPEC-003 ④ (ERP가 생성, DB 기본값 없음)
);
