#!/usr/bin/env python3
"""
상판연구소(대표 이원표) 인스타그램 릴스(Instagram Reels) 정식 검증 및 업로더.

준수 원칙:
1. 비공식 스크래핑·브라우저 자동화는 인스타그램 약관 위반 위험이 있으므로 절대 사용하지 않는다.
2. 두 가지 정식 업로드 경로를 지원한다:
   - [경로 A · 기본 추천] 모바일 10초 업로드:
     Google Drive `완성_릴스` 링크에서 폰으로 MP4 저장 -> 인스타 앱에서 인기 음원 선택(노BGM 영상 시) + 캡션 복붙
   - [경로 B · 공식 API 자동 게시] Meta Instagram Graph API v21.0 (Content Publishing API — REELS):
     비즈니스/크리에이터 계정 토큰(`IG_USER_ID`, `IG_ACCESS_TOKEN`)과 HTTPS 영상 URL(`--video-url`)이 주어지면
     공식 `/media` 컨테이너 생성 -> 인코딩 완료 대기 -> `/media_publish`로 정식 게시하고 퍼머링크를 반환한다.
3. 인증 정보는 `~/.config/sangpan-reels/instagram.env` 또는 환경변수로만 읽으며 GitHub에 절대 저장하지 않는다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"
DEFAULT_ENV_PATH = Path.home() / ".config" / "sangpan-reels" / "instagram.env"
HASHTAG_RE = re.compile(r"#[0-9A-Za-z가-힣_]+")


def load_env_file(env_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def probe_reels_video(video_path: Path) -> dict:
    if not video_path.is_file():
        raise FileNotFoundError(f"릴스 영상 파일을 찾을 수 없습니다: {video_path}")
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
    streams = data.get("streams", [])
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not vstream:
        raise RuntimeError("비디오 스트림을 찾을 수 없습니다.")

    w = int(vstream.get("width", 0))
    h = int(vstream.get("height", 0))
    dur = float(data.get("format", {}).get("duration", 0.0))
    size_mb = int(data.get("format", {}).get("size", 0)) / (1024 * 1024)
    aspect = round(w / max(1, h), 4)

    issues: list[str] = []
    if not (w > 0 and h > w and abs(aspect - (9 / 16)) < 0.03):
        issues.append(f"세로 9:16 비율 권장 (현재 {w}x{h})")
    if not (3.0 <= dur <= 90.0):
        issues.append(f"릴스 길이는 3~90초여야 합니다 (현재 {dur:.2f}초)")
    if vstream.get("codec_name") != "h264":
        issues.append(f"H.264 비디오 코덱 권장 (현재 {vstream.get('codec_name')})")
    if size_mb > 100.0:
        issues.append(f"모바일/API 업로드 안정성을 위해 100MB 이하 권장 (현재 {size_mb:.2f}MB)")

    return {
        "width": w,
        "height": h,
        "duration": round(dur, 2),
        "size_mb": round(size_mb, 2),
        "video_codec": vstream.get("codec_name", ""),
        "audio_codec": astream.get("codec_name", "") if astream else "none",
        "ok": len(issues) == 0,
        "issues": issues,
    }


def validate_caption_text(caption: str) -> dict:
    tags = HASHTAG_RE.findall(caption)
    char_len = len(caption)
    first_line = next((ln.strip() for ln in caption.splitlines() if ln.strip()), "")
    issues: list[str] = []
    if char_len == 0:
        issues.append("캡션이 비어 있습니다.")
    if char_len > 2200:
        issues.append(f"캡션 2,200자 초과 ({char_len}자)")
    if len(tags) > 5:
        issues.append(f"해시태그는 5개 이하 권장 (현재 {len(tags)}개)")
    return {
        "length": char_len,
        "first_line": first_line,
        "hashtags": tags,
        "ok": len(issues) == 0,
        "issues": issues,
    }


def publish_via_graph_api(
    ig_user_id: str,
    access_token: str,
    video_url: str,
    caption: str,
    share_to_feed: bool = True,
    poll_interval: int = 5,
    timeout_sec: int = 180,
) -> dict:
    import requests

    if not video_url.startswith("https://"):
        raise ValueError("Instagram Graph API 업로드를 위한 --video-url은 공개 접근 가능한 https:// URL이어야 합니다.")

    # 1단계: REELS 미디어 컨테이너 생성
    create_resp = requests.post(
        f"{GRAPH_API_BASE}/{ig_user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true" if share_to_feed else "false",
            "access_token": access_token,
        },
        timeout=30,
    )
    create_data = create_resp.json()
    if create_resp.status_code >= 400 or "id" not in create_data:
        raise RuntimeError(f"인스타 미디어 컨테이너 생성 실패: {create_data}")
    creation_id = create_data["id"]
    print(f"[instagram] 미디어 컨테이너 생성됨 (ID: {creation_id}), 인코딩 대기 중...", flush=True)

    # 2단계: 컨테이너 처리 상태 폴링 (FINISHED 확인)
    deadline = time.time() + timeout_sec
    last_status = "IN_PROGRESS"
    while time.time() < deadline:
        st_resp = requests.get(
            f"{GRAPH_API_BASE}/{creation_id}",
            params={"fields": "status_code,status", "access_token": access_token},
            timeout=20,
        )
        st_data = st_resp.json()
        last_status = st_data.get("status_code", "UNKNOWN")
        if last_status == "FINISHED":
            break
        if last_status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"인스타 컨테이너 인코딩 오류: {st_data}")
        time.sleep(poll_interval)
    else:
        raise TimeoutError(f"인스타 컨테이너 인코딩 대기 시간 초과 (마지막 상태: {last_status})")

    # 3단계: 정식 게시 (media_publish)
    pub_resp = requests.post(
        f"{GRAPH_API_BASE}/{ig_user_id}/media_publish",
        data={"creation_id": creation_id, "access_token": access_token},
        timeout=30,
    )
    pub_data = pub_resp.json()
    if pub_resp.status_code >= 400 or "id" not in pub_data:
        raise RuntimeError(f"인스타 릴스 게시 실패: {pub_data}")
    media_id = pub_data["id"]

    permalink = ""
    try:
        perm_resp = requests.get(
            f"{GRAPH_API_BASE}/{media_id}",
            params={"fields": "permalink,shortcode", "access_token": access_token},
            timeout=20,
        ).json()
        permalink = perm_resp.get("permalink", "")
    except Exception:
        pass

    return {
        "creation_id": creation_id,
        "media_id": media_id,
        "permalink": permalink,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="상판연구소 인스타그램 릴스 규격 검증 및 공식 Graph API 업로더")
    p.add_argument("--video", required=True, help="검증할 로컬 릴스 MP4 경로")
    p.add_argument("--caption-file", default="", help="인스타 캡션 .txt 파일 경로")
    p.add_argument("--caption", default="", help="인스타 캡션 문자열 직접 입력")
    p.add_argument("--video-url", default="", help="Graph API 게시용 HTTPS 영상 URL")
    p.add_argument("--env-file", default=str(DEFAULT_ENV_PATH), help=f"인스타 API 설정 파일 (기본: {DEFAULT_ENV_PATH})")
    p.add_argument("--publish", action="store_true", help="공식 Meta Instagram Graph API로 실제 릴스 게시 실행")
    p.add_argument("--dry-run", action="store_true", help="업로드 없이 영상·캡션 인스타 규격만 검증")
    args = p.parse_args(argv)

    video_path = Path(args.video).expanduser().resolve()
    v_info = probe_reels_video(video_path)

    caption_text = args.caption
    if args.caption_file:
        caption_text = Path(args.caption_file).expanduser().resolve().read_text(encoding="utf-8")
    c_info = validate_caption_text(caption_text.strip()) if caption_text.strip() else None

    print(
        f"[instagram] 영상 점검: {v_info['width']}x{v_info['height']} ({v_info['video_codec']}/{v_info['audio_codec']}), "
        f"{v_info['duration']}초, {v_info['size_mb']} MB -> {'통과' if v_info['ok'] else '확인 필요'}"
    )
    for iss in v_info["issues"]:
        print(f"  ! {iss}")

    if c_info:
        print(
            f"[instagram] 캡션 점검: {c_info['length']}자, 해시태그 {len(c_info['hashtags'])}개 "
            f"({' '.join(c_info['hashtags'])}) -> {'통과' if c_info['ok'] else '확인 필요'}"
        )
        for iss in c_info["issues"]:
            print(f"  ! {iss}")

    if not args.publish or args.dry_run:
        print("[instagram] 인스타 업로드 준비 완료 (모바일 앱 업로드 또는 --publish --video-url 공식 API 게시 가능)")
        return 0 if (v_info["ok"] and (c_info is None or c_info["ok"])) else 1

    env_map = load_env_file(Path(args.env_file).expanduser())
    ig_user_id = os.environ.get("IG_USER_ID") or env_map.get("IG_USER_ID", "")
    access_token = os.environ.get("IG_ACCESS_TOKEN") or env_map.get("IG_ACCESS_TOKEN", "")
    if not ig_user_id or not access_token:
        raise SystemExit(
            f"공식 Instagram Graph API 게시에 필요한 IG_USER_ID / IG_ACCESS_TOKEN이 없습니다.\n"
            f"  설정 파일 위치: {args.env_file} (깃허브 비커밋 로컬 전용)\n"
            "  또는 Google Drive 링크에서 스마트폰으로 내려받아 인스타 앱에서 바로 업로드하세요."
        )
    if not args.video_url:
        raise SystemExit("공식 Instagram Graph API 게시(--publish) 시에는 --video-url <https://...> 인자가 필요합니다.")

    res = publish_via_graph_api(ig_user_id, access_token, args.video_url, caption_text.strip())
    print(f"[instagram] 공식 Graph API 게시 완료! Media ID: {res['media_id']}")
    if res["permalink"]:
        print(f"  - 릴스 링크: {res['permalink']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
