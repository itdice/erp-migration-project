---
id: SPEC-002
요구: REQ-002
근거: M-02 안건1·안건2 (회계팀장 박서연, 2026-11-11)
상태: 구현됨
---

# SPEC-002 취소 주문 처리

## ① 목적과 담당 요구

[REQ-002](../요구사항/REQ-002_취소주문처리.md) · [요구사항정의서 REQ-002](../1_분석/요구사항정의서.md#REQ-002%20%EC%B7%A8%EC%86%8C%20%EC%A3%BC%EB%AC%B8%20%EC%B2%98%EB%A6%AC) — 취소 주문을 원금과 상태를 남긴 채 정산 0원으로 처리하고 조회에 포함한다.

## ② 근거 결정

- [M-02 안건1](../../processed/회의록/M-02_취소.md#%EC%95%88%EA%B1%B4%201%20%20%EC%9A%94%EA%B5%AC%EC%82%AC%ED%95%AD%EC%A0%95%EC%9D%98%EC%84%9C%EC%97%90%EC%84%9C%20RFP-02%EA%B0%80%20%EB%B9%A0%EC%A7%84%20%EC%82%AC%EC%9C%A0) `P8` “취소 주문은 주문 원본 금액과 취소 상태를 보존한다. 할인금액과 정산금액은 0원으로 저장하고 표시한다. 취소 주문도 조회 화면에 포함한다.” — 회계팀장 박서연, 2026-11-11
- [M-02 안건1](../../processed/회의록/M-02_취소.md#%EC%95%88%EA%B1%B4%201%20%20%EC%9A%94%EA%B5%AC%EC%82%AC%ED%95%AD%EC%A0%95%EC%9D%98%EC%84%9C%EC%97%90%EC%84%9C%20RFP-02%EA%B0%80%20%EB%B9%A0%EC%A7%84%20%EC%82%AC%EC%9C%A0) `P9` “조회 화면의 합계 행에서 주문금액 합계에는 취소 주문의 원금을 포함하고, 할인금액·정산금액 합계에는 0원으로 반영한다.” — 회계팀장 박서연, 2026-11-11
- [M-02 안건2](../../processed/회의록/M-02_취소.md#%EC%95%88%EA%B1%B4%202%20%20%EC%B7%A8%EC%86%8C%20%EC%A3%BC%EB%AC%B8%EC%9D%98%20%ED%99%94%EB%A9%B4%20%ED%91%9C%EA%B8%B0) `P13` “1차 범위에서 상태 열 표기는 "취소"로 한다.” — 회계팀장 박서연, 2026-11-11

## ③ 업무 규칙

- status가 CANCELLED이면 할인금액 0원, 정산금액 0원이다.
- 주문 원본 금액과 취소 상태는 바꾸지 않고 보존한다.
- 합계: 주문금액 합계에는 취소 원금을 포함하고, 할인금액·정산금액 합계에는 0원으로 반영한다.
- 예: O1003, 90,000원·500bps·CANCELLED → 원금 90,000원 보존, 할인 0원, 정산 0원.

## ④ 데이터 요건

- 주문 원본 금액과 상태(COMPLETED 또는 CANCELLED, [OMS규격](../../raw/연계/OMS규격.md) `L6`)를 보존한다.
- 취소 주문도 할인금액 0원·정산금액 0원을 저장한다.

→ ID:

- [DB-001](DB-001.sql) `TB_ORDER.amount`·`status` (COMPLETED·CANCELLED)
- [DB-001](DB-001.sql) `TB_SETTLEMENT.discount_amount`·`net_amount` 취소는 0

## ⑤ 연계 요건

없음 (주문 수신은 SPEC-003)

## ⑥ 화면 요건

- 취소 주문도 조회 화면에 포함한다.
- 상태 열은 “취소”로 표시한다 (1차 범위).
- 할인금액·정산금액은 0원으로 표시한다.
- 합계 행: 주문금액 합계에 취소 원금 포함, 할인·정산 합계에는 0원.

→ ID:

- [화면목록](화면목록.md) UI-001 주문정산관리
- [UI-001](UI-001.md) 상태 “취소”, 원금 표시, 0원, 합계 행

## ⑦ 검사

| 검사 | 유형 | 기대값 |
|---|---|---|
| [UT-02](../1_분석/검사기준.md#UT-02) | 자동 | 원금 90000과 상태 CANCELLED 보존, 할인액 0, 정산액 0 |
| [IT-01](../1_분석/검사기준.md#IT-01) | 자동 | 201 4회, TB_ORDER 4행, TB_SETTLEMENT 4행, 화면 일곱 열에 ID별 값 표시 |
| [MT-01](../1_분석/검사기준.md#MT-01) | 수동 | 전체 4건 정산 합계 235904, 완료 3건 235904, 취소 1건 원금 90000 정산 0, 11-03은 취소 1건, 빈 기간은 안내 문구, 전체 조회 합계 주문금액 341005·할인금액 15101, 취소 주문 상태 "취소", 할인율 O1001 0%·O1002 10%·O1003 5%·O1004 10% |

→ 계획 ID:

- [UT-001](UT-001.md) UT-02
- [IT-001](IT-001.md) IT-01, MT-01

## ⑧ 미결·가정

- 결정되지 않은 업무 항목: 없음.
- CR-001(“취소(정산 제외)” 표기)은 승인 전 변경 요청이라 반영하지 않는다(7교시).

## ⑨ 구현

→ 파일·함수·커밋:

- [src/정산.py](../../src/정산.py) 정산() — @[0b88d7d](https://github.com/itdice/erp-migration-project/commit/0b88d7d)
- [src/조회.py](../../src/조회.py) 조회() — @[0b88d7d](https://github.com/itdice/erp-migration-project/commit/0b88d7d)
- [src/서버.py](../../src/서버.py) 표()·화면()·do_GET() — @[0b88d7d](https://github.com/itdice/erp-migration-project/commit/0b88d7d)
- [src/정산.py](../../src/정산.py) settle() — @[2ec9411](https://github.com/itdice/erp-migration-project/commit/2ec9411) (이름 영문화)
- [src/조회.py](../../src/조회.py) query_orders() — @[2ec9411](https://github.com/itdice/erp-migration-project/commit/2ec9411) (이름 영문화)
- [src/서버.py](../../src/서버.py) render_table()·render_page()·do_GET() — @[2ec9411](https://github.com/itdice/erp-migration-project/commit/2ec9411) (이름 영문화)
- [src/조회.py](../../src/조회.py) query_orders() — @[c5f7642](https://github.com/itdice/erp-migration-project/commit/c5f7642) (주문일 열)
- [src/서버.py](../../src/서버.py) render_table() — @[c5f7642](https://github.com/itdice/erp-migration-project/commit/c5f7642) (주문일 열)
- [src/서버.py](../../src/서버.py) render_table() — @[22cf9a3](https://github.com/itdice/erp-migration-project/commit/22cf9a3a1b05bc4035d05eb1d3f09989a46b9405) (CR-001, [SPEC-002 v2](SPEC-002_v2.md) ⑥, 병합 `a8db59e`)
