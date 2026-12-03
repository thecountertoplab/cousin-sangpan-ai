# cousin-sangpan-ai — 상판연구소 30초 릴스·쇼츠 자동화 & 인스타 한국어 스킬 공용 저장소

**상판연구소(`@the_countertop_lab_kr`, 대표 이원표)** 전용 30초 세로형(`1080×1920`) 시공 Before/After 릴스 자동 제작 엔진(`countertop-reels`), 한국어 인스타그램 스킬 13종(`ig-*-ko`), 주방 시공 워크플로우(`kitchen-before-after-ko`), 공식 API 암호화 배포 스킬(`social-publish`)을 함께 관리하는 공용 저장소입니다.

---

## 1. 공용 GitHub 동기화 & 우선순위 병합 원칙

이 저장소(`thecountertoplab/cousin-sangpan-ai`)는 공용으로 함께 사용하며, 작업 시작 시 `skills/countertop-reels/scripts/sync_github_skills.py`가 `main` 브랜치의 최신 push 여부를 자동으로 확인합니다.

- **더 최신 Push가 있을 때 자동 스킬 재작성**:
  - 원격 `main`에 로컬(`SYNC_STATE.json`)보다 최신 커밋이 있으면, 최신 코드를 내려받아 병합한 뒤 Antigravity의 `save_skill(..., overwrite=True)`로 계정 스킬을 재작성합니다.
- **릴스 자체 · 말투 자체 지적 시 즉시 수정 & GitHub 필수 반영 원칙**:
  - 어떤 작업 중이든 **릴스 자체**(자막·레이아웃·전환·크롭·음성 등)나 **말투 자체**(어미·어휘·금지어·캡션/대본 톤 등)에 대한 지적이 있으면, 해당 원천 파일(`voice.md`, `render_cinema_reel.py`, `render_reel.py`, `auto_reel.py`, `SKILL.md` 등)을 즉시 수정하고 **반드시 `thecountertoplab/cousin-sangpan-ai`에 commit & push** + `save_skill` 동기화합니다.
- **절대 우선순위 (충돌 시 기준)**:
  1. **내 직접 지시 (1순위 · 최우선)**: 이번 대화에서 지시한 **내가 원하는 말투, 고객이 누구인지, 어디서 무엇을 시공했는지(지역·아파트·자재·협업·기간·서비스)**는 어떤 기본값보다 우선합니다.
  2. **내 계정 고유 설정 (2순위 · 항상 보존)**: `skills/countertop-reels/voice.md`, `skills/countertop-reels/my_settings.json` (단, 피드백으로 GitHub에 새로 push된 경우 최신 push본 적용).
  3. **GitHub 최신 기술·연동 (3순위 · 자동 최신화)**: 새로운 영상 기법(`render_cinema_reel.py`, `render_reel.py`, `auto_reel.py`), 검증 스크립트(`*.js`), 외부 연동(`social-publish`)은 항상 GitHub `main`의 최신 push를 따릅니다.

---

## 2. 저장소 · 미디어 분리 및 배포 원칙

| 구분 | 저장 위치 | 동작 원칙 |
| --- | --- | --- |
| **코드 · 말투 · 스킬 · 캡션 이력** | **GitHub (`thecountertoplab/cousin-sangpan-ai`)** | 스크립트, `voice.md`, `SKILL.md` 16종, `fonts/`, `reels_history/<현장>/caption.txt`, `spec.json` (지적 수정 시 즉시 push) |
| **완성 결과물 자동 저장** | **Google Drive (`이원표/완성_릴스`)** | 사진 업로드 시 시공 현장명 파일명(`상판연구소_날짜_현장명_특징_릴스_1080p.mp4` + `_캡션.txt`)으로 결과물만 딱 저장 (인스타그램 자동 업로드는 하지 않음) |
| **유튜브 쇼츠 자동 업로드** | **YouTube Shorts (`social-publish`)** | 매번 완료 시 `"유튜브에도 자동으로 올릴까요?"` 질문 → `"올려"` 승인 시 AES-256-GCM 암호화 금고 OAuth로 자동 업로드 |

> `.gitignore`에 의해 `.mp4`, `.mov`, `.jpg`, `.heic`, 인증 파일(`.env`, `.enc`, `*secret*`)은 GitHub에 절대 올라가지 않으며, 반대로 Google Drive(`이원표` 폴더)에는 코딩 파일을 두지 않고 실제 영상·사진·캡션 결과물만 보관합니다.

---

## 3. 디렉터리 구조

```text
cousin-sangpan-ai/
├── bootstrap_remote.sh              # 클라우드 VM 자동 환경 준비 + GitHub 최신 동기화
├── install.sh / install.bat         # PC 원클릭 스킬 설치 (기존 내 말투·설정 보존)
├── make_reel.sh / make_reel.bat     # 터미널·드래그앤드롭 간편 실행기
├── requirements.txt                 # Python 패키지 목록
├── fonts/                           # Pretendard (Medium/SemiBold/Bold/ExtraBold) OTF
├── reels_history/                   # 현장별 캡션·장면 명세 아카이브 (영상 제외)
└── skills/
    ├── countertop-reels/            # 상판연구소 30초 릴스 렌더링·배포·동기화 메인 스킬
    │   ├── SKILL.md
    │   ├── voice.md                 # [개인 설정 보존] 내 말투·타깃 고객·금지 표현
    │   ├── my_settings.json         # [개인 설정 보존] 내 브랜드·드라이브 폴더·기본 옵션
    │   ├── scripts/
    │   │   ├── sync_github_skills.py
    │   │   ├── auto_reel.py
    │   │   ├── render_cinema_reel.py
    │   │   ├── render_reel.py
    │   │   ├── fetch_drive_media.py
    │   │   ├── upload_drive.py
    │   │   ├── instagram_reels.py
    │   │   ├── youtube_shorts.py
    │   │   └── publish_reel.py
    │   └── reels_history/
    ├── ig-audit-ko/                 # 인스타 계정 성과 분석
    ├── ig-caption-ko/               # 인스타 캡션 작성 + caption-check.js
    ├── ig-carousel-ko/              # 인스타 캐러셀 기획·문구
    ├── ig-comment-ko/               # 소통 댓글 작성
    ├── ig-dm-ko/                    # 전환형 DM 시퀀스
    ├── ig-human-ko/                 # AI 말투 제거 + detect.js / humanize.js
    ├── ig-plan-ko/                  # 주간 콘텐츠 계획
    ├── ig-profile-ko/               # 인스타 프로필 100점 채점표
    ├── ig-reel-ko/                  # 26종 훅 채점(hook-score.js) + 초 단위 대본(reel-beats.js)
    ├── ig-reply-ko/                 # 댓글 우선순위 답글
    ├── ig-repurpose-ko/             # 긴 콘텐츠 → 릴스·캐러셀 변환
    ├── ig-story-ko/                 # 인스타 스토리 시퀀스
    ├── ig-viral-ko/                 # 바이럴 릴스 스와이프 조사(swipe.js)
    ├── kitchen-before-after-ko/     # 주방 비포/애프터 기본 워크플로우
    └── social-publish/              # AES-256-GCM 공식 API 유튜브·인스타 업로더
```
