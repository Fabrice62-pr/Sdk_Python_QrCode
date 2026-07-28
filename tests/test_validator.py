"""Tests des regles de validation BCEAO / EMVCo."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

import corpus
from uemoa_qrcode import validator
from uemoa_qrcode.exceptions import QRValidationError
from uemoa_qrcode.models import MerchantInfo, QRPaymentData, QRType


def merchant(**overrides: Any) -> MerchantInfo:
    base = {
        "alias": "test-123",
        "name": "TEST SHOP",
        "city": "Abidjan",
        "country_code": "CI",
    }
    base.update(overrides)
    return MerchantInfo(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize("vector", corpus.COMPLIANT, ids=corpus.ids(corpus.COMPLIANT))
def test_corpus_entries_are_valid(vector: dict[str, Any]) -> None:
    validator.validate(corpus.to_payment_data(vector))


# --- Presence des informations ---------------------------------------------


def test_static_requires_merchant_info() -> None:
    with pytest.raises(QRValidationError, match="marchand"):
        validator.validate(QRPaymentData(type=QRType.STATIC))


def test_p2p_requires_beneficiary() -> None:
    with pytest.raises(QRValidationError, match="beneficiaire"):
        validator.validate(QRPaymentData(type=QRType.P2P))


def test_dynamic_accepts_url_without_merchant_info() -> None:
    validator.validate(
        QRPaymentData(type=QRType.DYNAMIC, dynamic_url="pi.psp-ci.com/t/1")
    )


def test_dynamic_requires_url_or_merchant_info() -> None:
    with pytest.raises(QRValidationError):
        validator.validate(QRPaymentData(type=QRType.DYNAMIC))


# --- Marchand --------------------------------------------------------------


@pytest.mark.parametrize("alias", ["", "   ", None])
def test_alias_is_mandatory(alias: str | None) -> None:
    with pytest.raises(QRValidationError, match="alias"):
        validator.validate(QRPaymentData(merchant_info=merchant(alias=alias)))


@pytest.mark.parametrize("name", ["", "   ", None])
def test_name_is_mandatory_for_merchants(name: str | None) -> None:
    with pytest.raises(QRValidationError, match="nom"):
        validator.validate(QRPaymentData(merchant_info=merchant(name=name)))


def test_name_is_optional_for_p2p() -> None:
    """Un beneficiaire peut rester anonyme : le generateur masque en XXX."""
    validator.validate(
        QRPaymentData(type=QRType.P2P, merchant_info=merchant(name=""))
    )


def test_p2p_still_checks_name_length_when_provided() -> None:
    with pytest.raises(QRValidationError, match="25"):
        validator.validate(
            QRPaymentData(type=QRType.P2P, merchant_info=merchant(name="N" * 26))
        )


def test_name_max_25_characters() -> None:
    validator.validate(QRPaymentData(merchant_info=merchant(name="N" * 25)))
    with pytest.raises(QRValidationError, match="25"):
        validator.validate(QRPaymentData(merchant_info=merchant(name="N" * 26)))


def test_city_max_15_characters() -> None:
    validator.validate(QRPaymentData(merchant_info=merchant(city="C" * 15)))
    with pytest.raises(QRValidationError, match="15"):
        validator.validate(QRPaymentData(merchant_info=merchant(city="C" * 16)))


@pytest.mark.parametrize("country", sorted(validator.UEMOA_COUNTRY_CODES))
def test_all_uemoa_countries_are_accepted(country: str) -> None:
    validator.validate(QRPaymentData(merchant_info=merchant(country_code=country)))


@pytest.mark.parametrize("country", ["FR", "US", "ci", "CIV", "C"])
def test_non_uemoa_country_is_rejected(country: str) -> None:
    with pytest.raises(QRValidationError, match="pays"):
        validator.validate(QRPaymentData(merchant_info=merchant(country_code=country)))


def test_non_latin1_field_is_rejected_with_field_name() -> None:
    with pytest.raises(QRValidationError) as excinfo:
        validator.validate(QRPaymentData(merchant_info=merchant(name="БОУТИК")))

    assert excinfo.value.field == "merchant_info.name"


# --- Montant ---------------------------------------------------------------


@pytest.mark.parametrize("amount", [0, -1, "-5000"])
def test_amount_must_be_positive(amount: object) -> None:
    with pytest.raises(QRValidationError, match="superieur a 0"):
        validator.validate(
            QRPaymentData(merchant_info=merchant(), amount=amount)  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("amount", ["5000.50", "0.01", "1000.001"])
def test_amount_rejects_decimals(amount: str) -> None:
    """Le XOF n'a pas de sous-unite : refuser plutot qu'arrondir en silence."""
    with pytest.raises(QRValidationError, match="sous-unite"):
        validator.validate(QRPaymentData(merchant_info=merchant(), amount=amount))


@pytest.mark.parametrize("amount", ["5000", "5000.00", "5E+3", 1])
def test_amount_accepts_integral_values(amount: object) -> None:
    """``5000.00`` vaut un entier : l'echelle n'est pas une decimale reelle."""
    validator.validate(
        QRPaymentData(merchant_info=merchant(), amount=amount)  # type: ignore[arg-type]
    )


def test_amount_is_optional() -> None:
    validator.validate(QRPaymentData(merchant_info=merchant(), amount=None))


# --- References ------------------------------------------------------------


@pytest.mark.parametrize(
    "value", ["TX-2026-0001", "abc", "A" * 25, "123", "a-b-c"]
)
def test_valid_references(value: str) -> None:
    validator.validate(QRPaymentData(merchant_info=merchant(), transaction_id=value))


@pytest.mark.parametrize(
    "value", ["", "A" * 26, "TX 001", "TX_001", "TX/001", "TX#1", "CAFÉ"]
)
def test_invalid_references(value: str) -> None:
    with pytest.raises(QRValidationError):
        validator.validate(
            QRPaymentData(merchant_info=merchant(), transaction_id=value)
        )


def test_references_are_optional() -> None:
    validator.validate(
        QRPaymentData(
            merchant_info=merchant(),
            transaction_id=None,
            bill_reference=None,
            subscription_id=None,
        )
    )


@pytest.mark.parametrize(
    "field", ["transaction_id", "bill_reference", "subscription_id"]
)
def test_all_reference_fields_are_checked(field: str) -> None:
    with pytest.raises(QRValidationError) as excinfo:
        validator.validate(
            QRPaymentData(merchant_info=merchant(), **{field: "invalide!"})
        )
    assert excinfo.value.field == field


# --- Donnees additionnelles ------------------------------------------------


@pytest.mark.parametrize("key", ["1", "123", "AB", "0a"])
def test_additional_data_keys_must_be_two_digits(key: str) -> None:
    with pytest.raises(QRValidationError, match="deux chiffres"):
        validator.validate(
            QRPaymentData(merchant_info=merchant(), additional_data={key: "valeur"})
        )


def test_additional_data_accepts_two_digit_keys() -> None:
    validator.validate(
        QRPaymentData(merchant_info=merchant(), additional_data={"07": "valeur"})
    )


# --- Divers ----------------------------------------------------------------


def test_none_data_is_rejected() -> None:
    with pytest.raises(QRValidationError):
        validator.validate(None)  # type: ignore[arg-type]


def test_invalid_type_is_rejected() -> None:
    data = QRPaymentData(merchant_info=merchant())
    data.type = "STATIC"  # type: ignore[assignment]
    with pytest.raises(QRValidationError, match="Type"):
        validator.validate(data)


def test_error_carries_field_name() -> None:
    with pytest.raises(QRValidationError) as excinfo:
        validator.validate(QRPaymentData(merchant_info=merchant(city="")))

    assert excinfo.value.field == "merchant_info.city"
    assert "merchant_info.city" in str(excinfo.value)


def test_decimal_amount_comparison_is_exact() -> None:
    """Garde-fou : la regle doit s'appuyer sur Decimal, pas sur un float."""
    with pytest.raises(QRValidationError):
        validator.validate(
            QRPaymentData(merchant_info=merchant(), amount=Decimal("0.1"))
        )
