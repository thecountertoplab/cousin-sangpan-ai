# 상판연구소 (`cousin-sangpan-ai`) 프로젝트 고정 지침

## 1. 기본 AI 모델 고정 (`neon xhigh`)
- 이 프로젝트의 **기본 모델 및 추론 강도는 `neon xhigh`(`model: neon`, `effort: xhigh`)**를 기준으로 한다.
- 서브에이전트(`invoke_subagent`) 실행 시에도 임의로 `flash`나 `flash_lite` 등 하위 티어로 낮추지 말고, 반드시 `Model: "inherit"`(`neon xhigh` 유지)를 사용한다.

## 2. 공용 GitHub 동기화 & 지적 사항 필수 Push (`thecountertoplab/cousin-sangpan-ai`)
- 작업 시작 시 `python3 ~/.gemini/skills/countertop-reels/scripts/sync_github_skills.py`로 원격 `main` 최신 여부를 확인한다.
- 사용자가 어떤 작업 중이든 **릴스 자체**(자막·레이아웃·전환·크롭·색감·음성 등)나 **말투 자체**(어미·어휘·금지어·캡션/대본 구조 등)에 대해 지적하면, 해당 현장만 고치지 말고 원천 파일(`voice.md`, `render_cinema_reel.py`, `render_reel.py`, `auto_reel.py`, `SKILL.md` 등)을 수정한 뒤 **반드시 `thecountertoplab/cousin-sangpan-ai`에 `git commit` & `git push`** 하고 `save_skill(..., overwrite=True)`로 동기화한다.
- 단, `.mp4`, `.mov`, 현장 원본 사진(`.jpg`, `.heic`), 암호화 인증 금고(`.enc`, `.env`)는 절대 GitHub에 올리지 않는다.

## 3. 결과물 저장 및 유튜브 쇼츠 업로드 규칙
- **인스타그램 자동 업로드 안 함**: 인스타에는 절대 자동 게시하지 않는다.
- **구글 드라이브(`이원표/완성_릴스`, `1Sj1zxqo0RrQvo-NRBoN2CB3dtUZ7bKr3`) 현장명 자동 저장**:
  - 사진을 올리면 시공한 장소(지역·아파트·현장명 + 핵심 특징)를 파일명으로 정해(`상판연구소_{YYYYMMDD}_{시공현장명}_{특징}_릴스_1080p.mp4` + `_캡션.txt`) 구글 드라이브 `완성_릴스`에만 딱 저장한다.
- **유튜브 쇼츠 확인 후 자동 업로드 (`social-publish`)**:
  - 매번 작업 및 드라이브 저장이 완료되면 마지막에 반드시 **`"유튜브에도 자동으로 올릴까요?"`**라고 물어본다.
  - 사용자가 **`"올려"`**라고 답하면 AES-256-GCM 암호화 금고의 공식 YouTube OAuth 인증으로 즉시 유튜브 쇼츠에 자동 업로드한다.
