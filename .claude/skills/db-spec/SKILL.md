---
name: db-spec
description: SPEC들의 ④ 데이터 요건을 모아 테이블 정의 DB-001.sql과 키 관계 ERD-001.md를 만든다. 호출 /db-spec SPEC-001 SPEC-002 SPEC-003
---
# db-spec — 데이터 설계

## 입력
- 인자의 SPEC 파일들(wiki/2_설계/SPEC-00x.md)의 ④ 데이터 요건과 ③ 업무 규칙
- raw/양식/주문테이블초안.sql (현행 초안 — 그대로 쓰지 않고 요건과 대조)
- raw/데이터베이스/ 의 점검용 DB는 읽지 않는다(6교시 MCP 범위)

## 절차
1. SPEC마다 ④에서 저장할 값·제약을 뽑아 표로 만든다(SPEC ID · 열 · 형식 · 제약 · 근거).
2. 초안 SQL과 대조해 다른 곳을 표시한다(예: 초안 20자 vs SPEC-003 30자 → 30자 채택, 근거 M-03).
3. `wiki/2_설계/DB-001.sql`: TB_ORDER·TB_SETTLEMENT의 CREATE TABLE. 열마다 주석으로 `-- SPEC-00x ④` 근거를 적는다. 길이 제약은 CHECK로, 주문당 정산 1행은 TB_SETTLEMENT.order_id를 PK이자 FK로. 시각 열(created_at 등)은 NOT NULL이면 기본값 여부를 명시한다.
4. `wiki/2_설계/ERD-001.md`: Mermaid erDiagram으로 키 관계. 아래에 ‘SPEC → 열’ 대응표.
5. **실행하지 않는다.** 파일만 쓴다.

## 공통 규칙 (모든 설계 Skill)
- 입력 문서에 없는 사실을 만들지 않는다. 결정이 없으면 ‘미결’로 적고 질의로 돌린다.
- 모든 산출물 첫 줄(frontmatter)에 `근거: SPEC-00x / M-xx 안건 n` 형식으로 근거 ID를 적는다.
- 파일은 wiki/2_설계/ 아래 지정된 이름으로만 만들고, 기존 파일이 있으면 덮어쓰기 전에 보고한다.
- 실제 업무 코드(src/)는 작성하지 않는다. DDL은 파일로만 쓰고 실행하지 않는다.
- 끝나면 만든 파일 목록과, 입력 SPEC 중 반영하지 못한 요건을 표로 보고한다.
