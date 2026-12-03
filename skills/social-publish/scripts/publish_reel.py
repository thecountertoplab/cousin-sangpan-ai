#!/usr/bin/env python3
"""유튜브 쇼츠 암호화 자동 업로드 & 구글 드라이브(완성_릴스) 현장명 자동 저장 CLI.

사용 예시:
  1) 연동 상태 확인 (비밀키·토큰 노출 없음):
     python3 publish_reel.py status

  2) 보안 환경변수로부터 암호화 금고 자동 설정 / 갱신:
     python3 publish_reel.py setup

  3) 유튜브 OAuth 승인 링크 발급 및 승인 코드 완료:
     python3 publish_reel.py yt-auth-url
     python3 publish_reel.py yt-finish-auth --code "http://localhost:8080/?code=4/0A..."

  4) 완성된 릴스·캡션을 시공 현장명 파일명으로 구글 드라이브(완성_릴스)에 저장:
     python3 publish_reel.py save-drive --video output.mp4 --caption-file caption.txt --site "인천에코메트로" --feature "크리스탈베이지"

  5) 사용자 승인("올려") 후 유튜브 쇼츠 자동 업로드 실행:
     python3 publish_reel.py publish --video output.mp4 --caption-file caption.txt --privacy public
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from caption_formatter import CaptionValidationError, prepare_social_copy
from instagram_uploader import (
    InstagramUploadError,
    maybe_refresh_instagram_token,
    setup_instagram_credentials,
    upload_instagram_reel,
)
from vault import VaultError, get_masked_status, load_vault, save_vault
from youtube_uploader import (
    YouTubeUploadError,
    build_youtube_oauth_url,
    exchange_code_for_refresh_token,
    fetch_my_channel_info,
    parse_client_credentials,
    refresh_youtube_access_token,
    upload_youtube_short,
)

# 이원표 / 완성_릴스 고정 폴더 ID
DEFAULT_REELS_DRIVE_FOLDER_ID = "1Sj1zxqo0RrQvo-NRBoN2CB3dtUZ7bKr3"
KST = timezone(timedelta(hours=9))


def _sanitize_filename_part(text: str) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|\s]+", "", (text or "").strip())
    return cleaned.strip("_-.")


def build_site_filenames(
    site_name: str,
    feature: str | None = None,
    date_yyyymmdd: str | None = None,
) -> tuple[str, str]:
    """시공 현장명을 반영한 표준 드라이브 저장 파일명(MP4, 캡션 TXT)을 생성한다."""
    ymd = (date_yyyymmdd or datetime.now(KST).strftime("%Y%m%d")).strip()
    site = _sanitize_filename_part(site_name) or "현장시공"
    feat = _sanitize_filename_part(feature or "")

    if feat:
        stem = f"상판연구소_{ymd}_{site}_{feat}"
    else:
        stem = f"상판연구소_{ymd}_{site}"

    return f"{stem}_릴스_1080p.mp4", f"{stem}_릴스_캡션.txt"


def inspect_video_specs(video_path: Path) -> dict[str, Any]:
    if not video_path.exists() or video_path.stat().st_size == 0:
        raise RuntimeError(f"영상 파일을 찾을 수 없거나 비어 있습니다: {video_path}")

    info: dict[str, Any] = {
        "path": str(video_path),
        "size_mb": round(video_path.stat().st_size / (1024 * 1024), 2),
        "warnings": [],
    }
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return info

    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return info

    try:
        parsed = json.loads(proc.stdout)
        duration = float((parsed.get("format") or {}).get("duration") or 0.0)
        info["duration_sec"] = round(duration, 2)
        for st in parsed.get("streams") or []:
            if st.get("codec_type") == "video":
                w = int(st.get("width") or 0)
                h = int(st.get("height") or 0)
                info["width"] = w
                info["height"] = h
                info["video_codec"] = st.get("codec_name") or ""
            elif st.get("codec_type") == "audio":
                info["audio_codec"] = st.get("codec_name") or ""

        if duration > 0:
            if duration < 3.0:
                raise RuntimeError(f"영상 길이({duration:.1f}초)가 너무 짧습니다 (최소 3초 이상 필요).")
            if duration > 180.0:
                info["warnings"].append(f"영상 길이({duration:.1f}초)가 3분을 초과해 쇼츠 분류에서 제외될 수 있습니다.")
            elif duration > 60.0:
                info["warnings"].append(f"영상 길이({duration:.1f}초)가 60초를 넘습니다 (30초 내외 권장).")

        w = info.get("width", 0)
        h = info.get("height", 0)
        if w and h and w >= h:
            info["warnings"].append(f"가로/정방형 해상도({w}x{h})입니다. 쇼츠·릴스는 세로형(1080x1920)을 권장합니다.")
    except RuntimeError:
        raise
    except Exception:
        pass

    return info


def cmd_save_drive(args: argparse.Namespace) -> int:
    """완성된 MP4와 캡션을 시공 현장명 파일명으로 구글 드라이브 완성_릴스 폴더에 저장한다."""
    video_path = Path(args.video).resolve()
    if not video_path.exists() or video_path.stat().st_size == 0:
        raise RuntimeError(f"저장할 영상 파일을 찾을 수 없습니다: {video_path}")
    caption_text = _load_caption_text(args)

    gbin = shutil.which("gdrive") or (
        "/opt/antigravity/bin/gdrive" if Path("/opt/antigravity/bin/gdrive").exists() else None
    )
    if not gbin:
        raise RuntimeError("gdrive 도구를 찾을 수 없습니다.")

    mp4_name, txt_name = build_site_filenames(
        args.site,
        feature=args.feature,
        date_yyyymmdd=args.date,
    )
    folder_id = (args.folder_id or DEFAULT_REELS_DRIVE_FOLDER_ID).strip()

    with tempfile.TemporaryDirectory(prefix="drive_reel_") as tmpd:
        staged_mp4 = Path(tmpd) / mp4_name
        staged_txt = Path(tmpd) / txt_name
        shutil.copy2(video_path, staged_mp4)
        staged_txt.write_text(caption_text.strip() + "\n", encoding="utf-8")

        up_mp4 = subprocess.run(
            [gbin, "mutate", "upload", str(staged_mp4), "--parent", folder_id, "--json"],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if up_mp4.returncode != 0:
            raise RuntimeError(f"구글 드라이브 영상 업로드 실패: {up_mp4.stderr.strip()[:200]}")

        up_txt = subprocess.run(
            [gbin, "mutate", "upload", str(staged_txt), "--parent", folder_id, "--json"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if up_txt.returncode != 0:
            raise RuntimeError(f"구글 드라이브 캡션 업로드 실패: {up_txt.stderr.strip()[:200]}")

    mp4_info = _parse_json_safe(up_mp4.stdout)
    txt_info = _parse_json_safe(up_txt.stdout)
    mp4_id = mp4_info.get("id") or ""
    txt_id = txt_info.get("id") or ""

    out = {
        "ok": True,
        "folder_id": folder_id,
        "folder_url": f"https://drive.google.com/drive/folders/{folder_id}",
        "video": {
            "name": mp4_name,
            "id": mp4_id,
            "url": f"https://drive.google.com/file/d/{mp4_id}/view" if mp4_id else "",
        },
        "caption": {
            "name": txt_name,
            "id": txt_id,
            "url": f"https://drive.google.com/file/d/{txt_id}/view" if txt_id else "",
        },
        "ask_user_next": "유튜브에도 자동으로 올릴까요?",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def _parse_json_safe(raw: str) -> dict[str, Any]:
    try:
        parsed = json.loads((raw or "").strip())
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def cmd_status(_args: argparse.Namespace) -> int:
    st = get_masked_status(auto_restore_gdrive=True)
    print(json.dumps(st, ensure_ascii=False, indent=2))
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    sync_gdrive = not getattr(args, "no_gdrive_sync", False)
    vault_data = load_vault(auto_restore_gdrive=sync_gdrive)
    actions: list[str] = []
    next_steps: list[str] = []

    yt_cid_env = (os.environ.get("YOUTUBE_CLIENT_ID") or "").strip()
    yt_csec_env = (os.environ.get("YOUTUBE_CLIENT_SECRET") or "").strip()
    yt_json_env = (os.environ.get("YOUTUBE_CLIENT_JSON") or "").strip()
    yt_code_env = (getattr(args, "yt_code", None) or os.environ.get("YOUTUBE_OAUTH_CODE") or "").strip()
    yt_rtok_env = (os.environ.get("YOUTUBE_REFRESH_TOKEN") or "").strip()

    existing_yt = vault_data.get("youtube") or {}
    if yt_cid_env or yt_csec_env or yt_json_env:
        cid, csec = parse_client_credentials(yt_cid_env, yt_csec_env, yt_json_env)
        existing_yt["client_id"] = cid
        existing_yt["client_secret"] = csec
        existing_yt["updated_at"] = datetime.now(timezone.utc).isoformat()
        vault_data["youtube"] = existing_yt
        actions.append("유튜브 OAuth 클라이언트 키 암호화 적재 완료")

    cid_now = (vault_data.get("youtube") or {}).get("client_id", "")
    csec_now = (vault_data.get("youtube") or {}).get("client_secret", "")

    if yt_rtok_env and cid_now and csec_now:
        yt_block = {
            "client_id": cid_now,
            "client_secret": csec_now,
            "refresh_token": yt_rtok_env,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        atok = refresh_youtube_access_token(yt_block)
        ch_info = fetch_my_channel_info(atok)
        yt_block.update(ch_info)
        vault_data["youtube"] = yt_block
        actions.append(f"유튜브 채널 연동 완료: {ch_info.get('channel_title') or '확인됨'}")
    elif yt_code_env and cid_now and csec_now:
        yt_block = exchange_code_for_refresh_token(cid_now, csec_now, yt_code_env)
        vault_data["youtube"] = yt_block
        actions.append(f"유튜브 채널 1회 승인 및 연동 완료: {yt_block.get('channel_title') or '확인됨'}")
    elif cid_now and csec_now and not (vault_data.get("youtube") or {}).get("refresh_token"):
        auth_url = build_youtube_oauth_url(cid_now)
        next_steps.append(
            f"[유튜브 마지막 1단계] 아래 구글 공식 승인 링크를 눌러 채널을 승인한 뒤, "
            f"이동된 주소창의 URL(http://localhost:8080/?code=...)을 알려주세요:\n{auth_url}"
        )

    ig_tok_env = (os.environ.get("IG_ACCESS_TOKEN") or "").strip()
    ig_app_id = (os.environ.get("IG_APP_ID") or "").strip()
    ig_app_sec = (os.environ.get("IG_APP_SECRET") or "").strip()
    ig_uid_env = (os.environ.get("IG_USER_ID") or "").strip()

    if ig_tok_env:
        ig_block = setup_instagram_credentials(
            ig_tok_env,
            app_id=ig_app_id or None,
            app_secret=ig_app_sec or None,
            explicit_ig_user_id=ig_uid_env or None,
        )
        vault_data["instagram"] = ig_block
        actions.append(
            f"인스타그램 공식 API 연동 완료: {ig_block.get('ig_username') or ig_block.get('ig_user_id')}"
        )

    if not actions and not next_steps:
        print("새로 감지된 인증 환경변수가 없습니다. 현재 상태를 확인하려면 `status` 명령을 실행하세요.")
        return 0

    save_res = save_vault(vault_data, sync_gdrive=sync_gdrive)
    result = {
        "ok": True,
        "actions": actions,
        "vault": save_res,
        "next_steps": next_steps,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_yt_auth_url(_args: argparse.Namespace) -> int:
    yt_cid_env = (os.environ.get("YOUTUBE_CLIENT_ID") or "").strip()
    yt_csec_env = (os.environ.get("YOUTUBE_CLIENT_SECRET") or "").strip()
    yt_json_env = (os.environ.get("YOUTUBE_CLIENT_JSON") or "").strip()

    cid = ""
    if yt_cid_env or yt_json_env:
        cid, _ = parse_client_credentials(
            yt_cid_env, yt_csec_env or "placeholder", yt_json_env
        )
    else:
        vault_data = load_vault(auto_restore_gdrive=True)
        cid = ((vault_data.get("youtube") or {}).get("client_id") or "").strip()

    if not cid:
        raise YouTubeUploadError("저장된 YOUTUBE_CLIENT_ID가 없습니다. 먼저 클라이언트 ID를 입력해 주세요.")

    print(build_youtube_oauth_url(cid))
    return 0


def cmd_yt_finish_auth(args: argparse.Namespace) -> int:
    sync_gdrive = not getattr(args, "no_gdrive_sync", False)
    vault_data = load_vault(auto_restore_gdrive=sync_gdrive)
    yt = vault_data.get("youtube") or {}

    yt_cid_env = (os.environ.get("YOUTUBE_CLIENT_ID") or "").strip()
    yt_csec_env = (os.environ.get("YOUTUBE_CLIENT_SECRET") or "").strip()
    yt_json_env = (os.environ.get("YOUTUBE_CLIENT_JSON") or "").strip()
    if yt_cid_env or yt_csec_env or yt_json_env:
        cid, csec = parse_client_credentials(yt_cid_env, yt_csec_env, yt_json_env)
    else:
        cid = (yt.get("client_id") or "").strip()
        csec = (yt.get("client_secret") or "").strip()

    code_input = args.code or os.environ.get("YOUTUBE_OAUTH_CODE") or ""
    yt_block = exchange_code_for_refresh_token(cid, csec, code_input)
    vault_data["youtube"] = yt_block
    save_res = save_vault(vault_data, sync_gdrive=sync_gdrive)
    print(
        json.dumps(
            {
                "ok": True,
                "youtube_connected": True,
                "channel_title": yt_block.get("channel_title"),
                "channel_id": yt_block.get("channel_id"),
                "vault": save_res,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _load_caption_text(args: argparse.Namespace) -> str:
    if getattr(args, "caption", None):
        return args.caption
    if getattr(args, "caption_file", None):
        p = Path(args.caption_file)
        if not p.exists():
            raise RuntimeError(f"캡션 파일을 찾을 수 없습니다: {p}")
        return p.read_text(encoding="utf-8")
    raise RuntimeError("--caption 또는 --caption-file 중 하나를 지정해 주세요.")


def cmd_dry_run(args: argparse.Namespace) -> int:
    video_path = Path(args.video).resolve()
    raw_caption = _load_caption_text(args)

    video_info = inspect_video_specs(video_path)
    copy_pack = prepare_social_copy(
        raw_caption,
        youtube_title=args.yt_title,
        youtube_description=args.yt_description,
        allow_placeholders=args.allow_placeholders,
    )
    vault_status = get_masked_status(auto_restore_gdrive=True)

    output = {
        "ok": True,
        "mode": "dry-run (실제 업로드 안 함)",
        "video": video_info,
        "youtube_preview": {
            "title": copy_pack.youtube_title,
            "description": copy_pack.youtube_description,
            "tags": copy_pack.youtube_tags,
            "privacy": args.privacy,
        },
        "warnings": [*video_info.get("warnings", []), *copy_pack.warnings],
        "connection_status": {
            "youtube_connected": vault_status["youtube"].get("connected", False),
        },
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    video_path = Path(args.video).resolve()
    raw_caption = _load_caption_text(args)

    video_info = inspect_video_specs(video_path)
    copy_pack = prepare_social_copy(
        raw_caption,
        youtube_title=args.yt_title,
        youtube_description=args.yt_description,
        allow_placeholders=args.allow_placeholders,
    )

    sync_gdrive = not getattr(args, "no_gdrive_sync", False)
    vault_data = load_vault(auto_restore_gdrive=sync_gdrive)

    targets = args.targets
    want_yt = targets in ("youtube", "both")
    want_ig = targets in ("instagram", "both")

    results: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "video": video_info,
        "uploads": {},
        "errors": {},
    }

    if want_yt:
        try:
            yt_res = upload_youtube_short(
                vault_data.get("youtube") or {},
                video_path=video_path,
                title=copy_pack.youtube_title,
                description=copy_pack.youtube_description,
                tags=copy_pack.youtube_tags,
                privacy_status=args.privacy,
            )
            results["uploads"]["youtube"] = yt_res
        except Exception as exc:
            results["errors"]["youtube"] = str(exc)

    if want_ig:
        try:
            ig_creds = vault_data.get("instagram") or {}
            refreshed_ig, changed = maybe_refresh_instagram_token(ig_creds)
            if changed:
                vault_data["instagram"] = refreshed_ig
                save_vault(vault_data, sync_gdrive=sync_gdrive)
            ig_res = upload_instagram_reel(
                refreshed_ig,
                video_path=video_path,
                caption=copy_pack.instagram_caption,
                share_to_feed=not args.no_feed,
                thumb_offset_ms=args.thumb_offset_ms,
                video_url=args.ig_video_url,
            )
            results["uploads"]["instagram"] = ig_res
        except Exception as exc:
            results["errors"]["instagram"] = str(exc)

    results["ok"] = len(results["errors"]) == 0 and len(results["uploads"]) > 0

    if args.receipt_out:
        out_p = Path(args.receipt_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if results["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="유튜브 쇼츠 암호화 자동 업로드 & 드라이브 현장명 저장 도구")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="암호화 금고 및 유튜브 연동 상태 확인")

    p_setup = sub.add_parser("setup", help="보안 환경변수에서 인증키를 읽어 암호화 금고에 저장")
    p_setup.add_argument("--yt-code", help="유튜브 OAuth 1회 승인 코드 또는 리다이렉트 URL")
    p_setup.add_argument("--no-gdrive-sync", action="store_true", help="드라이브 동기화 생략")

    sub.add_parser("yt-auth-url", help="유튜브 채널 연결용 1회 구글 승인 URL 출력")

    p_yt_fin = sub.add_parser("yt-finish-auth", help="유튜브 OAuth 승인 코드 교환 및 암호화 저장")
    p_yt_fin.add_argument("--code", required=False, help="승인 후 주소창의 URL 또는 code 값")
    p_yt_fin.add_argument("--no-gdrive-sync", action="store_true", help="드라이브 동기화 생략")

    p_drive = sub.add_parser("save-drive", help="시공 현장명 파일명으로 구글 드라이브(완성_릴스)에 MP4+캡션 저장")
    p_drive.add_argument("--video", required=True, help="저장할 완성 MP4 경로")
    p_drive.add_argument("--caption-file", help="캡션 텍스트 파일 경로")
    p_drive.add_argument("--caption", help="캡션 문자열 직접 전달")
    p_drive.add_argument("--site", required=True, help="시공 현장명 (예: 인천에코메트로, 부천한신더휴, 송도자이)")
    p_drive.add_argument("--feature", help="핵심 시공/자재 포인트 (예: 크리스탈베이지, 사각싱크볼 — 선택)")
    p_drive.add_argument("--date", help="날짜 YYYYMMDD (미지정 시 오늘 한국 날짜)")
    p_drive.add_argument("--folder-id", default=DEFAULT_REELS_DRIVE_FOLDER_ID, help="완성_릴스 드라이브 폴더 ID")

    for name, help_txt in (
        ("dry-run", "실제 업로드 없이 제목·캡션·빈칸·영상 규격 사전 검증"),
        ("publish", "유튜브 쇼츠 실제 자동 업로드 (기본: youtube 전용)"),
    ):
        sp = sub.add_parser(name, help=help_txt)
        sp.add_argument("--video", required=True, help="업로드할 MP4 파일 경로")
        sp.add_argument("--caption-file", help="캡션 텍스트 파일(.txt) 경로")
        sp.add_argument("--caption", help="캡션 문자열 직접 전달")
        sp.add_argument("--yt-title", help="유튜브 쇼츠 제목 직접 지정 (미지정 시 캡션 첫 줄에서 자동 생성)")
        sp.add_argument("--yt-description", help="유튜브 쇼츠 설명 직접 지정")
        sp.add_argument(
            "--privacy",
            choices=["public", "unlisted", "private"],
            default="public",
            help="유튜브 공개 범위 (기본: public)",
        )
        sp.add_argument(
            "--allow-placeholders",
            action="store_true",
            help="{{시공 기간}} 같은 빈칸이 있어도 강제 허용 (기본은 차단)",
        )
        if name == "publish":
            sp.add_argument(
                "--targets",
                choices=["youtube", "instagram", "both"],
                default="youtube",
                help="업로드 대상 플랫폼 (기본: youtube 전용 — 인스타 자동 게시 안 함)",
            )
            sp.add_argument("--no-feed", action="store_true", help="인스타 피드 제외")
            sp.add_argument("--thumb-offset-ms", type=int, help="커버 프레임 시점(ms)")
            sp.add_argument("--ig-video-url", help="임시 영상 URL")
            sp.add_argument("--receipt-out", help="업로드 결과 영수증 JSON 저장 경로")
            sp.add_argument("--no-gdrive-sync", action="store_true", help="드라이브 동기화 생략")

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "status":
            return cmd_status(args)
        if args.command == "setup":
            return cmd_setup(args)
        if args.command == "yt-auth-url":
            return cmd_yt_auth_url(args)
        if args.command == "yt-finish-auth":
            return cmd_yt_finish_auth(args)
        if args.command == "save-drive":
            return cmd_save_drive(args)
        if args.command == "dry-run":
            return cmd_dry_run(args)
        if args.command == "publish":
            return cmd_publish(args)
    except (VaultError, CaptionValidationError, YouTubeUploadError, InstagramUploadError, RuntimeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
