import io

import pytest
from fastapi import UploadFile

from app.domain.exceptions import InvalidCoverError
from app.infrastructure import cover_storage
from app.infrastructure.cover_storage import (
    MAX_COVER_BYTES,
    delete_cover,
    detect_extension,
    save_cover,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 32
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"0" * 32


def upload(data: bytes, filename: str = "cover.png") -> UploadFile:
    return UploadFile(file=io.BytesIO(data), filename=filename)


@pytest.fixture(autouse=True)
def covers_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(cover_storage, "COVERS_DIR", tmp_path / "covers")
    return tmp_path / "covers"


@pytest.mark.parametrize(
    ("data", "extension"),
    [(PNG, ".png"), (JPEG, ".jpg"), (WEBP, ".webp"), (b"GIF89a", None), (b"", None)],
)
def test_detect_extension_uses_file_signature(data, extension):
    assert detect_extension(data) == extension


@pytest.mark.asyncio
async def test_save_cover_stores_file_under_random_name(covers_dir):
    name = await save_cover(upload(PNG, filename="../../evil.php"))

    assert name is not None
    assert name.endswith(".png")
    assert "evil" not in name
    assert (covers_dir / name).read_bytes() == PNG


@pytest.mark.asyncio
@pytest.mark.parametrize("empty", [None, upload(b"", filename="")])
async def test_save_cover_ignores_missing_file(empty):
    assert await save_cover(empty) is None


@pytest.mark.asyncio
async def test_save_cover_rejects_non_image_even_with_image_name():
    with pytest.raises(InvalidCoverError):
        await save_cover(upload(b"<?php echo 1;", filename="cover.png"))


@pytest.mark.asyncio
async def test_save_cover_rejects_oversized_file(covers_dir):
    with pytest.raises(InvalidCoverError):
        await save_cover(upload(PNG + b"0" * MAX_COVER_BYTES))

    assert not covers_dir.exists() or not list(covers_dir.iterdir())


@pytest.mark.asyncio
async def test_delete_cover_removes_only_files_inside_covers_dir(covers_dir, tmp_path):
    name = await save_cover(upload(PNG))
    outside = tmp_path / "keep.txt"
    outside.write_text("keep")

    delete_cover("../keep.txt")
    delete_cover(name)
    delete_cover(None)

    assert outside.exists()
    assert not (covers_dir / name).exists()
