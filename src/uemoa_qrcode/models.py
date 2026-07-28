"""Modeles de donnees du SDK.

Portage des classes ``model`` du core Java. Les noms d'attributs passent en
``snake_case`` selon l'usage Python ; la correspondance avec le Java est donnee
dans les docstrings.

Ces dataclasses restent volontairement construisibles avec des valeurs
invalides : la validation metier est appliquee par :mod:`uemoa_qrcode.validator`
au moment de la generation. C'est ce qui permet au parser de representer un QR
code lu sur le terrain, meme non conforme.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import Enum

from .exceptions import QRValidationError

__all__ = [
    "EMVField",
    "MerchantChannel",
    "MerchantInfo",
    "QRPaymentData",
    "QRType",
]


@dataclass
class EMVField:
    """Champ EMV elementaire au format TLV (Tag / Length / Value).

    Portage de ``model/EMVField.java``.
    """

    id: str
    value: str
    sub_fields: list[EMVField] = field(default_factory=list)

    def add_sub_field(self, sub_field: EMVField) -> None:
        self.sub_fields.append(sub_field)

    def find_sub_field_by_id(self, sub_field_id: str) -> EMVField | None:
        for candidate in self.sub_fields:
            if candidate.id == sub_field_id:
                return candidate
        return None


class QRType(Enum):
    """Type de QR code. Portage de ``QRPaymentData.QRType``."""

    STATIC = "STATIC"
    """QR marchand statique, avec ou sans montant."""

    DYNAMIC = "DYNAMIC"
    """QR genere pour une transaction unique."""

    P2P = "P2P"
    """QR de transfert entre particuliers."""


class MerchantChannel(Enum):
    """Canaux marchands definis par la specification BCEAO.

    Portage de ``QRPaymentData.MerchantChannel``. La valeur est le couple
    ``(code, description)`` ; le code est ce qui part dans le sous-champ 11 du
    tag 62.
    """

    STATIC_ONSITE = (100, "QR statique sur site")
    STATIC_WITH_AMOUNT = (110, "QR statique avec montant")
    STATIC_WITH_TXID = (120, "QR statique avec ID transaction")
    STATIC_INVOICE = (131, "QR statique sur facture")

    DYNAMIC_ONSITE = (500, "QR dynamique sur site")
    DYNAMIC_ECOMMERCE_WEB = (521, "QR dynamique e-commerce Web")
    DYNAMIC_ECOMMERCE_APP = (522, "QR dynamique e-commerce App")

    P2P_STATIC = (731, "QR statique pour particulier")

    def __init__(self, code: int, description: str) -> None:
        self._code = code
        self._description = description

    @property
    def code(self) -> int:
        return self._code

    @property
    def description(self) -> str:
        return self._description

    @classmethod
    def from_code(cls, code: int) -> MerchantChannel | None:
        """Retrouve un canal par son code numerique.

        Retourne ``None`` si le code est inconnu, comme le ``fromCode`` du Java :
        un canal non reconnu ne doit pas faire echouer la lecture d'un QR.
        """
        for channel in cls:
            if channel.code == code:
                return channel
        return None


@dataclass
class MerchantInfo:
    """Informations du marchand ou du beneficiaire particulier.

    Portage de ``model/MerchantInfo.java``.
    """

    alias: str
    """Alias/proxy du compte (tag 36, sous-champ 01)."""

    name: str
    """Nom, 25 caracteres maximum (tag 59)."""

    city: str
    """Ville, 15 caracteres maximum (tag 60)."""

    country_code: str
    """Code pays ISO a 2 lettres, restreint a l'UEMOA (tag 58)."""

    category_code: str | None = None
    """MCC optionnel (tag 52)."""


@dataclass
class QRPaymentData:
    """Donnees de paiement soumises a la generation.

    Portage de ``model/QRPaymentData.java``.

    Le montant est un :class:`~decimal.Decimal`. Les entiers et les chaines sont
    convertis automatiquement ; les ``float`` sont refuses, car un binaire
    flottant ne represente pas exactement un montant et n'a rien a faire dans
    une chaine de paiement.
    """

    type: QRType = QRType.STATIC
    merchant_info: MerchantInfo | None = None
    amount: Decimal | None = None
    transaction_id: str | None = None
    bill_reference: str | None = None
    subscription_id: str | None = None
    merchant_channel: MerchantChannel | None = None
    dynamic_url: str | None = None
    additional_data: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.amount is None or isinstance(self.amount, Decimal):
            return
        if isinstance(self.amount, (bool, float)):
            raise TypeError(
                "Le montant doit etre un Decimal, un int ou une chaine ; "
                f"recu {type(self.amount).__name__}. Un float ne represente pas "
                "exactement un montant monetaire."
            )
        if isinstance(self.amount, (int, str)):
            try:
                self.amount = Decimal(self.amount)
            except InvalidOperation as exc:
                raise QRValidationError(
                    f"Montant illisible : {self.amount!r}", field="amount"
                ) from exc
        else:
            raise TypeError(
                "Le montant doit etre un Decimal, un int ou une chaine ; "
                f"recu {type(self.amount).__name__}."
            )

    @property
    def point_of_initiation_method(self) -> str:
        """Valeur du tag 01 : ``12`` pour un QR dynamique, ``11`` sinon."""
        return "12" if self.type is QRType.DYNAMIC else "11"
