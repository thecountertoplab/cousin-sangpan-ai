#!/usr/bin/env python3
"""인스타그램 릴스 공식 API(Meta Graph API / Instagram API) 인증·자동 연장·업로더.

지원 모드:
1. Facebook Graph API (`EAA...` 토큰, 강력 권장):
   - 로컬 MP4 파일을 외부 공개 URL 없이 `rupload.facebook.com` Resumable 프로토콜로 직접 전송!
   - App ID + App Secret 함께 입력 시 1시간 단기 토큰을 '무기한 페이지 토큰(만료 없음)'으로 자동 승격!
2. Instagram Login API (`IGAA...` 토큰):
   - 60일 장기 토큰 자동 갱신(`ig_refresh_token`) 지원 + `video_url` 기반 릴스 게시 지원.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

FB_GRAPH_VERSION = "v21.0"
FB_GRAPH_BASE = f"https://graph.facebook.com/{FB_GRAPH_VERSION}"
FB_RUPLOAD_BASE = f"https://rupload.facebook.com/ig-api-upload/{FB_GRAPH_VERSION}"
IG_GRAPH_BASE = f"https://graph.instagram.com/{FB_GRAPH_VERSION}"


class InstagramUploadError(RuntimeError):
    """인스타그램 공식 API 연동 또는 업로드 오류."""


def detect_token_mode(access_token: str) -> str:
    tok = (access_token or "").strip()
    if tok.startswith(("IGAA", "IGQV", "IG")):
        return "instagram_login"
    return "facebook_graph"


def setup_instagram_credentials(
    access_token: str,
    *,
    app_id: str | None = None,
    app_secret: str | None = None,
    explicit_ig_user_id: str | None = None,
) -> dict[str, Any]:
    """토큰 종류를 자동 판별하고, 가능한 경우 장기/무기한 토큰으로 승격하며 계정 ID를 자동 조회한다."""
    token = (access_token or "").strip()
    if not token:
        raise InstagramUploadError("인스타그램 액세스 토큰(IG_ACCESS_TOKEN)이 비어 있습니다.")

    mode = detect_token_mode(token)
    now = datetime.now(timezone.utc)

    if mode == "instagram_login":
        # IGAA... 토큰: 계정 정보 조회
        resp = requests.get(
            f"{IG_GRAPH_BASE}/me",
            params={"fields": "user_id,id,username", "access_token": token},
            timeout=20,
        )
        if resp.status_code != 200:
            raise InstagramUploadError(
                f"인스타그램 토큰 확인 실패 ({resp.status_code}): {_safe_meta_err(resp)}"
            )
        me = resp.json()
        ig_uid = str(explicit_ig_user_id or me.get("user_id") or me.get("id") or "").strip()
        username = me.get("username") or ""
        if not ig_uid:
            raise InstagramUploadError("인스타그램 비즈니스/크리에이터 계정 ID를 찾을 수 없습니다.")

        expires_at = (now + timedelta(days=59)).isoformat()
        return {
            "mode": "instagram_login",
            "access_token": token,
            "ig_user_id": ig_uid,
            "ig_username": f"@{username}" if username and not username.startswith("@") else username,
            "app_id": (app_id or "").strip(),
            "app_secret": (app_secret or "").strip(),
            "token_type": "long_lived_60d",
            "expires_at": expires_at,
            "last_refreshed_at": now.isoformat(),
            "updated_at": now.isoformat(),
        }

    # Facebook Graph API (`EAA...` 토큰)
    aid = (app_id or "").strip()
    asec = (app_secret or "").strip()
    working_user_token = token
    token_type = "user_or_system_token"
    expires_at = ""

    # 1) App ID + App Secret이 있으면 단기 토큰을 60일 장기 사용자 토큰으로 먼저 교환 시도
    if aid and asec:
        ex_resp = requests.get(
            f"{FB_GRAPH_BASE}/oauth/access_token",
            params={
                "grant_type": "fb_exchange_token",
                "client_id": aid,
                "client_secret": asec,
                "fb_exchange_token": token,
            },
            timeout=20,
        )
        if ex_resp.status_code == 200:
            ex_data = ex_resp.json()
            if ex_data.get("access_token"):
                working_user_token = ex_data["access_token"]
                token_type = "long_lived_60d"
                exp_sec = int(ex_data.get("expires_in") or 5184000)
                expires_at = (now + timedelta(seconds=exp_sec)).isoformat()

    # 2) 연결된 Facebook 페이지 및 instagram_business_account 자동 탐색 (+ 무기한 페이지 토큰 확보!)
    pages_resp = requests.get(
        f"{FB_GRAPH_BASE}/me/accounts",
        params={
            "fields": "id,name,access_token,instagram_business_account{id,username}",
            "access_token": working_user_token,
        },
        timeout=20,
    )
    if pages_resp.status_code == 200:
        pages = pages_resp.json().get("data") or []
        for page in pages:
            ig_acct = page.get("instagram_business_account") or {}
            ig_id = str(ig_acct.get("id") or "").strip()
            if not ig_id:
                continue
            if explicit_ig_user_id and ig_id != str(explicit_ig_user_id).strip():
                continue
            page_token = page.get("access_token") or working_user_token
            username = ig_acct.get("username") or ""
            is_permanent = bool(aid and asec and page.get("access_token"))
            return {
                "mode": "facebook_graph",
                "access_token": page_token,
                "ig_user_id": ig_id,
                "ig_username": f"@{username}" if username and not username.startswith("@") else username,
                "page_id": str(page.get("id") or ""),
                "page_name": page.get("name") or "",
                "app_id": aid,
                "app_secret": asec,
                "token_type": "page_never_expires" if is_permanent else token_type,
                "expires_at": "무기한(영구 페이지 토큰)" if is_permanent else (expires_at or "확인됨"),
                "last_refreshed_at": now.isoformat(),
                "updated_at": now.isoformat(),
            }

    # 3) 시스템 유저 토큰이거나 직접 IG_USER_ID를 지정한 경우 확인
    if explicit_ig_user_id:
        ig_uid = str(explicit_ig_user_id).strip()
        ig_resp = requests.get(
            f"{FB_GRAPH_BASE}/{ig_uid}",
            params={"fields": "id,username", "access_token": working_user_token},
            timeout=20,
        )
        if ig_resp.status_code == 200:
            ig_info = ig_resp.json()
            uname = ig_info.get("username") or ""
            return {
                "mode": "facebook_graph",
                "access_token": working_user_token,
                "ig_user_id": ig_uid,
                "ig_username": f"@{uname}" if uname and not uname.startswith("@") else uname,
                "app_id": aid,
                "app_secret": asec,
                "token_type": token_type,
                "expires_at": expires_at or "시스템/직접 지정 토큰",
                "last_refreshed_at": now.isoformat(),
                "updated_at": now.isoformat(),
            }

    err_detail = _safe_meta_err(pages_resp) if pages_resp.status_code != 200 else "연결된 인스타 프로페셔널 계정이 있는 Facebook 페이지를 찾지 못했습니다."
    raise InstagramUploadError(
        f"인스타그램 비즈니스/크리에이터 계정 탐색 실패: {err_detail}\n"
        "확인 사항:\n"
        "1) 인스타그램 앱 [프로필 편집 → 페이지]에서 Facebook 페이지와 연결되어 있는지 확인해 주세요.\n"
        "2) 토큰 발급 시 `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement` 권한이 체크되었는지 확인해 주세요."
    )


def maybe_refresh_instagram_token(ig_creds: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """60일 장기 토큰의 만료가 다가오거나 7일 이상 지났으면 자동으로 연장한다."""
    token_type = ig_creds.get("token_type") or ""
    if token_type == "page_never_expires":
        return ig_creds, False

    last_str = ig_creds.get("last_refreshed_at") or ig_creds.get("updated_at") or ""
    now = datetime.now(timezone.utc)
    should_refresh = False
    if last_str:
        try:
            last_dt = datetime.fromisoformat(last_str)
            if (now - last_dt) >= timedelta(days=7):
                should_refresh = True
        except Exception:
            pass

    if not should_refresh:
        return ig_creds, False

    mode = ig_creds.get("mode") or "facebook_graph"
    token = (ig_creds.get("access_token") or "").strip()
    if mode == "instagram_login" and token:
        resp = requests.get(
            "https://graph.instagram.com/refresh_access_token",
            params={"grant_type": "ig_refresh_token", "access_token": token},
            timeout=20,
        )
        if resp.status_code == 200 and resp.json().get("access_token"):
            updated = dict(ig_creds)
            updated["access_token"] = resp.json()["access_token"]
            exp_sec = int(resp.json().get("expires_in") or 5184000)
            updated["expires_at"] = (now + timedelta(seconds=exp_sec)).isoformat()
            updated["last_refreshed_at"] = now.isoformat()
            updated["updated_at"] = now.isoformat()
            return updated, True

    elif mode == "facebook_graph" and ig_creds.get("app_id") and ig_creds.get("app_secret"):
        resp = requests.get(
            f"{FB_GRAPH_BASE}/oauth/access_token",
            params={
                "grant_type": "fb_exchange_token",
                "client_id": ig_creds["app_id"],
                "client_secret": ig_creds["app_secret"],
                "fb_exchange_token": token,
            },
            timeout=20,
        )
        if resp.status_code == 200 and resp.json().get("access_token"):
            updated = dict(ig_creds)
            updated["access_token"] = resp.json()["access_token"]
            exp_sec = int(resp.json().get("expires_in") or 5184000)
            updated["expires_at"] = (now + timedelta(seconds=exp_sec)).isoformat()
            updated["last_refreshed_at"] = now.isoformat()
            updated["updated_at"] = now.isoformat()
            return updated, True

    return ig_creds, False


def upload_instagram_reel(
    ig_creds: dict[str, Any],
    *,
    video_path: Path,
    caption: str,
    share_to_feed: bool = True,
    thumb_offset_ms: int | None = None,
    video_url: str | None = None,
) -> dict[str, Any]:
    if not video_path.exists() or video_path.stat().st_size == 0:
        raise InstagramUploadError(f"업로드할 릴스 영상 파일을 찾을 수 없습니다: {video_path}")

    token = (ig_creds.get("access_token") or "").strip()
    ig_user_id = str(ig_creds.get("ig_user_id") or "").strip()
    mode = ig_creds.get("mode") or detect_token_mode(token)

    if not token or not ig_user_id:
        raise InstagramUploadError(
            "인스타그램 연동 정보가 설정되지 않았습니다. 먼저 인스타그램 공식 API 토큰을 등록해 주세요."
        )

    if mode == "instagram_login":
        if not video_url:
            raise InstagramUploadError(
                "현재 등록된 토큰은 'Instagram 전용 로그인(IGAA...)' 방식이라 Meta 정책상 영상의 임시 HTTPS URL(--video-url)이 필요합니다. "
                "외부 URL 없이 로컬 MP4 파일을 직접 전송하려면 Facebook 페이지가 연결된 Graph API 토큰(EAA...)으로 등록해 주세요."
            )
        return _publish_via_video_url(
            graph_base=IG_GRAPH_BASE,
            ig_user_id=ig_user_id,
            access_token=token,
            video_url=video_url,
            caption=caption,
            share_to_feed=share_to_feed,
            thumb_offset_ms=thumb_offset_ms,
        )

    # Facebook Graph API (`EAA...`) — 로컬 MP4 직접 Resumable 업로드 (`rupload.facebook.com`)
    file_size = video_path.stat().st_size
    create_payload: dict[str, Any] = {
        "media_type": "REELS",
        "upload_type": "resumable",
        "caption": caption,
        "share_to_feed": "true" if share_to_feed else "false",
        "access_token": token,
    }
    if thumb_offset_ms is not None:
        create_payload["thumb_offset"] = str(thumb_offset_ms)

    init_resp = requests.post(
        f"{FB_GRAPH_BASE}/{ig_user_id}/media",
        data=create_payload,
        timeout=30,
    )
    if init_resp.status_code != 200:
        raise InstagramUploadError(
            f"인스타그램 릴스 컨테이너 생성 실패 ({init_resp.status_code}): {_safe_meta_err(init_resp)}"
        )

    init_json = init_resp.json()
    container_id = init_json.get("id")
    upload_uri = init_json.get("uri") or f"{FB_RUPLOAD_BASE}/{container_id}"
    if not container_id:
        raise InstagramUploadError("인스타그램 미디어 컨테이너 ID를 받지 못했습니다.")

    # 2단계: rupload.facebook.com 으로 로컬 MP4 바이너리 직접 전송
    video_bytes = video_path.read_bytes()
    upload_ok = False
    last_rupload_err = ""
    for attempt in range(1, 4):
        up_resp = requests.post(
            upload_uri,
            headers={
                "Authorization": f"OAuth {token}",
                "offset": "0",
                "file_size": str(file_size),
                "Content-Type": "application/octet-stream",
            },
            data=video_bytes,
            timeout=180,
        )
        if up_resp.status_code == 200:
            upload_ok = True
            break
        last_rupload_err = f"HTTP {up_resp.status_code}: {_safe_meta_err(up_resp)}"
        if up_resp.status_code in (500, 502, 503, 504) and attempt < 3:
            time.sleep(3 * attempt)
            continue
        break

    if not upload_ok:
        raise InstagramUploadError(f"인스타그램 영상 파일 전송(rupload) 실패: {last_rupload_err}")

    # 3단계: 인코딩 완료(FINISHED) 대기 후 게시(media_publish)
    return _wait_and_publish_container(
        graph_base=FB_GRAPH_BASE,
        ig_user_id=ig_user_id,
        container_id=container_id,
        access_token=token,
    )


def _publish_via_video_url(
    *,
    graph_base: str,
    ig_user_id: str,
    access_token: str,
    video_url: str,
    caption: str,
    share_to_feed: bool,
    thumb_offset_ms: int | None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true" if share_to_feed else "false",
        "access_token": access_token,
    }
    if thumb_offset_ms is not None:
        payload["thumb_offset"] = str(thumb_offset_ms)

    resp = requests.post(f"{graph_base}/{ig_user_id}/media", data=payload, timeout=30)
    if resp.status_code != 200:
        raise InstagramUploadError(
            f"인스타그램 컨테이너 생성 실패 ({resp.status_code}): {_safe_meta_err(resp)}"
        )
    container_id = resp.json().get("id")
    if not container_id:
        raise InstagramUploadError("컨테이너 ID가 반환되지 않았습니다.")

    return _wait_and_publish_container(
        graph_base=graph_base,
        ig_user_id=ig_user_id,
        container_id=container_id,
        access_token=access_token,
    )


def _wait_and_publish_container(
    *,
    graph_base: str,
    ig_user_id: str,
    container_id: str,
    access_token: str,
    max_wait_sec: int = 210,
) -> dict[str, Any]:
    deadline = time.time() + max_wait_sec
    last_status = "IN_PROGRESS"
    while time.time() < deadline:
        st_resp = requests.get(
            f"{graph_base}/{container_id}",
            params={"fields": "status_code,status", "access_token": access_token},
            timeout=20,
        )
        if st_resp.status_code == 200:
            st_data = st_resp.json()
            code = (st_data.get("status_code") or "").upper()
            last_status = code or last_status
            if code == "FINISHED":
                break
            if code == "PUBLISHED":
                return {"platform": "instagram", "container_id": container_id, "status": "PUBLISHED"}
            if code in ("ERROR", "EXPIRED"):
                detail = st_data.get("status") or json.dumps(st_data, ensure_ascii=False)
                raise InstagramUploadError(f"인스타그램 서버 영상 처리 오류 ({code}): {detail}")
        time.sleep(5)
    else:
        raise InstagramUploadError(
            f"인스타그램 영상 인코딩 대기 시간({max_wait_sec}초) 초과 (마지막 상태: {last_status})"
        )

    pub_resp = requests.post(
        f"{graph_base}/{ig_user_id}/media_publish",
        data={"creation_id": container_id, "access_token": access_token},
        timeout=30,
    )
    if pub_resp.status_code != 200:
        raise InstagramUploadError(
            f"인스타그램 릴스 최종 게시(media_publish) 실패 ({pub_resp.status_code}): {_safe_meta_err(pub_resp)}"
        )

    media_id = pub_resp.json().get("id")
    permalink = ""
    if media_id:
        perm_resp = requests.get(
            f"{graph_base}/{media_id}",
            params={"fields": "id,permalink,shortcode", "access_token": access_token},
            timeout=15,
        )
        if perm_resp.status_code == 200:
            permalink = perm_resp.json().get("permalink") or ""

    return {
        "platform": "instagram",
        "media_id": media_id,
        "container_id": container_id,
        "permalink": permalink or "https://www.instagram.com/",
    }


def _safe_meta_err(resp: requests.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            err = data["error"]
            msg = err.get("error_user_msg") or err.get("message") or ""
            code = err.get("code")
            sub = err.get("error_subcode")
            return f"{msg} (code={code}, subcode={sub})"
        return json.dumps(data, ensure_ascii=False)[:250]
    except Exception:
        return (resp.text or "").strip()[:250]
