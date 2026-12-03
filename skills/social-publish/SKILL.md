---
name: social-publish
description: 완성된 릴스·쇼츠 MP4 영상과 캡션을 시공 현장명 파일명으로 구글 드라이브(완성_릴스)에 저장하고, 사용자가 "올려"라고 승인하면 AES-256-GCM 암호화 금고에 저장된 공식 YouTube Data API v3 인증으로 유튜브 쇼츠(YouTube Shorts)에 자동 업로드하는 스킬. "올려", "유튜브 올려줘", "유튜브 연동", "연동 상태 확인해줘" 요청 시 사용한다. (인스타그램 자동 업로드는 하지 않음)
---
# 구글 드라이브 현장명 저장 & 유튜브 쇼츠 암호화 자동 업로드 스킬 (`social-publish`)

완성된 세로형 릴스·쇼츠 MP4(`1080x1920`)와 캡션을 **시공 현장명 파일명으로 구글 드라이브(`완성_릴스`)에 저장**하고, 사용자가 승인하면 **구글 공식 YouTube Data API v3**로 **유튜브 쇼츠(YouTube Shorts)**에 안전하게 자동 게시합니다.

---

## 1. 절대 지켜야 할 운영 · 보안 원칙

1. **인스타그램 자동 게시 안 함**:
   - 인스타그램에는 절대 자동 업로드하지 않는다. 인스타용 결과물은 구글 드라이브(`완성_릴스`, 폴더 ID: `1Sj1zxqo0RrQvo-NRBoN2CB3dtUZ7bKr3`)에 **시공 현장명이 들어간 파일명**으로 깔끔하게 저장만 해 둔다.
2. **매번 완료 시 `"유튜브에도 자동으로 올릴까요?"` 질문 필수 → `"올려"` 승인 후 업로드**:
   - 릴스 제작 및 구글 드라이브 저장을 마친 직후에는 **절대 묻지 않고 바로 유튜브에 올리지 않는다.**
   - 반드시 마지막에 **`"유튜브에도 자동으로 올릴까요?"`**라고 묻고, 사용자가 **`"올려"` / `"응"` / `"올려줘"` / `"네"`**라고 답했을 때만 `publish --targets youtube` 명령을 실행한다.
   - 캡션에 `{{시공 기간}}` 같은 미완성 빈칸이 남아 있으면 업로드 전에 먼저 채우거나 자연스럽게 다듬어 빈칸 채로 올라가지 않게 한다(코드에서도 `{{...}}` 빈칸 자동 차단).
3. **비밀키 평문 입력 금지 & AES-256-GCM 이중 암호화**:
   - 절대 사용자에게 비밀번호·시크릿을 채팅창에 치라고 하지 않으며, `<credential-card kind="raw_secret" ...></credential-card>` 보안 카드로만 입력받는다.
   - 유튜브 OAuth 토큰은 `REELS_VAULT_KEY` 기반 `AES-256-GCM`(PBKDF2 600,000회)으로 암호화되어 로컬 `.vault/social_credentials.enc` 및 비공개 구글 드라이브(`.reels_vault_encrypted/social_credentials.enc`)에 자동 백업·복원된다(절대 외부 공개 공유 금지).

---

## 2. 새 대화창(모바일 Antigravity Remote 등) 자동 준비

1. 로컬에 `/home/antigravity/kitchen-reels-project/publisher/publish_reel.py`가 없으면 `get_skill_resources`로 아래 파일들을 `/tmp/social_publish/scripts/`에 내려받는다:
   - `scripts/vault.py`
   - `scripts/caption_formatter.py`
   - `scripts/youtube_uploader.py`
   - `scripts/instagram_uploader.py`
   - `scripts/publish_reel.py`
2. 필수 패키지 확인:
   ```bash
   python3 -c "import requests, cryptography" 2>/dev/null || pip install -q requests cryptography
   ```

---

## 3. 상황별 실행 명령어

(`PUB_SCRIPT`는 `/home/antigravity/kitchen-reels-project/publisher/publish_reel.py` 또는 내려받은 `scripts/publish_reel.py`)

### A. 시공 현장명 파일명으로 구글 드라이브(`완성_릴스`) 저장 (`save-drive`)
사용자의 메시지·폴더명·파일명·메모에서 **어디서 시공했는지(지역·아파트·현장명)**와 **핵심 자재/시공 포인트**를 파악해 실행한다:
```bash
python3 "$PUB_SCRIPT" save-drive \
  --video "<완성_릴스.mp4>" \
  --caption-file "<완성_캡션.txt>" \
  --site "인천에코메트로" \
  --feature "크리스탈베이지"
```
- 생성되는 파일명 형식:
  - `상판연구소_{YYYYMMDD}_{시공현장명}_{특징}_릴스_1080p.mp4`
  - `상판연구소_{YYYYMMDD}_{시공현장명}_{특징}_릴스_캡션.txt`
- 만약 사용자가 사진만 올리고 시공 장소를 아직 안 알려줬다면, 우선 저장한 뒤 *"어느 현장(동네/아파트) 시공인가요? 알려주시면 드라이브 파일명에 반영해 둘게요. 유튜브에도 자동으로 올릴까요?"*라고 묻고 답변을 받아 `gdrive mutate rename`으로 파일명을 맞춰 준다.

### B. 사용자가 `"올려"`라고 답했을 때 유튜브 쇼츠 자동 업로드 (`publish`)
```bash
python3 "$PUB_SCRIPT" publish \
  --video "<완성_릴스.mp4>" \
  --caption-file "<완성_캡션.txt>" \
  --targets youtube \
  --privacy public
```
- 업로드 완료 시 반환된 **유튜브 쇼츠 링크(`shorts_url`)**와 제목을 깔끔하게 알려 준다.

### C. 최초 1회 유튜브 OAuth 연동 (`setup` / `yt-finish-auth` / `status`)
```bash
# 연동 상태 점검 (원본 토큰 노출 없음)
python3 "$PUB_SCRIPT" status

# REELS_VAULT_KEY, YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET 암호화 저장 + 1회 승인 URL 발급
python3 "$PUB_SCRIPT" setup

# 사용자가 구글 승인 후 주소창의 http://localhost:8080/?code=... URL(또는 코드)을 전달하면 최종 연동 완료
python3 "$PUB_SCRIPT" yt-finish-auth --code "<승인_후_URL_또는_코드>"
```
