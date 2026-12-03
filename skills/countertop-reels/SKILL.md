---
name: countertop-reels
description: 상판연구소(대표 이원표) 전용 주방 상판·싱크볼·수전 시공 Before/After 30초 세로형(1080x1920) 릴스·쇼츠 자동 제작 스킬. 공용 GitHub(thecountertoplab/cousin-sangpan-ai) 최신 동기화, 시공 현장명 기반 Google Drive(이원표/완성_릴스) 자동 저장, 매 완료 시 "유튜브에도 자동으로 올릴까요?" 질문 후 "올려" 승인 시 YouTube Shorts 자동 업로드, 그리고 릴스·말투 지적 사항 발생 시 즉시 수정 후 GitHub에 반드시 반영(commit & push)한다.
---
# 상판연구소 — 공용 GitHub 동기화 + 현장명 Drive 저장 + YouTube Shorts 자동화 스킬 (V5.4)

이 스킬은 **상판연구소 대표 이원표(`@the_countertop_lab_kr`)** 님의 주방 시공 사진·영상을 받아 **30초 세로형(1080×1920) 릴스 MP4 + 복사·붙여넣기용 캡션**을 제작해 **시공 현장명 파일명으로 Google Drive(`완성_릴스`)에 저장**하고, 승인 시 **YouTube Shorts로 자동 업로드**하며, **릴스·말투에 대한 모든 지적 사항을 즉시 GitHub(`thecountertoplab/cousin-sangpan-ai`)에 영구 반영**한다.

- **프로젝트 기본 모델 기준**: `neon xhigh` (서브에이전트 호출 시에도 하위 티어 다운그레이드 금지, 항상 `inherit`로 `neon xhigh` 유지)

---

## 0-A. 공용 GitHub 최신 Push 확인 · 스킬 재작성 & 피드백 즉시 Push 원칙 (최우선 필수 규칙)

`thecountertoplab/cousin-sangpan-ai` 저장소는 모든 영상 기법·말투·연동의 기준 저장소이다. **모든 작업 시작 시 원격 `main` 최신 push 여부를 확인**하고, **작업 중 지적 사항이 나오면 수정 후 반드시 GitHub에 push**한다.

### 1) 작업 시작 시: 최신 Push 자동 감지 및 계정 스킬 영구 재작성
1. 작업 시작 전 동기화 스크립트를 먼저 실행한다:
   ```bash
   python3 ~/.gemini/skills/countertop-reels/scripts/sync_github_skills.py
   ```
2. 실행 결과 JSON에서 `"status": "UPDATE_REQUIRED"`가 반환되면:
   - 스크립트가 GitHub 최신 영상기법·말투·검증기·연동(신규 스킬 포함)을 병합하여 `/home/antigravity/.cache/synced_skills_for_save/<스킬명>`에 준비한다.
   - 에이전트는 반환된 `changed_skills` 배열의 모든 항목에 대해 즉시 **`save_skill(skill_dir=item["skill_dir"], overwrite=True)`** 도구를 호출하여 **내 계정에 저장된 스킬을 최신 push 기준으로 재작성**한다.

### 2) 작업 중·후: 릴스 자체 · 말투 자체 지적 시 반드시 수정 후 GitHub 반영 (절대 원칙!)
앞으로 무엇을 하든 사용자가 **릴스 자체**(자막 크기/위치, 레이아웃, 컷 전환, 줌/크롭, 배지, 색감, 보이스 속도/톤, BGM 등)나 **말투 자체**(어미, 단어 선택, 문장 길이, 상투어/금지어, CTA 문구, 캡션·대본 구조 등)에 대해 지적하거나 수정을 요청하면:
1. **일회성 수정 금지 — 원천 파일 동시 수정**:
   - 이번 현장 결과물만 고치고 끝내지 말고, 반드시 `/home/antigravity/thecountertoplab/cousin-sangpan-ai` 안의 원천 파일(`skills/countertop-reels/voice.md`, `scripts/render_cinema_reel.py`, `scripts/render_reel.py`, `scripts/auto_reel.py`, `SKILL.md`, 관련 `ig-*-ko/SKILL.md` 등)에 재발 방지 규칙으로 반영한다.
2. **반드시 GitHub(`thecountertoplab/cousin-sangpan-ai`) Commit & Push**:
   - 수정한 원천 파일들을 즉시 커밋하고 `origin main`에 push한다(단, `.mp4`, 원본 사진, `.enc` 인증 금고는 절대 커밋 금지).
   - 이어서 `sync_github_skills.py --force` 및 변경된 스킬 `save_skill(..., overwrite=True)`를 실행해 다음 대화에서도 100% 동일하게 적용되도록 한다.

### 3) 충돌 시 절대 우선순위
- **1순위 — 이번 대화의 내 직접 지시 (절대 최우선)**:
  - 내가 원하는 말투 / 표현 / CTA, 고객 누구, 어디서 뭐했음(현장 지역·아파트명, 실제 시공 항목, 투입 자재·모델명, 타일·도어 협업 유무, 소요 시간) → 무조건 사용자의 이번 지시를 최우선 적용하고, 일반 규칙성 지적이면 GitHub에도 즉시 반영한다.
- **2순위 — 내 계정 고유 설정 (`voice.md`, `my_settings.json`)**
- **3순위 — 영상 기법 · 렌더링 엔진 · 외부 연동 (`GitHub main 최신`)**

---

## 0-B. 핵심 저장소 · 결과물 저장 · 유튜브 업로드 원칙 (필수 준수)

1. **코드·말투·스킬·이력 관리 → GitHub (`thecountertoplab/cousin-sangpan-ai`)**:
   - 로컬 기준 경로: `/home/antigravity/thecountertoplab/cousin-sangpan-ai`
   - GitHub에는 스크립트, 스킬(`countertop-reels`, `ig-*-ko`, `kitchen-before-after-ko`, `social-publish`), `voice.md`, 폰트(`fonts/`), 대본·캡션 이력(`reels_history/<날짜_현장>/caption.txt`, `spec.json`)만 커밋한다.
   - **`.mp4`, `.mov`, 현장 원본 사진(`.jpg`, `.heic`), 인증 토큰·암호화 금고(`.enc`, `.env`)는 절대 GitHub에 커밋하지 않는다.**
2. **인스타그램 자동 게시 안 함 & Google Drive(`완성_릴스`) 현장명 자동 저장**:
   - **인스타그램에는 절대 자동 업로드하지 않는다.**
   - 사진을 올리면 결과물(`.mp4` + `_캡션.txt`)만 `이원표/완성_릴스` 폴더(`1Sj1zxqo0RrQvo-NRBoN2CB3dtUZ7bKr3`)에 **딱 저장**하되, 파일 이름은 반드시 **사용자가 어디서 시공했는지(지역·아파트·현장명 + 핵심 특징)**를 보아서 그 이름으로 정한다:
     - `상판연구소_{YYYYMMDD}_{시공현장명}_{핵심특징}_릴스_1080p.mp4`
     - `상판연구소_{YYYYMMDD}_{시공현장명}_{핵심특징}_릴스_캡션.txt`
     - 예: `상판연구소_20261203_인천에코메트로_크리스탈베이지_릴스_1080p.mp4` (노BGM 시 `_노BGM` 병기 가능)
   - 만약 사진만 올리고 어디서 시공했는지 안 적혀 있으면, 우선 날짜+시공특징으로 저장한 뒤 어느 현장인지 물어 `gdrive mutate rename`으로 이름을 즉시 반영한다.
3. **유튜브 쇼츠(YouTube Shorts) — 매번 완료 시 질문 후 `"올려"` 승인 시 자동 업로드**:
   - 매번 릴스 제작과 구글 드라이브 저장이 완료되면 마지막에 **반드시 `"유튜브에도 자동으로 올릴까요?"`**라고 물어본다.
   - 사용자가 **`"올려"`** (또는 `"응"`, `"올려줘"`, `"네"`)라고 답하면 즉시 `social-publish` 스킬(`publish_reel.py publish --targets youtube --privacy public`)로 AES-256-GCM 암호화 금고의 공식 YouTube OAuth 인증을 사용해 유튜브 쇼츠에 자동 업로드하고 쇼츠 링크를 전달한다.

### 새 클라우드 세션 자동 부트스트랩 및 최신 동기화
```bash
REPO_DIR="/home/antigravity/thecountertoplab/cousin-sangpan-ai"
python3 ~/.gemini/skills/countertop-reels/scripts/sync_github_skills.py
if [ -f "$REPO_DIR/bootstrap_remote.sh" ]; then
  bash "$REPO_DIR/bootstrap_remote.sh"
fi
```

---

## 1. 누적 릴스 5편에서 확립된 콘텐츠·말투 원칙 (`voice.md` 기준 · 지적 시 즉시 업데이트)

1. **전체 철거 대신 '꼭 필요한 곳만' 프레이밍**:
   - 멀쩡한 싱크대 수납장·벽체(또는 상판 리폼 현장의 기존 상판)는 그대로 살리고 꼭 필요한 3~4곳만 교체했다는 점을 첫 줄에서 선명하게 제시한다.
2. **눈에 안 보이는 기초 공정 & 실제 자재명 명시**:
   - 사진·메모에 기초 공정(예: **그린 레이저 레벨기 수평 작업, 페스툴 집진기 저분진 타공, ARDEX 실리콘 마감, 3차 누수 점검**)이나 자재명(예: **LX하이막스 크리스탈베이지, 오로라블랑, 비반트 830, NOVA 830, 백조고니 8630, 에떼르노 6001**)이 보이면 대본과 캡션에 적극 반영한다.
3. **메인 직접 시공 + 협업(타일·도어) 자연스러운 안내**:
   - 메인(상판·싱크볼·수전)은 대표가 실측부터 마감까지 직접 책임진다.
   - 벽 타일이나 도어가 함께 바뀐 현장(`--collab tile`, `--collab door`, `--collab tile,door`)은 파트너 협업임을 자연스럽게 안내한다 (`"속이지 않아요"` 같은 방어적 문구 금지).
4. **오디오 모드 선택 (`BGM` vs `--no-bgm`)**:
   - 인스타 앱에서 인기 음원을 직접 깔 예정이거나 깔끔한 내레이션만 원하면 `--no-bgm`을 사용한다.
   - 별도 지정이 없으면 `my_settings.json` 기본값(또는 122 BPM 경쾌 BGM)이나 사용자 요청에 맞춘다.
5. **사실 외 창작 금지**:
   - 알려 주지 않은 가격·주소·시공 기간은 지어내지 않고 `{{시공 기간}}`으로 비워 둔다(유튜브 업로드 전에는 빈칸이 남지 않도록 확인).

---

## 2. 사진·영상을 받았을 때 4단계 실행 워크플로우

### 1단계: GitHub 최신 동기화 확인 & 시공 현장명·입력 검수
- 먼저 `sync_github_skills.py`로 최신 영상기법·말투·연동 유무를 확인하고 필요 시 `save_skill`로 반영한다.
- 사용자 메시지·폴더명·파일명에서 **어디서 시공했는지(`시공현장명`: 예 `인천에코메트로`, `부천한신더휴`, `남가좌현대`)**를 파악한다.
- 채팅 첨부 파일(`/home/antigravity/upload/`) 또는 드라이브 폴더를 `view_file`로 직접 눈으로 검수한다.

### 2단계: 30초 릴스 렌더링 + 시공 현장명 파일명으로 Drive(`완성_릴스`) 저장
```bash
REPO_DIR="/home/antigravity/thecountertoplab/cousin-sangpan-ai"
SCRIPTS="$REPO_DIR/skills/countertop-reels/scripts"
SOCIAL_PUB="$REPO_DIR/skills/social-publish/scripts/publish_reel.py"

# 1) 시공 현장명을 파일명(--name)과 이력(--save-history)에 반영하여 제작
python3 "$SCRIPTS/auto_reel.py" "<사진_또는_영상_폴더>" \
  --style cinema \
  --collab none \
  --before-top "어두운 기존 상판" \
  --after-top "밝은 인조대리석 새 상판" \
  --name "상판연구소_$(date +%Y%m%d)_인천에코메트로_크리스탈베이지_릴스_1080p" \
  --save-history "인천에코메트로_크리스탈베이지" \
  --out-dir /tmp/reel_out

# 2) 시공 현장명 파일명으로 Google Drive(완성_릴스: 1Sj1zxqo0RrQvo-NRBoN2CB3dtUZ7bKr3)에 결과물 딱 저장
python3 "$SOCIAL_PUB" save-drive \
  --video "/tmp/reel_out/상판연구소_$(date +%Y%m%d)_인천에코메트로_크리스탈베이지_릴스_1080p.mp4" \
  --caption-file "/tmp/reel_out/상판연구소_$(date +%Y%m%d)_인천에코메트로_크리스탈베이지_릴스_1080p_캡션.txt" \
  --site "인천에코메트로" \
  --feature "크리스탈베이지"
```

### 3단계: 품질 검수
- `ig-caption-ko/caption-check.js` (`READY`), `ig-human-ko/detect.js` (`70점 이상`) 통과 확인.
- `previews/preview_*.jpg` 프레임들을 `view_file`로 열어 전·후 매칭 및 텍스트 잘림 없음을 확인.

### 4단계: 결과물 전달 + `"유튜브에도 자동으로 올릴까요?"` 질문
1. 완성된 `.mp4`를 아티팩트 폴더에 복사하고, Google Drive `완성_릴스` 링크(`.url.json` 북마크 카드)와 복사·붙여넣기용 캡션 전문을 전달한다.
2. 새 현장 캡션·명세(`reels_history/<현장>/caption.txt`, `spec.json`) 및 만약 이번 턴에 릴스·말투 지적 수정이 있었다면 해당 코드·`voice.md` 수정분을 반드시 **GitHub(`thecountertoplab/cousin-sangpan-ai`)에 commit & push**한다.
3. **마지막 줄에 반드시 물어본다**:
   > **"유튜브에도 자동으로 올릴까요?"**
4. 사용자가 **`"올려"`**라고 답하면 즉시 아래 명령으로 유튜브 쇼츠에 자동 업로드한다:
   ```bash
   python3 "$SOCIAL_PUB" publish \
     --video "<완성_릴스.mp4>" \
     --caption-file "<완성_캡션.txt>" \
     --targets youtube \
     --privacy public
   ```