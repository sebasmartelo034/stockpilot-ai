"""Validación de archivos cargados: formato real (por contenido, no por extensión), tamaño, integridad y
legibilidad. Todo archivo cargado se trata como dato no confiable."""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

MAX_UPLOAD_BYTES = 15_000_000
MAX_IMAGE_PIXELS = 40_000_000
MIN_IMAGE_SIDE = 600  # por debajo, una foto de factura no es legible
API_IMAGE_MAX_SIDE = 2000


class FileRejected(ValueError):
    pass


@dataclass
class CheckedFile:
    kind: str  # xml | zip | pdf | image
    mime: str
    sha256: str
    size: int
    extension: str
    pages: int | None = None
    width: int | None = None
    height: int | None = None


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def detect(content: bytes) -> tuple[str, str, str]:
    head = content[:16]
    if head.startswith(b"%PDF-"):
        return "pdf", "application/pdf", ".pdf"
    if head.startswith(b"PK\x03\x04"):
        return "zip", "application/zip", ".zip"
    if head.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg", ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "image/png", ".png"
    stripped = content.lstrip(b"\xef\xbb\xbf \t\r\n")
    if stripped.startswith(b"<?xml") or stripped.startswith(b"<"):
        return "xml", "application/xml", ".xml"
    raise FileRejected("Formato no admitido. Carga un PDF, XML, ZIP de factura electrónica, JPG o PNG.")


def check_upload(content: bytes, filename: str) -> CheckedFile:
    if not content:
        raise FileRejected("El archivo está vacío.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise FileRejected(f"El archivo pesa más de {MAX_UPLOAD_BYTES // 1_000_000} MB.")
    kind, mime, ext = detect(content)
    info = CheckedFile(kind, mime, sha256(content), len(content), ext)

    if kind == "pdf":
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError

        try:
            reader = PdfReader(io.BytesIO(content))
            if reader.is_encrypted:
                raise FileRejected("El PDF está protegido con contraseña. Cárgalo sin protección.")
            info.pages = len(reader.pages)
        except (PdfReadError, ValueError, KeyError) as exc:
            raise FileRejected("El PDF está dañado o incompleto.") from exc
        if info.pages == 0:
            raise FileRejected("El PDF no tiene páginas.")
        if info.pages > 20:
            raise FileRejected("El PDF tiene más de 20 páginas; carga solo la factura.")

    if kind == "image":
        from PIL import Image, UnidentifiedImageError

        Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
        try:
            with Image.open(io.BytesIO(content)) as im:
                im.verify()
            with Image.open(io.BytesIO(content)) as im:
                info.width, info.height = im.size
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise FileRejected("La imagen está dañada o no se puede abrir.") from exc
        if min(info.width or 0, info.height or 0) < MIN_IMAGE_SIDE:
            raise FileRejected(
                f"La foto es muy pequeña ({info.width}×{info.height}). Toma la foto más cerca o con mejor resolución."
            )
    return info


def image_for_api(content: bytes) -> tuple[bytes, str]:
    """Reescala y normaliza la foto (orientación EXIF, sin metadatos) para enviarla al modelo."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(content)) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((API_IMAGE_MAX_SIDE, API_IMAGE_MAX_SIDE))
        out = io.BytesIO()
        im.save(out, format="JPEG", quality=88)
        return out.getvalue(), "image/jpeg"
