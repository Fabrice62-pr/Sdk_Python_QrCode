"""Tests du rendu graphique."""

from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path

import pytest

import corpus
from uemoa_qrcode import image
from uemoa_qrcode.config import UemoaQRConfig
from uemoa_qrcode.exceptions import QRImageGenerationError

pytest.importorskip("qrcode", reason="extra [image] non installe")
pytest.importorskip("PIL", reason="extra [image] non installe")

from PIL import Image

QR = corpus.by_name("static-with-amount")["qr"]

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def test_render_png_returns_a_png() -> None:
    assert image.render_png(QR).startswith(PNG_MAGIC)


def test_rendered_image_has_requested_dimensions() -> None:
    rendered = Image.open(BytesIO(image.render_png(QR)))
    assert rendered.size == (300, 300)


@pytest.mark.parametrize("size", [120, 300, 512, 1024])
def test_dimensions_follow_configuration(size: int) -> None:
    config = UemoaQRConfig(qr_image_size=size)
    rendered = Image.open(BytesIO(image.render_png(QR, config)))
    assert rendered.size == (size, size)


def test_uses_error_correction_level_l() -> None:
    """ZXing rend en niveau L ; ``qrcode`` utilise M par defaut.

    Sans cet alignement, la meme donnee produirait une matrice plus dense que
    celle du SDK Java.
    """
    import qrcode

    code = image._build_code(QR, UemoaQRConfig())
    assert code.error_correction == qrcode.constants.ERROR_CORRECT_L


def test_modules_occupy_whole_pixels() -> None:
    """Un module doit couvrir un nombre entier de pixels.

    Un facteur d'echelle fractionnaire produit des modules de largeurs
    inegales, que certains scanners refusent.
    """
    config = UemoaQRConfig(qr_image_size=300)
    code = image._build_code(QR, config)

    modules = code.modules_count + 2 * config.qr_image_margin
    assert code.box_size == 300 // modules
    assert code.box_size >= 1


def test_margin_follows_configuration() -> None:
    code = image._build_code(QR, UemoaQRConfig(qr_image_margin=4))
    assert code.border == 4


def test_render_base64_round_trip() -> None:
    encoded = image.render_base64(QR)
    assert base64.b64decode(encoded).startswith(PNG_MAGIC)


def test_save_writes_file(tmp_path: Path) -> None:
    destination = image.save(QR, tmp_path / "sous-dossier" / "qr.png")

    assert destination.exists()
    assert destination.read_bytes().startswith(PNG_MAGIC)


def test_save_creates_missing_directories(tmp_path: Path) -> None:
    destination = image.save(QR, tmp_path / "a" / "b" / "c" / "qr.png")
    assert destination.parent.is_dir()


@pytest.mark.parametrize("value", ["", None])
def test_empty_payload_is_rejected(value: str | None) -> None:
    with pytest.raises(QRImageGenerationError, match="vides"):
        image.render_png(value)  # type: ignore[arg-type]


def test_oversized_payload_raises_image_error() -> None:
    """Au-dela de la capacite d'un QR code, l'erreur reste dans le SDK."""
    with pytest.raises(QRImageGenerationError):
        image.render_png("A" * 10_000)


@pytest.mark.parametrize("vector", corpus.LATIN1, ids=corpus.ids(corpus.LATIN1))
def test_every_corpus_vector_renders(vector: dict[str, object]) -> None:
    assert image.render_png(str(vector["qr"])).startswith(PNG_MAGIC)


def test_accented_payload_renders() -> None:
    """La charge utile est gravee en UTF-8, comme le hint ZXing du Java."""
    assert image.render_png(corpus.by_name("static-accented-name")["qr"])
