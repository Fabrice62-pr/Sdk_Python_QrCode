"""Tests des modeles de donnees."""

from __future__ import annotations

from decimal import Decimal

import pytest

from uemoa_qrcode.exceptions import QRValidationError
from uemoa_qrcode.models import (
    EMVField,
    MerchantChannel,
    MerchantInfo,
    QRPaymentData,
    QRType,
)


def test_default_type_is_static() -> None:
    """Le defaut manquait cote Java : @Builder ignorait l'initialisation."""
    assert QRPaymentData().type is QRType.STATIC


@pytest.mark.parametrize(
    ("qr_type", "expected"),
    [(QRType.STATIC, "11"), (QRType.DYNAMIC, "12"), (QRType.P2P, "11")],
)
def test_point_of_initiation_method(qr_type: QRType, expected: str) -> None:
    assert QRPaymentData(type=qr_type).point_of_initiation_method == expected


@pytest.mark.parametrize(
    ("code", "channel"),
    [
        (100, MerchantChannel.STATIC_ONSITE),
        (131, MerchantChannel.STATIC_INVOICE),
        (500, MerchantChannel.DYNAMIC_ONSITE),
        (731, MerchantChannel.P2P_STATIC),
    ],
)
def test_merchant_channel_from_code(code: int, channel: MerchantChannel) -> None:
    assert MerchantChannel.from_code(code) is channel


def test_merchant_channel_unknown_code_returns_none() -> None:
    """Un canal inconnu ne doit pas empecher de lire un QR."""
    assert MerchantChannel.from_code(999) is None


def test_merchant_channel_exposes_description() -> None:
    assert MerchantChannel.P2P_STATIC.code == 731
    assert MerchantChannel.P2P_STATIC.description == "QR statique pour particulier"


# --- Montant ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [(5000, Decimal(5000)), ("5000", Decimal(5000)), (Decimal(5000), Decimal(5000))],
)
def test_amount_is_coerced_to_decimal(value: object, expected: Decimal) -> None:
    data = QRPaymentData(amount=value)  # type: ignore[arg-type]
    assert data.amount == expected
    assert isinstance(data.amount, Decimal)


def test_amount_preserves_scale() -> None:
    """L'echelle est conservee : '5000.50' ne doit pas devenir '5000.5'."""
    assert str(QRPaymentData(amount="5000.50").amount) == "5000.50"


@pytest.mark.parametrize("value", [5000.0, 5000.5, True])
def test_amount_rejects_float_and_bool(value: object) -> None:
    """Un flottant binaire n'a pas sa place dans une chaine de paiement."""
    with pytest.raises(TypeError):
        QRPaymentData(amount=value)  # type: ignore[arg-type]


def test_amount_rejects_unparseable_string() -> None:
    with pytest.raises(QRValidationError):
        QRPaymentData(amount="cinq mille")


def test_amount_none_stays_none() -> None:
    assert QRPaymentData().amount is None


# --- Champs invalides tolerés a la construction ----------------------------


def test_models_accept_invalid_data_at_construction() -> None:
    """La validation metier appartient au validateur, pas au constructeur.

    Le parser doit pouvoir representer un QR lu sur le terrain meme s'il ne
    respecte pas les regles BCEAO.
    """
    data = QRPaymentData(
        merchant_info=MerchantInfo(alias="", name="X" * 80, city="", country_code="ZZ"),
        transaction_id="id avec espaces",
    )
    assert data.merchant_info is not None
    assert data.merchant_info.country_code == "ZZ"


# --- EMVField --------------------------------------------------------------


def test_emv_field_sub_fields_are_independent() -> None:
    """Piege classique du mutable par defaut : chaque instance a sa liste."""
    first, second = EMVField("62", "x"), EMVField("62", "y")
    first.add_sub_field(EMVField("01", "TX"))

    assert len(first.sub_fields) == 1
    assert second.sub_fields == []


def test_find_sub_field_by_id() -> None:
    field = EMVField("62", "x", [EMVField("01", "TX"), EMVField("11", "500")])

    found = field.find_sub_field_by_id("11")
    assert found is not None and found.value == "500"
    assert field.find_sub_field_by_id("99") is None
