"""Socle commun aux trois generateurs.

Portage de ``generator/BaseQRGenerator.java``, avec une difference structurelle
assumee : le Java stocke les champs en cours de construction dans un attribut
d'instance (``protected Map<String, String> fields``) alors que les generateurs
sont des singletons Spring. Deux requetes concurrentes ecrasent mutuellement
leur etat. Ici, le dictionnaire est local a l'appel : les generateurs sont sans
etat, donc reentrants et partageables entre threads.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from decimal import Decimal

from .. import crc, emv, validator
from ..config import DEFAULT_CONFIG, UemoaQRConfig
from ..models import QRPaymentData

__all__ = ["BaseQRGenerator"]

logger = logging.getLogger(__name__)

CRC_PLACEHOLDER = "6304"
"""Tag 63 et sa longueur : le CRC couvre la chaine jusqu'a ce marqueur inclus."""


class BaseQRGenerator(ABC):
    """Base des generateurs de QR codes EMVCo UEMOA."""

    def __init__(self, config: UemoaQRConfig | None = None) -> None:
        self.config = config or DEFAULT_CONFIG

    @abstractmethod
    def generate(self, data: QRPaymentData) -> str:
        """Produit la chaine EMVCo correspondant a ``data``."""

    # -- Construction des champs -------------------------------------------

    def _initialize_defaults(self) -> dict[str, str]:
        """Champs presents dans tout QR code UEMOA."""
        return {
            "00": self.config.payload_format_indicator,
            "52": self.config.merchant_category_code,
            "53": self.config.currency_code,
        }

    def _merchant_account_info(self, alias: str) -> str:
        """Tag 36 adosse a un alias de compte."""
        return emv.format_sub_field("00", self.config.bceao_prefix) + emv.format_sub_field(
            "01", alias
        )

    def _dynamic_merchant_info(self, url: str) -> str:
        """Tag 36 adosse a une URL de PSP."""
        return emv.format_sub_field("00", self.config.bceao_prefix) + emv.format_sub_field(
            "02", url
        )

    def _collect_additional_data(
        self,
        data: QRPaymentData,
        *,
        transaction_id: bool = True,
        bill_reference: bool = True,
        subscription_id: bool = True,
        default_channel_code: int | None = None,
    ) -> dict[str, str]:
        """Assemble les sous-champs du tag 62.

        Les champs nommes ont la priorite sur ``additional_data`` : une cle
        deja pourvue n'est pas ecrasee par une valeur personnalisee.
        """
        collected: dict[str, str] = {}

        if transaction_id and data.transaction_id:
            collected["01"] = data.transaction_id
        if bill_reference and data.bill_reference:
            collected["02"] = data.bill_reference
        if subscription_id and data.subscription_id:
            collected["03"] = data.subscription_id

        if data.merchant_channel is not None:
            collected["11"] = str(data.merchant_channel.code)
        elif default_channel_code is not None:
            collected["11"] = str(default_channel_code)

        for key, value in (data.additional_data or {}).items():
            collected.setdefault(key, value)

        return collected

    def _apply_additional_data(
        self, fields: dict[str, str], additional_data: dict[str, str]
    ) -> None:
        """Serialise le tag 62, en ordre canonique croissant des sous-champs."""
        if not additional_data:
            return

        payload = "".join(
            emv.format_sub_field(key, value)
            for key, value in sorted(additional_data.items())
            if value
        )
        if payload:
            fields["62"] = payload

    @staticmethod
    def _format_amount(amount: Decimal) -> str:
        """Rend le montant sans notation exponentielle.

        Equivalent de ``BigDecimal.toPlainString()`` : ``Decimal("5E+3")`` doit
        sortir ``5000`` et non ``5E+3``.
        """
        return format(amount, "f")

    # -- Assemblage final ---------------------------------------------------

    def _build_qr_string(self, fields: dict[str, str]) -> str:
        """Assemble les champs, ajoute le tag 63 et son CRC."""
        payload = emv.build_emv_string(fields, exclude_crc=True) + CRC_PLACEHOLDER
        checksum = crc.calculate(payload)

        result = payload + checksum
        logger.debug("QR code genere : longueur=%d, CRC=%s", len(result), checksum)
        return result

    @staticmethod
    def _validate(data: QRPaymentData) -> None:
        """Applique les regles metier avant toute construction."""
        validator.validate(data)
