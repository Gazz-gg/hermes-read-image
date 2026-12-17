"""read-image: one image tool for Hermes Agent.

The plugin replaces Hermes's built-in ``vision_analyze`` (same name). For a local image file it returns
the image itself in Hermes's multimodal tool-result envelope and calls no other model: a model that can
see looks with its own eyes. Hermes replaces the image with ``text_summary`` for a model that cannot see;
that text tells it to call again with ``ask_vision_model: true``, and only then a vision model (the
configured ``auxiliary.vision``) writes a description. Crops (``region``) are cut here, so they never go
to another model either. Web URLs and ``data:`` URLs go to the built-in tool unchanged.

Replacing a built-in tool needs the ``tools.override`` capability, granted once per profile.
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
        "references an image or you need to check a screenshot, render, photo or reference. The image is "
        "put in your own context and you look at it with your own vision. If the result says no image "
        "reached you, you cannot see images: then call again with ask_vision_model set to true. Answer only "
        "from what you received; never look for the image's content elsewhere on the machine."),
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
            "ask_vision_model": {"type": "boolean",
                                 "description": ("Only after a previous result told you that no image reached "
                                                 "you: a separate vision model then writes a text description "
                                                 "for you. Never set it when you received the image.")},
        },
        "required": ["image_url"],
    },
}


def _error(message: str) -> str:
    return json.dumps({"success": False, "error": message})


def _encode(path: Path, region) -> tuple[str, str, str]:
    """Return (data_url, note, dims): the file, cropped to ``region`` if given, resized only if too big."""
    raw = path.read_bytes()
    mime = FORMATS.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "image/png"
    dims, note = "", ""
    try:
        from PIL import Image
    except ImportError:
        if region:
            raise ValueError("cropping needs Pillow, which is not available")
        if len(raw) > MAX_BYTES:
            raise ValueError("image too large and Pillow is not available to resize it")
        return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}", note, dims
    with Image.open(io.BytesIO(raw)) as im:
        dims = f"{im.width}x{im.height}"
        out, changed = im, False
        if region:
            x1, y1, x2, y2 = (int(v) for v in region)
            x1, y1 = max(0, min(x1, im.width)), max(0, min(y1, im.height))
            x2, y2 = max(x1 + 1, min(x2, im.width)), max(y1 + 1, min(y2, im.height))
            out, changed = im.crop((x1, y1, x2, y2)), True
            note += f" Cropped to [{x1}, {y1}, {x2}, {y2}] ({out.width}x{out.height})."
        if (len(raw) > MAX_BYTES and not region) or max(out.size) > MAX_SIDE:
            out = out.convert("RGB")
            out.thumbnail((MAX_SIDE, MAX_SIDE))
            changed = True
            note += f" Resized to {out.width}x{out.height} to fit the model's limits."
        if changed:
            buf = io.BytesIO()
            if mime == "image/png" and "Resized" not in note:   # a plain crop of a PNG stays a PNG
                out.save(buf, format="PNG")
                mime = "image/png"
            else:
                out.convert("RGB").save(buf, format="JPEG", quality=85)
                mime = "image/jpeg"
            raw = buf.getvalue()
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}", note, dims


def _local_path(image_url: str) -> Path | None:
    s = (image_url or "").strip().strip('"')
    if not s or s.startswith(("http://", "https://", "data:")):
        return None
    if s.startswith("file://"):
        s = s[len("file://"):]
    return Path(s).expanduser()


def make_handler(builtin):
    """Build the replacement handler around the built-in one (``builtin`` has a ``handler``, or is None)."""

    async def call_builtin(args, kw):
        if builtin is None:
            return _error("vision_analyze: the built-in vision model route is not available")
        res = builtin.handler(args, **kw)
        return await res if inspect.isawaitable(res) else res

    async def handler(args, **kw):
        args = dict(args or {})
        ask = args.pop("ask_vision_model", False) is True
        path = _local_path(args.get("image_url", ""))
        if path is None:
            return await call_builtin(args, kw)              # web and data: URLs, as before
        if not path.is_file():
            return _error(f"No image at {args.get('image_url')}. Do not search for another image or for "
                          "descriptions: ask for the right path.")
        if path.suffix.lower() not in FORMATS:
            return _error(f"{path.name} is not a supported image ({', '.join(sorted(FORMATS))}).")
        if ask:                                              # explicit request: a vision model describes it
            args.setdefault("question", "Describe this image.")
            return await call_builtin(args, kw)
        try:
            data_url, note, dims = _encode(path, args.get("region"))
        except Exception as exc:
            return _error(f"Could not read {path.name}: {exc}")
        question = str(args.get("question") or "").strip()
        text = f"Image {path.name} ({dims}) is now in your context.{note} Answer from what you see in it."
        if question:
            text += f"\n\nQuestion: {question}"
        return {
            "_multimodal": True,
            "content": [{"type": "text", "text": text}, {"type": "image_url", "image_url": {"url": data_url}}],
            "text_summary": (f"No image reached you: this model cannot see images. Call vision_analyze again "
                             f"with the same image_url and ask_vision_model set to true, and a vision model "
                             f"will describe {path.name} for you. Do not guess and do not look for its "
                             f"content elsewhere."),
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
        logger.warning("read-image: built-in vision_analyze not found (%s); ask_vision_model is off", exc)
        builtin = None
    reg = ctx.register_tool(name=TOOL, toolset=TOOLSET, schema=SCHEMA, handler=make_handler(builtin),
                            is_async=True, emoji="👁️", override=True,
                            description="Look at an image with the model's own vision; a vision model only on request.")
    if reg is None:
        logger.warning("read-image: vision_analyze was not replaced (grant tools.override to the plugin)")


__all__ = ["register", "make_handler"]
