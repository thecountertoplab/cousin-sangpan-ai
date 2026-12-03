#!/usr/bin/env python3
"""
상판연구소(대표 이원표) 사진·영상 통합 원클릭 30초 비포/애프터 릴스 & 유튜브 쇼츠 자동 제작기 (V5).

사진(JPG/PNG/HEIC) 2장 이상, 또는 폰 촬영 영상(MP4/MOV)이나 사진+영상 혼합 폴더,
또는 구글 드라이브 날짜·시간대(--drive-folder --date today --time 09:00-15:00)만 넘기면:
1. 시공 전(Before) / 시공 후(After) 자동 분류 (폴더명 -> 파일명 -> EXIF/촬영시각 -> 비율·밝기 순)
2. 대표 컷 자동 선별 (영상은 선명한 구간 자동 컷편집, 사진은 3D 깊이 패럴랙스 + 짐벌 모션)
3. 확실한 BEFORE -> AFTER 클라이맥스 전환 + 메인(상판·싱크볼·수전) 강조 + 타일·도어 협업 자연 안내
4. 30초 세로형 MP4(1080x1920, 20MB 미만, Supertone M3 보이스 + 122 BPM BGM) 렌더링
5. 인스타 캡션(.txt) + 유튜브 쇼츠 메타(.json) 생성 및 선택 시 쇼츠 업로드(--upload-shorts)

100% 자체 코드 렌더링 (외부 AI 영상 생성 도구·유료 크레딧 미사용).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

try:
    import pillow_heif  # type: ignore

    pillow_heif.register_heif_opener()
except Exception:
    pass

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
REPO_ROOT = SKILL_DIR.parent.parent
RENDER_EDITORIAL = SCRIPT_DIR / "render_reel.py"
RENDER_CINEMA = SCRIPT_DIR / "render_cinema_reel.py"
DRIVE_FETCHER = SCRIPT_DIR / "fetch_drive_media.py"
DRIVE_UPLOADER = SCRIPT_DIR / "upload_drive.py"
IG_PUBLISHER = SCRIPT_DIR / "instagram_reels.py"
YOUTUBE_UPLOADER = SCRIPT_DIR / "youtube_shorts.py"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic", ".heif"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS

BEFORE_DIR_TOKENS = ("before", "시공전", "시공 전", "작업전", "작업 전", "철거전", "전", "old")
AFTER_DIR_TOKENS = ("after", "시공후", "시공 후", "작업후", "작업 후", "완성", "완료", "후", "new")
BEFORE_NAME_RE = re.compile(r"(before|시공전|작업전|교체전|old|(?:^|[_\-\s])전(?:$|[_\-\s\d.]))", re.I)
AFTER_NAME_RE = re.compile(r"(after|시공후|작업후|교체후|완성|완료|new|(?:^|[_\-\s])후(?:$|[_\-\s\d.]))", re.I)
DURATION_RE = re.compile(r"(반나절|반일|하루|당일|[1-5]\s*일|[1-9]\s*시간(?:\s*반)?)")


@dataclass
class MediaInfo:
    path: Path
    rel_key: str
    is_video: bool
    thumb_key: str  # 영상인 경우 추출된 대표 JPG 경로(엔딩 BEFORE/AFTER 썸네일용)
    width: int
    height: int
    luma: float
    sharpness: float
    hist: np.ndarray
    ts: float | None


def parse_exif_timestamp(im: Image.Image) -> float | None:
    try:
        exif = im.getexif()
        if not exif:
            return None
        for tag_id in (36867, 36868, 306):
            val = exif.get(tag_id)
            if isinstance(val, str) and val.strip():
                try:
                    return dt.datetime.strptime(val.strip()[:19], "%Y:%m:%d %H:%M:%S").timestamp()
                except ValueError:
                    continue
    except Exception:
        return None
    return None


def parse_video_creation_ts(video_path: Path) -> float | None:
    try:
        raw = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-show_entries", "format_tags=creation_time",
                "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
            ]
        ).decode("utf-8").strip()
        if raw:
            return dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except Exception:
        pass
    try:
        return video_path.stat().st_mtime
    except OSError:
        return None


def extract_video_thumb(video_path: Path, thumb_dir: Path) -> Path:
    thumb_dir.mkdir(parents=True, exist_ok=True)
    dst = thumb_dir / f"vthumb_{video_path.stem}.jpg"
    if not dst.is_file():
        subprocess.check_call(
            [
                "ffmpeg", "-y", "-v", "error", "-ss", "0.5", "-i", str(video_path),
                "-frames:v", "1", "-q:v", "3", str(dst),
            ]
        )
        if not dst.is_file():
            subprocess.check_call(
                ["ffmpeg", "-y", "-v", "error", "-i", str(video_path), "-frames:v", "1", "-q:v", "3", str(dst)]
            )
    return dst


def analyze_media(path: Path, base_dir: Path, thumb_dir: Path) -> MediaInfo:
    is_vid = path.suffix.lower() in VIDEO_EXTS
    img_path = extract_video_thumb(path, thumb_dir) if is_vid else path
    ts = parse_video_creation_ts(path) if is_vid else None

    try:
        with Image.open(img_path) as raw:
            if not is_vid:
                ts = parse_exif_timestamp(raw)
            im = ImageOps.exif_transpose(raw).convert("RGB")
            w, h = im.size
            thumb = im.copy()
            thumb.thumbnail((256, 256), Image.Resampling.BILINEAR)
    except Exception as exc:
        if path.suffix.lower() in (".heic", ".heif"):
            raise RuntimeError(
                f"아이폰 HEIC 사진({path.name})을 열 수 없습니다. JPG로 변환하거나 `pip install pillow-heif`를 설치해 주세요."
            ) from exc
        raise RuntimeError(f"미디어를 읽을 수 없습니다: {path} ({exc})") from exc

    gray = thumb.convert("L")
    luma = float(np.asarray(gray, dtype=np.float32).mean())
    edges = gray.filter(ImageFilter.FIND_EDGES)
    sharpness = float(np.asarray(edges, dtype=np.float32).var())

    arr = np.asarray(thumb, dtype=np.uint8)
    hists = [np.histogram(arr[:, :, ch], bins=8, range=(0, 256))[0].astype(np.float32) for ch in range(3)]
    hist = np.concatenate(hists)
    hist /= max(1.0, float(hist.sum()))

    try:
        rel_key = path.resolve().relative_to(base_dir.resolve()).as_posix()
    except ValueError:
        rel_key = str(path.resolve())
    thumb_key = str(img_path.resolve()) if is_vid else rel_key

    return MediaInfo(
        path=path.resolve(),
        rel_key=rel_key,
        is_video=is_vid,
        thumb_key=thumb_key,
        width=w,
        height=h,
        luma=luma,
        sharpness=sharpness,
        hist=hist,
        ts=ts,
    )


def collect_media(inputs: list[Path]) -> tuple[list[Path], Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    skip_dirs = {"reels_out", "previews", "render_work", "cinema_work", "__pycache__", ".git", "work", "vthumbs"}

    def _add(p: Path) -> None:
        rp = p.resolve()
        if rp in seen:
            return
        if rp.name.startswith(".") or rp.name.lower().startswith(("preview_", "vthumb_")):
            return
        if rp.suffix.lower() in MEDIA_EXTS and rp.is_file():
            seen.add(rp)
            found.append(rp)

    for inp in inputs:
        p = inp.expanduser().resolve()
        if p.is_file():
            _add(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if any(part.lower() in skip_dirs for part in child.relative_to(p).parts[:-1]):
                    continue
                if child.is_file():
                    _add(child)
        else:
            raise FileNotFoundError(f"경로를 찾을 수 없습니다: {inp}")

    if len(inputs) == 1 and inputs[0].expanduser().resolve().is_dir():
        base_dir = inputs[0].expanduser().resolve()
    elif found:
        common = Path(found[0]).parent
        for f in found[1:]:
            while common not in f.parents and common != f.parent:
                common = common.parent
        base_dir = common
    else:
        base_dir = Path.cwd()
    return sorted(found), base_dir


def _dir_role(path: Path, base_dir: Path) -> str | None:
    try:
        parts = [p.lower().strip() for p in path.relative_to(base_dir).parts[:-1]]
    except ValueError:
        parts = [path.parent.name.lower().strip()]
    for part in reversed(parts):
        if any(tok == part or tok in part for tok in BEFORE_DIR_TOKENS if len(tok) > 1) or part == "전":
            return "before"
        if any(tok == part or tok in part for tok in AFTER_DIR_TOKENS if len(tok) > 1) or part == "후":
            return "after"
    return None


def _cluster_by_res_or_luma(infos: list[MediaInfo]) -> tuple[list[MediaInfo], list[MediaInfo], str]:
    groups: dict[tuple[float, int], list[MediaInfo]] = {}
    for info in infos:
        ar = round(info.width / max(1, info.height), 1)
        scale = max(info.width, info.height) // 500
        groups.setdefault((ar, scale), []).append(info)

    ordered = sorted(groups.values(), key=len, reverse=True)
    if len(ordered) >= 2 and (len(ordered[0]) + len(ordered[1])) >= int(len(infos) * 0.85):
        g0, g1 = ordered[0], ordered[1]
        m0 = float(np.mean([i.luma for i in g0]))
        m1 = float(np.mean([i.luma for i in g1]))
        return (g0, g1, "해상도·밝기 자동 군집") if m0 <= m1 else (g1, g0, "해상도·밝기 자동 군집")

    by_luma = sorted(infos, key=lambda i: i.luma)
    if len(by_luma) == 2:
        return [by_luma[0]], [by_luma[1]], "2건 밝기 비교(어두운 컷=전, 밝은 컷=후)"

    best_gap, best_idx = -1.0, max(1, len(by_luma) // 2)
    for idx in range(1, len(by_luma)):
        gap = by_luma[idx].luma - by_luma[idx - 1].luma
        if gap > best_gap:
            best_gap, best_idx = gap, idx
    return by_luma[:best_idx], by_luma[best_idx:], "밝기 변화 자동 분류"


def classify_media(
    infos: list[MediaInfo],
    base_dir: Path,
    thumb_dir: Path,
    explicit_before: list[Path] | None = None,
    explicit_after: list[Path] | None = None,
    swap: bool = False,
) -> tuple[list[MediaInfo], list[MediaInfo], str]:
    """
    shortcut: 폴더명/파일명/EXIF/해상도 군집이 모두 없는 무라벨 미디어 묶음은 밝기(luma) 분기로 전·후를 추정한다.
    전·후 밝기가 비슷하거나 반전된 현장은 --swap, before/after 하위 폴더, 또는 --before/--after로 지정한다.
    """
    if explicit_before or explicit_after:
        b_paths, _ = collect_media(explicit_before or [])
        a_paths, _ = collect_media(explicit_after or [])
        b_set, a_set = set(b_paths), set(a_paths)
        b_list = [i for i in infos if i.path in b_set] or [analyze_media(p, base_dir, thumb_dir) for p in b_paths]
        a_list = [i for i in infos if i.path in a_set] or [analyze_media(p, base_dir, thumb_dir) for p in a_paths]
        reason = "사용자 지정(--before/--after)"
    else:
        b_dir = [i for i in infos if _dir_role(i.path, base_dir) == "before"]
        a_dir = [i for i in infos if _dir_role(i.path, base_dir) == "after"]
        if b_dir and a_dir:
            b_list, a_list, reason = b_dir, a_dir, "하위 폴더명(before/after)"
        else:
            b_name = [i for i in infos if BEFORE_NAME_RE.search(i.path.stem)]
            a_name = [i for i in infos if AFTER_NAME_RE.search(i.path.stem) and i not in b_name]
            if b_name and a_name:
                b_list, a_list, reason = b_name, a_name, "파일명 키워드(전/후)"
            else:
                with_ts = sorted([i for i in infos if i.ts is not None], key=lambda x: x.ts or 0.0)
                if len(with_ts) >= max(2, int(len(infos) * 0.8)):
                    gaps = [(with_ts[k + 1].ts - with_ts[k].ts, k + 1) for k in range(len(with_ts) - 1)]
                    max_gap, split_idx = max(gaps, key=lambda x: x[0])
                    if max_gap >= 900.0:
                        b_list, a_list = with_ts[:split_idx], with_ts[split_idx:]
                        reason = f"촬영시각 간격({max_gap / 60:.0f}분 차이)"
                    else:
                        b_list, a_list, reason = _cluster_by_res_or_luma(infos)
                else:
                    b_list, a_list, reason = _cluster_by_res_or_luma(infos)

    if swap:
        b_list, a_list = a_list, b_list
        reason += " + --swap 반전"

    if not b_list or not a_list:
        raise RuntimeError("시공 전(Before) 1건 이상, 시공 후(After) 1건 이상이 필요합니다.")
    return b_list, a_list, reason


def pick_diverse_shots(pool: list[MediaInfo], count: int) -> list[MediaInfo]:
    """실제 영상 클립 우선 + 선명도·색감 다양성 기준으로 겹치지 않게 선별."""
    ranked = sorted(pool, key=lambda x: (1 if x.is_video else 0, x.sharpness), reverse=True)
    if len(ranked) == 1:
        return [ranked[0]] * count

    selected: list[MediaInfo] = [ranked[0]]
    remaining = ranked[1:]
    while len(selected) < count and remaining:
        best_idx, best_score = 0, -1.0
        max_sharp = max(r.sharpness for r in remaining) or 1.0
        for idx, cand in enumerate(remaining):
            min_dist = min(float(np.abs(cand.hist - s.hist).sum()) for s in selected)
            vid_bonus = 0.20 if cand.is_video else 0.0
            score = min_dist * 0.65 + (cand.sharpness / max_sharp) * 0.25 + vid_bonus
            if score > best_score:
                best_score, best_idx = score, idx
        selected.append(remaining.pop(best_idx))

    while len(selected) < count:
        selected.append(selected[len(selected) % len(ranked)])
    return selected


def parse_collab(collab_arg: str | None, memo: str) -> set[str]:
    result: set[str] = set()
    if collab_arg:
        raw = collab_arg.strip().lower()
        if raw in ("none", "없음", "no", "x", "-"):
            return set()
        for token in re.split(r"[,+/|\s]+", raw):
            if token in ("tile", "타일", "벽타일", "벽"):
                result.add("tile")
            elif token in ("door", "도어", "문짝", "문", "필름", "시트지"):
                result.add("door")
        return result
    if memo:
        if re.search(r"타일", memo):
            result.add("tile")
        if re.search(r"도어|문짝", memo):
            result.add("door")
    return result


def parse_duration_from_memo(memo: str) -> str:
    if not memo:
        return "{{시공 기간}}"
    m = DURATION_RE.search(memo)
    return m.group(1).strip() if m else "{{시공 기간}}"


def josa(word: str, kind: str) -> str:
    text = word.strip()
    if not text:
        return text
    last = text[-1]
    has_batchim, is_rieul = False, False
    if "가" <= last <= "힣":
        jong = (ord(last) - 0xAC00) % 28
        has_batchim = jong != 0
        is_rieul = jong == 8
    if kind == "으로":
        return text + ("로" if (not has_batchim or is_rieul) else "으로")
    if kind == "이었":
        return text + ("이었" if has_batchim else "였")
    if kind == "이":
        return text + ("이" if has_batchim else "가")
    return text


def build_common_texts(collab: set[str], args: argparse.Namespace) -> dict:
    has_tile = "tile" in collab
    has_door = "door" in collab
    brand = args.brand
    before_top, after_top = args.before_top, args.after_top
    before_sink, after_sink = args.before_sink, args.after_sink
    before_faucet, after_faucet = args.before_faucet, args.after_faucet
    duration_text = parse_duration_from_memo(args.memo or "")

    outro_rows = [
        ["주방 상판", f"{before_top} → {after_top}"],
        ["싱크볼", f"{before_sink} → {after_sink}"],
        ["수도꼭지", f"{before_faucet} → {after_faucet}"],
    ]

    if has_tile and has_door:
        reveal_sub = "시공 후 · 메인 3곳 + 타일·도어 협업"
        collab_line = "이번 집은 파트너 협업으로 벽 타일과 도어까지 함께 맞췄어요."
        collab_opt_tts = "필요하시면 벽 타일이나 도어 교체도 파트너와 협업해 함께 진행해 드려요."
        outro_rows.append(["협업 시공", "벽 타일 · 싱크대 도어 파트너 협업 완료"])
        outro_h2 = "필요하면 타일·도어도 함께."
        cap_hook = "싱크대 통째로 안 뜯고 메인 3곳과 타일·도어 협업으로 바꾼 주방 상판 교체, 궁금하면 댓글에 '상판' 남겨 주세요."
        cap_collab = (
            f"{brand}는 주방 상판, 싱크볼, 수도꼭지 3가지가 메인 전문이거든요. "
            "제가 현장에 가 보니 기존 수납장 틀은 멀쩡해서 그대로 살렸고, 이번 집은 전문 파트너와 협업해 벽 타일과 도어까지 함께 맞췄어요."
        )
        shorts_title = "싱크대 안 뜯고 상판·싱크볼·수전 + 타일·도어 협업 전후 #Shorts"
    elif has_tile:
        reveal_sub = "시공 후 · 메인 3곳 + 벽 타일 협업"
        collab_line = "이번 집은 파트너 협업으로 벽 타일도 함께 맞췄어요."
        collab_opt_tts = "필요하시면 벽 타일이나 도어 교체도 파트너와 협업해 함께 진행해 드려요."
        outro_rows.append(["협업 시공", "벽 타일 함께 교체 완료 · 도어 교체도 협업 가능"])
        outro_h2 = "필요하면 타일·도어도 함께."
        cap_hook = "싱크대 다 안 뜯고 메인 3곳과 벽 타일 협업으로 바꾼 주방 상판 교체, 궁금하면 댓글에 '상판' 남겨 주세요."
        cap_collab = (
            f"{brand}는 주방 상판, 싱크볼, 수도꼭지 3가지가 메인 전문이거든요. "
            "제가 현장에 가 보니 기존 수납장은 멀쩡해서 그대로 살렸고, 이번 집은 전문 파트너와 협업해 벽 타일도 함께 맞췄어요."
        )
        shorts_title = "싱크대 안 뜯고 상판·싱크볼·수전 + 벽 타일 협업 전후 #Shorts"
    elif has_door:
        reveal_sub = "시공 후 · 메인 3곳 + 도어 협업"
        collab_line = "이번 집은 파트너 협업으로 싱크대 도어도 함께 맞췄어요."
        collab_opt_tts = "필요하시면 벽 타일이나 도어 교체도 파트너와 협업해 함께 진행해 드려요."
        outro_rows.append(["협업 시공", "싱크대 도어 함께 교체 완료 · 벽 타일도 협업 가능"])
        outro_h2 = "필요하면 타일·도어도 함께."
        cap_hook = "싱크대 다 안 뜯고 메인 3곳과 도어 협업으로 바꾼 주방 상판 교체, 궁금하면 댓글에 '상판' 남겨 주세요."
        cap_collab = (
            f"{brand}는 주방 상판, 싱크볼, 수도꼭지 3가지가 메인 전문이거든요. "
            "제가 현장에 가 보니 기존 수납장 틀은 멀쩡해서 살렸고, 이번 집은 전문 파트너와 협업해 싱크대 도어도 함께 맞췄어요."
        )
        shorts_title = "싱크대 안 뜯고 상판·싱크볼·수전 + 도어 협업 전후 #Shorts"
    else:
        reveal_sub = "시공 후 · 상판 · 싱크볼 · 수전"
        collab_line = "멀쩡한 수납장은 그대로 두고 메인 3곳만 깔끔하게 바꿨어요."
        collab_opt_tts = "필요하시면 벽 타일이나 도어 교체도 파트너와 협업해 함께 진행해 드려요."
        outro_h2 = "필요하면 타일·도어도 함께."
        cap_hook = "싱크대 안 뜯고 상판·싱크볼·수전 딱 3곳만 바꾼 주방 상판 교체, 궁금하면 댓글에 '상판' 남겨 주세요."
        cap_collab = (
            f"{brand}는 주방 상판, 싱크볼, 수도꼭지 3가지가 메인 전문이거든요. "
            "제가 현장에 가 보니 기존 수납장은 멀쩡하더라고요. 그래서 꼭 필요한 메인 3곳만 깔끔하게 바꿨죠."
        )
        shorts_title = "싱크대 안 뜯고 상판·싱크볼·수전 딱 3곳만 바꾼 주방 전후 #Shorts"

    caption = (
        f"{cap_hook}\n\n"
        "수납장은 그대로예요.\n\n"
        f"{cap_collab}\n\n"
        "핵심만 정리해 볼게요.\n\n"
        f"1번 메인은 주방 상판 교체예요. 원래 {before_top}에서 {josa(after_top, '으로')} 맞추니 주방 중심이 확 살더라고요.\n"
        f"2번은 싱크볼 교체예요. {before_sink} 대신 큰 냄비도 씻는 {josa(after_sink, '으로')} 바꿨어요.\n"
        f"3번은 수전 교체예요. {before_faucet}에서 물때 덜 티 나는 {josa(after_faucet, '으로')} 맞췄죠.\n\n"
        "필요하시면 벽 타일이나 싱크대 도어 교체도 믿고 맡길 수 있는 파트너와 협업해 함께 진행해 드려요. 메인 3곳은 제가 직접 실측부터 마감까지 끝까지 책임집니다.\n\n"
        f"{duration_text}이나 우리 집 주방 상판 교체 범위가 궁금하면 댓글에 '상판'만 적어 주세요.\n\n"
        "#주방상판교체 #싱크볼교체 #수전교체 #상판연구소\n"
    )
    shorts_meta = {
        "title": shorts_title,
        "description": caption.strip() + "\n#Shorts",
        "tags": ["Shorts", "주방상판교체", "싱크볼교체", "수전교체", "상판연구소", "주방인테리어"],
    }
    return {
        "reveal_sub": reveal_sub,
        "collab_line": collab_line,
        "collab_opt_tts": collab_opt_tts,
        "outro_rows": outro_rows,
        "outro_h2": outro_h2,
        "caption": caption,
        "shorts_meta": shorts_meta,
    }


def _cinema_shot_entry(
    sid: int,
    item: MediaInfo,
    is_after: bool,
    cam: dict,
    transition: str,
    tts: str,
    beats: list,
    tag: str | None = None,
    label: str | None = None,
    extra: dict | None = None,
) -> dict:
    entry = {
        "id": sid,
        "mode": "video_shot" if item.is_video else "cinema_shot",
        "img": item.rel_key,
        "is_after": is_after,
        "cam": cam,
        "transition": transition,
        "tts": tts,
        "beats": beats,
    }
    if item.is_video:
        entry["video"] = item.rel_key
    if tag:
        entry["tag"] = tag
    if label:
        entry["label"] = label
    if extra:
        entry.update(extra)
    return entry


def build_cinema_spec(before_list: list[MediaInfo], after_list: list[MediaInfo], txt: dict, args: argparse.Namespace) -> dict:
    b_pick = pick_diverse_shots(before_list, 3)
    a_pick = pick_diverse_shots(after_list, 7)
    few_after = len(after_list) <= 2

    scenes = [
        _cinema_shot_entry(
            1, a_pick[0], True,
            {"x0": 0.38, "x1": 0.62, "y0": 0.49, "y1": 0.48, "z0": 1.08, "z1": 1.18,
             "parallax_x": 26, "parallax_y": 8, "parallax_z": 16, "pivot": 0.46,
             "rack_focus": 0.30, "focus_depth": 0.56, "light_sheen": True, "handheld": 0.9, "ramp": "hero_glide"},
            "whip_right",
            "싱크대 안 뜯고 바꾼 주방! 먼저 시공 전부터 볼까요?",
            [[0.0, 0.52, "싱크대 안 뜯고 바꾼 주방!"], [0.52, 1.0, "먼저 시공 전부터 볼까요?"]],
            extra={
                "eyebrow": f"{args.brand}  ·  상판 · 싱크볼 · 수전 전문",
                "title_lines": ["싱크대 다 안 뜯고", "상판 중심으로 바꿨습니다"],
                "brand": args.brand,
            },
        ),
        _cinema_shot_entry(
            2, b_pick[0], False,
            {"x0": 0.45, "x1": 0.56, "y0": 0.50, "y1": 0.48, "z0": 1.10, "z1": 1.20,
             "parallax_x": 22, "parallax_y": 6, "parallax_z": 14, "pivot": 0.45, "handheld": 1.0, "ramp": "hero_glide"},
            "whip_left",
            "원래는 어둡고 답답한 옛날 주방이었거든요.",
            [[0.0, 1.0, "원래는 어둡고 답답한 옛날 주방이었거든요"]],
            tag="BEFORE 시공 전", label="기존 주방 상태",
        ),
        _cinema_shot_entry(
            3, b_pick[1], False,
            {"x0": 0.36, "x1": 0.58, "y0": 0.47, "y1": 0.49, "z0": 1.10, "z1": 1.20,
             "parallax_x": -24, "parallax_y": 8, "parallax_z": 15, "pivot": 0.48, "handheld": 0.95, "ramp": "hero_glide"},
            "whip_right",
            f"원래는 {josa(args.before_top, '이었')}거든요.",
            [[0.0, 1.0, f"기존 {args.before_top}"]],
            tag="BEFORE 시공 전", label=args.before_top,
        ),
        _cinema_shot_entry(
            4, b_pick[2], False,
            {"x0": 0.56, "x1": 0.48, "y0": 0.47, "y1": 0.48, "z0": 1.10, "z1": 1.25,
             "parallax_x": 20, "parallax_y": 6, "parallax_z": 18, "pivot": 0.50,
             "handheld": 1.0, "ramp": "ramp_in", "punch_end": True},
            "zoom_punch",
            f"{josa(args.before_sink, '이')}라 설거지도 불편했어요.",
            [[0.0, 1.0, f"{args.before_sink}이라 불편했어요"]],
            tag="BEFORE 시공 전", label=args.before_sink, extra={"pad": 0.14},
        ),
        _cinema_shot_entry(
            5, a_pick[1], True,
            {"x0": 0.36, "x1": 0.56, "y0": 0.52, "y1": 0.50, "z0": 1.16, "z1": 1.08,
             "parallax_x": 28, "parallax_y": 9, "parallax_z": -16, "pivot": 0.48,
             "warm_bloom": True, "light_sheen": True, "handheld": 0.9, "ramp": "punch_out", "punch_start": True},
            "whip_left",
            f"자, 시공 후 애프터! 일 번 메인, {josa(args.after_top, '으로')} 맞추니 주방이 확 살죠?",
            [[0.0, 0.36, "AFTER · 지금부터 시공 후예요!"], [0.36, 1.0, f"01 메인 · {args.after_top}"]],
            tag="AFTER 시공 후", label=f"01 메인 · {args.after_top}",
            extra={"after_reveal": {"eyebrow": "BEFORE  →  AFTER", "title": "A F T E R", "sub": txt["reveal_sub"], "t1": 0.44}},
        ),
        _cinema_shot_entry(
            6, a_pick[2], True,
            {"x0": 0.58, "x1": 0.38, "y0": 0.48, "y1": 0.50, "z0": 1.08, "z1": 1.17,
             "parallax_x": -25, "parallax_y": 8, "parallax_z": 14, "pivot": 0.48, "light_sheen": True, "handheld": 0.85, "ramp": "hero_glide"},
            "whip_right",
            "멀쩡한 기존 수납장은 그대로 살렸어요.",
            [[0.0, 1.0, "멀쩡한 기존 수납장은 그대로 살렸어요"]],
            tag="AFTER 시공 후", label="기존 수납장 보존",
        ),
        _cinema_shot_entry(
            7, a_pick[3], True,
            {"x0": 0.42, "x1": 0.58, "y0": 0.56 if few_after else 0.54, "y1": 0.52,
             "z0": 1.14 if few_after else 1.08, "z1": 1.24 if few_after else 1.20,
             "parallax_x": 28, "parallax_y": 10, "parallax_z": 18, "pivot": 0.46,
             "rack_focus": 0.28, "focus_depth": 0.54, "light_sheen": True, "handheld": 0.9, "ramp": "hero_glide"},
            "whip_left",
            f"이 번은 {args.after_sink}! 큰 냄비도 쑥 들어가요.",
            [[0.0, 0.48, f"02 메인 · {args.after_sink}"], [0.48, 1.0, "큰 냄비도 편하게 씻는 깊이감"]],
            tag="AFTER 시공 후", label=f"02 메인 · {args.after_sink}",
        ),
        _cinema_shot_entry(
            8, a_pick[4], True,
            {"x0": 0.45, "x1": 0.56, "y0": 0.36, "y1": 0.44,
             "z0": 1.16 if few_after else 1.10, "z1": 1.26 if few_after else 1.22,
             "parallax_x": -26, "parallax_y": 10, "parallax_z": 16, "pivot": 0.44,
             "rack_focus": 0.28, "focus_depth": 0.52, "light_sheen": True, "handheld": 0.85, "ramp": "hero_glide"},
            "whip_right",
            f"삼 번은 {args.after_faucet}! 물때가 덜 보여 관리가 편해요.",
            [[0.0, 0.46, f"03 메인 · 깔끔한 {args.after_faucet}"], [0.46, 1.0, "물때 덜 보여 관리가 편해요"]],
            tag="AFTER 시공 후", label=f"03 메인 · 깔끔한 {args.after_faucet}",
        ),
        _cinema_shot_entry(
            9, a_pick[5], True,
            {"x0": 0.38, "x1": 0.62, "y0": 0.48, "y1": 0.50, "z0": 1.08, "z1": 1.16,
             "parallax_x": 24, "parallax_y": 7, "parallax_z": 12, "pivot": 0.46, "light_sheen": True, "handheld": 0.85, "ramp": "hero_glide"},
            "whip_left",
            txt["collab_line"],
            [[0.0, 1.0, txt["collab_line"]]],
            tag="AFTER 시공 후", label="시공 디테일 & 협업 범위",
        ),
        _cinema_shot_entry(
            10, a_pick[6], True,
            {"x0": 0.58, "x1": 0.42, "y0": 0.48, "y1": 0.49, "z0": 1.18, "z1": 1.07,
             "parallax_x": -26, "parallax_y": 8, "parallax_z": -16, "pivot": 0.46, "light_sheen": True, "handheld": 0.85, "ramp": "hero_glide"},
            "dissolve",
            txt["collab_opt_tts"],
            [[0.0, 0.48, "필요하시면 벽 타일·도어 교체도"], [0.48, 1.0, "파트너와 협업해 함께 진행해 드려요"]],
            tag="AFTER 시공 후", label="타일 · 도어 협업 가능",
        ),
        {
            "id": 11,
            "mode": "editorial_outro",
            "before_img": b_pick[0].thumb_key,
            "after_img": a_pick[0].thumb_key,
            "img": a_pick[0].thumb_key,
            "top_left": f"{args.brand}  시공 요약",
            "top_right": "BEFORE · AFTER",
            "head1": "메인은 직접 시공,",
            "head2": txt["outro_h2"],
            "desc": "상판·싱크볼·수전은 대표가 실측부터 마감까지 직접 책임집니다.",
            "rows": txt["outro_rows"],
            "cta_title": "현장 사진으로 간편히 상담 받아보기",
            "cta_sub": "댓글에 '상판' 남기거나 인스타 DM으로 편하게 보내주세요",
            "brand_left": f"{args.brand} · {args.ceo}",
            "brand_right": args.handle,
            "tts": "상판, 볼, 수전은 대표가 직접 책임지고 타일·도어도 함께 협업해 드려요! 댓글에 상판 남겨 주세요.",
            "pad": 0.16,
            "beats": [],
        },
    ]
    return {
        "title": f"{args.brand} 실사 영상 스타일 30초 비포/애프터 릴스",
        "voice": {"engine": "supertonic", "voice": args.voice, "speed": args.speed, "steps": 16, "pad_sec": 0.04},
        "scenes": scenes,
    }


def build_editorial_spec(before_list: list[MediaInfo], after_list: list[MediaInfo], txt: dict, args: argparse.Namespace) -> dict:
    b_pick = pick_diverse_shots(before_list, 5)
    a_pick = pick_diverse_shots(after_list, 6)
    few_after = len(after_list) <= 2
    sink_pan = (0.44, 0.56, 0.58, 0.54, 1.12, 1.22) if few_after else (0.44, 0.55, 0.56, 0.52, 1.02, 1.09)
    faucet_pan = (0.48, 0.56, 0.36, 0.42, 1.16, 1.26) if few_after else (0.47, 0.53, 0.36, 0.42, 1.05, 1.13)

    scenes = [
        {
            "id": 1, "mode": "hero_fullbleed", "img": a_pick[0].thumb_key, "is_after": True,
            "pan_x0": 0.36, "pan_x1": 0.62, "pan_y0": 0.48, "pan_y1": 0.48, "z0": 1.02, "z1": 1.09,
            "eyebrow": f"{args.brand}  ·  상판 · 싱크볼 · 수전 전문",
            "title_lines": ["싱크대 다 안 뜯고", "상판 중심으로 바꿨습니다"], "brand": args.brand,
            "tts": "싱크대 안 뜯고, 상판 중심으로 싹 바꾼 주방 전후예요!", "pad": 0.04,
            "beats": [[0.0, 0.52, "싱크대 안 뜯고 상판 중심으로"], [0.52, 1.0, "싹 바꾼 주방 전후예요"]],
        },
        {
            "id": 2, "mode": "ivory_split", "top_img": b_pick[0].thumb_key, "bot_img": a_pick[1].thumb_key,
            "eyebrow": "BEFORE  ·  AFTER", "head1": "상판·볼·수전이 메인,", "head2": txt["outro_h2"],
            "chips": ["메인 상판·싱크볼·수전", "필요 시 벽 타일·도어 협업"],
            "brand": f"{args.brand}  |  {args.ceo} 직접 시공", "tts": txt["collab_line"],
            "beats": [[0.0, 1.0, txt["collab_line"]]],
        },
        {
            "id": 3, "mode": "fullbleed_wipe", "before_img": b_pick[1].thumb_key, "after_img": a_pick[2].thumb_key,
            "b_x0": 0.44, "b_x1": 0.48, "b_y0": 0.48, "b_y1": 0.48,
            "a_x0": 0.44, "a_x1": 0.50, "a_y0": 0.50, "a_y1": 0.50, "wipe_t0": 0.30, "wipe_t1": 0.70,
            "card": {"t0": 0.04, "num": "01", "title": "메인 · 주방 상판 교체", "sub": f"{args.before_top}  →  {args.after_top}"},
            "tts": f"일 번 메인, 주방 상판! 원래는 {josa(args.before_top, '이었')}거든요.",
            "beats": [[0.0, 0.40, "01. 메인 시공 · 주방 상판"], [0.40, 1.0, f"원래 {args.before_top}에서 깔끔하게"]],
        },
        {
            "id": 4, "mode": "fullbleed_detail", "img": a_pick[2].thumb_key, "is_after": True,
            "pan_x0": 0.34, "pan_x1": 0.48, "pan_y0": 0.52, "pan_y1": 0.50, "z0": 1.03, "z1": 1.10,
            "card": {"t0": 0.02, "num": "01", "title": args.after_top, "sub": args.top_detail},
            "before_inset": {"t0": 0.06, "img": b_pick[1].thumb_key, "x": 636, "y": 970, "w": 384, "h": 252,
                             "fx": 0.46, "fy": 0.48, "zoom": 1.38, "label": f"시공 전 · {args.before_top[:14]}"},
            "tts": f"깔끔한 {josa(args.after_top, '으로')} 맞추니 주방 중심이 확 살죠?",
            "beats": [[0.0, 0.50, args.after_top], [0.50, 1.0, "주방 중심이 확 살죠?"]],
        },
        {
            "id": 5, "mode": "fullbleed_detail", "img": a_pick[3].thumb_key, "is_after": True,
            "pan_x0": sink_pan[0], "pan_x1": sink_pan[1], "pan_y0": sink_pan[2], "pan_y1": sink_pan[3], "z0": sink_pan[4], "z1": sink_pan[5],
            "card": {"t0": 0.02, "num": "02", "title": f"메인 · {args.after_sink}", "sub": f"{args.before_sink} 대신 큰 냄비도 편하게 씻는 깊이"},
            "before_inset": {"t0": 0.06, "img": b_pick[2].thumb_key, "x": 54, "y": 970, "w": 384, "h": 252,
                             "fx": 0.52, "fy": 0.50, "zoom": 1.35, "label": f"시공 전 · {args.before_sink[:14]}"},
            "tts": f"이 번은 {args.after_sink}! 큰 냄비도 편하게 씻는 깊이예요.",
            "beats": [[0.0, 0.46, f"02. {args.after_sink}"], [0.46, 1.0, "큰 냄비도 편하게 씻는 깊이감"]],
        },
        {
            "id": 6, "mode": "fullbleed_detail", "img": a_pick[4].thumb_key, "is_after": True,
            "pan_x0": faucet_pan[0], "pan_x1": faucet_pan[1], "pan_y0": faucet_pan[2], "pan_y1": faucet_pan[3], "z0": faucet_pan[4], "z1": faucet_pan[5],
            "card": {"t0": 0.02, "num": "03", "title": f"메인 · 깔끔한 {args.after_faucet}", "sub": "물때가 덜 티 나고, 구석까지 씻기 편한 수전"},
            "before_inset": {"t0": 0.06, "img": b_pick[3].thumb_key, "x": 54, "y": 970, "w": 384, "h": 252,
                             "fx": 0.58, "fy": 0.38, "zoom": 1.50, "label": f"시공 전 · {args.before_faucet[:14]}"},
            "tts": f"삼 번은 {args.after_faucet}! 물때가 덜 보여 관리가 진짜 편해요.",
            "beats": [[0.0, 0.46, f"03. 깔끔한 {args.after_faucet}"], [0.46, 1.0, "물때 덜 보여 관리가 진짜 편해요"]],
        },
        {
            "id": 7, "mode": "ivory_split", "top_img": b_pick[4].thumb_key, "bot_img": a_pick[5].thumb_key,
            "eyebrow": "RESULT  ·  전·후 비교", "head1": "상판·볼·수전은 대표 직접 시공,", "head2": txt["outro_h2"],
            "chips": ["메인 대표 직접 시공", "타일 · 도어 전문 파트너 협업"],
            "brand": f"{args.brand}  |  {args.ceo} 직접 시공", "tts": txt["collab_opt_tts"],
            "beats": [[0.0, 0.48, "필요하시면 벽 타일·도어 교체도"], [0.48, 1.0, "파트너와 협업해 함께 진행해 드려요"]],
        },
        {
            "id": 8, "mode": "editorial_outro",
            "before_img": b_pick[0].thumb_key, "after_img": a_pick[0].thumb_key, "img": a_pick[0].thumb_key,
            "top_left": f"{args.brand}  시공 요약", "top_right": "BEFORE · AFTER",
            "head1": "메인은 직접 시공,", "head2": txt["outro_h2"],
            "desc": "상판·싱크볼·수전은 대표가 실측부터 마감까지 직접 책임집니다.",
            "rows": txt["outro_rows"],
            "cta_title": "현장 사진으로 간편히 상담 받아보기",
            "cta_sub": "댓글에 '상판' 남기거나 인스타 DM으로 편하게 보내주세요",
            "brand_left": f"{args.brand} · {args.ceo}", "brand_right": args.handle,
            "tts": "상판, 볼, 수전은 대표가 직접 책임지고 타일·도어도 함께 협업해 드려요! 댓글에 상판 남겨 주세요.",
            "pad": 0.16, "beats": [],
        },
    ]
    return {
        "title": f"{args.brand} 에디토리얼 30초 비포/애프터 릴스",
        "voice": {"engine": "supertonic", "voice": args.voice, "speed": args.speed, "steps": 16, "pad_sec": 0.05},
        "scenes": scenes,
    }


def run_optional_checks(caption_path: Path) -> None:
    node = shutil.which("node")
    if not node:
        return
    skills_root = SKILL_DIR.parent
    cap_check = skills_root / "ig-caption-ko" / "caption-check.js"
    human_check = skills_root / "ig-human-ko" / "detect.js"
    if cap_check.is_file():
        print("\n[캡션 점검 — ig-caption-ko]", flush=True)
        subprocess.run([node, str(cap_check), str(caption_path), "--keywords", "주방 상판 교체,싱크볼 교체,수전 교체"], check=False)
    if human_check.is_file():
        print("\n[사람다움 점검 — ig-human-ko]", flush=True)
        subprocess.run([node, str(human_check), str(caption_path)], check=False)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="상판연구소 사진·영상 30초 릴스 & 유튜브 쇼츠 원클릭 자동 제작기 (V5)")
    p.add_argument("inputs", nargs="*", help="시공 사진/영상 폴더 또는 파일 경로들")
    p.add_argument("--photos", nargs="+", help="시공 사진/영상 폴더 또는 파일 경로들")
    p.add_argument("--before", nargs="+", help="시공 전(Before) 파일/폴더 직접 지정")
    p.add_argument("--after", nargs="+", help="시공 후(After) 파일/폴더 직접 지정")
    p.add_argument("--swap", action="store_true", help="자동 분류된 시공 전/후 반전")
    p.add_argument("--style", choices=("cinema", "editorial"), default="cinema", help="영상 스타일: cinema(기본 실사 3D/영상 컷편집) 또는 editorial(매거진 분할)")
    p.add_argument("--drive-folder", help="구글 드라이브 폴더 ID에서 사진·영상 직접 가져오기 (예: 1j7N2k882kLqYzmGzTMmBQpmryAczXK0m)")
    p.add_argument("--date", default="all", help="드라이브 날짜 필터: today, yesterday, YYYY-MM-DD, all")
    p.add_argument("--time", default="", help="드라이브 KST 시간대 필터 (예: 09:00-15:00)")
    p.add_argument("--name-contains", default="", help="드라이브 파일/폴더명 키워드 (예: 강남)")
    p.add_argument("--collab", default=None, help="협업 시공: none, tile, door, tile,door (미지정 시 --memo에서 추출)")
    p.add_argument("--memo", default="", help="현장 한 줄 메모 (예: '벽 타일 협업, 반나절 걸림')")
    p.add_argument("--before-top", default="낡은 옛날 상판", help="시공 전 상판 쉬운 설명")
    p.add_argument("--after-top", default="하얀 새 상판", help="시공 후 상판 쉬운 설명")
    p.add_argument("--top-detail", default="이음새 없이 매끄럽게 맞춰 주방 중심이 확 살아요", help="상판 디테일 부제")
    p.add_argument("--before-sink", default="좁고 낡은 옛날 볼", help="시공 전 싱크볼 설명")
    p.add_argument("--after-sink", default="넓고 깊은 네모 싱크볼", help="시공 후 싱크볼 설명")
    p.add_argument("--before-faucet", default="오래된 기본 수도꼭지", help="시공 전 수도꼭지 설명")
    p.add_argument("--after-faucet", default="무광 수도꼭지", help="시공 후 수도꼭지 설명")
    p.add_argument("--voice", default="M3", help="Supertone 남성 보이스 (기본 M3)")
    p.add_argument("--speed", type=float, default=1.24, help="음성 속도 (기본 1.24)")
    p.add_argument("--brand", default="상판연구소", help="브랜드명")
    p.add_argument("--ceo", default="대표 이원표", help="대표자 표기")
    p.add_argument("--handle", default="@the_countertop_lab_kr", help="인스타그램 계정")
    p.add_argument("--out-dir", help="결과 저장 폴더")
    p.add_argument("--name", default="상판연구소_비포애프터_릴스_30초", help="출력 파일 기본 이름")
    p.add_argument("--no-bgm", action="store_true", help="배경음악 없이 음성만 렌더링 (인스타 앱에서 인기 음원 직접 선택용)")
    p.add_argument("--spec-only", action="store_true", help="spec.json·캡션·쇼츠 메타만 생성")
    p.add_argument("--no-validate", action="store_true", help="캡션 자동 점검 생략")
    p.add_argument("--save-history", default="", help="GitHub 이력 보관용 슬러그(예: 인천에코메트로_크리스탈베이지) — 영상 제외 캡션·명세만 reels_history/에 저장")
    p.add_argument("--upload-drive", action="store_true", help="렌더링 완료 후 Google Drive(이원표/완성_릴스)에 MP4 + 캡션 자동 업로드")
    p.add_argument("--drive-out-folder", default="1Sj1zxqo0RrQvo-NRBoN2CB3dtUZ7bKr3", help="드라이브 업로드 폴더 ID (기본: 완성_릴스)")
    p.add_argument("--publish-ig", action="store_true", help="공식 Meta Instagram Graph API로 릴스 직접 게시 (--ig-video-url 필요)")
    p.add_argument("--ig-video-url", default="", help="공식 Instagram Graph API 게시용 HTTPS 영상 URL")
    p.add_argument("--upload-shorts", action="store_true", help="렌더링 완료 후 유튜브 쇼츠 업로드 실행 (선택)")
    p.add_argument("--privacy", choices=("private", "unlisted", "public"), default="private", help="유튜브 쇼츠 공개 상태 (기본 private)")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    raw_inputs: list[Path] = []
    if args.drive_folder:
        dl_dir = Path(args.out_dir).expanduser().resolve() / "drive_media" if args.out_dir else Path("/tmp/drive_job_media")
        cmd = [
            sys.executable, str(DRIVE_FETCHER),
            "--folder-id", args.drive_folder,
            "--date", args.date,
            "--out-dir", str(dl_dir),
        ]
        if args.time:
            cmd.extend(["--time", args.time])
        if args.name_contains:
            cmd.extend(["--name-contains", args.name_contains])
        subprocess.check_call(cmd)
        raw_inputs.append(dl_dir)

    if args.photos:
        raw_inputs.extend(Path(x) for x in args.photos)
    if args.inputs:
        raw_inputs.extend(Path(x) for x in args.inputs)
    if not raw_inputs and (args.before or args.after):
        raw_inputs.extend(Path(x) for x in (args.before or []))
        raw_inputs.extend(Path(x) for x in (args.after or []))
    if not raw_inputs:
        parser.error("사진/영상 폴더 경로나 --drive-folder 옵션을 넣어 주세요.")

    all_paths, base_dir = collect_media(raw_inputs)
    if len(all_paths) < 2 and not (args.before and args.after):
        raise SystemExit(f"미디어가 {len(all_paths)}건뿐입니다. 시공 전 1건 + 시공 후 1건 이상(총 2건 이상) 넣어 주세요.")

    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else (base_dir / "reels_out")
    out_dir.mkdir(parents=True, exist_ok=True)
    thumb_dir = out_dir / "vthumbs"

    print(f"[1/4] 사진·영상 {len(all_paths)}건 분석 중... ({base_dir})", flush=True)
    infos = [analyze_media(p, base_dir, thumb_dir) for p in all_paths]
    before_list, after_list, reason = classify_media(
        infos, base_dir, thumb_dir,
        explicit_before=[Path(x) for x in args.before] if args.before else None,
        explicit_after=[Path(x) for x in args.after] if args.after else None,
        swap=args.swap,
    )
    n_vid = sum(1 for i in infos if i.is_video)
    print(f"  - 자동 분류 완료 [{reason}]: 시공 전 {len(before_list)}건 / 시공 후 {len(after_list)}건 (실사 영상 {n_vid}건 포함)", flush=True)
    print(f"  - 시공 전: {', '.join(i.path.name for i in before_list[:6])}{' ...' if len(before_list) > 6 else ''}")
    print(f"  - 시공 후: {', '.join(i.path.name for i in after_list[:6])}{' ...' if len(after_list) > 6 else ''}")

    collab = parse_collab(args.collab, args.memo)
    collab_label = ", ".join(sorted(collab)) if collab else "없음(메인 3곳)"
    bgm_label = "노BGM(음성전용)" if args.no_bgm else "122BPM 경쾌 BGM"
    print(f"[2/4] V5 대본·캡션 생성 중... (스타일: {args.style}, 오디오: {bgm_label}, 협업: {collab_label})", flush=True)

    txt = build_common_texts(collab, args)
    spec = build_cinema_spec(before_list, after_list, txt, args) if args.style == "cinema" else build_editorial_spec(before_list, after_list, txt, args)
    if args.no_bgm:
        spec["no_bgm"] = True

    out_stem = args.name
    if args.no_bgm and "노BGM" not in out_stem and "무음악" not in out_stem and out_stem == "상판연구소_비포애프터_릴스_30초":
        out_stem = f"{out_stem}_노BGM"

    spec_path = out_dir / "spec.json"
    caption_path = out_dir / f"{out_stem}_캡션.txt"
    shorts_meta_path = out_dir / f"{out_stem}_유튜브_쇼츠_메타.json"
    mp4_path = out_dir / f"{out_stem}.mp4"
    previews_dir = out_dir / "previews"
    work_dir = out_dir / "render_work"

    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    caption_path.write_text(txt["caption"], encoding="utf-8")
    shorts_meta_path.write_text(json.dumps(txt["shorts_meta"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  - 명세 저장: {spec_path}")
    print(f"  - 인스타 캡션: {caption_path}")

    if args.save_history:
        today_str = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d")
        slug = re.sub(r"[^\w가-힣-]+", "_", args.save_history.strip()).strip("_")
        history_roots = [SKILL_DIR / "reels_history"]
        if (REPO_ROOT / "reels_history").is_dir() and (REPO_ROOT / "reels_history") != (SKILL_DIR / "reels_history"):
            history_roots.insert(0, REPO_ROOT / "reels_history")
        for h_root in history_roots:
            if h_root.is_dir():
                hist_dir = h_root / f"{today_str}_{slug}"
                hist_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(caption_path, hist_dir / "caption.txt")
                shutil.copy2(spec_path, hist_dir / "spec.json")
                print(f"  - GitHub 이력 저장(영상 제외): {hist_dir}")

    if not args.no_validate:
        run_optional_checks(caption_path)

    if args.spec_only:
        print("\n[완료] --spec-only 모드로 명세·캡션만 생성했습니다.")
        return 0

    renderer = RENDER_CINEMA if args.style == "cinema" else RENDER_EDITORIAL
    print(f"\n[3/4] 30초 세로형 MP4 렌더링 중 ({args.style} 모드, {bgm_label}, 20MB 미만 최적화)...", flush=True)
    render_cmd = [
        sys.executable, str(renderer),
        "--spec", str(spec_path),
        "--photos", str(base_dir),
        "--work-dir", str(work_dir),
        "--out", str(mp4_path),
        "--previews", str(previews_dir),
    ]
    if args.no_bgm:
        render_cmd.append("--no-bgm")
    subprocess.check_call(render_cmd)

    # 인스타 릴스 규격 자동 점검
    subprocess.run(
        [sys.executable, str(IG_PUBLISHER), "--video", str(mp4_path), "--caption-file", str(caption_path), "--dry-run"],
        check=False,
    )

    if args.upload_drive:
        print(f"\n[Google Drive `완성_릴스` 업로드 실행]", flush=True)
        subprocess.check_call(
            [
                sys.executable, str(DRIVE_UPLOADER),
                "--video", str(mp4_path),
                "--caption", str(caption_path),
                "--folder-id", args.drive_out_folder,
            ]
        )

    if args.publish_ig:
        print("\n[Instagram 공식 Graph API 릴스 게시 실행]", flush=True)
        subprocess.check_call(
            [
                sys.executable, str(IG_PUBLISHER),
                "--video", str(mp4_path),
                "--caption-file", str(caption_path),
                "--video-url", args.ig_video_url,
                "--publish",
            ]
        )

    if args.upload_shorts:
        print(f"\n[유튜브 쇼츠 업로드 실행 — 공개설정: {args.privacy}]", flush=True)
        subprocess.check_call(
            [
                sys.executable, str(YOUTUBE_UPLOADER),
                "--video", str(mp4_path),
                "--meta-json", str(shorts_meta_path),
                "--privacy", args.privacy,
            ]
        )

    print("\n[4/4] 완료! 업로드용 파일 준비 끝:")
    print(f"  - 완성 릴스 MP4      : {mp4_path}")
    print(f"  - 인스타 캡션        : {caption_path}")
    print(f"  - 검수 프리뷰        : {previews_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
