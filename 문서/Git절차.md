# Git과 GitHub 형상관리
- 3교시부터 git status로 작업 중인 변경을 먼저 살핀다. 새 폴더에서 승인 후 git init -b main 으로 로컬 저장소를 만들고 계정과 이메일을 확인한다. git add 뒤에 승인된 경로만 넣고 git diff --cached 로 대상을 검토한다. git commit 은 한 시점의 변경 기록이다. git rev-parse HEAD 는 해당 식별자를 출력한다.
- 4~6교시에는 승인한 소스와 시험을 함께 커밋한 뒤 시험을 다시 수행한다. 원격이 허용되면 gh auth status로 본인 계정을 확인하고 승인 후 개인 비공개 저장소를 준비한다. 원격 주소와 소유자·비공개 여부, 모든 전송 이력을 확인한다. 기준 main 전송 승인을 받은 뒤 git push -u origin main 을 수행한다. 개인 설정, 자격 증명, 원본과 데이터가 포함되면 중단한다.
- 7교시 git fetch origin 후 HEAD와 origin/main을 대조한다. git switch -c feature/cr-001로 분기하고 승인된 표시 규칙만 바꾼다. 시험한 변경 커밋을 승인받아 git push -u origin feature/cr-001 로 올린다. 같은 PR이 없다면 승인 후 gh pr create --base main --head feature/cr-001로 생성한다. PR 본문에 명세 버전, 변경 파일, 시험 결과, 미결을 적는다.
- gh pr diff 로 실제 변경분을 검토하고 gh pr view 로 최신 커밋, 필수 조건과 승인 상태를 확인한다. 충돌과 미승인을 우회하지 않는다. 병합 승인 후 gh pr merge --merge --match-head-commit 에 실제 검토한 전체 ID를 지정한다. MERGED 확인 후 git switch main 및 git pull --ff-only origin main으로 기준 브랜치를 동기화하고 7개 검사를 다시 판정한다.
- 원격이 금지되면 git diff main...feature/cr-001로 로컬 검토 후 승인받아 main에서 git merge --no-ff feature/cr-001을 수행한다. 원격과 동료 승인은 미실행이다. 강제 초기화·이력 삭제·강제 전송을 하지 않는다. 8교시에는 실제 승인된 버전만 태그로 식별한다.
