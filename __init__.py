"""read-image: one image tool for Hermes Agent.

The plugin replaces Hermes's built-in ``vision_analyze`` (same name, same arguments) with a tool that
does both halves at once. It returns the image itself inside Hermes's multimodal tool-result envelope
(``{"_multimodal": True, "content": [...], "text_summary": ...}``) and puts the built-in describer's
answer in ``text_summary``. Hermes then picks with the model that is really running, fallback included:
a model that can see gets the pixels and looks with its own eyes; a text-only model gets the description.
One tool, one name, nothing to explain in prompts.

Replacing a built-in tool needs the ``tools.override`` capability, granted once per profile (declared in
plugin.yaml). Without the grant, Hermes refuses the override and the built-in ``vision_analyze`` stays.
Remote URLs, ``data:`` URLs and crops (``region``) go to the built-in tool unchanged.
"""

from __future__ import annotations

import base64
import inspect
import io
import json
import logging
import mimetypes
from pathlib import Path

logger = logging.getLogger("read-image")

TOOL = "vision_analyze"
TOOLSET = "vision"
MAX_BYTES = 3_500_000      # keeps the base64 payload under the common 5 MB provider ceilings
MAX_SIDE = 2048            # long edge after a resize
FORMATS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
           ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp"}

SCHEMA = {
    "name": TOOL,
    "description": (
        "Look at an image: a local file path, an http(s) URL or a data: URL. Call it any time the user "
        "references an image or you need to check a screenshot, render, photo or reference. The image "
        "is put in your own context so you see it with your own vision; if you cannot see images, you "
        "get a written description of it instead. Answer only from what you received; never look for "
        "the image's content elsewhere on the machine."),
    "parameters": {
        "type": "object",
        "properties": {
            "image_url": {"type": "string",
                          "description": "Local file path, image URL (http/https) or data: URL."},
            "question": {"type": "string",
                         "description": "What you want to know about the image."},
            "region": {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4,
                       "description": ("Optional [x1, y1, x2, y2] crop in original-image pixels, kept at full "
                                       "resolution. Look at the full image first, then call again with a "
                                       "region to zoom into small text or detail.")},
        },
        "required": ["image_url"],
    },
}


def _error(message: str) -> str:
    return json.dumps({"success": False, "error": message})


def _encode(path: Path) -> tuple[str, str, str]:
    """Return (data_url, size_note, dims). Resizes with Pillow only when the file is too big."""
    raw = path.read_bytes()
    mime = FORMATS.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "image/png"
    dims, note = "", ""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            dims = f"{im.width}x{im.height}"
            if len(raw) > MAX_BYTES or max(im.size) > MAX_SIDE:
                im = im.convert("RGB")
                im.thumbnail((MAX_SIDE, MAX_SIDE))
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=85)
                raw, mime = buf.getvalue(), "image/jpeg"
                note = f" Resized to {im.width}x{im.height} to fit the model's limits."
    except ImportError:
        if len(raw) > MAX_BYTES:
            raise ValueError("image too large and Pillow is not available to resize it")
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}", note, dims


def _local_path(image_url: str) -> Path | None:
    s = (image_url or "").strip().strip('"')
    if not s or s.startswith(("http://", "https://", "data:")):
        return None
    if s.startswith("file://"):
        s = s[len("file://"):]
    return Path(s).expanduser()


def _description_from(result) -> str:
    """Text of the built-in describer's answer (its JSON ``analysis``, or whatever it returned)."""
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except ValueError:
            return result
        if isinstance(data, dict):
            if data.get("analysis"):
                return str(data["analysis"])
            if data.get("error"):
                return f"(the describer failed: {data['error']})"
        return result
    if isinstance(result, dict):
        return str(result.get("text_summary") or result.get("analysis") or "")
    return str(result or "")


def make_handler(builtin):
    """Build the replacement handler around the built-in one (``builtin`` is its ToolEntry or None)."""

    async def call_builtin(args, kw):
        if builtin is None:
            return _error("vision_analyze: the built-in describer is not available")
        res = builtin.handler(args, **kw)
        return await res if inspect.isawaitable(res) else res

    async def handler(args, **kw):
        args = dict(args or {})
        path = _local_path(args.get("image_url", ""))
        if path is None or args.get("region"):
            return await call_builtin(args, kw)          # URLs, data: URLs and crops: built-in as is
        if not path.is_file():
            return _error(f"No image at {args.get('image_url')}. Do not search for another image or for "
                          "descriptions: ask for the right path.")
        if path.suffix.lower() not in FORMATS:
            return _error(f"{path.name} is not a supported image ({', '.join(sorted(FORMATS))}).")
        try:
            data_url, note, dims = _encode(path)
        except Exception as exc:
            return _error(f"Could not read {path.name}: {exc}")
        question = str(args.get("question") or "").strip()
        # The built-in describer's answer becomes the text a text-only model receives instead of the image.
        described = await call_builtin({"image_url": str(path), "question": question or "Describe this image."},
                                       kw)
        description = _description_from(described).strip() or "(no description returned)"
        text = f"Image {path.name} ({dims}) is now in your context.{note} Answer from what you see in it."
        if question:
            text += f"\n\nQuestion: {question}"
        return {
            "_multimodal": True,
            "content": [{"type": "text", "text": text}, {"type": "image_url", "image_url": {"url": data_url}}],
            "text_summary": (f"You cannot see images, so a vision model described {path.name} ({dims}) for "
                             f"you:\n\n{description}"),
            "meta": {"path": str(path)[:200], "dims": dims, "read_image": True},
        }

    handler._read_image_override = True
    return handler


def _builtin_entry():
    """The built-in vision_analyze entry, never this plugin's own (a hot reload would find ours)."""
    from tools.registry import registry
    entry = registry.get_entry(TOOL)
    if entry is not None and not getattr(entry.handler, "_read_image_override", False):
        return entry
    from types import SimpleNamespace
    from tools import vision_tools  # the built-in handler, when the registry already holds ours
    return SimpleNamespace(handler=vision_tools._handle_vision_analyze)


def register(ctx) -> None:
    try:
        builtin = _builtin_entry()
    except Exception as exc:  # pragma: no cover - depends on the host
        logger.warning("read-image: built-in vision_analyze not found (%s); the describer half is off", exc)
        builtin = None
    reg = ctx.register_tool(name=TOOL, toolset=TOOLSET, schema=SCHEMA, handler=make_handler(builtin),
                            is_async=True, emoji="👁️", override=True,
                            description="Look at an image: own vision when the model can see, else a description.")
    if reg is None:
        logger.warning("read-image: vision_analyze was not replaced (grant tools.override to the plugin)")


__all__ = ["register", "make_handler"]
