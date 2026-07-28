"""SDK Python pour les QR codes de paiement instantane UEMOA (EMVCo / BCEAO).

Portage du core Java ``uemoa-qrcode-sdk-core``. La conformite est verifiee
contre un corpus de vecteurs de reference exportes depuis le Java
(``tests/vectors/golden.json``) : pour une meme entree, les deux SDK doivent
produire la meme chaine EMVCo, octet pour octet.
"""

from __future__ import annotations

from .config import DEFAULT_CONFIG, UemoaQRConfig
from .exceptions import (
    QRImageGenerationError,
    QRParsingError,
    QRValidationError,
    UemoaQRError,
)
from .generators import DynamicQRGenerator, P2PQRGenerator, StaticQRGenerator
from .models import EMVField, MerchantChannel, MerchantInfo, QRPaymentData, QRType
from .parser import QRParser
from .service import UemoaQRService

__version__ = "0.1.0"

# Regroupe par role plutot que trie alphabetiquement : cette liste sert aussi
# de table des matieres de l'API publique.
__all__ = [  # noqa: RUF022
    "__version__",
    # Exceptions
    "UemoaQRError",
    "QRValidationError",
    "QRParsingError",
    "QRImageGenerationError",
    # Modeles
    "EMVField",
    "QRType",
    "MerchantChannel",
    "MerchantInfo",
    "QRPaymentData",
    # Configuration
    "UemoaQRConfig",
    "DEFAULT_CONFIG",
    # Generation et lecture
    "UemoaQRService",
    "StaticQRGenerator",
    "DynamicQRGenerator",
    "P2PQRGenerator",
    "QRParser",
]
