"""Morkyn LLM Engine (MLE).

Loads one local GGUF in-process and returns that completion only.
A listed word can be hidden for one call by masking whole-word tokens
at sample time. The weights file is not rewritten, and the returned
text is not edited.
"""

from __future__ import annotations

import os
import re
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from app.narration_pipeline import _STRUCTURE_WORDS

ENGINE_NAME = "MLE"
DEFAULT_MODEL = "qwen3:8b"
_FALLBACK_CONTEXT = 8192
_SPACE_MARKERS = ("\u2581", "\u0120")
_FORBIDDEN_CHARS = set("@[]{}<>")
_WORD_RE = re.compile(r"^[a-z][a-z'-]*$")
_CODE_RE = re.compile(r"^[a-z]+\d+[a-z0-9]*$")
_DIGIT_RE = re.compile(r"^\d+$")

_LOCK = threading.Lock()
# How long status() waits for _LOCK when the model still has to load. A turn
# in flight holds the lock for up to the MLE timeout; status must not.
_STATUS_LOCK_WAIT = 2.0
_MODEL = None
_MODEL_PATH = ""
_MODEL_CTX = 0
_DETAIL = ""
# The loaded window came from the automatic size (no env, no custom value).
# An automatic window is pinned for the life of the load: auto tracks live
# free VRAM, and re-reading it on every call reopened the model whenever free
# VRAM drifted by one 2048-token step.
_MODEL_CTX_AUTO = False
_KEY_CACHE: dict[str, tuple[str, ...]] = {}
_BAN_CACHE: dict[tuple[str, tuple[str, ...]], tuple[int, ...]] = {}
_PIECE_CACHE: dict[str, tuple[bytes, ...]] = {}
_SCRIPT_BAN_CACHE: dict[str, tuple[int, ...]] = {}
# The smaller context is used only once someone said yes to it (or the
# policy is auto). Per process: a restart asks again, on purpose.
_FALLBACK_ALLOWED = False
_LAST_PROBLEM: dict[str, Any] | None = None


class MleNotReady(RuntimeError):
    """MLE is the engine in use, and no model is loaded in it yet."""

    def __init__(self, message: str = "", problem: dict[str, Any] | None = None):
        super().__init__(message)
        self.problem = problem


class MleEngineMissing(MleNotReady):
    """llama_cpp itself would not import or load its library: no context size can help."""


def default_models_dir() -> Path:
    """Where models go when the player has not chosen a folder: an ``LLM`` folder they can find.

    Stell (2026-12-07): "default install location for models is in the root folder as
    LLM or somewhere else easily accessable". That is ``LLM`` beside the exe (Windows),
    in the checkout (source), and ``~/Morkyn/LLM`` for a Linux install, whose home is the
    hidden ``~/.local/share/morkyn``.
    """
    from app.paths import ROOT

    data_home = Path(os.getenv("XDG_DATA_HOME") or (Path.home() / ".local" / "share")).expanduser()
    try:
        ROOT.resolve().relative_to(data_home.resolve())
        return Path.home() / "Morkyn" / "LLM"
    except (ValueError, OSError):
        return ROOT / "LLM"


def legacy_models_dir() -> Path:
    """The folder models went to before 2026-12-07."""
    from app.paths import ROOT

    return ROOT / "data" / "mle-models"


_MIGRATED: set[str] = set()


def move_legacy_models(old: Path, new: Path) -> list[str]:
    """Move models (and half-downloaded .part files) from the old folder into the new one, once.

    A rename only: on the same drive it is instant and nothing is copied. A file whose
    name is already taken in the new folder, or that sits on another drive, stays where
    it is and is still found there (``_file_if_exists``). Returns the names moved.
    """
    key = f"{old}|{new}"
    if key in _MIGRATED:
        return []
    _MIGRATED.add(key)
    moved: list[str] = []
    try:
        if old.resolve() == new.resolve() or not old.is_dir():
            return moved
        files = [p for p in old.iterdir() if p.is_file() and (p.suffix.lower() == ".gguf" or p.name.lower().endswith(".gguf.part"))]
    except OSError:
        return moved
    for path in files:
        target = new / path.name
        if target.exists():
            continue
        try:
            new.mkdir(parents=True, exist_ok=True)
            os.replace(path, target)
            moved.append(path.name)
        except OSError:
            continue  # another drive or no permission: it stays and is still found
    if moved:
        try:
            (old / "MOVED_TO_LLM_FOLDER.txt").write_text(
                f"Mørkyn's models now live in {new}\nMoved: {', '.join(moved)}\n", encoding="utf-8"
            )
        except OSError:
            pass
    return moved


def models_dir() -> Path:
    """Directory of local GGUF weights: the player's Models folder setting, else the LLM folder."""
    chosen = str(os.getenv("MORKYN_MODELS_DIR") or "").strip()
    if chosen:
        return Path(chosen).expanduser()
    folder = default_models_dir()
    move_legacy_models(legacy_models_dir(), folder)
    return folder


def piece_should_hide(
    piece: str,
    hide_words: Iterable[str] | None,
    keep_words: Iterable[str] | None = None,
) -> bool:
    """True when this decoded token piece is exactly one hidden word.

    A piece the tokenizer split off a longer word stays visible. Length-1
    pieces, digits, letter-digit codes, punctuation, structure words, keep
    words, and pieces containing @ or brackets are never hidden.
    """
    key = _maskable_key(piece)
    if not key:
        return False
    if key in _word_set(keep_words):
        return False
    return key in _word_set(hide_words)


def resolve_model_path(model: str = "") -> Path | None:
    """Find a GGUF: explicit path, named file, MLE_GGUF, else the only file."""
    requested = str(model or "").strip()
    env_model = str(os.getenv("MLE_MODEL") or "").strip()
    for candidate in (requested, env_model):
        found = _file_if_exists(candidate)
        if found is not None:
            return found
    for candidate in (requested, env_model):
        found = _named_model_file(candidate)
        if found is not None:
            return found
    found = _file_if_exists(os.getenv("MLE_GGUF") or "")
    if found is not None:
        return found
    # "The only GGUF in the folder" stands in for the default name alone. A
    # model the player named (a path, or a file name other than the default)
    # that is not on disk is missing: loading some other file in its place
    # meant a launcher set to qwen3:8b quietly ran Qwen2.5 7B, and a path to a
    # model that does not exist reported ready.
    if any(_is_named_choice(candidate) for candidate in (requested, env_model)):
        return None
    files = _gguf_files(models_dir())
    if len(files) == 1:
        return files[0]
    if len(files) > 1:
        # Several files and only the default name: the catalog's recommended
        # model when it is one of them. A second download used to leave the
        # default resolving to nothing and the opening turn on fallback prose
        # with no warning (issue 165, 2026-11-05).
        return _recommended_model_file(files)
    return None


def _recommended_model_file(files: list[Path]) -> Path | None:
    """The catalog's recommended model among these files, else None."""
    try:
        from app.model_catalog import CATALOG
    except Exception:
        return None
    by_name = {path.name.lower(): path for path in files}
    for item in CATALOG:
        if item.get("recommended") and str(item.get("file") or "").lower() in by_name:
            return by_name[str(item["file"]).lower()]
    return None


def _is_named_choice(value: str) -> bool:
    text = str(value or "").strip()
    return bool(text) and text.lower() != DEFAULT_MODEL.lower()


def substitution_note(model: str = "") -> str:
    """Say so when the default name resolved to a differently named file."""
    path = resolve_model_path(model)
    label = _label(model)
    if path is None or _looks_like_path(label):
        return ""
    want = _bare_filename(label).lower().removesuffix(".gguf")
    if want and want == path.stem.lower():
        return ""
    if len(_gguf_files(models_dir())) > 1:
        return f"{label} is not in {models_dir()}; loaded {path.name}, the recommended model of the ones there."
    return f"{label} is not in {models_dir()}; loaded {path.name}, the only GGUF there."


def chat(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str = "",
    timeout: int = 90,
    temperature: float = 0.75,
    max_tokens: int | None = None,
    response_format: str | None = None,
    hide_words: Iterable[str] | None = None,
    keep_words: Iterable[str] | None = None,
    seed: int | None = None,
) -> str:
    """Return the new completion text only. Raises when no GGUF is loaded.

    `seed` fixes this call's sampling (setup passes, playtest #53); None
    leaves llama-cpp's own seed chain alone.
    """
    path = resolve_model_path(model)
    if path is None:
        raise MleNotReady(missing_model_detail(model))
    with _LOCK:
        _ensure_loaded(path)
        assert _MODEL is not None
        return _generate(
            _MODEL,
            str(path.resolve()),
            system_prompt,
            user_prompt,
            timeout=timeout,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
            hide_words=hide_words,
            keep_words=keep_words,
            seed=seed,
        )


def loaded_context() -> int:
    """The context the in-process model actually loaded with, or 0 when none is loaded.

    Read without the lock: a stale answer during a reload is harmless, and the
    budget code asks on every call.
    """
    return int(_MODEL_CTX or 0) if _MODEL is not None else 0


def status(model: str = "") -> dict[str, Any]:
    """ok is true only after the GGUF file has loaded; names the file that did."""
    report = _status(model)
    path = resolve_model_path(model)
    if path is not None:
        report["file"] = path.name
        note = substitution_note(model)
        if note:
            report["substituted"] = True
            report["detail"] = f"{note} {report.get('detail') or ''}".strip()
    return report


def _status(model: str = "") -> dict[str, Any]:
    label = _label(model)
    path = resolve_model_path(model)
    if path is None:
        return {
            "ok": False,
            "engine": ENGINE_NAME,
            "model": label,
            "detail": missing_model_detail(model),
        }
    # Already loaded for this path: _ensure_loaded would be a no-op, and
    # waiting on _LOCK here parks Test Connection (and the context-fallback
    # endpoint) behind a turn in flight for the rest of that turn.
    report = _loaded_report(label, str(path.resolve()))
    if report is not None:
        return report
    if not _LOCK.acquire(timeout=_STATUS_LOCK_WAIT):
        return {
            "ok": False,
            "busy": True,
            "engine": ENGINE_NAME,
            "model": label,
            "detail": f"{ENGINE_NAME} is generating a turn; try again when it finishes.",
        }
    try:
        _ensure_loaded(path)
        detail = _DETAIL
        loaded = _MODEL is not None
        context = _MODEL_CTX
    except MleNotReady as exc:
        report = {
            "ok": False,
            "engine": ENGINE_NAME,
            "model": label,
            "detail": str(exc),
        }
        if getattr(exc, "problem", None):
            report["problem"] = exc.problem
        return report
    finally:
        _LOCK.release()
    return {
        "ok": loaded,
        "engine": ENGINE_NAME,
        "model": label,
        "detail": detail if loaded else missing_model_detail(model),
        "context": context if loaded else 0,
        "context_requested": _context_tokens(),
    }


def _loaded_report(label: str, resolved: str) -> dict[str, Any] | None:
    """The status report when the model for ``resolved`` is already in memory, else None.

    Read without the lock, like loaded_context(): the fields are snapshotted
    once, and a reload racing this read only costs a stale answer.
    """
    model, loaded_path, context, detail = _MODEL, _MODEL_PATH, _MODEL_CTX, _DETAIL
    if model is None or loaded_path != resolved:
        return None
    return {
        "ok": True,
        "engine": ENGINE_NAME,
        "model": label,
        "detail": detail,
        "context": context,
        "context_requested": _context_tokens(),
    }


def missing_model_detail(model: str = "") -> str:
    label = _label(model)
    directory = models_dir()
    requested = str(model or "").strip() or str(os.getenv("MLE_MODEL") or "").strip()
    where = str(directory)
    if requested and _looks_like_path(requested):
        where = requested
    else:
        bare = _bare_filename(requested)
        if bare:
            filename = bare if bare.lower().endswith(".gguf") else f"{bare}.gguf"
            where = str(directory / filename)
    files = _gguf_files(directory) if not _is_named_choice(requested) else []
    if len(files) > 1:
        names = ", ".join(path.name for path in files)
        return (
            f"MLE has no model loaded ({label}). {len(files)} GGUF files are in {directory} ({names}); "
            f"pick one in LLM Settings."
        )
    return (
        f"MLE has no model loaded ({label}). "
        f"Download one from the list in LLM Settings (it goes into {directory}), "
        f"or set mle_model to a GGUF file path ({where})."
    )


def _label(model: str) -> str:
    chosen = str(model or "").strip() or str(os.getenv("MLE_MODEL") or "").strip()
    return chosen or DEFAULT_MODEL


def _context_tokens() -> int:
    """The window to open the model with: explicit env, else the model's resolved limit."""
    return _context_request()[0]


def _context_request() -> tuple[int, bool]:
    """(window, automatic): the window to open with, and whether it is the
    automatic size rather than an explicit env or the player's custom value."""
    raw = os.getenv("AI_RPG_CONTEXT_TOKENS", "").strip()
    # Unset is the common case; parsing "" raised on every call (3 per turn
    # in the engine ledger's swallowed list, 7B run 6).
    value = int(raw) if raw.isdigit() else 0
    if value > 0:
        return value, False
    auto = False
    try:
        from app.model_limits import resolve_limits

        limits = resolve_limits(with_facts=False)
        resolved = int(limits["context_tokens"])
        auto = str((limits.get("source") or {}).get("context_tokens") or "") == "auto"
    except Exception:
        resolved = 0
    return (resolved, auto) if resolved > 0 else (32768, False)


def _gpu_layers(path: str = "", n_ctx: int = 0) -> int:
    """A set count wins; -1 (the default) means all layers when the model fits
    the card, else as many as fit with the rest in system RAM."""
    raw = os.getenv("AI_RPG_LLAMA_CPP_GPU_LAYERS", "-1").strip()
    try:
        chosen = int(raw)
    except ValueError:
        chosen = -1
    if chosen != -1 or not path:
        return chosen
    try:
        from app.model_limits import gpu_layers_for, gpu_memory, model_facts

        return gpu_layers_for(model_facts({"gguf_model_path": path}), gpu_memory(refresh=True), n_ctx)
    except Exception:
        return -1


def _flash_attn() -> bool:
    raw = os.getenv("AI_RPG_LLAMA_CPP_FLASH_ATTN", "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _fallback_policy() -> str:
    """ask: stop at the requested size and offer the smaller one. auto: shrink silently."""
    return str(os.getenv("AI_RPG_CONTEXT_FALLBACK", "ask") or "ask").strip().lower()


def allow_context_fallback(flag: bool = True) -> None:
    """The player (or a script) accepted the smaller context for this process."""
    global _FALLBACK_ALLOWED
    _FALLBACK_ALLOWED = bool(flag)


def fallback_allowed() -> bool:
    return _FALLBACK_ALLOWED or _fallback_policy() == "auto"


def last_problem() -> dict[str, Any] | None:
    """The problem from the last failed load, for /api/model-status; None once a load succeeds."""
    return dict(_LAST_PROBLEM) if _LAST_PROBLEM else None


def _maskable_key(piece: str) -> str:
    raw = str(piece or "")
    if any(ch in raw for ch in _FORBIDDEN_CHARS):
        return ""
    text = raw
    for mark in _SPACE_MARKERS:
        text = text.replace(mark, " ")
    word = text.strip().lower()
    if len(word) < 2 or _DIGIT_RE.fullmatch(word) or _CODE_RE.fullmatch(word):
        return ""
    if not _WORD_RE.fullmatch(word) or word in _STRUCTURE_WORDS:
        return ""
    return word


def _word_set(words: Iterable[str] | None) -> set[str]:
    out: set[str] = set()
    for word in words or ():
        text = str(word or "").strip().lower()
        if text:
            out.add(text)
    return out


def _looks_like_path(value: str) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    if text.lower().endswith(".gguf") or "/" in text or "\\" in text:
        return True
    return len(text) > 2 and text[1] == ":"


def _bare_filename(value: str) -> str:
    text = str(value or "").strip()
    if not text or text in {".", ".."}:
        return ""
    if any(ch in text for ch in '\\/:*?"<>|'):
        return ""
    return text


def _file_if_exists(value: str) -> Path | None:
    text = str(value or "").strip()
    if not text:
        return None
    path = Path(text).expanduser()
    try:
        if path.is_file():
            return path
    except OSError:
        return None
    return None


def _named_model_file(name: str) -> Path | None:
    bare = _bare_filename(name)
    if not bare:
        return None
    filename = bare if bare.lower().endswith(".gguf") else f"{bare}.gguf"
    found = _file_if_exists(str(models_dir() / filename))
    if found is None and not str(os.getenv("MORKYN_MODELS_DIR") or "").strip():
        # A model that could not be moved out of the old folder (another drive) is still found.
        found = _file_if_exists(str(legacy_models_dir() / filename))
    return found


def _gguf_files(directory: Path) -> list[Path]:
    try:
        if not directory.is_dir():
            return []
        found = [
            path
            for path in directory.iterdir()
            if path.is_file() and path.suffix.lower() == ".gguf"
        ]
    except OSError:
        return []
    return sorted(found)


def _close_quiet(model) -> None:
    try:
        model.close()
    except Exception:
        pass


def _drop_model() -> None:
    global _MODEL, _MODEL_PATH, _MODEL_CTX, _MODEL_CTX_AUTO
    if _MODEL is not None:
        _close_quiet(_MODEL)
    _MODEL = None
    _MODEL_PATH = ""
    _MODEL_CTX = 0
    _MODEL_CTX_AUTO = False
    _KEY_CACHE.clear()
    _BAN_CACHE.clear()
    _PIECE_CACHE.clear()
    _SCRIPT_BAN_CACHE.clear()


def _open_model(path: str, n_ctx: int):
    try:
        from llama_cpp.llama import Llama
    except Exception as exc:
        raise MleEngineMissing(f"MLE could not import llama_cpp to load {path}. {exc}") from exc
    return Llama(
        model_path=path,
        n_ctx=n_ctx,
        n_batch=min(512, n_ctx),
        n_gpu_layers=_gpu_layers(path, n_ctx),
        flash_attn=_flash_attn(),
        use_mmap=True,
        use_mlock=False,
        verbose=False,
    )


def _ensure_loaded(path: Path) -> None:
    global _MODEL, _MODEL_PATH, _MODEL_CTX, _MODEL_CTX_AUTO, _DETAIL, _LAST_PROBLEM
    resolved = str(path.resolve())
    requested, automatic = _context_request()
    if _MODEL is not None and _MODEL_PATH == resolved:
        # Same file, same window: nothing to do. Same file at the accepted
        # fallback size with a bigger request: that fallback stands. Same file
        # opened at the automatic size and still asked for the automatic size:
        # that window stands too, whatever free VRAM reads now (the loaded
        # model's own buffers move it). Any other change in the requested
        # window (the player edited the model's limits) reopens the file.
        if _MODEL_CTX == requested or (_MODEL_CTX == _FALLBACK_CONTEXT and requested > _FALLBACK_CONTEXT):
            return
        if automatic and _MODEL_CTX_AUTO:
            return
    _drop_model()
    # A smaller context is a fallback only when the request is bigger than it,
    # and it is tried only once someone has accepted it: the browser shows the
    # tips and a "continue anyway" button, and AI_RPG_CONTEXT_FALLBACK=auto
    # says yes in advance for scripts and headless runs.
    can_shrink = requested > _FALLBACK_CONTEXT
    attempts = [requested] + ([_FALLBACK_CONTEXT] if can_shrink and fallback_allowed() else [])
    errors: list[str] = []
    for n_ctx in attempts:
        loaded = None
        try:
            loaded = _open_model(resolved, n_ctx)
        except MleEngineMissing as exc:
            # The engine is missing or broken (a pack without its CUDA libraries,
            # 2026-10-23): it was offered as "did not fit, continue with 8,192".
            from app.failsafe import engine_problem

            _LAST_PROBLEM = engine_problem(str(exc))
            exc.problem = _LAST_PROBLEM
            raise
        except Exception as exc:
            errors.append(f"context {n_ctx}: {exc}")
            if loaded is not None:
                _close_quiet(loaded)
            continue
        _MODEL = loaded
        _MODEL_PATH = resolved
        _MODEL_CTX = n_ctx
        _MODEL_CTX_AUTO = automatic
        _LAST_PROBLEM = None
        if n_ctx == requested:
            _DETAIL = f"Loaded {resolved} in-process (context {n_ctx})."
        else:
            _DETAIL = (
                f"Loaded {resolved} in-process (context {n_ctx}; "
                f"{requested} did not load)."
            )
        return
    if can_shrink and not fallback_allowed():
        from app.failsafe import context_problem

        _LAST_PROBLEM = context_problem(requested, _FALLBACK_CONTEXT, errors[-1] if errors else "")
        raise MleNotReady(
            f"MLE could not load {resolved} at context {requested}. " + " ".join(errors)
            + f" Accept the {_FALLBACK_CONTEXT}-token fallback to continue.",
            problem=_LAST_PROBLEM,
        )
    raise MleNotReady(f"MLE could not load {resolved}. " + " ".join(errors))


def _vocab_keys(model, path: str) -> tuple[str, ...]:
    cached = _KEY_CACHE.get(path)
    if cached is not None:
        return cached
    stored = tuple(
        _maskable_key(piece.decode("utf-8", errors="replace")) if piece else ""
        for piece in _vocab_pieces(model, path)
    )
    _KEY_CACHE[path] = stored
    return stored


def _vocab_pieces(model, path: str) -> tuple[bytes, ...]:
    """Every vocabulary piece as raw bytes, scanned once per loaded model."""
    cached = _PIECE_CACHE.get(path)
    if cached is not None:
        return cached
    import ctypes

    from llama_cpp import llama_cpp

    vocab = model._model.vocab
    n_vocab = int(model.n_vocab())
    size = 32
    buf = ctypes.create_string_buffer(size)
    pieces: list[bytes] = []
    for token in range(n_vocab):
        n_chars = int(llama_cpp.llama_token_to_piece(vocab, token, buf, size, 0, True))
        if n_chars < 0:
            need = -n_chars
            size = max(size * 2, need + 8, 64)
            if size > 8192:
                pieces.append(b"")
                continue
            buf = ctypes.create_string_buffer(size)
            n_chars = int(llama_cpp.llama_token_to_piece(vocab, token, buf, size, 0, True))
        if n_chars <= 0:
            pieces.append(b"")
            continue
        pieces.append(bytes(buf.raw[:n_chars]))
    stored = tuple(pieces)
    _PIECE_CACHE[path] = stored
    return stored


def _script_ban_ids(model, path: str) -> tuple[int, ...]:
    """
    Token ids that write Han, Kana or Hangul (playtest #49: Qwen3 finished
    "the stale, warm" with a Chinese word for air). The world is written in
    English, so these are masked at sample time on every call. A logit mask,
    not a text edit; the vocab scan is cached per model. AI_RPG_SCRIPT_GUARD=0
    turns it off.
    """
    from app.script_guard import guard_enabled, piece_is_out_of_script

    if not guard_enabled():
        return ()
    cached = _SCRIPT_BAN_CACHE.get(path)
    if cached is not None:
        return cached
    try:
        pieces = _vocab_pieces(model, path)
    except Exception:
        return ()
    banned = tuple(index for index, piece in enumerate(pieces) if piece and piece_is_out_of_script(piece))
    _SCRIPT_BAN_CACHE[path] = banned
    return banned


def _banned_ids(model, path: str, hide_words, keep_words) -> tuple[int, ...]:
    keep = _word_set(keep_words)
    hide = {key for key in (_maskable_key(word) for word in (hide_words or ())) if key and key not in keep}
    if not hide:
        return ()
    cache_key = (path, tuple(sorted(hide)))
    cached = _BAN_CACHE.get(cache_key)
    if cached is not None:
        return cached
    keys = _vocab_keys(model, path)
    banned = tuple(index for index, key in enumerate(keys) if key in hide)
    _BAN_CACHE[cache_key] = banned
    return banned


class _SampleMask:
    """Sample-time logit mask for one generation. Does not edit the text."""

    def __init__(self, banned, deadline: float, eos_id: int) -> None:
        self.banned = banned
        self.deadline = deadline
        self.eos_id = eos_id
        # Set once the deadline forces EOS. Without it the truncated text came
        # back as a normal completion and no timeout guard could see it.
        self.hit = False

    def __call__(self, input_ids, scores):
        del input_ids
        import numpy as np

        if self.deadline and time.monotonic() >= self.deadline:
            self.hit = True
            stopped = np.array(scores, dtype=np.float32, copy=True)
            stopped[:] = -np.inf
            if 0 <= self.eos_id < stopped.shape[0]:
                stopped[self.eos_id] = np.float32(0)
            return stopped
        banned = self.banned
        if banned is None or getattr(banned, "size", 0) == 0:
            return scores
        n = int(scores.shape[0])
        valid = banned[banned < n]
        if valid.size == 0:
            return scores
        try:
            scores[valid] = -np.inf
            return scores
        except Exception:
            updated = np.array(scores, dtype=np.float32, copy=True)
            updated[valid] = -np.inf
            return updated


PROSE_REPEAT_PENALTY = 1.1


def sampling_kwargs(response_format: str | None) -> dict[str, float]:
    """The sampling settings a call passes beside temperature and max_tokens.

    llama-cpp-python's default repeat_penalty is 1.0 (off); nobody in the repo
    chose it, and cheat100 T71 (F205) ran a draft to its token cap with one
    word repeated 645 times. A prose call (the draft, the retries, the voice)
    gets PROSE_REPEAT_PENALTY over the library's default 64-token window; a
    JSON ask keeps the default, since its answers are codes and names that
    must repeat. MORKYN_REPEAT_PENALTY overrides the prose value (1.0 turns it
    off) so a live run can measure it.
    """
    fmt = str(response_format or "").strip().lower()
    if fmt == "json":
        return {}
    raw = str(os.getenv("MORKYN_REPEAT_PENALTY") or "").strip()
    try:
        penalty = float(raw) if raw else PROSE_REPEAT_PENALTY
    except ValueError:
        penalty = PROSE_REPEAT_PENALTY
    if penalty <= 0 or abs(penalty - 1.0) < 1e-9:
        return {}
    return {"repeat_penalty": penalty}


def _generate(
    model,
    path: str,
    system_prompt: str,
    user_prompt: str,
    *,
    timeout: int,
    temperature: float,
    max_tokens: int | None,
    response_format: str | None,
    hide_words,
    keep_words,
    seed: int | None = None,
) -> str:
    import numpy as np

    banned_tokens = _banned_ids(model, path, hide_words, keep_words)
    script_tokens = _script_ban_ids(model, path)
    if script_tokens:
        banned_tokens = tuple(sorted(set(banned_tokens) | set(script_tokens)))
    banned = np.asarray(banned_tokens, dtype=np.int32)
    deadline = time.monotonic() + max(0, int(timeout)) if int(timeout or 0) > 0 else 0.0
    processor = None
    mask = None
    if banned.size or deadline:
        try:
            eos_id = int(model.token_eos())
        except Exception:
            eos_id = -1
        mask = _SampleMask(banned, deadline, eos_id)
        # Only a call that masks needs the library's list type, and it is a plain
        # list underneath; without the runtime pack (tests, a broken install) a
        # list does the same job instead of failing the whole call.
        try:
            from llama_cpp.llama import LogitsProcessorList
        except ImportError:
            LogitsProcessorList = list
        processor = LogitsProcessorList([mask])
    token_limit = None if max_tokens is None else int(max_tokens)
    if token_limit is not None and token_limit <= 0:
        token_limit = None
    fmt = str(response_format or "").strip().lower()
    seeded = {"seed": int(seed)} if seed is not None else {}
    if seed is not None and hasattr(model, "reset"):
        # A seed alone is not enough: llama-cpp reuses the cached prompt
        # prefix, and how much of the prompt was cached changes the logits a
        # little (one prompt, one seed, asked twice in a row gave two answers).
        # A seeded call (setup only) evaluates its whole prompt.
        try:
            model.reset()
        except Exception:
            pass
    try:
        payload = model.create_chat_completion(
            messages=[
                {"role": "system", "content": system_prompt or ""},
                {"role": "user", "content": user_prompt or ""},
            ],
            temperature=float(temperature),
            max_tokens=token_limit,
            response_format={"type": "json_object"} if fmt == "json" else None,
            logits_processor=processor,
            stream=False,
            **sampling_kwargs(fmt),
            **seeded,
        )
    except MleNotReady:
        raise
    except Exception as exc:
        raise MleNotReady(f"MLE generation failed ({path}). {exc}") from exc
    text = _completion_text(payload)
    if mask is not None and mask.hit:
        # The deadline forced EOS mid-generation. Raise the same way a server
        # timeout does so the timeout guards (and the failsafe) see it instead
        # of parsing a truncated draft as a finished turn.
        raise MleNotReady(
            f"MLE generation timed out after {int(timeout)}s ({path}); "
            f"{len(text)} characters were produced before the deadline."
        )
    return text


def _completion_text(payload) -> str:
    if isinstance(payload, str):
        return payload
    if not isinstance(payload, dict):
        return "" if payload is None else str(payload)
    choices = payload.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return ""
    choice = choices[0]
    message = choice.get("message")
    content = message.get("content") if isinstance(message, dict) else choice.get("text")
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                text = part.get("text")
                if text is None:
                    text = part.get("content")
                parts.append("" if text is None else str(text))
        return "".join(parts)
    return str(content)
