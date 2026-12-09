"""Read-only local device information. Never sends telemetry or enumerates files."""
from __future__ import annotations
import ctypes
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys


def model_directory() -> Path:
    """Ollama's usual store, respecting an explicit OLLAMA_MODELS override."""
    value = os.environ.get("OLLAMA_MODELS")
    return Path(value).expanduser().resolve() if value else Path.home() / ".ollama" / "models"


def available_disk_bytes(path: Path) -> int | None:
    try:
        path = path.resolve()
        while not path.exists() and path.parent != path:
            path = path.parent
        return shutil.disk_usage(path).free
    except (OSError, RuntimeError, ValueError):
        return None


def memory_bytes() -> int | None:
    try:
        if sys.platform == "darwin":
            return int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"], timeout=2, text=True).strip())
        if sys.platform == "win32":
            class MemoryStatus(ctypes.Structure):
                _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [(key, ctypes.c_uint64) for key in ("total_phys", "avail_phys", "total_page", "avail_page", "total_virtual", "avail_virtual", "avail_extended")]
            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            return int(status.total_phys) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return None


def device_info() -> dict:
    path = model_directory()
    return {"platform": "mac" if sys.platform == "darwin" else "win" if sys.platform == "win32" else "other",
            "os": platform.system(), "os_version": platform.mac_ver()[0] or platform.release(),
            "python": platform.python_version(), "memory_bytes": memory_bytes(),
            "free_bytes": available_disk_bytes(path), "custom_model_store": bool(os.environ.get("OLLAMA_MODELS"))}
