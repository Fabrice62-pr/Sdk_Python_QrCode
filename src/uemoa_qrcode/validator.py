"""Validation des donnees de paiement avant generation.

Ce module n'a pas d'equivalent direct dans le core Java : les regles y sont
portees par des annotations Bean Validation (``@NotBlank``, ``@Size``,
``@Pattern``, ``@DecimalMin``) sur les modeles, appliquees par Spring au seul
niveau du service. Un appel direct a un generateur les contourne entierement.
Le portage les materialise en code, applique systematiquement par
``generate()``.

Deux regles sortent du Java :

* **XOF sans decimales** — le franc CFA n'a pas de sous-unite. Le Java aurait
  emis ``54075000.50`` ; on refuse plutot que d'arrondir en silence.
* **Jeu Latin-1** — un caractere hors ISO-8859-1 rend le CRC incoherent avec la
  charge utile (cf. :mod:`uemoa_qrcode.crc`). Refuse ici pour attribuer
  l'erreur au bon champ.
"""

from __future__ import annotations

import re
from decimal import Decimal

from .crc import CHARSET
from .exceptions import QRValidationError
from .models import MerchantInfo, QRPaymentData, QRType

__all__ = [
    "MAX_CITY_LENGTH",
    "MAX_NAME_LENGTH",
    "REFERENCE_PATTERN",
    "UEMOA_COUNTRY_CODES",
    "validate",
    "validate_merchant_info",
]

UEMOA_COUNTRY_CODES = frozenset({"BF", "BJ", "CI", "GW", "ML", "NE", "SN", "TG"})
"""Les huit Etats membres de l'UEMOA."""

REFERENCE_PATTERN = re.compile(r"^[A-Za-z0-9-]{1,25}$")
"""Format des champs de reference (transaction, facture, abonnement)."""

MAX_NAME_LENGTH = 25
MAX_CITY_LENGTH = 15

_ADDITIONAL_KEY_PATTERN = re.compile(r"^[0-9]{2}$")


def _require_latin1(value: str, field: str) -> None:
    try:
        value.encode(CHARSET)
    except UnicodeEncodeError as exc:
        raise QRValidationError(
            f"Caractere non representable en {CHARSET} : {value[exc.start : exc.end]!r}. "
            f"Les QR codes UEMOA sont limites au jeu Latin-1.",
            field=field,
        ) from exc


def _require_text(value: str | None, field: str, label: str) -> str:
    if value is None or not value.strip():
        raise QRValidationError(f"{label} est obligatoire", field=field)
    _require_latin1(value, field)
    return value


def _require_max_length(value: str, maximum: int, field: str, label: str) -> None:
    if len(value) > maximum:
        raise QRValidationError(
            f"{label} ne doit pas depasser {maximum} caracteres (recu {len(value)})",
            field=field,
        )


def _validate_reference(value: str | None, field: str, label: str) -> None:
    """Un champ de reference optionnel : ignore si absent, strict sinon.

    ``None`` passe, comme ``@Pattern`` cote Bean Validation. Une chaine vide en
    revanche est refusee : elle signale une donnee manquante mal initialisee.
    """
    if value is None:
        return
    if not REFERENCE_PATTERN.match(value):
        raise QRValidationError(
            f"{label} ne doit contenir que des lettres, chiffres et tirets "
            f"(1 a 25 caracteres) ; recu {value!r}",
            field=field,
        )


def validate_merchant_info(
    merchant_info: MerchantInfo, *, require_name: bool = True
) -> None:
    """Valide les informations du marchand ou du beneficiaire.

    :param require_name: mis a ``False`` pour un QR P2P, ou un nom absent est
        legitime : le generateur le masque en ``XXX`` par confidentialite.
    """
    _require_text(merchant_info.alias, "merchant_info.alias", "L'alias du compte")

    if require_name or (merchant_info.name and merchant_info.name.strip()):
        name = _require_text(merchant_info.name, "merchant_info.name", "Le nom")
        _require_max_length(name, MAX_NAME_LENGTH, "merchant_info.name", "Le nom")

    city = _require_text(merchant_info.city, "merchant_info.city", "La ville")
    _require_max_length(city, MAX_CITY_LENGTH, "merchant_info.city", "La ville")

    country = _require_text(
        merchant_info.country_code, "merchant_info.country_code", "Le code pays"
    )
    if country not in UEMOA_COUNTRY_CODES:
        raise QRValidationError(
            f"Code pays invalide : {country!r}. Doit etre un Etat membre de "
            f"l'UEMOA ({', '.join(sorted(UEMOA_COUNTRY_CODES))})",
            field="merchant_info.country_code",
        )


def _validate_amount(amount: Decimal) -> None:
    if amount <= 0:
        raise QRValidationError(
            f"Le montant doit etre superieur a 0 (recu {amount})", field="amount"
        )
    if amount != amount.to_integral_value():
        raise QRValidationError(
            f"Le XOF n'a pas de sous-unite : le montant ne peut pas avoir de "
            f"decimales (recu {amount})",
            field="amount",
        )


def _validate_additional_data(additional_data: dict[str, str]) -> None:
    for key, value in additional_data.items():
        if not _ADDITIONAL_KEY_PATTERN.match(key):
            raise QRValidationError(
                f"Identifiant de donnee additionnelle invalide : {key!r}. "
                f"Un identifiant EMVCo est compose de deux chiffres.",
                field="additional_data",
            )
        if value:
            _require_latin1(value, f"additional_data[{key}]")


def validate(data: QRPaymentData) -> None:
    """Valide des donnees de paiement pour la generation.

    Ne retourne rien : leve a la premiere violation rencontree.

    :raises QRValidationError: si une regle EMVCo ou BCEAO n'est pas respectee.
    """
    if data is None:
        raise QRValidationError("Les donnees de paiement sont obligatoires")

    if not isinstance(data.type, QRType):
        raise QRValidationError(
            f"Type de QR code non supporte : {data.type!r}", field="type"
        )

    has_url = bool(data.dynamic_url)

    if data.type is QRType.DYNAMIC:
        if data.merchant_info is None and not has_url:
            raise QRValidationError(
                "Une URL dynamique ou les informations du marchand sont "
                "obligatoires pour un QR dynamique"
            )
    elif data.merchant_info is None:
        label = "du beneficiaire" if data.type is QRType.P2P else "du marchand"
        raise QRValidationError(
            f"Les informations {label} sont obligatoires pour un QR "
            f"{data.type.value.lower()}",
            field="merchant_info",
        )

    if data.merchant_info is not None:
        validate_merchant_info(
            data.merchant_info, require_name=data.type is not QRType.P2P
        )

    if has_url:
        _require_latin1(data.dynamic_url or "", "dynamic_url")

    if data.amount is not None:
        _validate_amount(data.amount)

    _validate_reference(data.transaction_id, "transaction_id", "L'ID de transaction")
    _validate_reference(data.bill_reference, "bill_reference", "La reference de facture")
    _validate_reference(data.subscription_id, "subscription_id", "L'ID d'abonnement")

    _validate_additional_data(data.additional_data or {})
