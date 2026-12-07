"""One-click local models: a short list of GGUFs known to load, downloaded into MLE's folder.

Stell (2026-10-23): "is it possible to add a one click install to a good 8b
model?" The list is short on purpose. A model on it has a fixed file, size and
SHA-256 from its Hugging Face repo, a context window the story contract fits
in (12288 tokens or more), and an architecture the pinned llama-cpp-python
loads. Hermes 3 (Llama 3.1 8B) is the recommended one, Stell's pick ("expecting
less and getting more is our goal anyway"); Qwen3 8B is the model the 8B runs
were measured on, kept so the baseline is one click away.

A download goes to ``<name>.part`` beside the others, resumes from where it
stopped (HTTP Range), is checked against its SHA-256 and only then renamed to
its ``.gguf`` name, so a cut download never looks like a model. ``use()`` sets
the engine to MLE with that file.
"""
from __future__ import annotations

import errno
import hashlib
import http.client
import os
import shutil
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from app.mle import models_dir

CATALOG: list[dict[str, Any]] = [
    {
        "id": "hermes-3-llama-3.1-8b",
        "title": "Hermes 3 (Llama 3.1 8B)",
        "summary": "Natural prose and a steady character voice; 128K context. Nous Research's Llama 3.1 tune.",
        "repo": "NousResearch/Hermes-3-Llama-3.1-8B-GGUF",
        "file": "Hermes-3-Llama-3.1-8B.Q4_K_M.gguf",
        "size": 4920733824,
        "sha256": "d4403ce5a6e930f4c2509456388c20d633a15ff08dd52ef3b142ff1810ec3553",
        "recommended": True,
    },
    {
        "id": "llama-3.1-8b-instruct",
        "title": "Llama 3.1 8B Instruct",
        "summary": "Meta's own Llama 3.1 8B, without a story tune; 128K context.",
        "repo": "bartowski/Meta-Llama-3.1-8B-Instruct-GGUF",
        "file": "Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf",
        "size": 4920739232,
        "sha256": "7b064f5842bf9532c91456deda288a1b672397a54fa729aa665952863033557c",
    },
    {
        "id": "qwen3-8b",
        "title": "Qwen3 8B",
        "summary": "The model Mørkyn's 8B test runs were measured on; the baseline to compare against.",
        "repo": "Qwen/Qwen3-8B-GGUF",
        "file": "Qwen3-8B-Q4_K_M.gguf",
        "size": 5027783488,
        "sha256": "d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785",
    },
    {
        "id": "qwen3-30b-a3b-instruct-2507",
        "title": "Qwen3 30B-A3B Instruct (2507)",
        "summary": "A 30B mixture-of-experts model that works only 3B per word, so it runs near 8B speed; "
        "larger than a 12 GB card, so part of it sits in system RAM. No thinking mode.",
        "repo": "unsloth/Qwen3-30B-A3B-Instruct-2507-GGUF",
        "file": "Qwen3-30B-A3B-Instruct-2507-UD-Q3_K_XL.gguf",
        "size": 13833048480,
        "sha256": "36c21449a36760933709aa8fe6ffafe946961a6dc9174b6ad10ba6000e649121",
    },
]

_PROGRESS: dict[str, dict[str, Any]] = {}
_LOCK = threading.Lock()
_CHUNK = 1 << 20


def entry(model_id: str) -> dict[str, Any] | None:
    return next((dict(e) for e in CATALOG if e["id"] == model_id), None)


def url_for(item: dict[str, Any]) -> str:
    return f"https://huggingface.co/{item['repo']}/resolve/main/{item['file']}"


def _target(item: dict[str, Any]) -> Path:
    return models_dir() / item["file"]


def _part(item: dict[str, Any]) -> Path:
    return models_dir() / (item["file"] + ".part")


def _set(model_id: str, **fields: Any) -> None:
    with _LOCK:
        current = dict(_PROGRESS.get(model_id) or {})
        current.update(fields)
        current["at"] = time.time()
        _PROGRESS[model_id] = current


def status() -> dict[str, Any]:
    """The catalog with what is on disk, what is downloading, and the free space where models go."""
    from app.launcher_prefs import load_prefs

    current = str(load_prefs().get("mle_model") or "")
    folder = models_dir()
    free = 0
    try:
        folder.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(folder).free
    except OSError:
        pass
    models = []
    for item in CATALOG:
        target, part = _target(item), _part(item)
        installed = target.is_file() and target.stat().st_size == item["size"]
        partial = part.stat().st_size if part.is_file() else 0
        models.append({
            **item,
            "url": url_for(item),
            "installed": installed,
            "partial": partial,
            "in_use": installed and current in {item["file"], item["file"].removesuffix(".gguf"), str(target)},
            "progress": dict(_PROGRESS.get(item["id"]) or {}),
        })
    try:
        any_model = any(folder.glob("*.gguf"))
    except OSError:
        any_model = False
    from app.mle import default_models_dir

    return {
        "folder": str(folder),
        "default_folder": str(default_models_dir()),
        "free": free,
        "models": models,
        "any_model": any_model,
    }


def open_folder(_model_id: str = "") -> dict[str, Any]:
    """Show the models folder in the system's file manager (made first if it is not there yet)."""
    import os
    import subprocess
    import sys

    folder = models_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as exc:
        return {"ok": False, "error": f"Could not open {folder}: {exc}"}
    return {"ok": True, "note": f"Opened {folder}", "folder": str(folder)}


def _hash_existing(path: Path, stop: threading.Event | None = None) -> "hashlib._Hash":
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(_CHUNK), b""):
            if stop is not None and stop.is_set():
                raise Cancelled()
            digest.update(block)
    return digest


class Cancelled(Exception):
    """The player pressed Cancel; the .part file stays so Resume carries on."""


class Fatal(Exception):
    """A failure waiting will not fix (the file is gone, access refused, no room)."""


# Seconds to wait before each retry after a cut connection; the last step repeats
# until the connection is back or the player cancels. Tests shorten it.
WAIT_STEPS: tuple[float, ...] = (3, 5, 10, 20, 30)
_CANCEL: dict[str, threading.Event] = {}


def plain_error(exc: BaseException) -> str:
    """One sentence a player can act on, from a download exception."""
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (401, 403):
            return "Hugging Face refused the download (access denied). The model may now need a login; try another one."
        if exc.code == 404:
            return "The model file is no longer on Hugging Face. Try another model, or update Mørkyn."
        if exc.code == 429:
            return "Hugging Face asked us to slow down (too many requests)."
        if exc.code >= 500:
            return f"Hugging Face is having trouble (error {exc.code})."
        return f"Hugging Face answered with error {exc.code}."
    if getattr(exc, "errno", None) in (errno.ENOSPC, errno.EDQUOT):
        return "The disk is full. Free some space, then press Resume."
    if getattr(exc, "errno", None) in (errno.EACCES, errno.EROFS):
        return "Mørkyn may not write to the models folder (permission denied)."
    text = str(getattr(exc, "reason", "") or exc).lower()
    if isinstance(exc, (TimeoutError, socket.timeout)) or "timed out" in text:
        return "The connection went quiet (timed out)."
    if "name or service not known" in text or "getaddrinfo" in text or "temporary failure in name resolution" in text:
        return "No internet connection (huggingface.co could not be found)."
    if "certificate" in text:
        return "The secure connection could not be checked (certificate problem). A clock that is wrong, or a proxy, can cause this."
    if "eof" in text or "reset" in text or "broken pipe" in text or "closed" in text or "incomplete" in text:
        return "The connection was cut."
    if "refused" in text or "unreachable" in text:
        return "Hugging Face could not be reached."
    return f"The download stopped: {exc}"[:200]


def _transient(exc: BaseException) -> bool:
    """True for a failure worth waiting out: a cut or quiet connection, a busy server."""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code == 429 or exc.code >= 500
    if getattr(exc, "errno", None) in (errno.ENOSPC, errno.EACCES, errno.EROFS, errno.EDQUOT):
        return False  # the disk, not the connection: waiting will not help
    return isinstance(exc, (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, ssl.SSLError, OSError))


def _pause(model_id: str, seconds: float, why: str, have: int, total: int) -> None:
    """Wait out a cut connection, telling the page how long; raise Cancelled if the player cancels."""
    until = time.time() + seconds
    stop = _CANCEL.setdefault(model_id, threading.Event())
    while True:
        left = until - time.time()
        if left <= 0:
            return
        _set(model_id, state="waiting", bytes=have, total=total, error=why, retry_in=int(left + 0.99))
        if stop.wait(min(1.0, left)):
            raise Cancelled()


def download(item: dict[str, Any], url: str | None = None) -> Path:
    """Fetch the model into its .part file, waiting out cut connections and resuming each time.

    Only whole bytes are ever appended and hashed, so the .part is always a clean
    prefix of the file. It is flushed to disk, checked against its SHA-256 and only
    then renamed to its .gguf name, so a cut, a crash or a bad copy never looks like
    a model.
    """
    model_id = item["id"]
    total = item["size"]
    target, part = _target(item), _part(item)
    stop = _CANCEL.setdefault(model_id, threading.Event())
    target.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.is_file() else 0
    if have > total:
        part.unlink()
        have = 0
    need = total - have
    free = shutil.disk_usage(target.parent).free
    if free < need + (256 << 20):
        raise Fatal(f"Not enough disk space: {need / 2**30:.1f} GB more is needed in {target.parent} and {free / 2**30:.1f} GB is free.")
    _set(model_id, state="checking" if have else "downloading", bytes=have, total=total, error="", retry_in=0)
    digest = _hash_existing(part, stop) if have else hashlib.sha256()
    failures = 0
    while have < total:
        if stop.is_set():
            raise Cancelled()
        req = urllib.request.Request(url or url_for(item), headers={"User-Agent": "Morkyn-Models"})
        if have:
            req.add_header("Range", f"bytes={have}-")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                if have and getattr(resp, "status", 200) != 206:
                    # The server ignored the range: start over rather than append the file again.
                    have, digest = 0, hashlib.sha256()
                    part.unlink(missing_ok=True)
                with part.open("ab") as fh:
                    while have < total:
                        if stop.is_set():
                            raise Cancelled()
                        chunk = resp.read(min(_CHUNK, total - have))
                        if not chunk:
                            break
                        fh.write(chunk)
                        digest.update(chunk)
                        have += len(chunk)
                        failures = 0
                        _set(model_id, state="downloading", bytes=have, total=total, error="", retry_in=0)
            if have < total:
                raise http.client.IncompleteRead(b"", total - have)
        except Cancelled:
            raise
        except Exception as exc:
            if not _transient(exc):
                raise Fatal(plain_error(exc)) from exc
            # The bytes already written are whole and hashed; carry on from the file's real end.
            have = part.stat().st_size if part.is_file() else 0
            if have == 0:
                digest = hashlib.sha256()
            wait = WAIT_STEPS[min(failures, len(WAIT_STEPS) - 1)]
            failures += 1
            _pause(model_id, wait, f"{plain_error(exc)} Waiting to try again; the download carries on from {have / 2**30:.2f} GB.", have, total)
    _set(model_id, state="checking", bytes=have, total=total, error="", retry_in=0)
    with part.open("rb+") as fh:
        os.fsync(fh.fileno())
    if have != total or digest.hexdigest() != item["sha256"]:
        part.unlink(missing_ok=True)
        raise Fatal("The downloaded file was damaged (its checksum did not match) and was removed. Press Install to download it again.")
    part.replace(target)
    return target


def install(model_id: str, *, wait: bool = False, url: str | None = None) -> dict[str, Any]:
    """Download a catalog model (in a thread unless ``wait``). Progress is read from status()."""
    item = entry(model_id)
    if item is None:
        return {"ok": False, "error": f"unknown model {model_id!r}"}
    if (_PROGRESS.get(model_id) or {}).get("state") in {"downloading", "checking", "waiting"}:
        return {"ok": True, "already": True}
    if _target(item).is_file() and _target(item).stat().st_size == item["size"]:
        return {"ok": True, "installed": True}
    _CANCEL[model_id] = threading.Event()

    def work() -> None:
        try:
            download(item, url)
            _set(model_id, state="installed", error="", retry_in=0)
            # The first model on disk becomes the one used, so a new player
            # does not also have to find the Use button.
            if [p.name for p in models_dir().glob("*.gguf")] == [item["file"]]:
                use(model_id)
        except Cancelled:
            have = _part(item).stat().st_size if _part(item).is_file() else 0
            _set(model_id, state="cancelled", bytes=have, error="", retry_in=0)
        except Fatal as exc:
            _set(model_id, state="failed", error=str(exc)[:300], retry_in=0)
        except Exception as exc:
            _set(model_id, state="failed", error=plain_error(exc), retry_in=0)

    _set(model_id, state="downloading", bytes=0, total=item["size"], error="", retry_in=0)
    if wait:
        work()
        return {"ok": _PROGRESS[model_id].get("state") == "installed", **_PROGRESS[model_id]}
    threading.Thread(target=work, daemon=True, name=f"model-{model_id}").start()
    return {"ok": True, "started": True}


def cancel(model_id: str) -> dict[str, Any]:
    """Stop a download; what was fetched stays so Resume carries on from there."""
    if entry(model_id) is None:
        return {"ok": False, "error": f"unknown model {model_id!r}"}
    event = _CANCEL.get(model_id)
    if event is not None:
        event.set()
    return {"ok": True, "note": "Download cancelled. What was downloaded is kept; press Resume to carry on, or Remove to delete it."}


def use(model_id: str) -> dict[str, Any]:
    """Make an installed catalog model the one MLE runs: the launcher prefs, the live env and the model settings."""
    from app.launcher_prefs import apply_prefs_to_env, save_prefs
    from app.llm import update_model_config

    item = entry(model_id)
    if item is None:
        return {"ok": False, "error": f"unknown model {model_id!r}"}
    if not _target(item).is_file():
        return {"ok": False, "error": f"{item['title']} is not installed"}
    apply_prefs_to_env(save_prefs({"model_provider": "mle", "mle_model": item["file"]}))
    update_model_config({"provider": "mle", "mle_model": item["file"]})
    return {"ok": True, "note": f"{item['title']} is the model now; it loads on the next turn."}


def remove(model_id: str) -> dict[str, Any]:
    item = entry(model_id)
    if item is None:
        return {"ok": False, "error": f"unknown model {model_id!r}"}
    if (_PROGRESS.get(model_id) or {}).get("state") in {"downloading", "checking", "waiting"}:
        # Stop the download first, so it does not write a new .part after the delete.
        cancel(model_id)
        for _ in range(50):
            if (_PROGRESS.get(model_id) or {}).get("state") not in {"downloading", "checking", "waiting"}:
                break
            time.sleep(0.1)
    for path in (_target(item), _part(item)):
        path.unlink(missing_ok=True)
    _PROGRESS.pop(model_id, None)
    return {"ok": True}
