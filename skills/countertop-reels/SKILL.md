---
name: countertop-reels
description: 상판연구소(대표 이원표) 전용 주방 상판·싱크볼·수전 시공 Before/After 30초 세로형(1080x1920) 인스타그램 릴스 자동 제작 & 배포 스킬. 공용 GitHub(thecountertoplab/cousin-sangpan-ai)에서 최신 영상기법·새로운 연동·캡션 이력을 자동 동기화해 스킬을 최신 상태로 재작성하되, 내 설정(voice.md, my_settings.json)과 내 지시(원하는 말투·고객·현장 시공내역)를 최우선 적용한다. 완성된 MP4 영상은 오직 Google Drive(이원표/완성_릴스) + Instagram Reels로만 업로드한다.
---
# 상판연구소 — 공용 GitHub 동기화 + Drive & Instagram 전용 30초 릴스 스킬 (V5.3)

이 스킬은 **상판연구소 대표 이원표(`@the_countertop_lab_kr`)** 님의 주방 시공 사진·영상을 받아 **30초 세로형(1080×1920) 릴스 MP4 + 복사·붙여넣기용 인스타 캡션**을 제작하고, 아래 공용 GitHub 동기화·우선순위 원칙과 미디어 분리 원칙을 엄격히 따른다.

---

## 0-A. 공용 GitHub 최신 Push 확인 · 스킬 재작성 & 우선순위 원칙 (최우선 필수 규칙)

`thecountertoplab/cousin-sangpan-ai` 저장소는 공용으로 함께 사용한다. **모든 작업 시작 시 반드시 원격 `main` 브랜치의 최신 push 여부를 확인**하고 아래 규칙을 따른다.

### 1) 최신 Push 자동 감지 및 계정 스킬 영구 재작성
1. 작업 시작 전 동기화 스크립트를 먼저 실행한다:
   ```bash
   python3 ~/.gemini/skills/countertop-reels/scripts/sync_github_skills.py
   ```
2. 실행 결과 JSON에서 `"status": "UPDATE_REQUIRED"`가 반환되면(공용 GitHub `main`에 내 스킬보다 더 최신 push가 존재함):
   - 스크립트가 **내 개인 설정(`voice.md`, `my_settings.json`, `~/.claude/instagram/voice.md`)은 절대 덮어쓰지 않고 보존**한 상태로, **GitHub 최신 영상기법·렌더링 코드·검증기·새로운 연동(신규 스킬 포함)**을 병합하여 `/home/antigravity/.cache/synced_skills_for_save/<스킬명>`에 준비한다.
   - 에이전트는 반환된 `changed_skills` 배열의 모든 항목에 대해 즉시 **`save_skill(skill_dir=item["skill_dir"], overwrite=True)`** 도구를 호출하여 **내 계정에 저장된 스킬을 최신 push 기준으로 재작성**한다.

### 2) 충돌 시 절대 우선순위 (내 지시 · 내 설정 > GitHub 최신 기술)
- **1순위 — 이번 대화의 내 직접 지시 (절대 최우선)**:
  - **내가 원하는 말투 / 표현 / CTA** (특정 어미, 반말·존댓말, 문의 유도 문구 등)
  - **고객 누구** (어떤 고객/주방 유형인지, 고객의 고민·요청사항)
  - **어디서 뭐했음** (현장 지역·아파트명, 실제 시공 항목, 투입 자재·모델명, 타일·도어 협업 유무, 소요 시간, 서비스 내역)
  → GitHub 기본 템플릿이나 예시와 다르더라도 **무조건 사용자의 이번 지시를 그대로 따른다.**
- **2순위 — 내 계정 고유 설정 (`voice.md`, `my_settings.json`)**:
  - 별도 지시가 없는 기본 말투·금지 표현·타깃 고객·브랜드 정보·드라이브 폴더 설정은 공용 GitHub 기본값보다 **내 계정에 보존된 `voice.md`와 `my_settings.json`을 우선**한다.
- **3순위 — 영상 기법 · 렌더링 엔진 · 새로운 연동 (`GitHub main 최신`)**:
  - 3D 패럴랙스/컷편집 기법(`render_cinema_reel.py`, `render_reel.py`, `auto_reel.py`), 자막·전환·오디오 처리, Google Drive / Instagram / YouTube 등 **새로운 외부 연동(`publish_reel.py`, `social-publish` 등)과 검증 도구(`*.js`)는 항상 GitHub 최신 push를 따른다.**

---

## 0-B. 핵심 저장소 · 미디어 분리 원칙 (필수 준수)

1. **프로젝트·코드·이력 관리 → 공용 GitHub (`thecountertoplab/cousin-sangpan-ai`)**:
   - 로컬 기준 경로: `/home/antigravity/thecountertoplab/cousin-sangpan-ai`
   - GitHub에는 **스크립트, 스킬(`countertop-reels`, `ig-*-ko`, `kitchen-before-after-ko`, `social-publish`), 폰트(`fonts/`), 대본·캡션(`reels_history/<날짜_현장>/caption.txt`), 장면 명세(`spec.json`)**만 커밋한다.
   - **`.mp4`, `.mov`, 현장 원본 사진(`.jpg`, `.heic`), 인증 토큰·암호화 금고(`.enc`, `.env`)는 절대 GitHub에 커밋하지 않는다** (`.gitignore`로 차단됨).
2. **완성 영상 배포 → 오직 Google Drive (`완성_릴스`) + Instagram Reels (요청 시 YouTube Shorts)**:
   - **Google Drive**: `이원표` 폴더(`1j7N2k882kLqYzmGzTMmBQpmryAczXK0m`) 하위의 **`완성_릴스`**(`1Sj1zxqo0RrQvo-NRBoN2CB3dtUZ7bKr3`)에 완성 `.mp4` + `_캡션.txt`를 업로드한다 (`upload_drive.py` / `--upload-drive`). `이원표` 드라이브에는 실제 영상·사진만 보관하고 코딩 파일은 두지 않는다.
   - **Instagram Reels**:
     - **기본(모바일 10초 업로드)**: 드라이브 링크에서 스마트폰 저장 → 인스타 앱에서 인기 음원 선택(`--no-bgm` 사용 시) + 캡션 붙여넣기.
     - **공식 API 게시(선택)**: 사용자가 명시적으로 승인(`"올려줘"`)한 경우 공식 Meta Graph API(`instagram_reels.py --publish` 또는 `social-publish`)로 게시한다. 비공식 스크래핑·브라우저 자동화는 절대 쓰지 않는다.

### 새 클라우드 세션 자동 부트스트랩 및 최신 동기화
```bash
REPO_DIR="/home/antigravity/thecountertoplab/cousin-sangpan-ai"
python3 ~/.gemini/skills/countertop-reels/scripts/sync_github_skills.py
if [ -f "$REPO_DIR/bootstrap_remote.sh" ]; then
  bash "$REPO_DIR/bootstrap_remote.sh"
fi
```

---

## 1. 누적 릴스 5편에서 확립된 콘텐츠·말투 원칙 (`voice.md` 기본값 · 사용자 지시 시 지시 우선)

1. **전체 철거 대신 '꼭 필요한 곳만' 프레이밍**:
   - 멀쩡한 싱크대 수납장·벽체(또는 상판 리폼 현장의 기존 상판)는 그대로 살리고 꼭 필요한 3~4곳만 교체했다는 점을 첫 줄에서 선명하게 제시한다.
2. **눈에 안 보이는 기초 공정 & 실제 자재명 명시**:
   - 사진·메모에 기초 공정(예: **그린 레이저 레벨기 수평 작업, 페스툴 집진기 저분진 타공, ARDEX 실리콘 마감, 3차 누수 점검**)이나 자재명(예: **LX하이막스 크리스탈베이지, 오로라블랑, 비반트 830, NOVA 830, 백조고니 8630, 에떼르노 6001**)이 보이면 대본과 캡션에 적극 반영한다.
3. **메인 직접 시공 + 협업(타일·도어) 자연스러운 안내**:
   - 메인(상판·싱크볼·수전)은 대표가 실측부터 마감까지 직접 책임진다.
   - 벽 타일이나 도어가 함께 바뀐 현장(`--collab tile`, `--collab door`, `--collab tile,door`)은 파트너 협업임을 자연스럽게 안내한다 (`"속이지 않아요"` 같은 방어적 문구 금지).
4. **오디오 모드 선택 (`BGM` vs `--no-bgm`)**:
   - 인스타 앱에서 인기 음원을 직접 깔 예정이거나 깔끔한 내레이션만 원하면 `--no-bgm`을 사용한다 (파일명에 `_노BGM` 표기 권장).
   - 별도 지정이 없으면 `my_settings.json` 기본값(또는 122 BPM 경쾌 BGM)이나 사용자 요청에 맞춘다.
5. **사실 외 창작 금지**:
   - 알려 주지 않은 가격·주소·시공 기간은 지어내지 않고 `{{시공 기간}}`으로 비워 둔다.

---

## 2. 사진·영상을 받았을 때 4단계 실행 워크플로우

### 1단계: GitHub 최신 동기화 확인 & 입력 검수 (채팅 업로드 또는 Google Drive 현장 폴더)
- 먼저 `sync_github_skills.py`로 최신 영상기법·연동 유무를 확인하고 필요 시 `save_skill`로 반영한다.
- 채팅 첨부 파일: `/home/antigravity/upload/` 확인 후 `view_file`로 직접 눈으로 검수.
- 드라이브 지정 시: `fetch_drive_media.py` 또는 `auto_reel.py --drive-folder 1j7N2k882kLqYzmGzTMmBQpmryAczXK0m --date today`로 `/tmp/reel_job/`에 수집.

### 2단계: 30초 릴스 렌더링 + GitHub 캡션 이력 저장 + Drive 업로드
```bash
REPO_DIR="/home/antigravity/thecountertoplab/cousin-sangpan-ai"
SCRIPTS="$REPO_DIR/skills/countertop-reels/scripts"

# 원클릭 제작 + 노BGM(인스타 음원용) + 드라이브 완성_릴스 업로드 + GitHub 이력(캡션·명세만) 기록
python3 "$SCRIPTS/auto_reel.py" "<사진_또는_영상_폴더>" \
  --style cinema \
  --no-bgm \
  --collab none \
  --before-top "어두운 기존 상판" \
  --after-top "밝은 인조대리석 새 상판" \
  --name "상판연구소_$(date +%Y%m%d)_현장명_1080p_노BGM" \
  --save-history "현장명" \
  --upload-drive \
  --out-dir /tmp/reel_out
```
- 사용자가 구체적인 말투·고객 사연·현장 내역("어디서 뭐했음")을 지시한 경우에는 `--spec-only`로 `spec.json` 초안을 만든 뒤 **사용자의 지시와 `voice.md` 말투를 1순위로 반영**해 장면별 `tts`/`beats`/`label`과 캡션을 작성하고 `render_cinema_reel.py`로 렌더링한 다음 `publish_reel.py`로 드라이브 + 인스타 검증/배포를 실행한다:
```bash
python3 "$SCRIPTS/publish_reel.py" \
  --video /tmp/reel_out/상판연구소_현장_1080p_노BGM.mp4 \
  --caption /tmp/reel_out/상판연구소_현장_1080p_노BGM_캡션.txt
```

### 3단계: 품질 검수
- `ig-caption-ko/caption-check.js` (`READY`), `ig-human-ko/detect.js` (`70점 이상`), `instagram_reels.py --dry-run` (`1080x1920`, H.264/AAC, 해시태그 5개 이하) 통과 확인.
- `previews/preview_*.jpg` 프레임들을 `view_file`로 열어 전·후 매칭 및 텍스트 잘림 없음을 확인.

### 4단계: 사용자 전달 (모바일 다운로드 + 인스타 업로드 즉시 가능)
1. 완성된 `.mp4`를 아티팩트 폴더에도 복사하고, Google Drive `완성_릴스` 업로드 링크를 `.url.json` 북마크 카드로 함께 제시한다.
2. 채팅창에 **복사·붙여넣기용 인스타 캡션 전문**을 코드 블록으로 출력한다.
3. 필요 시 `reels_history/`에 기록된 새 현장 캡션·명세(`caption.txt`, `spec.json`)만 Git 커밋한다 (**`.mp4` 영상·원본 사진은 절대 Git 추가 금지, Drive에도 코딩 파일 업로드 금지**).