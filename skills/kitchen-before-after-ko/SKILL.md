---
name: kitchen-before-after-ko
description: 주방 시공 Before/After 사진으로 30초 세로형(1080×1920) MP4 영상과 캡션을 제작해 시공 현장명 파일명으로 Google Drive(완성_릴스)에 저장하고, "유튜브에도 자동으로 올릴까요?" 질문 후 "올려" 승인 시 YouTube Shorts에 자동 업로드하며, 모든 릴스·말투 지적 사항을 즉시 GitHub(thecountertoplab/cousin-sangpan-ai)에 반영하는 기본 워크플로우.
---

# 주방 시공 Before/After 릴스·캡션·영상 제작 기본 워크플로우 (V5.4)

사용자가 주방 시공 Before/After 사진(또는 드라이브 폴더)을 제공하면, 공용 GitHub(`thecountertoplab/cousin-sangpan-ai`) 최신 여부를 먼저 확인(`sync_github_skills.py`)한 뒤 아래 순서대로 **30초 세로형(1080×1920) MP4 영상**을 완성해 **시공 현장명 파일명으로 Google Drive(`완성_릴스`)에 저장**한다.

> **절대 원칙**:
> 1. **인스타그램 자동 업로드 안 함** — 결과물은 시공 현장명 파일명으로 Google Drive(`완성_릴스`, `1Sj1zxqo0RrQvo-NRBoN2CB3dtUZ7bKr3`)에만 저장한다.
> 2. **유튜브 확인 후 업로드** — 매번 완료 시 **`"유튜브에도 자동으로 올릴까요?"`**라고 묻고, 사용자가 **`"올려"`**라고 답하면 `social-publish`로 YouTube Shorts에 자동 업로드한다.
> 3. **지적 사항 GitHub 필수 반영** — 릴스 자체(연출·자막·레이아웃·음성)나 말투 자체(톤·어휘·금지어·구조)에 대한 지적이 있으면 즉시 원천 파일(`voice.md`, `render_*.py`, `SKILL.md` 등)을 수정하고 **반드시 `thecountertoplab/cousin-sangpan-ai`에 commit & push** + `save_skill` 반영한다.

## 0단계: 공용 GitHub 최신 동기화 확인 (`countertop-reels`)
- `python3 ~/.gemini/skills/countertop-reels/scripts/sync_github_skills.py` 실행 → `"UPDATE_REQUIRED"` 시 `changed_skills`를 `save_skill(..., overwrite=True)`로 계정 스킬에 재작성 반영.

## 1단계: 릴스·쇼츠 대본 및 시간표 (ig-reel-ko)
- 26가지 훅 공식(hooks.json)으로 훅 후보 3개 이상 작성 → hook-score.js 채점
- Before → 시공 포인트 → After 반전 → CTA(1개) 대본 및 자막 작성 → reel-beats.js 검증

## 2단계: 게시물 캡션 (ig-caption-ko)
- '더 보기' 전 첫 줄, 본문, CTA 1개, 검색어, 해시태그(5개 이하) 작성 → caption-check.js 검증

## 3단계: AI 말투 제거 및 사람다움 점검 (ig-human-ko)
- humanize.js 및 detect.js로 상투어·줄표·어색한 문장 모양 정리 (목표: 70점 이상 통과)

## 4단계: 30초 세로형 MP4 제작 + 시공 현장명 Drive(`완성_릴스`) 저장 + 유튜브 질문
- `countertop-reels` 최신 렌더링 엔진(`render_cinema_reel.py` / `render_reel.py` / `auto_reel.py`) 실행
- 시공한 장소 이름을 넣어(`상판연구소_{YYYYMMDD}_{시공현장명}_{특징}_릴스_1080p.mp4` + `_캡션.txt`) Google Drive `이원표/완성_릴스`에 저장 (`social-publish/scripts/publish_reel.py save-drive`)
- 마지막에 **"유튜브에도 자동으로 올릴까요?"** 질문 → **"올려"** 승인 시 YouTube Shorts 자동 업로드 (`publish_reel.py publish --targets youtube`)
