# -*- coding: utf-8 -*-
"""추적표검사.py — wiki/요구사항추적표.csv가 깨지지 않았고, 각 교시까지 채워져야 할 칸이 채워졌는지 검사한다.

실행:  python tools\\추적표검사.py [교시번호]
       교시번호를 주면(예: 5) 그 교시까지 채워져야 할 열이 비었는지도 본다. 없으면 구조·ID 실존만 본다.
검사:  ① UTF-8(BOM)·열 16개·열 이름과 순서가 양식과 같은지
       ② 빈칸이 어느 행·열에 있는지 (‘없음’·‘미기록’은 채운 것으로 봄, 미기록은 따로 세어 보여 줌)
       ③ 요구ID·설계ID·검사ID·변경ID가 실제 파일(wiki/요구사항, wiki/2_설계, wiki/5_변경)로 존재하는지
       ④ 코드경로·납품경로가 실제 파일인지, 실행버전이 git 이력에 있는 커밋인지
결과:  OK / FAIL 목록. 고치지는 않는다 — 무엇이 비었는지 보고만 한다(wiki-link 규칙과 같다).
"""
import sys, csv, pathlib, subprocess, re
for _st in (sys.stdout, sys.stderr):
    try: _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass

ROOT = pathlib.Path(__file__).resolve().parents[1]
CSV = ROOT / "wiki" / "요구사항추적표.csv"
COLS = ["요구ID","원본ID","원문위치","질의ID","승인근거","설계ID","코드경로","검사ID","기대값","실제값","판정","실행버전","로그","변경ID","PR","납품경로"]
# 교시가 끝났을 때 비어 있으면 안 되는 열 (값 · '없음' · '미기록' 중 하나)
BY_PERIOD = {2: COLS[:5] + ["검사ID","기대값"], 3: ["설계ID"], 4: ["코드경로","실제값","판정","실행버전","로그"],
             5: ["코드경로","실제값","판정","실행버전","로그"], 6: [], 7: ["변경ID","PR"], 8: ["납품경로"]}
fails = []; unrecorded = []
def fail(msg): fails.append(msg)

raw = CSV.read_bytes()
if not raw.startswith(b"\xef\xbb\xbf"): fail("UTF-8 BOM 없음 — Excel에서 한글이 깨질 수 있음 (저장 시 'CSV UTF-8' 선택)")
text = raw.decode("utf-8-sig")
rows = list(csv.reader(text.splitlines()))
if not rows: fail("빈 파일");
header = rows[0] if rows else []
if header != COLS:
    fail(f"열 이름/순서 불일치 — 기대 {len(COLS)}개: {COLS}\n           실제 {len(header)}개: {header}")
data = [r for r in rows[1:] if any(c.strip() for c in r)]
print(f"추적표 — {CSV.relative_to(ROOT)}  행 {len(data)}개 (요구–검사 쌍)")

period = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else None
need = []
if period:
    for p_ in range(2, period + 1): need += BY_PERIOD.get(p_, [])
idx = {c: i for i, c in enumerate(header)}

def exists_any(globpat):
    return any(ROOT.glob(globpat))
def git_has(commit):
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", commit + "^{commit}"], capture_output=True)
        return r.returncode == 0
    except Exception:
        return None

for n, r in enumerate(data, start=2):
    if len(r) != len(header): fail(f"{n}행: 칸 수 {len(r)} ≠ 열 수 {len(header)} (따옴표·쉼표 깨짐 의심)"); continue
    get = lambda c: r[idx[c]].strip() if c in idx else ""
    for c in need:
        if get(c) == "": fail(f"{n}행 [{get('요구ID')}·{get('검사ID')}] {c} 비어 있음 — {period}교시 끝에는 값·‘없음’·‘미기록’ 중 하나여야 함")
        elif get(c) == "미기록": unrecorded.append(f"{n}행 [{get('요구ID')}·{get('검사ID')}] {c}")
    rid = get("요구ID")
    if rid and not exists_any(f"wiki/요구사항/{rid}*.md"): fail(f"{n}행 요구ID {rid}: wiki/요구사항/{rid}*.md 없음")
    for sid in re.split(r"[·,/ ]+", get("설계ID")):
        if sid and sid != "없음" and not exists_any(f"wiki/2_설계/{sid}*"): fail(f"{n}행 설계ID {sid}: wiki/2_설계/{sid}* 없음")
    cid = get("변경ID")
    if cid and cid != "없음" and not exists_any(f"wiki/5_변경/{cid}*"): fail(f"{n}행 변경ID {cid}: wiki/5_변경/{cid}* 없음")
    for c in ("코드경로", "납품경로"):
        v = get(c)
        if v and v != "없음" and not (ROOT / v.split("#")[0]).exists(): fail(f"{n}행 {c} {v}: 파일 없음")
    ver = get("실행버전")
    if ver and ver != "없음":
        h = re.findall(r"\b[0-9a-f]{7,40}\b", ver)
        if not h: fail(f"{n}행 실행버전 ‘{ver}’: 커밋 해시가 아님")
        else:
            g = git_has(h[0])
            if g is False: fail(f"{n}행 실행버전 {h[0]}: git 이력에 없음")

print("-" * 70)
if unrecorded:
    print(f"[미기록] {len(unrecorded)}칸 — 있어야 하는데 못 찾은 칸(8교시 지적 사항 후보):"); [print("          " + u_) for u_ in unrecorded]
if fails:
    for f in fails: print("[FAIL]", f)
    print("-" * 70); print(f"FAIL {len(fails)}건 — 추적표를 손으로 고치지 말고, 비어 있는 칸의 산출물·링크를 먼저 확인한 뒤 /wiki-link를 다시 실행하세요.")
    sys.exit(1)
print("OK — 구조·ID·" + (f"{period}교시까지의 필수 칸" if period else "실존") + " 모두 통과")
