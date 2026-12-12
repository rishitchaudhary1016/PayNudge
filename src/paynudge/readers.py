"""Turn an uploaded file into something the AI can read.

* Text PDFs  -> text, using pdfplumber (cheap, exact, no AI needed for this step)
* Scanned PDFs (no text layer) -> up to 4 pages rendered as images -> vision model
  (real invoices often print the total on page 2)
* Images (PNG/JPG/WEBP) -> sent to a vision model
* Pasted text / .txt -> text
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
from PIL import Image

IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
MAX_IMAGE_SIDE = 2000
MIN_TEXT_CHARS = 40
MAX_PAGES = 4


@dataclass
class ReadInput:
    kind: str                 # "pdf_text", "pdf_scanned", "image", "text"
    text: str = ""
    image_bytes: bytes | None = None          # first (or only) page
    mime: str | None = None
    more_pages: list[bytes] = field(default_factory=list)   # pages 2.. of a scanned PDF (PNG)
    pixels: int | None = None                 # longer side of the original image, in pixels

    @property
    def images(self) -> list[bytes]:
        return ([self.image_bytes] if self.image_bytes else []) + self.more_pages


def _shrink(img: Image.Image) -> bytes:
    img = img.convert("RGB")
    if max(img.size) > MAX_IMAGE_SIDE:
        img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def read_bytes(data: bytes, filename: str) -> ReadInput:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            text = "\n".join((p.extract_text() or "") for p in pdf.pages[:5]).strip()
            if len(text) >= MIN_TEXT_CHARS:
                return ReadInput("pdf_text", text=text)
            pages = [_shrink(p.to_image(resolution=200).original) for p in pdf.pages[:MAX_PAGES]]
            return ReadInput("pdf_scanned", image_bytes=pages[0], mime="image/png", more_pages=pages[1:])
    if suffix in IMAGE_TYPES:
        img = Image.open(io.BytesIO(data))
        return ReadInput("image", image_bytes=_shrink(img), mime="image/png", pixels=max(img.size))
    if suffix in {".txt", ".md", ""}:
        return ReadInput("text", text=data.decode("utf-8", errors="replace").strip())
    raise ValueError(f"Unsupported file type: {suffix}. Use PDF, PNG, JPG, WEBP or TXT.")


def read_path(path: str | Path) -> ReadInput:
    path = Path(path)
    return read_bytes(path.read_bytes(), path.name)


def read_text(text: str) -> ReadInput:
    return ReadInput("text", text=text.strip())
