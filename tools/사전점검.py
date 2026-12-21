# -*- coding: utf-8 -*-
"""
사전점검.py — 교육 전 환경 점검 (강사·수강생 공용)

실행:  C:\\ERP-3>  python tools\\사전점검.py
목적:  1교시 환경 점검에서 막힐 것을 교육 전날 미리 드러낸다.
       교육 PC와 같은 네트워크·같은 계정에서 돌려야 의미가 있다.
출력:  항목별 OK / FAIL / SKIP 과 조치 방법. 마지막 줄이 "전부 OK"면 1교시 환경 단계는 통과한다.
       결과를 파일로 보내려면:  python tools\\사전점검.py > 점검결과.txt   (UTF-8로 저장됨)
       GitHub push 리허설은 본인 계정에 임시 비공개 저장소를 만들었다가 지운다. 건너뛰려면 --no-push.
"""
import sys, os, subprocess, shutil, socket, importlib, platform, pathlib, tempfile, random, string
for _st in (sys.stdout, sys.stderr):
    try: _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass

ROOT = pathlib.Path(__file__).resolve().parents[1]
results = []

def rec(name, ok, detail="", fix="", skip=False):
    results.append((name, "SKIP" if skip else ("OK" if ok else "FAIL"), detail, fix))

def run(cmd, timeout=20):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=isinstance(cmd, str))
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return -1, str(e)

# 1. Python 버전
v = sys.version_info
rec("Python 3.10 이상", v >= (3, 10), f"{platform.python_version()}", "python.org에서 3.10+ 설치, 설치 시 'Add to PATH' 체크")

# 2. UTF-8 모드 (한글 파일명·경로 안전)
utf8 = os.environ.get("PYTHONUTF8") == "1" or sys.flags.utf8_mode == 1
rec("PYTHONUTF8=1 (UTF-8 모드)", utf8, f"PYTHONUTF8={os.environ.get('PYTHONUTF8')!r}, utf8_mode={sys.flags.utf8_mode}",
    "명령 프롬프트에서  setx PYTHONUTF8 1  후 창을 다시 연다 (사전준비_안내.md 참조)")

# 3. 한글 모듈명 import — 이 과정의 가장 큰 미검증 위험. 참고 구현으로 실제 시험한다.
ex = ROOT / "참고자료" / "구현예시"
if ex.exists():
    code = "import sys; sys.path.insert(0, r'%s'); import src.정산, src.저장, src.조회; from tools.모의송신 import 전송; print('import-ok')" % str(ex)
    rc, out = run([sys.executable, "-c", code])
    rec("한글 모듈명 import (src.정산 등)", rc == 0 and "import-ok" in out, out.strip()[-160:],
        "FAIL이면 강사에게 알림 — 파일명 영문화 패치가 준비돼 있음. PYTHONUTF8=1 미설정이 원인인 경우가 가장 흔함")
    # 4. 참고 구현 테스트 (unittest) — 실제 로직까지 돌아가는지
    rc, out = run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], timeout=60) if False else (None, "")
    try:
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=str(ex), capture_output=True, text=True, timeout=90)
        ok = r.returncode == 0 and "OK" in (r.stderr + r.stdout)
        rec("참고 구현 테스트 8건", ok, (r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "", "FAIL 내용을 그대로 강사에게 전달")
    except Exception as e:
        rec("참고 구현 테스트 8건", False, str(e), "python 설치 확인")
else:
    rec("한글 모듈명 import", False, "참고자료/구현예시 폴더 없음", "ZIP을 C:\\ERP-3에 다시 풀기 (폴더명이 깨졌으면 ZIP 해제 도구를 Windows 기본으로)", skip=False)

# 5. 표준 라이브러리만으로 서버가 뜨는지 (http.server + sqlite3)
try:
    import sqlite3, http.server, json, csv  # noqa
    rec("표준 라이브러리 sqlite3 / http.server", True, "")
except Exception as e:
    rec("표준 라이브러리 sqlite3 / http.server", False, str(e), "Python 재설치")

# 6. 포트 8765 비어 있는지 (5교시 서버)
s = socket.socket(); s.settimeout(0.5)
busy = s.connect_ex(("127.0.0.1", 8765)) == 0; s.close()
rec("포트 8765 사용 가능", not busy, "사용 중" if busy else "비어 있음", "다른 프로그램이 쓰고 있으면 종료하거나 환경구성스펙.md의 대체 포트 사용")

# 7. Git
rc, out = run(["git", "--version"])
rec("Git 설치", rc == 0, out.strip(), "git-scm.com에서 설치. 3교시 첫 커밋부터 필요")
rc, out = run(["git", "config", "--global", "user.name"]); rc2, out2 = run(["git", "config", "--global", "user.email"])
rec("Git 사용자 이름·이메일 설정", bool(out.strip()) and bool(out2.strip()), f"{out.strip()} / {out2.strip()}",
    "git config --global user.name \"이름\"  /  git config --global user.email \"메일\"")

# 8. Claude Code CLI (5교시부터)
cli = shutil.which("claude")
if cli:
    rc, out = run(["claude", "--version"])
    rec("Claude Code CLI", rc == 0, out.strip()[:80], "")
else:
    rec("Claude Code CLI (claude 명령)", False, "PATH에 없음", "사전준비_안내.md의 설치 절차. 5교시부터 필요하므로 오전엔 Desktop만으로 진행 가능", skip=False)

# 8b. GitHub CLI 로그인 (7교시)
rc2 = 1
rc, out = run(["gh", "--version"])
if rc == 0:
    rc2, out2 = run(["gh", "auth", "status"])
    rec("GitHub CLI 로그인 (gh auth status)", rc2 == 0, (out2.strip().splitlines() or [""])[0][:90],
        "명령 프롬프트에서 gh auth login (브라우저 로그인). 사전준비_안내.md 4-0 참조. GitHub가 막힌 환경이면 7교시는 로컬 병합으로 진행")
else:
    rec("GitHub CLI (gh)", False, "미설치", "cli.github.com 에서 설치. 7교시 원격 절차용 — 금지 환경이면 로컬 병합 대안 있음")

# 8c. GitHub push 리허설 (7교시 원격 절차) — 임시 비공개 저장소를 만들어 커밋 1개를 push한 뒤 삭제한다
#     gh auth status 가 OK여도 git push(POST)가 프록시·자격증명 도우미·SSO 때문에 막히는 경우를 교육 전에 드러내기 위함.
#     건너뛰려면: python tools\사전점검.py --no-push
if rc == 0 and rc2 == 0 and "--no-push" not in sys.argv:
    stage = "준비"
    name = "erp3-precheck-" + "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="erp3_push_"))
    try:
        rcu, user = run(["gh", "api", "user", "-q", ".login"]); user = user.strip()
        if rcu != 0 or not user: raise RuntimeError("계정 조회 실패: " + user[:80])
        full = f"{user}/{name}"
        stage = "repo create"
        rc3, o3 = run(["gh", "repo", "create", full, "--private"], timeout=40)
        if rc3 != 0: raise RuntimeError(o3.strip()[-160:])
        stage = "git push"
        (tmp / "README.md").write_text("ERP3 push 리허설\n", encoding="utf-8")
        for cmd in (["git", "init", "-q", "-b", "main"], ["git", "add", "README.md"],
                    ["git", "-c", "user.name=erp3", "-c", "user.email=erp3@example.com", "commit", "-q", "-m", "push rehearsal"],
                    ["git", "remote", "add", "origin", f"https://github.com/{full}.git"]):
            rcx, ox = run(["cmd", "/c", "cd", "/d", str(tmp), "&&"] + cmd) if os.name == "nt" else run(f'cd "{tmp}" && ' + " ".join(cmd))
            if rcx != 0: raise RuntimeError(ox.strip()[-160:])
        rcx, ox = run(["cmd", "/c", "cd", "/d", str(tmp), "&&", "git", "push", "-u", "origin", "main"], timeout=60) if os.name == "nt" else run(f'cd "{tmp}" && git push -u origin main', timeout=60)
        if rcx != 0: raise RuntimeError(ox.strip()[-160:])
        stage = "원격 확인"
        rc4, o4 = run(["gh", "api", f"repos/{full}/commits", "-q", "length"])
        if rc4 != 0 or not o4.strip().isdigit() or int(o4.strip()) < 1: raise RuntimeError("원격에 커밋이 보이지 않음: " + o4.strip()[:80])
        stage = "삭제"
        rc5, o5 = run(["gh", "repo", "delete", full, "--yes"], timeout=40)
        if rc5 != 0:
            rec("GitHub push 리허설", True, f"push OK · 임시 저장소 삭제는 실패 — 수동 삭제 필요: {full}",
                "gh auth refresh -s delete_repo 후 gh repo delete " + full + " --yes  (또는 GitHub 웹에서 삭제)")
        else:
            rec("GitHub push 리허설", True, f"repo create → push → 원격 커밋 확인 → 삭제 OK ({name})")
    except Exception as e:
        rec("GitHub push 리허설", False, f"실패 단계: {stage} — {str(e)[:120]}",
            {"repo create": "조직 정책으로 저장소 생성이 막혔거나 토큰 범위 부족. gh auth refresh -s repo 후 재시도. 끝내 안 되면 7교시는 로컬 병합 대안",
             "git push": "gh 로그인은 됐지만 git 자격증명 연결이 안 됨 → gh auth setup-git 실행. 프록시가 POST를 막으면 보안팀 문의",
             "원격 확인": "push는 됐는데 API 조회 실패 — SSO 조직이면 토큰 SSO 승인(GitHub 설정 → Tokens → Configure SSO)",
             "삭제": "임시 저장소 수동 삭제: " + name,
             "준비": "gh api user 실패 — gh auth login을 다시"}.get(stage, "사전준비_안내.md 4-0 참조"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
elif "--no-push" in sys.argv:
    rec("GitHub push 리허설", True, "--no-push 로 건너뜀", skip=True)
else:
    rec("GitHub push 리허설", False, "gh 미설치 또는 미로그인이라 실행 못 함", "위 gh 항목을 먼저 해결하고 다시 실행 — 7교시 push가 되는지는 이 항목으로만 확인됨")

# 9. Node.js (CLI 설치 경로에 따라 필요)
rc, out = run(["node", "--version"])
rec("Node.js (CLI 설치용)", rc == 0, out.strip(), "CLI가 이미 동작하면 무시해도 됨", skip=(rc != 0 and cli is not None))

# 10. mcp 패키지 (6교시, 선택)
try:
    import mcp  # noqa
    ver = getattr(mcp, "__version__", "?")
    rec("mcp 패키지 (6교시 MCP 서버)", True, f"version {ver}", "")
except Exception:
    rec("mcp 패키지 (6교시 MCP 서버)", False, "미설치", "pip install mcp  — 안 되면 6교시 MCP 덩어리는 강사 시연으로 대체 가능", skip=False)

# 10b. 변환용 패키지 (1교시 1-08, 없으면 Claude Code가 설치 시도)
for mod, pipname in [("fitz","PyMuPDF"),("openpyxl","openpyxl"),("docx","python-docx")]:
    try:
        importlib.import_module(mod); rec(f"{pipname} (1교시 변환용)", True, "")
    except Exception:
        rec(f"{pipname} (1교시 변환용)", False, "미설치", f"pip install {pipname}  — 1교시 1-05에서 Claude Code가 설치를 시도하므로 네트워크만 되면 됨")

# 11. 쓰기 권한 (실행/ 폴더 생성)
try:
    d = ROOT / "실행"; d.mkdir(exist_ok=True)
    t = d / "_점검.tmp"; t.write_text("ok", encoding="utf-8"); t.unlink()
    rec("C:\\ERP-3 쓰기 권한", True, str(ROOT))
except Exception as e:
    rec("C:\\ERP-3 쓰기 권한", False, str(e), "관리자 권한이 필요한 위치면 사용자 홈 아래(예: C:\\Users\\이름\\ERP-3)에 다시 풀기")

# 12. 지급물 구조
need = ["raw/원본", "raw/양식", "raw/연계", "raw/데이터베이스", "CLAUDE.md", "00_실습순서.md", "문서", "교안", "참고자료/구현예시"]
missing = [n for n in need if not (ROOT / n).exists()]
rec("ZIP 구조 (raw/·CLAUDE.md·문서·교안)", not missing, "누락: " + ", ".join(missing) if missing else "전부 있음", "ZIP을 빈 폴더에 다시 풀기")

# 13. 한글 파일명이 깨지지 않았는지
bad = [p.name for p in (ROOT / "raw").rglob("*") if any(ch in p.name for ch in "ÃÂ¬¢") or "?" in p.name] if (ROOT / "raw").exists() else []
rec("한글 파일명 정상", not bad, ("깨진 예: " + bad[0]) if bad else "", "Windows 탐색기(압축 풀기)로 다시 해제. 일부 압축 프로그램은 UTF-8 플래그를 무시함")

# 14. 네트워크 — Anthropic / GitHub / PyPI 도달 (회사 정책 확인용)
import urllib.request
for name, url in [("api.anthropic.com 도달", "https://api.anthropic.com"), ("github.com 도달", "https://github.com"), ("pypi.org 도달", "https://pypi.org/simple/")]:
    try:
        urllib.request.urlopen(url, timeout=6); rec(name, True, "")
    except Exception as e:
        code = getattr(e, "code", None)
        rec(name, code is not None and code < 500, f"{type(e).__name__} {code or ''}".strip(),
            "회사 프록시·방화벽 확인. 1주 전 보안팀에 사전준비_안내.md의 네트워크 항목 전달")

# 출력
w = max(len(r[0]) for r in results)
print("\n사전 점검 결과 —", ROOT)
print("-" * 78)
fails = 0
for name, st, detail, fix in results:
    mark = {"OK": "  OK ", "FAIL": " FAIL", "SKIP": " SKIP"}[st]
    print(f"[{mark}] {name.ljust(w)}  {detail}")
    if st == "FAIL":
        fails += 1
        if fix: print(" " * 9 + "→ 조치: " + fix)
print("-" * 78)
if fails == 0:
    print("전부 OK — 1교시 환경 단계는 통과합니다.")
else:
    print(f"FAIL {fails}건 — 위 조치를 적용한 뒤 다시 실행하세요. 해결이 안 되면 이 출력 전체를 강사에게 보내세요.")
