---
name: kitchen-before-after-ko
description: 주방 시공 Before/After 사진으로 인스타그램 릴스·쇼츠 대본, 게시물 캡션, 그리고 실제 업로드 가능한 30초 세로형(1080×1920) MP4 영상(광각 보존·멘트 싱크 콜아웃·한국어 최적화 남성 숏폼 보이스)까지 제작하는 기본 워크플로우. 반드시 countertop-reels(공용 GitHub 동기화 포함), ig-reel-ko, ig-caption-ko, ig-human-ko 스킬과 검증 도구를 순서대로 실행한다.
---

# 주방 시공 Before/After 릴스·캡션·영상 제작 기본 워크플로우

사용자가 주방 시공 Before/After 사진(또는 드라이브 폴더)을 제공하면, 공용 GitHub(`thecountertoplab/cousin-sangpan-ai`) 최신 여부를 먼저 확인(`sync_github_skills.py`)한 뒤 아래 순서대로 **30초 세로형(1080×1920) MP4 영상**까지 완성한다.

> **우선순위 원칙**: 영상 기법·렌더링·새로운 외부 연동은 GitHub `main` 최신 push를 따르되, **내가 원하는 말투, 고객이 누구인지, 어디서 무엇을 시공했는지**는 항상 사용자의 이번 지시(1순위)와 내 계정 설정(`voice.md`, `my_settings.json` · 2순위)을 최우선으로 따른다.

## 0단계: 공용 GitHub 최신 동기화 확인 (`countertop-reels`)
- `python3 ~/.gemini/skills/countertop-reels/scripts/sync_github_skills.py` 실행 → `"UPDATE_REQUIRED"` 시 `changed_skills`를 `save_skill(..., overwrite=True)`로 계정 스킬에 재작성 반영(내 설정 보존).

## 1단계: 릴스·쇼츠 대본 및 시간표 (ig-reel-ko)
- 26가지 훅 공식(hooks.json)으로 훅 후보 3개 이상 작성 → hook-score.js 채점
- Before → 시공 포인트 → After 반전 → CTA(1개) 대본 및 자막 작성 → reel-beats.js 검증

## 2단계: 인스타그램 게시물 캡션 (ig-caption-ko)
- '더 보기' 전 첫 줄, 본문, CTA 1개, 검색어, 해시태그(5개 이하) 작성 → caption-check.js 검증

## 3단계: AI 말투 제거 및 사람다움 점검 (ig-human-ko)
- humanize.js 및 detect.js로 상투어·줄표·어색한 문장 모양 정리 (목표: 70점 이상 통과)

## 4단계: 30초 세로형 릴스·쇼츠 MP4 영상 제작 및 드라이브(`완성_릴스`) 전달
- `countertop-reels` 최신 렌더링 엔진(`render_cinema_reel.py` / `render_reel.py` / `auto_reel.py`) 실행
- 대표 프레임 시각 품질 검수 완료 후 Google Drive `이원표/완성_릴스`에 MP4 + 캡션 전달 (GitHub에는 절대 MP4/원본 사진 커밋 금지)
