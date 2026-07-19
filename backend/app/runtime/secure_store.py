from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import os
from pathlib import Path


CRYPTPROTECT_LOCAL_MACHINE = 0x4


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


class SecureStoreError(RuntimeError):
    pass


def postgres_password_file() -> Path:
    program_data = Path(os.environ.get("ProgramData", r"C:\ProgramData"))
    return program_data / "Lepto Research Manager" / "secure" / "postgres_password.dpapi"


def store_postgres_password(password: str) -> Path:
    if not password:
        raise SecureStoreError("Database password cannot be blank.")
    encrypted = _protect(password.encode("utf-8"))
    path = postgres_password_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(base64.b64encode(encrypted).decode("ascii"), encoding="ascii")
    return path


def load_postgres_password() -> str | None:
    path = postgres_password_file()
    if not path.exists():
        return None
    try:
        encrypted = base64.b64decode(path.read_text(encoding="ascii"))
        return _unprotect(encrypted).decode("utf-8")
    except Exception as exc:  # pragma: no cover - host-specific Windows crypto behavior
        raise SecureStoreError("The packaged database credential could not be decrypted.") from exc


def _protect(data: bytes) -> bytes:
    input_blob = _blob_from_bytes(data)
    output_blob = DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(input_blob),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_LOCAL_MACHINE,
        ctypes.byref(output_blob),
    )
    if not ok:
        raise SecureStoreError("Windows could not protect the database credential.")
    return _bytes_from_blob(output_blob)


def _unprotect(data: bytes) -> bytes:
    input_blob = _blob_from_bytes(data)
    output_blob = DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(input_blob),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(output_blob),
    )
    if not ok:
        raise SecureStoreError("Windows could not unprotect the database credential.")
    return _bytes_from_blob(output_blob)


def _blob_from_bytes(data: bytes) -> DATA_BLOB:
    buffer = ctypes.create_string_buffer(data)
    return DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))


def _bytes_from_blob(blob: DATA_BLOB) -> bytes:
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob.pbData)
