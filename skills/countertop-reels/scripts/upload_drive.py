#!/usr/bin/env python3
"""
상판연구소(대표 이원표) 완성 릴스 영상 Google Drive 전용 업로더.

원칙:
- 코드·대본·캡션은 GitHub(cousin-sangpan-ai)에서 관리하고,
  완성된 대용량 MP4 영상은 오직 Google Drive(`이원표 / 완성_릴스`) + Instagram으로만 올린다.
- 기존 파일 삭제(trash)나 전체공개 권한 변경(--type anyone)은 절대 수행하지 않는다.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_ROOT_FOLDER_ID = "1j7N2k882kLqYzmGzTMmBQpmryAczXK0m"      # 이원표 공유 폴더
DEFAULT_REELS_FOLDER_ID = "1Sj1zxqo0RrQvo-NRBoN2CB3dtUZ7bKr3"     # 이원표 / 완성_릴스 폴더


def find_gdrive_bin() -> str:
    for cand in (
        "gdrive",
        "/opt/antigravity/bin/gdrive",
        "/opt/antigravity/plugins/gdrive/skills/gdrive/scripts/gdrive",
    ):
        found = shutil.which(cand)
        if found:
            return found
        if Path(cand).is_file():
            return cand
    raise RuntimeError("gdrive CLI를 찾을 수 없습니다. Google Drive 플러그인이 연결되어 있는지 확인해 주세요.")


def ensure_reels_folder(gbin: str, folder_id: str | None, root_folder_id: str = DEFAULT_ROOT_FOLDER_ID) -> str:
    if folder_id:
        return folder_id
    raw = subprocess.check_output([gbin, "readonly", "ls", root_folder_id, "--max", "100", "--json"]).decode("utf-8")
    items = json.loads(raw)
    if isinstance(items, dict):
        items = items.get("files") or items.get("items") or []
    for it in items:
        if it.get("mimeType") == "application/vnd.google-apps.folder" and it.get("name") == "완성_릴스":
            return str(it["id"])
    out = subprocess.check_output([gbin, "mutate", "mkdir", "완성_릴스", "--parent", root_folder_id]).decode("utf-8")
    m = re.search(r"([A-Za-z0-9_-]{20,})", out)
    if not m:
        raise RuntimeError(f"완성_릴스 폴더 생성 결과를 확인하지 못했습니다: {out}")
    return m.group(1)


def parse_uploaded_id(output: str) -> str | None:
    try:
        data = json.loads(output)
        if isinstance(data, dict) and data.get("id"):
            return str(data["id"])
    except Exception:
        pass
    for pat in (
        r"/file/d/([A-Za-z0-9_-]{20,})",
        r"(?:id|ID)\s*[:=]\s*([A-Za-z0-9_-]{20,})",
        r"\(([A-Za-z0-9_-]{25,})\)",
    ):
        m = re.search(pat, output)
        if m:
            return m.group(1)
    tokens = re.findall(r"\b([A-Za-z0-9_-]{28,44})\b", output)
    return tokens[0] if tokens else None


def upload_one(gbin: str, local_path: Path, parent_id: str, mime_type: str | None = None) -> dict:
    cmd = [gbin, "mutate", "upload", str(local_path), "--parent", parent_id]
    if mime_type:
        cmd.extend(["--mime-type", mime_type])
    out = subprocess.check_output(cmd, stderr=subprocess.STDOUT).decode("utf-8", errors="replace").strip()
    fid = parse_uploaded_id(out)
    web_url = f"https://drive.google.com/file/d/{fid}/view" if fid else ""
    if fid:
        try:
            url_out = subprocess.check_output([gbin, "readonly", "url", fid]).decode("utf-8").strip()
            if url_out.startswith("http"):
                web_url = url_out.splitlines()[0].strip()
        except Exception:
            pass
    return {
        "name": local_path.name,
        "id": fid or "",
        "url": web_url,
        "raw_output": out,
    }


def upload_reel_bundle(
    video_path: Path,
    caption_path: Path | None = None,
    folder_id: str = DEFAULT_REELS_FOLDER_ID,
    dry_run: bool = False,
) -> dict:
    if not video_path.is_file():
        raise FileNotFoundError(f"업로드할 MP4 파일을 찾을 수 없습니다: {video_path}")
    size_mb = video_path.stat().st_size / (1024 * 1024)
    gbin = find_gdrive_bin()

    if dry_run:
        status = subprocess.check_output([gbin, "auth", "status"], stderr=subprocess.STDOUT).decode("utf-8", errors="replace")
        logged_in = "Logged in" in status
        return {
            "dry_run": True,
            "logged_in": logged_in,
            "target_folder_id": folder_id,
            "video": str(video_path),
            "video_size_mb": round(size_mb, 2),
            "caption": str(caption_path) if (caption_path and caption_path.is_file()) else None,
        }

    target_folder = ensure_reels_folder(gbin, folder_id)
    vid_res = upload_one(gbin, video_path, target_folder, mime_type="video/mp4")
    cap_res = None
    if caption_path and caption_path.is_file():
        cap_res = upload_one(gbin, caption_path, target_folder, mime_type="text/plain")

    return {
        "dry_run": False,
        "target_folder_id": target_folder,
        "target_folder_url": f"https://drive.google.com/drive/folders/{target_folder}",
        "video": vid_res,
        "video_size_mb": round(size_mb, 2),
        "caption": cap_res,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="상판연구소 완성 릴스 MP4 + 캡션 Google Drive(`완성_릴스`) 업로더")
    p.add_argument("--video", required=True, help="업로드할 완성 릴스 MP4 파일 경로")
    p.add_argument("--caption", default="", help="함께 백업할 캡션 .txt 파일 경로 (선택)")
    p.add_argument(
        "--folder-id",
        default=DEFAULT_REELS_FOLDER_ID,
        help=f"업로드 대상 드라이브 폴더 ID (기본: 이원표/완성_릴스 {DEFAULT_REELS_FOLDER_ID})",
    )
    p.add_argument("--dry-run", action="store_true", help="실제 업로드 없이 드라이브 인증 및 파일 상태만 점검")
    p.add_argument("--json", action="store_true", help="결과를 JSON으로 출력")
    args = p.parse_args(argv)

    video_path = Path(args.video).expanduser().resolve()
    caption_path = Path(args.caption).expanduser().resolve() if args.caption else None
    result = upload_reel_bundle(video_path, caption_path, folder_id=args.folder_id, dry_run=args.dry_run)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if result["dry_run"]:
        print(f"[drive] DRY-RUN 점검 완료 (로그인={result['logged_in']}, 용량={result['video_size_mb']} MB)")
        print(f"  - 대상 폴더 ID : {result['target_folder_id']}")
        print(f"  - 영상 파일    : {result['video']}")
        if result["caption"]:
            print(f"  - 캡션 파일    : {result['caption']}")
        return 0

    print(f"[drive] 업로드 완료! ({result['video_size_mb']} MB)")
    print(f"  - 완성_릴스 폴더 : {result['target_folder_url']}")
    print(f"  - 영상 바로보기  : {result['video']['url'] or result['video']['raw_output']}")
    if result["caption"]:
        print(f"  - 캡션 파일      : {result['caption']['url'] or result['caption']['raw_output']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
