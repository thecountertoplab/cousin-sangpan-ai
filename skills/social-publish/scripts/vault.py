#!/usr/bin/env python3
"""AES-256-GCM 이중 암호화 인증 금고 (로컬 + 비공개 구글 드라이브 자동 동기화).

모든 인증 토큰·클라이언트 시크릿은 절대 평문으로 디스크나 드라이브에 저장하지 않으며,
Antigravity 보안 환경변수(`REELS_VAULT_KEY`)로부터 파생된 PBKDF2-HMAC-SHA256(600,000회)
256비트 키와 AES-256-GCM 인증 암호화로만 암·복호화됩니다.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

AAD_CONTEXT = b"sangpan-reels-vault-v1"
PBKDF2_ITERATIONS = 600_000
VAULT_FILENAME = "social_credentials.enc"
GDRIVE_VAULT_FOLDER_NAME = ".reels_vault_encrypted"
PREFERRED_GDRIVE_PARENT_ID = "1j7N2k882kLqYzmGzTMmBQpmryAczXK0m"  # 이원표 공유 드라이브 폴더 (접근 가능 시)

DEFAULT_LOCAL_VAULT_PATHS = [
    Path("/home/antigravity/kitchen-reels-project/.vault") / VAULT_FILENAME,
    Path.home() / ".config" / "reels-publisher" / VAULT_FILENAME,
]


class VaultError(RuntimeError):
    """암호화 금고 관련 오류."""


def get_master_key(explicit_key: str | None = None) -> str:
    key = (explicit_key or os.environ.get("REELS_VAULT_KEY") or "").strip()
    if not key:
        raise VaultError(
            "암호화 마스터 키(REELS_VAULT_KEY)가 설정되지 않았습니다. "
            "채팅의 보안 입력 카드(REELS_VAULT_KEY)에 나만의 암호문구(8자 이상)를 먼저 저장해 주세요."
        )
    if len(key) < 8:
        raise VaultError("보안을 위해 REELS_VAULT_KEY는 최소 8자 이상으로 설정해 주세요.")
    return key


def _derive_aes_key(master_key: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    )
    return kdf.derive(master_key.encode("utf-8"))


def encrypt_payload(payload: dict[str, Any], master_key: str) -> bytes:
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_aes_key(master_key, salt, PBKDF2_ITERATIONS)
    aesgcm = AESGCM(key)
    plaintext = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ciphertext = aesgcm.encrypt(nonce, plaintext, AAD_CONTEXT)
    envelope = {
        "v": 1,
        "cipher": "AES-256-GCM",
        "kdf": "PBKDF2-HMAC-SHA256",
        "iter": PBKDF2_ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    return (json.dumps(envelope, indent=2) + "\n").encode("utf-8")


def decrypt_payload(raw_bytes: bytes, master_key: str) -> dict[str, Any]:
    try:
        envelope = json.loads(raw_bytes.decode("utf-8"))
        salt = base64.b64decode(envelope["salt"])
        nonce = base64.b64decode(envelope["nonce"])
        ciphertext = base64.b64decode(envelope["ciphertext"])
        iterations = int(envelope.get("iter", PBKDF2_ITERATIONS))
    except Exception as exc:
        raise VaultError("암호화 금고 파일 형식이 손상되었거나 올바르지 않습니다.") from exc

    key = _derive_aes_key(master_key, salt, iterations)
    aesgcm = AESGCM(key)
    try:
        plaintext = aesgcm.decrypt(nonce, ciphertext, AAD_CONTEXT)
    except InvalidTag as exc:
        raise VaultError(
            "암호화 금고 복호화에 실패했습니다. REELS_VAULT_KEY 비밀번호가 처음 저장할 때와 일치하는지 확인해 주세요."
        ) from exc

    data = json.loads(plaintext.decode("utf-8"))
    if not isinstance(data, dict):
        raise VaultError("복호화된 금고 데이터 구조가 올바르지 않습니다.")
    return data


def _atomic_write_secure(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".vault_tmp_")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
        os.chmod(path, 0o600)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _gdrive_bin() -> str | None:
    return shutil.which("gdrive") or (
        "/opt/antigravity/bin/gdrive" if Path("/opt/antigravity/bin/gdrive").exists() else None
    )


def _run_gdrive_json(args: list[str], timeout: int = 20) -> Any | None:
    gbin = _gdrive_bin()
    if not gbin:
        return None
    cmd = [gbin, *args, "--json"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        return json.loads(proc.stdout)
    except Exception:
        return None


def _extract_files_list(parsed: Any) -> list[dict[str, Any]]:
    if isinstance(parsed, list):
        return [x for x in parsed if isinstance(x, dict)]
    if isinstance(parsed, dict):
        for k in ("files", "items", "results", "data"):
            if isinstance(parsed.get(k), list):
                return [x for x in parsed[k] if isinstance(x, dict)]
        if "id" in parsed and "name" in parsed:
            return [parsed]
    return []


def find_gdrive_vault_file_readonly() -> tuple[str | None, str | None]:
    """읽기 전용(`gdrive readonly`)으로 드라이브에 백업된 암호화 금고 파일 ID와 폴더 ID를 찾는다."""
    parsed = _run_gdrive_json(["readonly", "search", "--name-exact", VAULT_FILENAME])
    files = _extract_files_list(parsed)
    if files:
        file_id = files[0].get("id")
        parents = files[0].get("parents") or []
        parent_id = parents[0] if parents else None
        return file_id, parent_id

    folder_parsed = _run_gdrive_json(["readonly", "search", "--name-exact", GDRIVE_VAULT_FOLDER_NAME])
    folders = _extract_files_list(folder_parsed)
    if folders:
        folder_id = folders[0].get("id")
        if folder_id:
            in_folder = _extract_files_list(
                _run_gdrive_json(["readonly", "ls", folder_id, "--max", "20"])
            )
            for item in in_folder:
                if item.get("name") == VAULT_FILENAME:
                    return item.get("id"), folder_id
            return None, folder_id
    return None, None


def restore_vault_from_gdrive_if_needed(target_path: Path) -> bool:
    """로컬에 금고 파일이 없을 때 구글 드라이브에서 암호화된 `.enc` 파일을 내려받는다 (읽기 전용)."""
    if target_path.exists() and target_path.stat().st_size > 0:
        return True
    gbin = _gdrive_bin()
    if not gbin:
        return False
    file_id, _ = find_gdrive_vault_file_readonly()
    if not file_id:
        return False

    target_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(target_path.parent, 0o700)
    except OSError:
        pass
    tmp_path = target_path.with_suffix(".download_tmp")
    try:
        proc = subprocess.run(
            [gbin, "readonly", "download", file_id, "--out", str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if proc.returncode == 0 and tmp_path.exists() and tmp_path.stat().st_size > 0:
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, target_path)
            return True
    except Exception:
        pass
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
    return False


def sync_encrypted_vault_to_gdrive(local_enc_path: Path) -> tuple[bool, str]:
    """암호화된 `.enc` 파일만 비공개 드라이브 폴더에 백업한다 (전체공개 공유 절대 안 함)."""
    gbin = _gdrive_bin()
    if not gbin or not local_enc_path.exists():
        return False, "gdrive 미연결 (로컬 암호화 저장만 완료)"

    file_id, folder_id = find_gdrive_vault_file_readonly()
    if file_id:
        proc = subprocess.run(
            [gbin, "mutate", "update", file_id, str(local_enc_path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if proc.returncode == 0:
            return True, f"구글 드라이브 암호화 백업 갱신 완료 (ID: {file_id})"
        return False, f"드라이브 갱신 실패: {proc.stderr.strip()[:120]}"

    if not folder_id:
        # 이원표 폴더가 접근 가능하면 그 안에 비공개 폴더 생성, 아니면 내 드라이브 루트에 생성
        parent_check = _run_gdrive_json(["readonly", "info", PREFERRED_GDRIVE_PARENT_ID])
        mkdir_cmd = [gbin, "mutate", "mkdir", GDRIVE_VAULT_FOLDER_NAME]
        if parent_check:
            mkdir_cmd.extend(["--parent", PREFERRED_GDRIVE_PARENT_ID])
        mkdir_cmd.append("--json")
        proc = subprocess.run(mkdir_cmd, capture_output=True, text=True, timeout=20, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            try:
                created = json.loads(proc.stdout)
                folder_id = created.get("id")
            except Exception:
                pass
        if not folder_id:
            _, folder_id = find_gdrive_vault_file_readonly()

    upload_cmd = [gbin, "mutate", "upload", str(local_enc_path)]
    if folder_id:
        upload_cmd.extend(["--parent", folder_id])
    proc = subprocess.run(upload_cmd, capture_output=True, text=True, timeout=30, check=False)
    if proc.returncode == 0:
        return True, "구글 드라이브 비공개 암호화 금고 백업 완료"
    return False, f"드라이브 업로드 실패: {proc.stderr.strip()[:120]}"


def get_active_vault_path() -> Path:
    custom = os.environ.get("REELS_VAULT_PATH")
    if custom:
        return Path(custom)
    for p in DEFAULT_LOCAL_VAULT_PATHS:
        if p.exists():
            return p
    return DEFAULT_LOCAL_VAULT_PATHS[0]


def load_vault(master_key: str | None = None, auto_restore_gdrive: bool = True) -> dict[str, Any]:
    key = get_master_key(master_key)
    vault_path = get_active_vault_path()
    if not vault_path.exists() and auto_restore_gdrive:
        restore_vault_from_gdrive_if_needed(vault_path)
    if not vault_path.exists():
        return {"youtube": {}, "instagram": {}}
    raw = vault_path.read_bytes()
    data = decrypt_payload(raw, key)
    data.setdefault("youtube", {})
    data.setdefault("instagram", {})
    return data


def save_vault(
    data: dict[str, Any],
    master_key: str | None = None,
    sync_gdrive: bool = True,
) -> dict[str, Any]:
    key = get_master_key(master_key)
    encrypted_bytes = encrypt_payload(data, key)

    custom = os.environ.get("REELS_VAULT_PATH")
    paths = [Path(custom)] if custom else DEFAULT_LOCAL_VAULT_PATHS
    primary_path = paths[0]
    for p in paths:
        _atomic_write_secure(p, encrypted_bytes)

    gdrive_ok, gdrive_msg = (False, "건너뜀")
    if sync_gdrive and not custom:
        gdrive_ok, gdrive_msg = sync_encrypted_vault_to_gdrive(primary_path)

    return {
        "local_path": str(primary_path),
        "gdrive_synced": gdrive_ok,
        "gdrive_message": gdrive_msg,
    }


def get_masked_status(auto_restore_gdrive: bool = True) -> dict[str, Any]:
    """토큰 원문을 절대 노출하지 않고 연동 상태만 안전하게 반환한다."""
    vault_path = get_active_vault_path()
    has_key = bool((os.environ.get("REELS_VAULT_KEY") or "").strip())
    if not vault_path.exists() and auto_restore_gdrive:
        restore_vault_from_gdrive_if_needed(vault_path)

    status: dict[str, Any] = {
        "encryption": "AES-256-GCM (PBKDF2-HMAC-SHA256, 600,000 iterations)",
        "master_key_configured": has_key,
        "vault_file_exists": vault_path.exists(),
        "vault_path": str(vault_path),
        "youtube": {"connected": False},
        "instagram": {"connected": False},
    }
    if not has_key or not vault_path.exists():
        return status

    try:
        data = load_vault(auto_restore_gdrive=False)
    except VaultError as exc:
        status["error"] = str(exc)
        return status

    yt = data.get("youtube") or {}
    if yt.get("refresh_token") and yt.get("client_id") and yt.get("client_secret"):
        status["youtube"] = {
            "connected": True,
            "channel_title": yt.get("channel_title") or "(연결됨)",
            "channel_id": yt.get("channel_id") or "",
            "updated_at": yt.get("updated_at") or "",
        }
    elif yt.get("client_id") and yt.get("client_secret"):
        status["youtube"] = {
            "connected": False,
            "client_configured": True,
            "note": "클라이언트 키 저장됨 — 1회 구글 로그인 승인 대기 중",
        }

    ig = data.get("instagram") or {}
    if ig.get("access_token") and ig.get("ig_user_id"):
        status["instagram"] = {
            "connected": True,
            "username": ig.get("ig_username") or "(연결됨)",
            "ig_user_id": ig.get("ig_user_id"),
            "mode": ig.get("mode") or "facebook_graph",
            "token_type": ig.get("token_type") or "unknown",
            "expires_at": ig.get("expires_at") or "무기한(페이지 토큰)",
            "updated_at": ig.get("updated_at") or "",
        }
    return status
