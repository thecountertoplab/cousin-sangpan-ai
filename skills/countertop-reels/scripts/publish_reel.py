#!/usr/bin/env python3
"""
상판연구소(대표 이원표) 통합 배포 스크립트 — "영상은 드라이브 + 인스타로만!"

기능:
1. 완성된 MP4 영상과 캡션의 인스타 릴스 규격·AI말투·해시태그 자동 검증
2. Google Drive `이원표 / 완성_릴스` 폴더로 MP4 + 캡션 안전 업로드 및 모바일 다운로드 링크 출력
3. 스마트폰 10초 인스타 업로드 안내 (또는 공식 Meta Graph API 설정 시 `--ig-publish` 직접 게시)
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import instagram_reels as ig_mod  # noqa: E402
import upload_drive as drive_mod  # noqa: E402


def run_node_caption_checks(caption_path: Path) -> None:
    node = shutil.which("node")
    if not node or not caption_path.is_file():
        return
    skills_root = SKILL_DIR.parent
    cap_js = skills_root / "ig-caption-ko" / "caption-check.js"
    det_js = skills_root / "ig-human-ko" / "detect.js"
    if cap_js.is_file():
        subprocess.run([node, str(cap_js), str(caption_path)], check=False)
    if det_js.is_file():
        subprocess.run([node, str(det_js), str(caption_path)], check=False)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="완성 릴스 영상을 Google Drive(`완성_릴스`) + Instagram으로 배포")
    p.add_argument("--video", required=True, help="완성된 릴스 MP4 경로")
    p.add_argument("--caption", default="", help="인스타 캡션 .txt 파일 경로")
    p.add_argument(
        "--drive-folder",
        default=drive_mod.DEFAULT_REELS_FOLDER_ID,
        help=f"드라이브 업로드 폴더 ID (기본: 완성_릴스 {drive_mod.DEFAULT_REELS_FOLDER_ID})",
    )
    p.add_argument("--skip-drive", action="store_true", help="드라이브 업로드 생략")
    p.add_argument("--ig-publish", action="store_true", help="공식 Meta Instagram Graph API로 직접 게시")
    p.add_argument("--ig-video-url", default="", help="공식 Graph API 게시용 HTTPS 영상 URL")
    p.add_argument("--dry-run", action="store_true", help="실제 업로드 없이 드라이브·인스타 사전 점검만 실행")
    args = p.parse_args(argv)

    video_path = Path(args.video).expanduser().resolve()
    caption_path = Path(args.caption).expanduser().resolve() if args.caption else None
    caption_text = caption_path.read_text(encoding="utf-8").strip() if (caption_path and caption_path.is_file()) else ""

    print("=== [1/3] 인스타그램 릴스 영상·캡션 규격 점검 ===", flush=True)
    v_info = ig_mod.probe_reels_video(video_path)
    print(f"  - 영상 규격: {v_info['width']}x{v_info['height']} · {v_info['duration']}초 · {v_info['size_mb']} MB ({'정상' if v_info['ok'] else '확인 필요'})")
    if caption_path and caption_path.is_file():
        c_info = ig_mod.validate_caption_text(caption_text)
        print(f"  - 캡션 요약: {c_info['length']}자 · 해시태그 {len(c_info['hashtags'])}개 ({'정상' if c_info['ok'] else '확인 필요'})")
        run_node_caption_checks(caption_path)

    drive_res = None
    if not args.skip_drive:
        print("\n=== [2/3] Google Drive `완성_릴스` 업로드 ===", flush=True)
        drive_res = drive_mod.upload_reel_bundle(
            video_path=video_path,
            caption_path=caption_path,
            folder_id=args.drive_folder,
            dry_run=args.dry_run,
        )
        if args.dry_run:
            print(f"  - [DRY-RUN] 드라이브 로그인={drive_res['logged_in']} · 대상 폴더={drive_res['target_folder_id']}")
        else:
            print(f"  - 영상 링크: {drive_res['video']['url']}")
            print(f"  - 폴더 링크: {drive_res['target_folder_url']}")

    print("\n=== [3/3] Instagram 릴스 업로드 ===", flush=True)
    if args.ig_publish and not args.dry_run:
        env_map = ig_mod.load_env_file(ig_mod.DEFAULT_ENV_PATH)
        ig_uid = env_map.get("IG_USER_ID", "")
        ig_tok = env_map.get("IG_ACCESS_TOKEN", "")
        res = ig_mod.publish_via_graph_api(ig_uid, ig_tok, args.ig_video_url, caption_text)
        print(f"  - 공식 Graph API 게시 완료: {res.get('permalink') or res['media_id']}")
    else:
        print("  - 스마트폰에서 위 드라이브 영상 링크 열기 -> 영상 저장 -> 인스타그램 릴스 업로드 & 아래 캡션 붙여넣기!")
        if caption_text:
            print("\n--- [복사·붙여넣기용 인스타 캡션] ---")
            print(caption_text)
            print("------------------------------------")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
