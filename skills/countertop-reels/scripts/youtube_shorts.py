#!/usr/bin/env python3
"""
상판연구소(대표 이원표) 유튜브 쇼츠(YouTube Shorts) 자동 업로더 (YouTube Data API v3 · 크레딧 0원)

특징:
- 1080x1920 세로형 · 60초 이하 MP4 쇼츠 규격 자동 검증
- 기본 공개 상태: private(비공개 초안) — 사촌형이 유튜브 스튜디오에서 1초 확인 후 공개 전환 권장
  (직접 공개 원할 시 --privacy unlisted 또는 --privacy public 지정)
- 1회 OAuth 로그인(--auth-only)으로 리프레시 토큰 저장 후 무인 업로드 가능
- --dry-run 모드로 자격증명 없이 규격·제목·설명·태그 사전 검증 가능
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
DEFAULT_TOKEN_PATH = Path.home() / ".config" / "sangpan-reels" / "youtube_token.json"
DEFAULT_CRED_PATH = Path.home() / ".config" / "sangpan-reels" / "client_secret.json"


def probe_shorts_video(video_path: Path) -> dict:
    if not video_path.is_file():
        raise FileNotFoundError(f"영상 파일을 찾을 수 없습니다: {video_path}")
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size",
            "-show_entries",
            "stream=codec_type,codec_name,width,height",
            "-of",
            "json",
            str(video_path),
        ]
    ).decode("utf-8")
    data = json.loads(raw)
    vstream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not vstream:
        raise RuntimeError("비디오 스트림을 찾을 수 없습니다.")
    w = int(vstream.get("width", 0))
    h = int(vstream.get("height", 0))
    dur = float(data.get("format", {}).get("duration", 0.0))
    size_mb = int(data.get("format", {}).get("size", 0)) / (1024 * 1024)
    return {
        "width": w,
        "height": h,
        "duration": dur,
        "size_mb": size_mb,
        "codec": vstream.get("codec_name", ""),
        "is_vertical": h >= w and w > 0,
        "is_shorts_len": 0.5 <= dur <= 60.5,
    }


def normalize_shorts_meta(title: str, desc: str, tags: list[str]) -> tuple[str, str, list[str]]:
    clean_title = title.strip()
    if "#Shorts" not in clean_title and "#쇼츠" not in clean_title:
        if len(clean_title) <= 91:
            clean_title = f"{clean_title} #Shorts"
    if len(clean_title) > 100:
        clean_title = clean_title[:99].rstrip() + "…"

    clean_desc = desc.strip()
    if "#Shorts" not in clean_desc:
        clean_desc = f"{clean_desc}\n\n#Shorts #주방상판교체 #싱크볼교체 #수전교체 #상판연구소".strip()

    clean_tags = [t.lstrip("#").strip() for t in tags if t.strip()]
    for must in ("Shorts", "주방상판교체", "싱크볼교체", "수전교체", "상판연구소"):
        if must not in clean_tags:
            clean_tags.append(must)
    return clean_title, clean_desc, clean_tags[:15]


def get_youtube_service(cred_path: Path, token_path: Path):
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "YouTube 업로드 패키지가 없습니다. 아래 명령어로 1회 설치해 주세요:\n"
            "  pip install google-api-python-client google-auth-oauthlib google-auth-httplib2"
        ) from exc

    creds = None
    if token_path.is_file():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not cred_path.is_file():
                raise FileNotFoundError(
                    f"Google OAuth 클라이언트 파일이 없습니다: {cred_path}\n"
                    "Google Cloud Console -> API 및 서비스 -> YouTube Data API v3 사용 설정 -> "
                    "OAuth 2.0 클라이언트 ID(데스크톱 앱) JSON 다운로드 후 경로를 --credentials로 지정해 주세요."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(cred_path), SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")
        try:
            os.chmod(token_path, 0o600)
        except OSError:
            pass

    return build("youtube", "v3", credentials=creds)


def upload_short(
    video_path: Path,
    title: str,
    desc: str,
    tags: list[str],
    privacy: str,
    cred_path: Path,
    token_path: Path,
) -> str:
    from googleapiclient.http import MediaFileUpload

    yt = get_youtube_service(cred_path, token_path)
    body = {
        "snippet": {
            "title": title,
            "description": desc,
            "tags": tags,
            "categoryId": "26",  # Howto & Style (인테리어/시공)
            "defaultLanguage": "ko",
            "defaultAudioLanguage": "ko",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True, chunksize=4 * 1024 * 1024)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"  업로드 진행: {int(status.progress() * 100)}%", flush=True)
    vid = resp["id"]
    return f"https://youtube.com/shorts/{vid}"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="상판연구소 유튜브 쇼츠(YouTube Shorts) 자동 업로더")
    p.add_argument("--video", help="업로드할 세로형 MP4 경로")
    p.add_argument("--meta-json", help="auto_reel.py가 생성한 유튜브_쇼츠_메타.json 경로")
    p.add_argument("--title", default="", help="쇼츠 제목 (100자 이내)")
    p.add_argument("--desc", default="", help="쇼츠 설명")
    p.add_argument("--tags", default="", help="쉼표 구분 태그")
    p.add_argument(
        "--privacy",
        choices=("private", "unlisted", "public"),
        default="private",
        help="공개 상태 (기본 private 비공개 초안 — 확인 후 공개 전환 권장)",
    )
    p.add_argument(
        "--credentials",
        default=os.environ.get("YOUTUBE_CLIENT_SECRET", str(DEFAULT_CRED_PATH)),
        help="Google Cloud OAuth client_secret.json 경로",
    )
    p.add_argument(
        "--token",
        default=os.environ.get("YOUTUBE_TOKEN_PATH", str(DEFAULT_TOKEN_PATH)),
        help="저장된 OAuth 리프레시 토큰 JSON 경로",
    )
    p.add_argument("--auth-only", action="store_true", help="업로드 없이 OAuth 최초 1회 로그인 토큰만 발급")
    p.add_argument("--dry-run", action="store_true", help="실제 업로드 없이 쇼츠 규격·메타데이터만 검증")
    args = p.parse_args(argv)

    cred_path = Path(args.credentials).expanduser().resolve()
    token_path = Path(args.token).expanduser().resolve()

    if args.auth_only:
        get_youtube_service(cred_path, token_path)
        print(f"[youtube] OAuth 토큰 저장 완료: {token_path}")
        return 0

    if not args.video:
        p.error("--video 경로가 필요합니다 (토큰만 발급하려면 --auth-only 사용).")

    video_path = Path(args.video).expanduser().resolve()
    info = probe_shorts_video(video_path)
    print(
        f"[youtube] 영상 점검: {info['width']}x{info['height']} ({info['codec']}), "
        f"{info['duration']:.2f}초, {info['size_mb']:.2f} MB"
    )
    if not info["is_vertical"]:
        raise SystemExit("오류: 유튜브 쇼츠는 세로형(9:16, 높이 >= 너비) 영상이어야 합니다.")
    if not info["is_shorts_len"]:
        raise SystemExit(f"오류: 유튜브 쇼츠 길이는 60초 이하여야 합니다 (현재 {info['duration']:.2f}초).")

    meta_title, meta_desc, meta_tags = "", "", []
    if args.meta_json:
        m = json.loads(Path(args.meta_json).read_text(encoding="utf-8"))
        meta_title = m.get("title", "")
        meta_desc = m.get("description", "")
        meta_tags = m.get("tags", [])

    title = args.title or meta_title or "싱크대 안 뜯고 주방 상판·싱크볼·수전 교체 전후"
    desc = args.desc or meta_desc or "상판연구소(대표 이원표) 주방 상판·싱크볼·수전 시공 전후입니다."
    tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else meta_tags
    title, desc, tags = normalize_shorts_meta(title, desc, tags)

    print(f"[youtube] 제목({len(title)}자): {title}")
    print(f"[youtube] 공개설정: {args.privacy} | 태그: {', '.join(tags[:6])}")
    if args.dry_run:
        print("[youtube] DRY-RUN 통과: 유튜브 쇼츠 규격 및 메타데이터 정상 (실제 업로드 안 함)")
        return 0

    url = upload_short(video_path, title, desc, tags, args.privacy, cred_path, token_path)
    print(f"[youtube] 업로드 완료 ({args.privacy}): {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
