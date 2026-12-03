#!/usr/bin/env python3
"""캡션 안전 검증(빈칸 차단) 및 인스타그램 릴스 · 유튜브 쇼츠 맞춤형 포맷 변환기."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

PLACEHOLDER_RE = re.compile(r"\{\{\s*([^}]+?)\s*\}\}")
HASHTAG_RE = re.compile(r"#([0-9A-Za-z가-힣_]+)")

# 쇼츠 제목(100자 이내)을 깔끔하게 뽑기 위해 첫 줄 끝의 댓글/DM 유도 문구만 제목에서 분리
TITLE_CTA_TAIL_PATTERNS = [
    re.compile(r"[,，·\s]*(궁금하시면|견적이?\s*궁금하시면|상담이?\s*필요하시면).*$"),
    re.compile(r"[,，·\s]*댓글에\s*['\"‘’]?[^'\"’‘]+['\"‘’]?.*$"),
    re.compile(r"[,，·\s]*(편하게\s*)?DM\s*(주세요|남겨\s*주세요|문의).*$", re.IGNORECASE),
]


class CaptionValidationError(ValueError):
    """업로드 전 캡션 검증 실패 오류."""


@dataclass
class PreparedSocialCopy:
    instagram_caption: str
    youtube_title: str
    youtube_description: str
    youtube_tags: list[str]
    warnings: list[str]


def find_unfilled_placeholders(text: str) -> list[str]:
    return [m.group(1).strip() for m in PLACEHOLDER_RE.finditer(text or "")]


def extract_hashtags(text: str) -> list[str]:
    seen: set[str] = set()
    tags: list[str] = []
    for match in HASHTAG_RE.finditer(text or ""):
        tag = match.group(1).strip()
        low = tag.lower()
        if tag and low not in seen:
            seen.add(low)
            tags.append(tag)
    return tags


def build_youtube_shorts_title(raw_caption: str, explicit_title: str | None = None) -> str:
    if explicit_title and explicit_title.strip():
        base = explicit_title.strip()
    else:
        lines = [ln.strip() for ln in (raw_caption or "").splitlines() if ln.strip()]
        first_line = lines[0] if lines else "주방 상판·싱크볼 교체 비포 애프터"
        # 해시태그만 있는 줄이면 기본 제목 사용
        first_line_no_tags = HASHTAG_RE.sub("", first_line).strip()
        base = first_line_no_tags or "주방 상판·싱크볼 교체 비포 애프터"
        for pat in TITLE_CTA_TAIL_PATTERNS:
            cleaned = pat.sub("", base).strip(" ,.-·")
            if len(cleaned) >= 8:
                base = cleaned

    # #Shorts 태그 보장 (유튜브 100자 제한 준수)
    if "#shorts" not in base.lower():
        suffix = " #Shorts"
        max_base_len = 100 - len(suffix)
        if len(base) > max_base_len:
            base = base[: max_base_len - 1].rstrip() + "…"
        return f"{base}{suffix}"

    if len(base) > 100:
        return base[:99].rstrip() + "…"
    return base


def build_youtube_shorts_description(raw_caption: str, explicit_description: str | None = None) -> str:
    desc = (explicit_description if explicit_description is not None else raw_caption).strip()
    # 인스타 전용 '프로필 링크 / DM' 표현을 유튜브에서도 어색하지 않게 병기 안내
    desc = re.sub(
        r"DM\s*(주세요|보내\s*주세요|남겨\s*주세요)",
        "댓글 또는 인스타그램(@the_countertop_lab_kr) DM 남겨 주세요",
        desc,
        flags=re.IGNORECASE,
    )
    if "#shorts" not in desc.lower():
        if desc:
            desc = f"{desc}\n#Shorts"
        else:
            desc = "#Shorts"
    if len(desc) > 4900:
        desc = desc[:4900].rstrip() + "\n#Shorts"
    return desc


def prepare_social_copy(
    raw_caption: str,
    *,
    youtube_title: str | None = None,
    youtube_description: str | None = None,
    extra_tags: Sequence[str] | None = None,
    allow_placeholders: bool = False,
) -> PreparedSocialCopy:
    text = (raw_caption or "").strip()
    if not text and not (youtube_title and youtube_description):
        raise CaptionValidationError("캡션 내용이 비어 있습니다.")

    # 미완성 빈칸({{시공 기간}} 등) 업로드 원천 차단
    combined_check = "\n".join(filter(None, [text, youtube_title, youtube_description]))
    placeholders = find_unfilled_placeholders(combined_check)
    if placeholders and not allow_placeholders:
        uniq = ", ".join(f"{{{{{p}}}}}" for p in dict.fromkeys(placeholders))
        raise CaptionValidationError(
            f"캡션에 아직 채워지지 않은 빈칸({uniq})이 남아 있어 업로드를 안전하게 멈췄습니다. "
            f"실제 내용(예: 반나절, 하루)으로 채운 뒤 다시 실행해 주세요."
        )

    warnings: list[str] = []
    ig_caption = text
    if len(ig_caption) > 2200:
        raise CaptionValidationError(
            f"인스타그램 캡션 길이({len(ig_caption)}자)가 최대 허용치(2,200자)를 초과했습니다."
        )

    hashtags = extract_hashtags(ig_caption)
    if len(hashtags) > 30:
        raise CaptionValidationError(
            f"인스타그램 해시태그({len(hashtags)}개)가 최대 30개를 초과했습니다."
        )
    if len(hashtags) > 5:
        warnings.append(
            f"해시태그가 {len(hashtags)}개입니다 (권장 5개 이하 — 현재 그대로 업로드는 가능합니다)."
        )

    yt_title = build_youtube_shorts_title(ig_caption, explicit_title=youtube_title)
    yt_desc = build_youtube_shorts_description(ig_caption, explicit_description=youtube_description)

    yt_tags: list[str] = []
    total_tag_chars = 0
    candidates = [*hashtags, *(extra_tags or []), "Shorts", "주방인테리어", "상판연구소"]
    seen_low: set[str] = set()
    for t in candidates:
        clean_t = t.lstrip("#").strip()
        if not clean_t or clean_t.lower() in seen_low:
            continue
        # YouTube tags 합산 길이 제한 안전 마진(420자)
        if total_tag_chars + len(clean_t) + 2 > 420:
            break
        seen_low.add(clean_t.lower())
        yt_tags.append(clean_t)
        total_tag_chars += len(clean_t) + 1

    return PreparedSocialCopy(
        instagram_caption=ig_caption,
        youtube_title=yt_title,
        youtube_description=yt_desc,
        youtube_tags=yt_tags,
        warnings=warnings,
    )
