"""Facade principale du SDK.

Portage de ``service/UemoaQRService.java``. C'est le point d'entree normal :
elle assemble les trois generateurs, le parser et le rendu d'image derriere une
seule interface.

Difference assumee avec le Java : ``generateStaticQR`` et ses variantes y
appellent ``data.setType(...)``, donc **modifient l'objet de l'appelant**. Ici,
une copie est faite : passer les memes donnees a deux methodes differentes ne
laisse aucune trace.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path
from typing import Any

from . import image
from .config import DEFAULT_CONFIG, UemoaQRConfig
from .exceptions import QRValidationError, UemoaQRError
from .generators import DynamicQRGenerator, P2PQRGenerator, StaticQRGenerator
from .models import QRPaymentData, QRType
from .parser import QRParser

__all__ = ["UemoaQRService"]

logger = logging.getLogger(__name__)


class UemoaQRService:
    """Generation, lecture et rendu des QR codes de paiement UEMOA.

    L'instance est sans etat : elle peut etre creee une fois au demarrage de
    l'application et partagee entre threads.
    """

    def __init__(self, config: UemoaQRConfig | None = None) -> None:
        self.config = config or DEFAULT_CONFIG
        self._generators = {
            QRType.STATIC: StaticQRGenerator(self.config),
            QRType.DYNAMIC: DynamicQRGenerator(self.config),
            QRType.P2P: P2PQRGenerator(self.config),
        }
        self._parser = QRParser(self.config)

    # -- Generation ---------------------------------------------------------

    def generate_qr_data(self, data: QRPaymentData) -> str:
        """Produit la chaine EMVCo correspondant au type porte par ``data``."""
        if data is None:
            raise QRValidationError("Les donnees de paiement sont obligatoires")

        generator = self._generators.get(data.type)
        if generator is None:
            raise QRValidationError(
                f"Type de QR code non supporte : {data.type!r}", field="type"
            )

        return generator.generate(data)

    def generate_static_qr(self, data: QRPaymentData) -> str:
        """Force le type statique, sans modifier ``data``."""
        return self.generate_qr_data(replace(data, type=QRType.STATIC))

    def generate_dynamic_qr(self, data: QRPaymentData) -> str:
        """Force le type dynamique, sans modifier ``data``."""
        return self.generate_qr_data(replace(data, type=QRType.DYNAMIC))

    def generate_p2p_qr(self, data: QRPaymentData) -> str:
        """Force le type P2P, sans modifier ``data``."""
        return self.generate_qr_data(replace(data, type=QRType.P2P))

    # -- Lecture ------------------------------------------------------------

    def parse_qr_code(self, qr_data: str) -> QRPaymentData:
        """Lit un QR code EMVCo.

        :raises QRParsingError: si le QR code est illisible ou son CRC invalide.
        """
        return self._parser.parse(qr_data)

    def validate_qr_code(self, qr_data: str) -> bool:
        """Predicat : le QR code est-il lisible et son CRC correct ?"""
        try:
            self._parser.parse(qr_data)
        except UemoaQRError as exc:
            logger.debug("QR code invalide : %s", exc)
            return False
        return True

    def get_qr_code_details(self, qr_data: str) -> dict[str, Any]:
        """Decrit un QR code sous forme de dictionnaire serialisable.

        Ne leve jamais : en cas d'echec, retourne ``{"valid": False, "error": ...}``.
        Pratique pour un endpoint de diagnostic.
        """
        try:
            parsed = self._parser.parse(qr_data)
        except UemoaQRError as exc:
            return {"valid": False, "error": str(exc)}

        details: dict[str, Any] = {"valid": True, "type": parsed.type.value}

        if parsed.merchant_info is not None:
            details["merchant"] = {
                "alias": parsed.merchant_info.alias,
                "name": parsed.merchant_info.name,
                "city": parsed.merchant_info.city,
                "country": parsed.merchant_info.country_code,
            }

        if parsed.amount is not None:
            details["amount"] = str(parsed.amount)
        if parsed.transaction_id is not None:
            details["transactionId"] = parsed.transaction_id
        if parsed.bill_reference is not None:
            details["billReference"] = parsed.bill_reference
        if parsed.subscription_id is not None:
            details["subscriptionId"] = parsed.subscription_id
        if parsed.dynamic_url is not None:
            details["dynamicUrl"] = parsed.dynamic_url
        if parsed.merchant_channel is not None:
            details["channel"] = {
                "code": parsed.merchant_channel.code,
                "description": parsed.merchant_channel.description,
            }
        if parsed.additional_data:
            details["additionalData"] = dict(parsed.additional_data)

        return details

    # -- Image --------------------------------------------------------------

    def generate_qr_image_bytes(self, data: QRPaymentData | str) -> bytes:
        """Rend l'image du QR code.

        Accepte soit des donnees de paiement, soit une chaine EMVCo deja
        construite.
        """
        return image.render_png(self._as_qr_string(data), self.config)

    def generate_qr_image(self, data: QRPaymentData | str) -> str:
        """Rend l'image du QR code, encodee en Base64."""
        return image.render_base64(self._as_qr_string(data), self.config)

    def save_qr_image(self, data: QRPaymentData | str, path: str | Path) -> Path:
        """Rend l'image du QR code et l'ecrit sur disque."""
        return image.save(self._as_qr_string(data), path, self.config)

    def _as_qr_string(self, data: QRPaymentData | str) -> str:
        return data if isinstance(data, str) else self.generate_qr_data(data)
