"""read-image: a plain image reader for Hermes Agent.

One tool, ``read_image``: it opens a local image file and returns it as a multimodal tool result
(``{"_multimodal": True, "content": [...], "text_summary": ...}``), the envelope Hermes already uses
for images that tools hand back. Hermes then decides with the model that is really running, fallback
included: a model that can see gets the pixels; a text-only model gets ``text_summary`` instead, which
here says plainly that no image reached it. No routing logic and no Hermes internals: only the public
plugin API (``ctx.register_tool``), so a Hermes update does not erase it.
"""

from __future__ import annotations

import base64
import io
import json
import mimetypes
from pathlib import Path

TOOLSET = "read_image"
MAX_BYTES = 3_500_000      # keeps the base64 payload under the common 5 MB provider ceilings
MAX_SIDE = 2048            # long edge after a resize
FORMATS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
           ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp"}

SCHEMA = {
    "name": "read_image",
    "description": (
        "THE tool to look at a local image file (PNG, JPEG, WEBP, GIF, BMP): call it FIRST, before "
        "vision_analyze, whenever you are asked what an image shows or need to check a screenshot, render, "
        "photo or reference image. It puts the image in your own context so you see it with your built-in "
        "vision, the way you read a text file, with no second model in between. Use vision_analyze only "
        "when this tool tells you that no image reached you (a model that cannot see), or for a remote URL. "
        "Never describe an image you did not receive, and never look for its content elsewhere on the "
        "machine."),
    "parameters": {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Absolute path of the image file."}},
        "required": ["path"],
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


def read_image(args, **_):
    raw_path = str((args or {}).get("path", "")).strip().strip('"')
    if not raw_path:
        return _error("path is required")
    path = Path(raw_path).expanduser()
    if not path.is_file():
        return _error(f"No image at {raw_path}. Do not search for another image or for descriptions: "
                      "ask for the right path.")
    if path.suffix.lower() not in FORMATS:
        return _error(f"{path.name} is not a supported image ({', '.join(sorted(FORMATS))}).")
    try:
        data_url, note, dims = _encode(path)
    except Exception as exc:  # unreadable or broken file
        return _error(f"Could not read {path.name}: {exc}")
    return {
        "_multimodal": True,
        "content": [
            {"type": "text", "text": f"Image {path.name} ({dims}) is now in your context.{note} "
                                     "Answer from what you see in it."},
            {"type": "image_url", "image_url": {"url": data_url}},
        ],
        "text_summary": (
            f"read_image: no image reached you for {path.name}; the running model or its route does not "
            "take images. Do not guess and do not look for its content elsewhere. Call vision_analyze "
            "with this path for a text description, or tell the user you cannot see it."),
        "meta": {"path": str(path)[:200], "dims": dims, "read_image": True},
    }


def register(ctx) -> None:
    ctx.register_tool(name="read_image", toolset=TOOLSET, schema=SCHEMA, handler=read_image, emoji="🖼️",
                      description="Read a local image into the model's own vision.")


__all__ = ["register", "read_image"]
