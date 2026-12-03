---
name: social-publish
description: 완성된 릴스·쇼츠 MP4 영상과 캡션을 AES-256-GCM 암호화 금고에 저장된 공식 API 인증(YouTube Data API v3 + Meta Instagram Graph API)을 사용해 유튜브 쇼츠와 인스타그램 릴스에 안전하게 자동 업로드하는 스킬. "유튜브 올려줘", "인스타 올려줘", "올려줘", "유튜브 연동", "인스타 자동 업로드 설정", "연동 상태 확인해줘" 요청 시 사용한다.
---
# 유튜브 쇼츠 · 인스타그램 릴스 암호화 자동 업로드 스킬 (`social-publish`)

완성된 세로형 릴스·쇼츠 MP4(`1080x1920`)와 캡션을 **구글·메타 공식 API**로 **유튜브 쇼츠(YouTube Shorts)** 및 **인스타그램 릴스(Instagram Reels)**에 안전하게 게시합니다.

---

## 1. 절대 지켜야 할 보안 · 안전 원칙

1. **선(先) 검수 · 후(後) 업로드 원칙 (무단 즉시 게시 금지)**:
   - 릴스를 방금 제작한 직후에는 **절대 묻지 않고 바로 업로드하지 않는다.**
   - 반드시 완성된 MP4 영상과 캡션을 사용자에게 먼저 보여주고, **`{{시공 기간}}` 같은 미완성 빈칸이 없는지 확인**한 뒤, 사용자가 **`"올려줘"` / `"유튜브랑 인스타 올려줘"` / `"유튜브만 올려줘"`**처럼 승인했을 때만 `publish` 명령을 실행한다.
   - 코드 차원에서도 `{{...}}` 빈칸이 남아 있으면 업로드가 자동 차단된다.
2. **비밀번호 · 인증키 채팅창 평문 입력 유도 금지 & AES-256-GCM 이중 암호화**:
   - 절대 사용자에게 비밀번호, 토큰, 클라이언트 시크릿을 채팅 메시지로 치라고 요구하지 않는다.
   - 새 시크릿 입력이 필요할 때는 반드시 `<credential-card kind="raw_secret" ...></credential-card>` 보안 입력 카드를 단독 줄에 출력해 안전하게 환경변수로 주입받는다.
   - 모든 토큰은 `REELS_VAULT_KEY`(PBKDF2-HMAC-SHA256 600,000회 + AES-256-GCM)로 암호화되어 `.vault/social_credentials.enc`(`0600` 권한) 및 비공개 구글 드라이브(`.reels_vault_encrypted/social_credentials.enc`)에 백업된다(절대 `share --type anyone` 금지).
   - `status` 등 어떤 출력에서도 원본 토큰·시크릿 문자열을 절대 화면에 출력하지 않는다.

---

## 2. 새 대화창(모바일 Antigravity Remote 등) 자동 준비

새 가상머신에서도 이 스킬에 번들된 스크립트 5종을 꺼내 바로 실행할 수 있다.

1. 로컬에 `/home/antigravity/kitchen-reels-project/publisher/publish_reel.py`가 없으면 `get_skill_resources`로 아래 5개 파일을 `/tmp/social_publish/scripts/`에 내려받는다:
   - `scripts/vault.py`
   - `scripts/caption_formatter.py`
   - `scripts/youtube_uploader.py`
   - `scripts/instagram_uploader.py`
   - `scripts/publish_reel.py`
2. 필수 패키지(`requests`, `cryptography`) 확인:
   ```bash
   python3 -c "import requests, cryptography" 2>/dev/null || pip install -q requests cryptography
   ```
3. `publish_reel.py`는 로컬 금고가 없을 때 자동으로 `gdrive readonly`를 통해 구글 드라이브의 암호화된 `social_credentials.enc`를 내려받고 `REELS_VAULT_KEY`로 메모리상에서만 복호화한다.

---

## 3. 상황별 실행 명령어

(`PUB_SCRIPT`는 `/home/antigravity/kitchen-reels-project/publisher/publish_reel.py` 또는 내려받은 `scripts/publish_reel.py`)

### A. 연동 상태 점검 (`status`)
```bash
python3 "$PUB_SCRIPT" status
```

### B. 최초 1회 연동 또는 토큰 갱신 (`setup` / `yt-finish-auth`)
사용자가 `<credential-card>`에 키를 저장한 뒤 실행:
```bash
# 환경변수(REELS_VAULT_KEY, YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, IG_ACCESS_TOKEN, IG_APP_ID, IG_APP_SECRET)를 읽어 암호화 금고 저장 + 드라이브 백업
python3 "$PUB_SCRIPT" setup
```
- 유튜브 `refresh_token`이 아직 없으면 `setup` 결과의 `next_steps`에 **구글 공식 1회 승인 URL**이 출력된다.
- 사용자에게 해당 링크를 클릭해 채널 승인 후, 주소창에 뜬 `http://localhost:8080/?code=...` 주소(또는 코드)를 알려달라고 안내한 뒤 아래 명령으로 마무리한다:
```bash
python3 "$PUB_SCRIPT" yt-finish-auth --code "<승인_후_URL_또는_코드>"
```

### C. 업로드 직전 사전 점검 (`dry-run`)
```bash
python3 "$PUB_SCRIPT" dry-run \
  --video "<완성_릴스.mp4>" \
  --caption-file "<완성_캡션.txt>" \
  --privacy public
```
- 영상 해상도(`1080x1920`), 길이, 코덱, `{{시공 기간}}` 빈칸 여부, 자동 변환된 유튜브 쇼츠 제목(`#Shorts` 포함, 100자 이내) 및 인스타 캡션을 검증한다.

### D. 사용자 승인("올려줘") 후 실제 업로드 (`publish`)
```bash
# 유튜브 쇼츠 + 인스타그램 릴스 동시 전체공개 업로드
python3 "$PUB_SCRIPT" publish \
  --video "<완성_릴스.mp4>" \
  --caption-file "<완성_캡션.txt>" \
  --targets both \
  --privacy public
```
- 유튜브만 올릴 때: `--targets youtube`
- 인스타만 올릴 때: `--targets instagram`
- 유튜브 비공개/일부공개 테스트 시: `--privacy unlisted` 또는 `--privacy private`
- 업로드가 완료되면 반환된 **유튜브 쇼츠 링크(`shorts_url`)**와 **인스타그램 릴스 링크(`permalink`)**를 사용자에게 깔끔하게 전달한다.

---

## 4. 필요한 보안 환경변수 목록 (`<credential-card kind="raw_secret">`)

- `REELS_VAULT_KEY`: 암호화 금고 마스터 비밀번호 (사용자 지정 8자 이상 암호문구 — 필수)
- 유튜브 공식 연동 (YouTube Data API v3, 데스크톱 OAuth 클라이언트):
  - `YOUTUBE_CLIENT_ID`: Google Cloud OAuth 클라이언트 ID
  - `YOUTUBE_CLIENT_SECRET`: Google Cloud OAuth 클라이언트 보안 비밀번호
- 인스타그램 공식 연동 (Meta Graph API — 프로페셔널 계정 + Facebook 페이지 연결 권장):
  - `IG_ACCESS_TOKEN`: Meta Graph API 액세스 토큰 (`EAA...` 권장 — 로컬 MP4 직접 전송 지원)
  - `IG_APP_ID`: (권장) Meta 앱 ID — 입력 시 단기 토큰을 **무기한 영구 페이지 토큰**으로 자동 승격
  - `IG_APP_SECRET`: (권장) Meta 앱 시크릿 코드 — 무기한 토큰 자동 승격용