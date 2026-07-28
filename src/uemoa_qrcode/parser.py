"""Lecture des QR codes EMVCo UEMOA.

Portage de ``parser/QRParser.java``, avec un durcissement volontaire de la
verification du CRC.

Le Java localisait le champ CRC avec ``lastIndexOf("6304")`` : si le motif ne
tombait pas exactement en position ``longueur - 8``, la verification etait
**silencieusement ignoree** et un QR code corrompu passait pour valide. Ici la
position est structurelle : le tag 63 et sa longueur 04 doivent terminer la
chaine, sans quoi la lecture echoue. Des QR codes acceptes par le Java sont donc
rejetes par ce parser — c'est l'effet recherche.
"""

from __future__ import annotations

import logging
import re
from decimal import Decimal, InvalidOperation

from . import crc, emv
from .config import DEFAULT_CONFIG, UemoaQRConfig
from .exceptions import QRParsingError
from .models import MerchantChannel, MerchantInfo, QRPaymentData, QRType

__all__ = ["QRParser"]

logger = logging.getLogger(__name__)

CRC_PLACEHOLDER = "6304"
_RESERVED_ADDITIONAL_IDS = frozenset({"01", "02", "03", "11"})
_DIGITS = re.compile(r"^[0-9]+$")


class QRParser:
    """Transforme une chaine EMVCo en :class:`~uemoa_qrcode.models.QRPaymentData`."""

    def __init__(self, config: UemoaQRConfig | None = None) -> None:
        self.config = config or DEFAULT_CONFIG

    def parse(self, qr_data: str) -> QRPaymentData:
        """Lit un QR code EMVCo.

        :raises QRParsingError: chaine vide, CRC absent ou invalide.
        """
        if not qr_data:
            raise QRParsingError("Les donnees du QR code ne peuvent pas etre vides")

        if self.config.validate_crc:
            self._validate_crc(qr_data)

        fields = emv.fields_to_map(emv.parse_all_fields(qr_data))

        payment = QRPaymentData(
            type=QRType.DYNAMIC if fields.get("01") == "12" else QRType.STATIC
        )

        self._parse_merchant_info(fields, payment)
        self._parse_amount(fields, payment)
        self._parse_additional_data(fields, payment)

        logger.info(
            "QR code lu : type=%s, montant=%s", payment.type.value, payment.amount
        )
        return payment

    # -- CRC ----------------------------------------------------------------

    @staticmethod
    def _validate_crc(qr_data: str) -> None:
        """Verifie le CRC par sa position structurelle, pas par recherche."""
        if len(qr_data) < 8 or qr_data[-8:-4] != CRC_PLACEHOLDER:
            raise QRParsingError(
                "Le QR code ne se termine pas par un champ CRC valide "
                f"(tag 63, longueur 04 attendus en position {max(len(qr_data) - 8, 0)})"
            )

        if not crc.validate(qr_data):
            expected = crc.calculate(qr_data[:-4])
            raise QRParsingError(
                f"Le QR code a un CRC invalide : {qr_data[-4:]!r} recu, "
                f"{expected!r} attendu"
            )

    # -- Champs -------------------------------------------------------------

    @staticmethod
    def _parse_merchant_info(fields: dict[str, str], payment: QRPaymentData) -> None:
        merchant_account = fields.get("36")
        if not merchant_account:
            return

        sub_fields = emv.fields_to_map(emv.parse_sub_fields(merchant_account))

        alias = sub_fields.get("01")
        if not alias:
            alias = sub_fields.get("02")
            if alias and alias.startswith("pi."):
                # Convention BCEAO : une URL de PSP est prefixee "pi.". Sans ce
                # prefixe, le core Java ne la reconnait pas comme URL dynamique
                # et la valeur reste un simple alias. Comportement conserve.
                payment.dynamic_url = alias

        if not alias:
            return

        payment.merchant_info = MerchantInfo(
            alias=alias,
            name=fields.get("59") or "",
            city=fields.get("60") or "",
            country_code=fields.get("58") or "",
            category_code=fields.get("52"),
        )

    @staticmethod
    def _parse_amount(fields: dict[str, str], payment: QRPaymentData) -> None:
        raw = fields.get("54")
        if not raw:
            return
        try:
            payment.amount = Decimal(raw)
        except InvalidOperation:
            # Comme le core Java : un montant illisible n'invalide pas le QR,
            # il est simplement absent du resultat.
            logger.warning("Montant illisible dans le QR code : %r", raw)

    @classmethod
    def _parse_additional_data(
        cls, fields: dict[str, str], payment: QRPaymentData
    ) -> None:
        additional = fields.get("62")
        if not additional:
            return

        sub_fields = emv.fields_to_map(emv.parse_sub_fields(additional))

        payment.transaction_id = sub_fields.get("01")
        payment.bill_reference = sub_fields.get("02")
        payment.subscription_id = sub_fields.get("03")

        cls._parse_channel(sub_fields.get("11"), payment)

        extras = {
            key: value
            for key, value in sub_fields.items()
            if key not in _RESERVED_ADDITIONAL_IDS
        }
        if extras:
            payment.additional_data = extras

    @staticmethod
    def _parse_channel(raw: str | None, payment: QRPaymentData) -> None:
        if not raw:
            return

        if not _DIGITS.match(raw):
            logger.warning("Canal marchand illisible : %r", raw)
            return

        channel = MerchantChannel.from_code(int(raw))
        if channel is None:
            logger.warning("Canal marchand inconnu : %s", raw)
            return

        payment.merchant_channel = channel
        if channel is MerchantChannel.P2P_STATIC:
            payment.type = QRType.P2P
