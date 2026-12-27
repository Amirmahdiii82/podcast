"""Google Drive sync helper using the authenticated `gdrive` CLI.

Mirrors local unified `output/` (podcasts, transcripts, scripts, reels) into a
Google Drive folder (`GDRIVE_FOLDER_ID`), updating existing files in place so
Drive links stay stable across machines.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

FOLDER_MIME = "application/vnd.google-apps.folder"
SKIP_NAMES = {".DS_Store", "Thumbs.db"}


def _gdrive(*args: str, parse_json: bool = False):
    if not shutil.which("gdrive"):
        raise RuntimeError(
            "gdrive CLI not found on PATH. Sign in via the Google Drive plugin or install gdrive."
        )
    cmd = ["gdrive", *args]
    if parse_json and "--json" not in cmd:
        cmd.append("--json")
    delay = 3.0
    for attempt in range(5):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0:
            if parse_json:
                return json.loads(r.stdout) if r.stdout.strip() else []
            return r.stdout.strip()
        msg = (r.stderr or r.stdout).strip()
        retryable = any(k in msg for k in ("RATE_LIMIT_EXCEEDED", "rateLimitExceeded", "429", "500", "503"))
        if retryable and attempt < 4:
            print(f"  ! Drive rate limit, retrying in {delay:.0f}s...")
            time.sleep(delay)
            delay = min(delay * 2, 30.0)
            continue
        raise RuntimeError(f"gdrive {' '.join(args)} failed: {msg[:400]}")
    raise RuntimeError("unreachable")


def _list_children(folder_id: str) -> dict[str, dict]:
    data = _gdrive("readonly", "ls", folder_id, parse_json=True)
    items = data.get("files", data) if isinstance(data, dict) else data
    out: dict[str, dict] = {}
    for it in items or []:
        name = it.get("name")
        if name:
            out[name] = it
    return out


def _ensure_folder(name: str, parent_id: str, existing: dict[str, dict]) -> str:
    cur = existing.get(name)
    if cur and cur.get("mimeType") == FOLDER_MIME:
        return str(cur["id"])
    out_txt = _gdrive("mutate", "mkdir", name, "--parent", parent_id)
    # Refresh parent listing to get the exact created folder ID reliably
    refreshed = _list_children(parent_id)
    fid = (refreshed.get(name) or {}).get("id")
    if not fid:
        raise RuntimeError(f"Could not resolve created Drive folder id for {name} (output: {out_txt})")
    return str(fid)


def find_or_create_root_folder(folder_name: str) -> str:
    """Find an existing top-level Drive folder by exact name, or create it."""
    data = _gdrive("readonly", "search", "--name-exact", folder_name, parse_json=True)
    items = data.get("files", data) if isinstance(data, dict) else data
    for it in items or []:
        if it.get("mimeType") == FOLDER_MIME and not it.get("trashed"):
            return str(it["id"])
    _gdrive("mutate", "mkdir", folder_name)
    data2 = _gdrive("readonly", "search", "--name-exact", folder_name, parse_json=True)
    items2 = data2.get("files", data2) if isinstance(data2, dict) else data2
    for it in items2 or []:
        if it.get("mimeType") == FOLDER_MIME and not it.get("trashed"):
            return str(it["id"])
    raise RuntimeError(f"Could not create or locate Google Drive folder: {folder_name}")


def sync_directory(
    local_dir: Path,
    remote_folder_id: str = "",
    *,
    folder_name: str = "Bizy Content Studio",
    include_hidden: bool = False,
) -> tuple[str, dict[str, int]]:
    """Recursively upload/update all files from `local_dir` into Google Drive."""
    if not local_dir.is_dir():
        raise FileNotFoundError(f"Directory not found: {local_dir}")
    target_id = remote_folder_id or find_or_create_root_folder(folder_name)

    stats = {"uploaded": 0, "updated": 0, "folders": 0}

    def walk(cur_local: Path, cur_remote_id: str) -> None:
        existing = _list_children(cur_remote_id)
        for entry in sorted(cur_local.iterdir()):
            if entry.name in SKIP_NAMES:
                continue
            if not include_hidden and entry.name.startswith("."):
                continue
            if entry.is_dir():
                sub_id = _ensure_folder(entry.name, cur_remote_id, existing)
                stats["folders"] += 1
                walk(entry, sub_id)
            elif entry.is_file():
                cur = existing.get(entry.name)
                if cur and cur.get("mimeType") != FOLDER_MIME:
                    print(f"  ↻ updating {entry.relative_to(local_dir)}")
                    _gdrive("mutate", "update", str(cur["id"]), str(entry))
                    stats["updated"] += 1
                else:
                    print(f"  ↑ uploading {entry.relative_to(local_dir)}")
                    _gdrive("mutate", "upload", str(entry), "--parent", cur_remote_id)
                    stats["uploaded"] += 1

    walk(local_dir, target_id)
    return target_id, stats
