import logging
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.domain.exceptions import InvalidCoverError

logger = logging.getLogger(__name__)

COVERS_DIR = (
    Path(__file__).resolve().parent.parent
    / "presentation"
    / "api"
    / "endpoints"
    / "templates"
    / "uploads"
    / "covers"
)
MAX_COVER_BYTES = 2 * 1024 * 1024

# Расширение определяется по содержимому файла, а не по имени или заголовку.
SIGNATURES = (
    (b"\xff\xd8\xff", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", ".png"),
)


def detect_extension(data: bytes) -> str | None:
    for signature, extension in SIGNATURES:
        if data.startswith(signature):
            return extension
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


async def save_cover(upload: UploadFile | None) -> str | None:
    """Сохраняет обложку и возвращает имя файла; без файла возвращает None."""
    if upload is None or not upload.filename:
        return None

    data = await upload.read(MAX_COVER_BYTES + 1)
    if not data:
        return None
    if len(data) > MAX_COVER_BYTES:
        raise InvalidCoverError("Обложка слишком большая: максимум 2 МБ")

    extension = detect_extension(data)
    if extension is None:
        raise InvalidCoverError("Обложка должна быть изображением JPG, PNG или WebP")

    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{extension}"
    (COVERS_DIR / name).write_bytes(data)
    return name


def delete_cover(name: str | None) -> None:
    if not name:
        return
    try:
        (COVERS_DIR / Path(name).name).unlink(missing_ok=True)
    except OSError:
        logger.warning("Не удалось удалить файл обложки: name=%s", name)
