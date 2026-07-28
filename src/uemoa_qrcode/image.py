"""Rendu graphique des QR codes.

Portage de la partie image de ``service/UemoaQRService.java``, qui s'appuie sur
ZXing. Ici, ``qrcode`` et ``Pillow`` remplissent le meme role, et ne sont
requis que par l'extra ``uemoa-qrcode-sdk[image]`` : le coeur du SDK (TLV, CRC,
generateurs, parser) reste installable sans aucune dependance.

Deux parametres alignent le rendu sur celui du core Java :

* **Niveau de correction L** — c'est le defaut de ZXing, alors que ``qrcode``
  utilise M. Sans cet alignement, les deux SDK produisent des images de tailles
  differentes pour la meme donnee.
* **Encodage UTF-8 de la charge utile** — le hint ``CHARACTER_SET`` du Java.
  A ne pas confondre avec l'ISO-8859-1 du CRC : le premier decrit comment les
  octets sont graves dans l'image, le second sur quoi la somme de controle est
  calculee. Un scanner decode l'UTF-8, obtient la chaine, et recalcule le CRC
  sur ses octets Latin-1 : les deux restent coherents.
"""

from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path
from typing import Any

from .config import DEFAULT_CONFIG, UemoaQRConfig
from .exceptions import QRImageGenerationError

__all__ = ["render_base64", "render_png", "save"]

_MISSING_DEPENDENCIES = (
    "Le rendu d'image necessite les dependances optionnelles 'qrcode' et "
    "'pillow'. Installez-les avec : pip install uemoa-qrcode-sdk[image]"
)


def _import_backends() -> tuple[Any, Any]:
    """Importe les backends graphiques a l'usage, pas au chargement du module.

    C'est ce qui permet au coeur du SDK de rester sans dependance : un
    environnement qui ne rend pas d'image n'a pas a installer Pillow.
    """
    try:
        import qrcode
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - depend de l'installation
        raise QRImageGenerationError(_MISSING_DEPENDENCIES) from exc
    return qrcode, Image


def _build_code(qr_data: str, config: UemoaQRConfig) -> Any:
    """Construit la matrice du QR code, ajustee a la taille demandee."""
    qrcode, _ = _import_backends()

    code = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=1,
        border=config.qr_image_margin,
    )
    code.add_data(qr_data)
    code.make(fit=True)

    # Meme strategie que MatrixToImageWriter cote ZXing : un module occupe un
    # nombre entier de pixels, et l'image est centree dans le cadre demande.
    # Un facteur fractionnaire produirait des modules de largeurs inegales,
    # que certains scanners refusent.
    modules = code.modules_count + 2 * config.qr_image_margin
    code.box_size = max(config.qr_image_size // modules, 1)
    return code


def render_png(qr_data: str, config: UemoaQRConfig | None = None) -> bytes:
    """Rend un QR code en image.

    :param qr_data: la chaine EMVCo complete, CRC inclus.
    :param config: taille, marge et format de sortie.
    :return: les octets de l'image, au format indique par la configuration.
    :raises QRImageGenerationError: chaine vide, dependances absentes, ou echec
        de l'encodage (donnee trop longue pour un QR code).
    """
    if not qr_data:
        raise QRImageGenerationError("Les donnees du QR code ne peuvent pas etre vides")

    settings = config or DEFAULT_CONFIG
    _, Image = _import_backends()

    try:
        code = _build_code(qr_data, settings)
        rendered = code.make_image(fill_color="black", back_color="white").convert("RGB")

        size = settings.qr_image_size
        if rendered.size[0] > size:
            rendered = rendered.resize((size, size), Image.Resampling.NEAREST)
        elif rendered.size[0] < size:
            canvas = Image.new("RGB", (size, size), "white")
            offset = (size - rendered.size[0]) // 2
            canvas.paste(rendered, (offset, offset))
            rendered = canvas

        buffer = BytesIO()
        rendered.save(buffer, format=settings.image_format)
        return buffer.getvalue()
    except QRImageGenerationError:
        raise
    except Exception as exc:
        raise QRImageGenerationError(
            f"Echec du rendu du QR code : {exc}"
        ) from exc


def render_base64(qr_data: str, config: UemoaQRConfig | None = None) -> str:
    """Rend un QR code et l'encode en Base64, pret pour une reponse HTTP."""
    return base64.b64encode(render_png(qr_data, config)).decode("ascii")


def save(
    qr_data: str, path: str | Path, config: UemoaQRConfig | None = None
) -> Path:
    """Ecrit l'image du QR code sur disque.

    :return: le chemin ecrit.
    """
    destination = Path(path)
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(render_png(qr_data, config))
    except QRImageGenerationError:
        raise
    except OSError as exc:
        raise QRImageGenerationError(
            f"Impossible d'ecrire l'image dans {destination} : {exc}"
        ) from exc
    return destination
