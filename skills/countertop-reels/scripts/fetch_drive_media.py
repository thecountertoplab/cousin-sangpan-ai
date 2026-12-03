#!/usr/bin/env python3
"""
구글 드라이브(이원표 공유 폴더) 날짜·시간대(KST)·현장 키워드 기반 사진/영상 자동 수집기.

예시:
  # 오늘 오전 9시~오후 3시 사이 올라온 현장 사진·영상만 내려받기
  python3 fetch_drive_media.py --date today --time 09:00-15:00 --out-dir /tmp/today_job

  # 특정 날짜 + 파일/폴더명 키워드('강남')로 필터링해 미리보기(--dry-run)
  python3 fetch_drive_media.py --date 2026-12-03 --name-contains 강남 --dry-run
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))
DEFAULT_FOLDER_ID = "1j7N2k882kLqYzmGzTMmBQpmryAczXK0m"  # 이원표 공유 폴더

MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".mp4", ".mov", ".m4v"}
SKIP_FOLDER_KEYWORDS = ("완성_릴스", "완성_쇼츠", "릴스_스킬", "kitchen-reels-project", "output", "preview")
SKIP_FILE_KEYWORDS = ("릴스_30초", "실사영상스타일", "스킬팩", "preview_")


def _gdrive_bin() -> str:
    for cand in ("gdrive", "/opt/antigravity/bin/gdrive", "/opt/antigravity/plugins/gdrive/skills/gdrive/scripts/gdrive"):
        if shutil.which(cand) or Path(cand).is_file():
            return cand
    raise RuntimeError("gdrive CLI를 찾을 수 없습니다. Google Drive 플러그인 연결을 확인해 주세요.")


def list_drive_items(folder_id: str, recursive: bool = True, max_depth: int = 3) -> list[dict]:
    gbin = _gdrive_bin()
    results: list[dict] = []

    def _walk(fid: str, rel_prefix: str, depth: int) -> None:
        raw = subprocess.check_output([gbin, "readonly", "ls", fid, "--max", "200", "--json"]).decode("utf-8")
        items = json.loads(raw)
        if isinstance(items, dict):
            items = items.get("files") or items.get("items") or []
        for it in items:
            name = str(it.get("name") or "")
            mime = str(it.get("mimeType") or "")
            iid = str(it.get("id") or "")
            if not iid or not name:
                continue
            if mime == "application/vnd.google-apps.folder":
                if not recursive or depth >= max_depth:
                    continue
                if any(k in name for k in SKIP_FOLDER_KEYWORDS):
                    continue
                _walk(iid, f"{rel_prefix}/{name}".strip("/"), depth + 1)
                continue

            ext = Path(name).suffix.lower()
            is_media = ext in MEDIA_EXTS or mime.startswith("image/") or mime.startswith("video/")
            if not is_media:
                continue
            if any(k in name for k in SKIP_FILE_KEYWORDS):
                continue

            it["_rel_folder"] = rel_prefix
            results.append(it)

    _walk(folder_id, "", 0)
    return results


def parse_drive_kst(item: dict) -> dt.datetime | None:
    for key in ("createdTime", "modifiedTime", "modified_time", "created_time"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            try:
                iso = val.strip().replace("Z", "+00:00")
                return dt.datetime.fromisoformat(iso).astimezone(KST)
            except ValueError:
                continue
    return None


def parse_date_arg(date_arg: str) -> dt.date | None:
    s = (date_arg or "").strip().lower()
    if not s or s in ("all", "전체"):
        return None
    now_kst = dt.datetime.now(KST).date()
    if s in ("today", "오늘"):
        return now_kst
    if s in ("yesterday", "어제"):
        return now_kst - dt.timedelta(days=1)
    return dt.date.fromisoformat(s)


def parse_time_range(time_arg: str) -> tuple[dt.time, dt.time] | None:
    s = (time_arg or "").strip()
    if not s or s in ("all", "전체"):
        return None
    parts = [p.strip() for p in s.replace("~", "-").split("-") if p.strip()]
    if len(parts) != 2:
        raise ValueError(f"시간대 형식은 HH:MM-HH:MM 이어야 합니다 (입력값: {time_arg})")

    def _pt(x: str) -> dt.time:
        hhmm = x.split(":")
        h = int(hhmm[0])
        m = int(hhmm[1]) if len(hhmm) > 1 else 0
        return dt.time(hour=h, minute=m)

    return _pt(parts[0]), _pt(parts[1])


def filter_items(
    items: list[dict],
    target_date: dt.date | None,
    time_range: tuple[dt.time, dt.time] | None,
    name_contains: str | None,
) -> list[dict]:
    out: list[dict] = []
    kw = (name_contains or "").strip().lower()
    for it in items:
        full_label = f"{it.get('_rel_folder', '')}/{it.get('name', '')}".lower()
        if kw and kw not in full_label:
            continue
        ts = parse_drive_kst(it)
        if target_date is not None:
            if ts is None or ts.date() != target_date:
                continue
        if time_range is not None:
            if ts is None:
                continue
            t0, t1 = time_range
            cur_t = ts.time().replace(second=0, microsecond=0)
            if not (t0 <= cur_t <= t1):
                continue
        it["_kst"] = ts.strftime("%Y-%m-%d %H:%M") if ts else "unknown"
        out.append(it)
    out.sort(key=lambda x: (x.get("_kst", ""), x.get("name", "")))
    return out


def download_items(items: list[dict], out_dir: Path) -> list[Path]:
    gbin = _gdrive_bin()
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    for it in items:
        rel = it.get("_rel_folder") or ""
        sub = out_dir / rel if rel else out_dir
        sub.mkdir(parents=True, exist_ok=True)
        dst = sub / it["name"]
        subprocess.check_call([gbin, "readonly", "download", it["id"], "--out", str(dst)])
        saved.append(dst)
    return saved


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="이원표 구글 드라이브 날짜·시간대(KST) 기준 사진/영상 자동 수집")
    p.add_argument("--folder-id", default=DEFAULT_FOLDER_ID, help=f"드라이브 폴더 ID (기본: 이원표 {DEFAULT_FOLDER_ID})")
    p.add_argument("--date", default="all", help="날짜 필터: today(오늘), yesterday(어제), YYYY-MM-DD, all(전체)")
    p.add_argument("--time", default="", help="KST 시간대 필터 (예: 09:00-15:00)")
    p.add_argument("--name-contains", default="", help="파일명 또는 하위 폴더명 키워드 (예: 강남, before)")
    p.add_argument("--no-recursive", action="store_true", help="하위 폴더 탐색 안 함")
    p.add_argument("--out-dir", default="/tmp/drive_job_media", help="내려받을 로컬 폴더")
    p.add_argument("--dry-run", action="store_true", help="다운로드 없이 일치 항목만 출력")
    args = p.parse_args(argv)

    target_date = parse_date_arg(args.date)
    time_range = parse_time_range(args.time)

    print(f"[drive] 폴더 스캔 중... (ID: {args.folder_id})", flush=True)
    all_items = list_drive_items(args.folder_id, recursive=not args.no_recursive)
    matched = filter_items(all_items, target_date, time_range, args.name_contains)
    print(f"[drive] 전체 미디어 {len(all_items)}건 중 조건 일치: {len(matched)}건", flush=True)
    for it in matched[:30]:
        rel = f"{it['_rel_folder']}/" if it.get("_rel_folder") else ""
        print(f"  - [{it['_kst']} KST] {rel}{it['name']} ({it.get('mimeType', '')})")
    if len(matched) > 30:
        print(f"  ... 외 {len(matched) - 30}건")

    if args.dry_run:
        return 0
    if not matched:
        raise SystemExit("조건에 맞는 사진/영상이 드라이브에 없습니다. 날짜(--date)나 시간대(--time)를 확인해 주세요.")

    saved = download_items(matched, Path(args.out_dir).expanduser().resolve())
    print(f"[drive] 다운로드 완료: {len(saved)}건 -> {Path(args.out_dir).resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
