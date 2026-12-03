#!/usr/bin/env python3
"""유튜브 쇼츠(YouTube Data API v3) 공식 OAuth 2.0 인증 및 Resumable 자동 업로더."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import requests

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
YOUTUBE_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
YOUTUBE_CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"

DEFAULT_REDIRECT_URI = "http://localhost:8080"
YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


class YouTubeUploadError(RuntimeError):
    """유튜브 연동 또는 업로드 오류."""


def parse_client_credentials(
    client_id: str | None = None,
    client_secret: str | None = None,
    client_json: str | None = None,
) -> tuple[str, str]:
    """개별 ID/Secret 문자열 또는 Google Cloud에서 받은 JSON 문자열 모두에서 안전하게 추출한다."""
    for candidate in (client_json, client_id, client_secret):
        raw = (candidate or "").strip()
        if raw.startswith("{") and raw.endswith("}"):
            try:
                parsed = json.loads(raw)
                block = parsed.get("installed") or parsed.get("web") or parsed
                cid = (block.get("client_id") or "").strip()
                csec = (block.get("client_secret") or "").strip()
                if cid and csec:
                    return cid, csec
            except Exception:
                pass

    cid = (client_id or "").strip()
    csec = (client_secret or "").strip()
    if not cid or not csec:
        raise YouTubeUploadError(
            "유튜브 OAuth 클라이언트 ID(YOUTUBE_CLIENT_ID)와 클라이언트 보안 비밀번호(YOUTUBE_CLIENT_SECRET)가 필요합니다."
        )
    return cid, csec


def build_youtube_oauth_url(client_id: str, redirect_uri: str = DEFAULT_REDIRECT_URI) -> str:
    params = {
        "client_id": client_id.strip(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(YOUTUBE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def extract_oauth_code(code_or_redirect_url: str) -> str:
    raw = (code_or_redirect_url or "").strip()
    if not raw:
        raise YouTubeUploadError("인증 코드(또는 승인 후 이동된 주소창 URL)가 비어 있습니다.")
    if raw.startswith("http://") or raw.startswith("https://") or "code=" in raw:
        parsed = urlparse(raw if "://" in raw else f"http://localhost/?{raw.lstrip('?')}")
        qs = parse_qs(parsed.query)
        if "error" in qs:
            raise YouTubeUploadError(f"구글 로그인 승인이 취소되었거나 거부되었습니다: {qs['error'][0]}")
        codes = qs.get("code") or []
        if codes and codes[0].strip():
            return codes[0].strip()
    return raw


def exchange_code_for_refresh_token(
    client_id: str,
    client_secret: str,
    code_or_url: str,
    redirect_uri: str = DEFAULT_REDIRECT_URI,
) -> dict[str, Any]:
    code = extract_oauth_code(code_or_url)
    resp = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=25,
    )
    if resp.status_code != 200:
        detail = _safe_err_msg(resp)
        raise YouTubeUploadError(
            f"구글 인증 코드 교환에 실패했습니다 ({resp.status_code}): {detail}\n"
            f"(참고: 인증 코드는 1회용이므로 만료된 경우 새 승인 링크에서 다시 한 번 승인해 주세요.)"
        )

    token_data = resp.json()
    refresh_token = token_data.get("refresh_token")
    access_token = token_data.get("access_token")
    if not refresh_token:
        raise YouTubeUploadError(
            "구글에서 refresh_token이 반환되지 않았습니다. 승인 화면에서 모든 권한 체크박스를 선택했는지 확인해 주세요."
        )

    channel_info = fetch_my_channel_info(access_token) if access_token else {}
    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "channel_id": channel_info.get("channel_id", ""),
        "channel_title": channel_info.get("channel_title", ""),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def refresh_youtube_access_token(yt_creds: dict[str, Any]) -> str:
    client_id = (yt_creds.get("client_id") or "").strip()
    client_secret = (yt_creds.get("client_secret") or "").strip()
    refresh_token = (yt_creds.get("refresh_token") or "").strip()
    if not (client_id and client_secret and refresh_token):
        raise YouTubeUploadError(
            "유튜브 연동 정보가 아직 완성되지 않았습니다. 먼저 1회 구글 채널 연동(setup)을 완료해 주세요."
        )

    resp = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=25,
    )
    if resp.status_code != 200:
        detail = _safe_err_msg(resp)
        raise YouTubeUploadError(
            f"유튜브 액세스 토큰 갱신 실패 ({resp.status_code}): {detail}\n"
            f"(만약 Google Cloud OAuth 동의 화면이 '테스트(Testing)' 모드여서 7일 만료가 발생했다면, "
            f"'앱 게시(프로덕션 전환)' 버튼을 누른 뒤 1회 재승인하면 영구적으로 유지됩니다.)"
        )
    access_token = resp.json().get("access_token")
    if not access_token:
        raise YouTubeUploadError("유튜브 액세스 토큰 응답이 비어 있습니다.")
    return access_token


def fetch_my_channel_info(access_token: str) -> dict[str, str]:
    try:
        resp = requests.get(
            YOUTUBE_CHANNELS_URL,
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=15,
        )
        if resp.status_code == 200:
            items = resp.json().get("items") or []
            if items:
                ch = items[0]
                snippet = ch.get("snippet") or {}
                custom_url = snippet.get("customUrl") or ""
                title = snippet.get("title") or ""
                display = f"{title} ({custom_url})" if custom_url else title
                return {
                    "channel_id": ch.get("id") or "",
                    "channel_title": display,
                }
    except Exception:
        pass
    return {}


def upload_youtube_short(
    yt_creds: dict[str, Any],
    *,
    video_path: Path,
    title: str,
    description: str,
    tags: list[str] | None = None,
    privacy_status: str = "public",
    category_id: str = "26",  # 26: 노하우/스타일 (인테리어·시공에 적합), 22: 인물/블로그
) -> dict[str, Any]:
    if not video_path.exists() or video_path.stat().st_size == 0:
        raise YouTubeUploadError(f"업로드할 영상 파일을 찾을 수 없습니다: {video_path}")
    if privacy_status not in ("public", "unlisted", "private"):
        raise YouTubeUploadError(f"올바르지 않은 공개 설정입니다: {privacy_status}")

    access_token = refresh_youtube_access_token(yt_creds)
    file_size = video_path.stat().st_size

    metadata = {
        "snippet": {
            "title": title[:100],
            "description": description[:4950],
            "tags": tags or ["Shorts"],
            "categoryId": category_id,
            "defaultLanguage": "ko",
            "defaultAudioLanguage": "ko",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    init_headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Length": str(file_size),
        "X-Upload-Content-Type": "video/mp4",
    }
    init_resp = requests.post(
        YOUTUBE_UPLOAD_URL,
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers=init_headers,
        data=json.dumps(metadata, ensure_ascii=False).encode("utf-8"),
        timeout=30,
    )
    if init_resp.status_code not in (200, 201):
        raise YouTubeUploadError(
            f"유튜브 업로드 세션 시작 실패 ({init_resp.status_code}): {_safe_err_msg(init_resp)}"
        )

    upload_url = init_resp.headers.get("Location")
    if not upload_url:
        raise YouTubeUploadError("유튜브 업로드 세션 URL(Location 헤더)을 받지 못했습니다.")

    video_bytes = video_path.read_bytes()
    last_err = ""
    for attempt in range(1, 4):
        put_resp = requests.put(
            upload_url,
            headers={
                "Content-Length": str(file_size),
                "Content-Type": "video/mp4",
            },
            data=video_bytes,
            timeout=180,
        )
        if put_resp.status_code in (200, 201):
            result = put_resp.json()
            video_id = result.get("id")
            actual_privacy = (result.get("status") or {}).get("privacyStatus", privacy_status)
            return {
                "platform": "youtube",
                "video_id": video_id,
                "shorts_url": f"https://www.youtube.com/shorts/{video_id}",
                "watch_url": f"https://youtu.be/{video_id}",
                "studio_url": f"https://studio.youtube.com/video/{video_id}/edit",
                "privacy_status": actual_privacy,
                "title": title,
            }
        if put_resp.status_code in (500, 502, 503, 504) and attempt < 3:
            time.sleep(2 * attempt)
            continue
        last_err = f"HTTP {put_resp.status_code}: {_safe_err_msg(put_resp)}"
        break

    raise YouTubeUploadError(f"유튜브 영상 데이터 전송 실패: {last_err}")


def _safe_err_msg(resp: requests.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            if isinstance(data.get("error"), dict):
                return data["error"].get("message") or json.dumps(data["error"], ensure_ascii=False)[:250]
            if data.get("error_description"):
                return f"{data.get('error')}: {data.get('error_description')}"
        return json.dumps(data, ensure_ascii=False)[:250]
    except Exception:
        return (resp.text or "").strip()[:250]
