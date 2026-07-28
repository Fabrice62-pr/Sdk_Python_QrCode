"""Configuration du SDK.

Portage de ``config/UemoaQrProperties.java``. Les valeurs par defaut sont celles
de la specification BCEAO et n'ont pas vocation a etre changees en production ;
elles restent surchargeable pour les tests et les environnements pilotes.

Deux proprietes du Java ne sont pas reprises : ``generateQrImage`` (en Python
c'est l'extra ``[image]`` qui decide si le rendu est disponible) et
``debugMode`` (le module utilise ``logging``, configure par l'application hote).
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["DEFAULT_CONFIG", "UemoaQRConfig"]


@dataclass(frozen=True)
class UemoaQRConfig:
    """Parametres de generation. Immuable : partageable entre threads."""

    payload_format_indicator: str = "01"
    """Tag 00. Toujours ``01`` selon EMVCo."""

    merchant_category_code: str = "0000"
    """Tag 52. ``0000`` pour tous les marchands selon la BCEAO."""

    currency_code: str = "952"
    """Tag 53. ``952`` = XOF (Franc CFA BCEAO)."""

    bceao_prefix: str = "int.bceao.pi"
    """Sous-champ 00 du tag 36, identifiant le schema BCEAO."""

    default_country_code: str = "CI"
    """Code pays applique quand aucun n'est fourni."""

    validate_crc: bool = True
    """Verifier le CRC a la lecture d'un QR code."""

    qr_image_size: int = 300
    """Cote de l'image generee, en pixels."""

    qr_image_margin: int = 1
    """Marge (quiet zone) en modules.

    La valeur du core Java est ``1``, alors que la norme ISO/IEC 18004 en exige
    ``4``. Elle est conservee par defaut pour rester aligne sur le Java, mais
    une marge insuffisante degrade la lecture par certains scanners.
    """

    image_format: str = "PNG"
    """Format de sortie de l'image."""


DEFAULT_CONFIG = UemoaQRConfig()
"""Instance partagee, utilisee quand aucune configuration n'est fournie."""
