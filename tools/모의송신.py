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

루트 = Path(__file__).resolve().parent.parent
기본_주소 = "http://127.0.0.1:8765/api/orders"
기본_파일 = 루트 / "raw" / "연계" / "주문4건.json"


def 보내기(주소, 주문):
    """IF-001 / IT-001 — 주문 1건을 JSON으로 POST하고 (응답 코드, 응답 본문)을 돌려준다. 4xx·5xx도 그대로 돌려준다."""
    데이터 = json.dumps(주문, ensure_ascii=False).encode("utf-8")
    요청 = urllib.request.Request(
        주소, data=데이터, method="POST", headers={"Content-Type": "application/json; charset=utf-8"}
    )
    try:
        with urllib.request.urlopen(요청, timeout=10) as 응답:
            return 응답.status, 응답.read().decode("utf-8")
    except urllib.error.HTTPError as 오류:
        return 오류.code, 오류.read().decode("utf-8", "replace")


def 차례로_보내기(주소, 주문들):
    """IF-001 / IT-001 — 주문 목록을 순서대로 한 건씩 보내고 [(order_id, 코드, 본문)]을 돌려준다."""
    return [(주문.get("order_id"), *보내기(주소, 주문)) for 주문 in 주문들]


def main():
    """IF-001 / IT-001 — 파일의 주문(배열 또는 객체 1건)을 차례로 보내고 결과를 출력한다. 전부 201이면 종료 코드 0."""
    sys.stdout.reconfigure(encoding="utf-8")
    인수해석 = argparse.ArgumentParser(description="OMS 모의 송신기 (HTTP POST, 한 건씩)")
    인수해석.add_argument("--url", default=기본_주소)
    인수해석.add_argument("--file", default=str(기본_파일), help="주문 JSON 파일 (배열 또는 객체 1건)")
    인수 = 인수해석.parse_args()

    내용 = json.loads(Path(인수.file).read_text(encoding="utf-8"))
    주문들 = 내용 if isinstance(내용, list) else [내용]

    결과 = 차례로_보내기(인수.url, 주문들)
    for 주문번호, 코드, 본문 in 결과:
        print(f"{주문번호}\t{코드}\t{본문}")
    print(f"전송 {len(결과)}건, 201 {sum(코드 == 201 for _, 코드, _ in 결과)}건")
    return 0 if all(코드 == 201 for _, 코드, _ in 결과) else 1


if __name__ == "__main__":
    sys.exit(main())
