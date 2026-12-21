"""OMS 모의 송신기 — 주문을 POST /api/orders로 한 건씩 HTTP 전송한다 (IF-001 / IT-001).

DB에 직접 넣지 않고 반드시 서버의 HTTP 수신을 지나게 하는 교육·보조 도구다. 운영 배포 대상이 아니다.

실행: python tools/모의송신.py [--url http://127.0.0.1:8765/api/orders] [--file raw/연계/주문4건.json]
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_URL = "http://127.0.0.1:8765/api/orders"
DEFAULT_FILE = ROOT / "raw" / "연계" / "주문4건.json"


def send_order(url, order):
    """IF-001 / IT-001 — 주문 1건을 JSON으로 POST하고 (응답 코드, 응답 본문)을 돌려준다. 4xx·5xx도 그대로 돌려준다."""
    data = json.dumps(order, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method="POST", headers={"Content-Type": "application/json; charset=utf-8"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")


def send_all(url, orders):
    """IF-001 / IT-001 — 주문 목록을 순서대로 한 건씩 보내고 [(order_id, 코드, 본문)]을 돌려준다."""
    return [(order.get("order_id"), *send_order(url, order)) for order in orders]


def main():
    """IF-001 / IT-001 — 파일의 주문(배열 또는 객체 1건)을 차례로 보내고 결과를 출력한다. 전부 201이면 종료 코드 0."""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="OMS 모의 송신기 (HTTP POST, 한 건씩)")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--file", default=str(DEFAULT_FILE), help="주문 JSON 파일 (배열 또는 객체 1건)")
    args = parser.parse_args()

    content = json.loads(Path(args.file).read_text(encoding="utf-8"))
    orders = content if isinstance(content, list) else [content]

    results = send_all(args.url, orders)
    for order_id, code, body in results:
        print(f"{order_id}\t{code}\t{body}")
    print(f"전송 {len(results)}건, 201 {sum(code == 201 for _, code, _ in results)}건")
    return 0 if all(code == 201 for _, code, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
