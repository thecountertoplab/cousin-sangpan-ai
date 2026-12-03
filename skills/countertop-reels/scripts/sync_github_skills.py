#!/usr/bin/env python3
"""
공용 GitHub(thecountertoplab/cousin-sangpan-ai) 최신 Push 확인 및 계정 스킬 자동 병합·재작성 도구.

핵심 동작 원칙:
1. 원격 GitHub `main` 브랜치에 로컬 스킬(`SYNC_STATE.json`)보다 더 최신 push가 있는지 확인한다.
2. 더 최신 push가 있으면:
   - [GitHub 최신 반영]: 영상 기법(`render_*.py`, `auto_reel.py`), 새로운 외부 연동(`publish_reel.py`,
     `social-publish`, 신규 스킬 폴더 등), 검증 도구(`*.js`), 공통 `SKILL.md` 지침은 GitHub 최신을 가져온다.
   - [내 설정 최우선 보존]: 내 계정에 이미 저장된 개인 설정(`voice.md`, `my_settings.json`,
     `~/.claude/instagram/voice.md`)은 절대 덮어쓰지 않고 내 설정을 그대로 유지한다
     (단, `--overwrite-personal` 명시 시에만 GitHub 값으로 초기화).
   - [이력 합집합 보존]: `reels_history/`는 GitHub 신규 이력과 내 로컬 이력을 합집합으로 병합한다.
3. 병합된 스킬 디렉터리를 `~/.gemini/skills/`에 즉시 반영하고, Antigravity 에이전트가
   `save_skill(skill_dir=..., overwrite=True)`로 계정 스킬을 영구 재작성할 수 있도록
   `/home/antigravity/.cache/synced_skills_for_save/<skill_name>` 경로와 `changed_skills` 목록을 JSON으로 출력한다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_REPO_OWNER = "thecountertoplab"
DEFAULT_REPO_NAME = "cousin-sangpan-ai"
DEFAULT_REPO_SLUG = f"{DEFAULT_REPO_OWNER}/{DEFAULT_REPO_NAME}"
DEFAULT_REPO_URL = f"https://github.com/{DEFAULT_REPO_SLUG}.git"
DEFAULT_BRANCH = "main"
DEFAULT_CHECKOUT_DIR = Path(f"/home/antigravity/{DEFAULT_REPO_OWNER}/{DEFAULT_REPO_NAME}")
STAGED_SAVE_ROOT = Path.home() / ".cache" / "synced_skills_for_save"

PERSONAL_PROTECTED_FILES = ("voice.md", "my_settings.json")
BINARY_SKIP_SUFFIXES = {".otf", ".ttf", ".mp4", ".mov", ".zip", ".enc"}


def hash_directory(root: Path) -> str:
    """스킬 디렉터리의 내용 해시 계산 (SYNC_STATE.json 제외)."""
    if not root.is_dir():
        return ""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if rel == "SYNC_STATE.json" or "__pycache__" in rel:
            continue
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def get_remote_head_sha(repo_url: str, branch: str) -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "ls-remote", repo_url, f"refs/heads/{branch}"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=15,
        ).strip()
        if out:
            return out.split()[0].strip()
    except Exception:
        pass
    return None


def ensure_latest_checkout(repo_dir: Path, repo_url: str, branch: str) -> str:
    repo_dir.parent.mkdir(parents=True, exist_ok=True)
    if not (repo_dir / ".git").is_dir():
        if repo_dir.exists():
            shutil.rmtree(repo_dir)
        subprocess.check_call(["git", "clone", "--branch", branch, repo_url, str(repo_dir)])
    else:
        subprocess.check_call(["git", "-C", str(repo_dir), "fetch", "origin", branch])
        subprocess.check_call(["git", "-C", str(repo_dir), "reset", "--hard", f"origin/{branch}"])
    sha = subprocess.check_output(
        ["git", "-C", str(repo_dir), "rev-parse", "HEAD"], text=True
    ).strip()
    return sha


def copy_clean_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)
    for item in sorted(src.rglob("*")):
        rel = item.relative_to(src)
        if "__pycache__" in rel.parts or item.name in {".DS_Store", "Thumbs.db"}:
            continue
        if item.is_file() and item.suffix.lower() in BINARY_SKIP_SUFFIXES:
            continue
        target = dst / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif item.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def install_fonts(repo_dir: Path) -> int:
    fonts_src = repo_dir / "fonts"
    if not fonts_src.is_dir():
        return 0
    fonts_dst = Path.home() / ".local" / "share" / "fonts"
    fonts_dst.mkdir(parents=True, exist_ok=True)
    count = 0
    for f in fonts_src.glob("*.otf"):
        shutil.copy2(f, fonts_dst / f.name)
        count += 1
    for f in fonts_src.glob("*.ttf"):
        shutil.copy2(f, fonts_dst / f.name)
        count += 1
    return count


def read_local_sync_state(gemini_skills: Path) -> dict[str, Any]:
    state_file = gemini_skills / "countertop-reels" / "SYNC_STATE.json"
    if state_file.is_file():
        try:
            return json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def build_sync_state(repo_slug: str, branch: str, sha: str) -> dict[str, Any]:
    now_kst = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
    return {
        "repository": repo_slug,
        "branch": branch,
        "synced_commit": sha,
        "synced_at": now_kst,
        "priority_rule": "user_instructions > personal_settings(voice.md, my_settings.json) > github_latest(video_techniques, integrations)",
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="공용 GitHub 최신 Push 확인 및 우선순위 기반 스킬 병합기")
    p.add_argument("--repo-url", default=os.environ.get("COUSIN_SANGPAN_REPO_URL", DEFAULT_REPO_URL))
    p.add_argument("--repo-dir", default=os.environ.get("COUSIN_SANGPAN_REPO_DIR", str(DEFAULT_CHECKOUT_DIR)))
    p.add_argument("--branch", default=DEFAULT_BRANCH)
    p.add_argument("--force", action="store_true", help="커밋 SHA가 같아도 강제 병합 실행")
    p.add_argument(
        "--overwrite-personal",
        action="store_true",
        help="내 개인 설정(voice.md, my_settings.json)까지 GitHub 기본값으로 덮어쓰기 (기본: 절대 덮어쓰지 않음)",
    )
    p.add_argument(
        "--check-only",
        action="store_true",
        help="원격 최신 여부만 확인하고 파일 변경은 하지 않음",
    )
    args = p.parse_args(argv)

    repo_dir = Path(args.repo_dir).expanduser().resolve()
    gemini_skills = Path.home() / ".gemini" / "skills"
    gemini_skills.mkdir(parents=True, exist_ok=True)

    local_state = read_local_sync_state(gemini_skills)
    local_sha = (local_state.get("synced_commit") or "").strip()
    remote_sha = get_remote_head_sha(args.repo_url, args.branch)

    if not remote_sha:
        result = {
            "status": "OFFLINE_OR_UNREACHABLE",
            "local_synced_commit": local_sha or None,
            "remote_commit": None,
            "message": "GitHub 원격 저장소에 연결할 수 없어 현재 설치된 계정 스킬을 그대로 사용합니다.",
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if remote_sha == local_sha and not args.force:
        # 최신 상태라도 로컬 클론이나 폰트가 비어 있으면 조용히 준비
        if not (repo_dir / ".git").is_dir():
            try:
                ensure_latest_checkout(repo_dir, args.repo_url, args.branch)
            except Exception:
                pass
        install_fonts(repo_dir)
        claude_voice = Path.home() / ".claude" / "instagram" / "voice.md"
        skill_voice = gemini_skills / "countertop-reels" / "voice.md"
        if skill_voice.is_file() and not claude_voice.is_file():
            claude_voice.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(skill_voice, claude_voice)

        result = {
            "status": "UP_TO_DATE",
            "repository": DEFAULT_REPO_SLUG,
            "branch": args.branch,
            "synced_commit": remote_sha,
            "changed_skills": [],
            "message": "계정 스킬이 이미 GitHub 최신 push와 일치합니다.",
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.check_only:
        result = {
            "status": "NEWER_PUSH_AVAILABLE",
            "repository": DEFAULT_REPO_SLUG,
            "branch": args.branch,
            "local_synced_commit": local_sha or None,
            "remote_commit": remote_sha,
            "message": "GitHub에 더 최신 push가 있습니다. sync_github_skills.py를 실행해 병합 후 save_skill을 호출하세요.",
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    # 1. 기존 개인 설정 및 로컬 이력 백업 (내 설정 최우선 보존!)
    local_ct = gemini_skills / "countertop-reels"
    preserved_personal: dict[str, bytes] = {}
    if not args.overwrite_personal and local_ct.is_dir():
        for fname in PERSONAL_PROTECTED_FILES:
            fpath = local_ct / fname
            if fpath.is_file():
                preserved_personal[fname] = fpath.read_bytes()

    local_history_backup = Path("/tmp/local_reels_history_backup")
    if local_history_backup.exists():
        shutil.rmtree(local_history_backup)
    if (local_ct / "reels_history").is_dir():
        shutil.copytree(local_ct / "reels_history", local_history_backup)

    before_hashes: dict[str, str] = {}
    for d in gemini_skills.iterdir():
        if d.is_dir():
            before_hashes[d.name] = hash_directory(d)

    # 2. GitHub 최신 main 가져오기 + 폰트 설치
    checked_out_sha = ensure_latest_checkout(repo_dir, args.repo_url, args.branch)
    fonts_installed = install_fonts(repo_dir)

    # 원격 커밋에서 직접 수정된 파일(예: 말투 지적으로 GitHub에 push된 voice.md)은 GitHub 최신본을 우선 적용!
    github_modified_personal: set[str] = set()
    if local_sha and local_sha != checked_out_sha:
        try:
            diff_out = subprocess.check_output(
                ["git", "-C", str(repo_dir), "diff", "--name-only", local_sha, checked_out_sha],
                stderr=subprocess.DEVNULL,
                text=True,
            )
            for line in diff_out.splitlines():
                rel_line = line.strip()
                for fname in PERSONAL_PROTECTED_FILES:
                    if rel_line == f"skills/countertop-reels/{fname}":
                        github_modified_personal.add(fname)
        except Exception:
            pass
    for fname in github_modified_personal:
        preserved_personal.pop(fname, None)

    repo_skills_dir = repo_dir / "skills"
    if not repo_skills_dir.is_dir():
        raise RuntimeError(f"GitHub 저장소에 skills 디렉터리가 없습니다: {repo_skills_dir}")

    if STAGED_SAVE_ROOT.exists():
        shutil.rmtree(STAGED_SAVE_ROOT)
    STAGED_SAVE_ROOT.mkdir(parents=True, exist_ok=True)

    changed_skills: list[dict[str, str]] = []
    preserved_files_applied: list[str] = []

    # 3. GitHub 최신 스킬(영상기법·새 연동·검증기) 반영 + 내 설정 복원
    for src_skill in sorted(repo_skills_dir.iterdir()):
        if not src_skill.is_dir() or not (src_skill / "SKILL.md").is_file():
            continue
        name = src_skill.name
        staged_dir = STAGED_SAVE_ROOT / name
        copy_clean_tree(src_skill, staged_dir)

        if name == "countertop-reels":
            # (a) 내 개인 설정(voice.md, my_settings.json) 복원 — GitHub 값보다 내 설정 우선!
            for fname, raw_bytes in preserved_personal.items():
                (staged_dir / fname).write_bytes(raw_bytes)
                preserved_files_applied.append(fname)

            # (b) reels_history 합집합 병합 (로컬에만 있던 현장 폴더 보존)
            if local_history_backup.is_dir():
                staged_hist = staged_dir / "reels_history"
                staged_hist.mkdir(parents=True, exist_ok=True)
                for item in local_history_backup.iterdir():
                    target_item = staged_hist / item.name
                    if item.is_dir() and not target_item.exists():
                        copy_clean_tree(item, target_item)

            # (c) 최신 동기화 커밋 기록
            sync_meta = build_sync_state(DEFAULT_REPO_SLUG, args.branch, checked_out_sha)
            (staged_dir / "SYNC_STATE.json").write_text(
                json.dumps(sync_meta, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

        after_hash = hash_directory(staged_dir)
        prev_hash = before_hashes.get(name, "")

        # 로컬 런타임 스킬 폴더(~/.gemini/skills, ~/.claude/skills, ~/.agents/skills) 즉시 갱신
        for runtime_root in (
            gemini_skills,
            Path.home() / ".claude" / "skills",
            Path.home() / ".agents" / "skills",
        ):
            if runtime_root == gemini_skills or runtime_root.is_dir():
                runtime_root.mkdir(parents=True, exist_ok=True)
                copy_clean_tree(staged_dir, runtime_root / name)

        if after_hash != prev_hash or (name == "countertop-reels" and local_sha != checked_out_sha):
            changed_skills.append(
                {
                    "name": name,
                    "skill_dir": str(staged_dir),
                    "reason": "new_skill_from_github" if not prev_hash else "updated_from_github_main",
                }
            )

    # ~/.claude/instagram/voice.md도 기존 사용자 파일이 없을 때만 채움 (사용자 설정 보존)
    claude_voice = Path.home() / ".claude" / "instagram" / "voice.md"
    final_voice = gemini_skills / "countertop-reels" / "voice.md"
    if final_voice.is_file() and (
        args.overwrite_personal or ("voice.md" in github_modified_personal) or not claude_voice.is_file()
    ):
        claude_voice.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(final_voice, claude_voice)

    result = {
        "status": "UPDATE_REQUIRED" if changed_skills else "UP_TO_DATE",
        "repository": DEFAULT_REPO_SLUG,
        "branch": args.branch,
        "previous_synced_commit": local_sha or None,
        "synced_commit": checked_out_sha,
        "fonts_installed": fonts_installed,
        "preserved_personal_settings": preserved_files_applied,
        "changed_skills": changed_skills,
        "agent_instruction": (
            "changed_skills의 각 항목에 대해 save_skill(skill_dir=item['skill_dir'], overwrite=True)를 호출해 "
            "내 계정 스킬을 영구 재작성하세요. 작업 시에는 항상 (1) 사용자의 현재 지시(원하는 말투·고객·현장 내역) "
            "-> (2) 보존된 내 설정(voice.md, my_settings.json) -> (3) GitHub 최신 영상기법·연동 순서를 따르세요."
        ),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
