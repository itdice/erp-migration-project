# -*- coding: utf-8 -*-
"""00_실습순서.md에서 wiki/0_개요/실습단계.md를 다시 만든다.

실행: .venv\\Scripts\\python.exe tools\\실습단계표.py 3-02   (마지막으로 끝낸 번호)
그 번호까지는 완료, 바로 다음 번호는 ‘다음’으로 표시한다.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "00_실습순서.md"
TARGET = ROOT / "wiki" / "0_개요" / "실습단계.md"
NOT_APPLICABLE = {"1-04"}  # 누락 도구 설치: 해당 없었음


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        print("사용법: 실습단계표.py <마지막으로 끝낸 번호, 예 3-02>")
        return 1
    last = sys.argv[1]

    blocks, title = [], None
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if re.match(r"^## \d교시", line):
            title = line
        if not re.match(r"^\| \d-\d\d \|", line):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 5:
            raise SystemExit(f"중단: 표 형식이 다름 {cells[0]}")
        if title:
            blocks.append((title, []))
            title = None
        blocks[-1][1].append(cells)

    numbers = [cells[0] for _, rows in blocks for cells in rows]
    if last not in numbers:
        print(f"중단: {last} 번호가 없음")
        return 1
    done = numbers.index(last) + 1

    out = ["# 실습 단계별 입력 문장", "",
           f"> [00_실습순서.md](../../00_실습순서.md)에서 옮긴 표다. 기준 시점: {last}까지 완료. 요약은 [프로젝트개요](프로젝트개요.md).",
           "> 교안의 `C:\\ERP-3`은 이번 실습에서 `C:\\workspace\\claude\\ERP3`이다.",
           f"> 전체 {len(numbers)}단계 중 완료(해당 없음 포함) {done}단계, 남은 단계 {len(numbers) - done}개."]
    position = 0
    for heading, rows in blocks:
        out += ["", heading, "", "| 번호 | 상태 | 입력할 문장 | 확인할 결과 |", "|---|---|---|---|"]
        for number, _, prompt, expected, _ in rows:
            if number in NOT_APPLICABLE:
                state = "해당 없음"
            elif position < done:
                state = "완료"
            elif position == done:
                state = "**다음**"
            else:
                state = "남음"
            position += 1
            out.append(f"| {number} | {state} | {prompt} | {expected} |")
    TARGET.write_bytes(("\n".join(out) + "\n").encode("utf-8"))
    print(f"{TARGET.relative_to(ROOT).as_posix()}: {done}/{len(numbers)} 완료")
    return 0


if __name__ == "__main__":
    sys.exit(main())
