"""The secret key behind every pseudonym and date shift.

Whoever holds the key and a list of patient IDs can undo the pseudonyms, so the file is
readable by its owner only, stays out of git, and is never printed.

The file is one line: the key as 64 hex characters, a colon, and a short checksum. The checksum
matters because a damaged key would not fail by itself. It would silently give every patient a
new pseudonym.
"""

import hashlib
import os
import secrets
import subprocess  # noqa: S404 - used once, for the Windows tool icacls
import warnings
from pathlib import Path

KEY_BYTES = 32
OWNER_RIGHTS = "*S-1-3-4"  # the built-in Windows account "OWNER RIGHTS", the same in every language


class KeyFileError(Exception):
    """The key file exists but cannot be trusted."""


def load_key(path: Path) -> bytes:
    """Return the key stored at `path`, creating it on first use."""
    path = Path(path)
    if not path.exists():
        _create(path)
    return _read(path)


def _create(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(KEY_BYTES)
    # O_EXCL refuses to overwrite a key that another process created in the meantime.
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w", encoding="ascii") as file:
        restrict_to_owner(path)  # before the key is written, not after
        file.write(f"{key.hex()}:{_checksum(key)}\n")


def _read(path: Path) -> bytes:
    try:
        key_hex, checksum = path.read_text(encoding="ascii").strip().split(":")
        key = bytes.fromhex(key_hex)
    except ValueError:
        key, checksum = b"", ""
    if len(key) != KEY_BYTES or checksum != _checksum(key):
        raise KeyFileError(
            f"The key file {path} is damaged or incomplete. Restore it from a backup, or delete it "
            "to start with a new key. A new key changes every pseudonym, so the guard history must "
            "be reset as well."
        )
    return key


def _checksum(key: bytes) -> str:
    return hashlib.sha256(b"checksum:" + key).hexdigest()[:8]


def restrict_to_owner(path: Path) -> None:
    """Let only the owner read a file, or a folder with everything that is created in it later."""
    is_folder = path.is_dir()
    if os.name != "nt":
        path.chmod(0o700 if is_folder else 0o600)
        return
    # Windows ignores the POSIX mode, so remove inherited access and keep only the owner.
    access = f"{OWNER_RIGHTS}:{'(OI)(CI)' if is_folder else ''}F"
    icacls = Path(os.environ["SYSTEMROOT"]) / "System32" / "icacls.exe"
    command = [str(icacls), str(path), "/inheritance:r", "/grant:r", access]
    result = subprocess.run(command, capture_output=True, check=False)  # noqa: S603 - fixed command
    if result.returncode != 0:
        warnings.warn(f"Could not restrict access to {path}. Check its permissions.", stacklevel=2)
