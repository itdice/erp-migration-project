"""점검 DB의 두 테이블 구조만 돌려주는 읽기 전용 MCP 서버 (stdio).

실행: .venv\\Scripts\\python.exe tools\\주문스키마.py  (등록하면 Claude Code가 이 프로세스를 띄운다)
대상: raw/데이터베이스/점검용.sqlite3 하나로 고정하고 읽기 전용(mode=ro)으로 연다.
허용: TB_ORDER, TB_SETTLEMENT의 PRAGMA table_info뿐이다. SQL·경로를 인수로 받지 않고 데이터 행을 읽지 않는다.
필요 패키지: mcp 2.x (교육·보조 스크립트이며 운영 배포 대상이 아니다).
"""
import sqlite3
from contextlib import closing
from pathlib import Path

from mcp.server import MCPServer

DB_PATH = Path(__file__).resolve().parent.parent / "raw" / "데이터베이스" / "점검용.sqlite3"
TABLES = ("TB_ORDER", "TB_SETTLEMENT")
COLUMNS = ("cid", "name", "type", "notnull", "dflt_value", "pk")

server = MCPServer("order-schema", log_level="WARNING")


def read_schema(db_path=DB_PATH):
    """SPEC-003 / 6-08 — 두 테이블의 열 정보를 PRAGMA table_info로 읽는다. 없는 테이블은 빈 목록이다."""
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        return {
            table: [dict(zip(COLUMNS, row)) for row in conn.execute(f"PRAGMA table_info({table})")]
            for table in TABLES
        }


@server.tool(
    name="table_schema",
    description="점검 DB의 TB_ORDER, TB_SETTLEMENT 열 구조(PRAGMA table_info)를 돌려준다. 인수는 없고 데이터 행은 읽지 않는다.",
)
def table_schema() -> dict[str, list[dict]]:
    """SPEC-003 / 6-08 — MCP 도구. 고정된 점검 DB의 두 테이블 구조를 돌려준다."""
    return read_schema()


if __name__ == "__main__":
    server.run("stdio")
