"""Conformite des generateurs au corpus de reference Java."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

import corpus
from uemoa_qrcode import emv
from uemoa_qrcode.config import UemoaQRConfig
from uemoa_qrcode.exceptions import QRValidationError
from uemoa_qrcode.generators import (
    DynamicQRGenerator,
    P2PQRGenerator,
    StaticQRGenerator,
)
from uemoa_qrcode.models import (
    MerchantChannel,
    MerchantInfo,
    QRPaymentData,
    QRType,
)

GENERATORS = {
    QRType.STATIC: StaticQRGenerator(),
    QRType.DYNAMIC: DynamicQRGenerator(),
    QRType.P2P: P2PQRGenerator(),
}


def generate(data: QRPaymentData) -> str:
    return GENERATORS[data.type].generate(data)


def merchant(**overrides: Any) -> MerchantInfo:
    base = {
        "alias": "test-123",
        "name": "TEST SHOP",
        "city": "Abidjan",
        "country_code": "CI",
    }
    base.update(overrides)
    return MerchantInfo(**base)  # type: ignore[arg-type]


# --- Conformite au corpus --------------------------------------------------


@pytest.mark.parametrize("vector", corpus.COMPLIANT, ids=corpus.ids(corpus.COMPLIANT))
def test_generation_matches_java(vector: dict[str, Any]) -> None:
    """Le test central du portage : meme entree, meme chaine EMVCo.

    Une seule difference d'un caractere fait diverger le CRC et casse
    l'interoperabilite avec le SDK Java et le portage JavaScript.
    """
    assert generate(corpus.to_payment_data(vector)) == vector["qr"]


@pytest.mark.parametrize("vector", corpus.DIVERGENT, ids=corpus.ids(corpus.DIVERGENT))
def test_divergent_vectors_are_rejected(vector: dict[str, Any]) -> None:
    """Les vecteurs non conformes du Java doivent etre refuses, pas reproduits."""
    with pytest.raises(QRValidationError):
        generate(corpus.to_payment_data(vector))


# --- Structure de la sortie ------------------------------------------------


def test_static_qr_structure() -> None:
    qr = generate(QRPaymentData(merchant_info=merchant()))

    assert qr.startswith("000201")  # tag 00, payload format
    assert "010211" in qr  # tag 01, initiation statique
    assert "52040000" in qr  # tag 52, MCC
    assert "5303952" in qr  # tag 53, XOF
    assert "5802CI" in qr  # tag 58, pays
    assert qr[-8:-4] == "6304"  # tag 63 terminal


def test_dynamic_qr_uses_initiation_12() -> None:
    qr = generate(QRPaymentData(type=QRType.DYNAMIC, merchant_info=merchant()))
    assert "010212" in qr


def test_dynamic_qr_injects_default_channel() -> None:
    qr = generate(QRPaymentData(type=QRType.DYNAMIC, merchant_info=merchant()))
    tag62 = emv.fields_to_map(emv.parse_all_fields(qr))["62"]
    assert emv.fields_to_map(emv.parse_sub_fields(tag62))["11"] == "500"


def test_dynamic_url_takes_precedence_over_alias() -> None:
    """Avec une URL et un alias, l'URL gagne : c'est elle qui porte la session."""
    qr = generate(
        QRPaymentData(
            type=QRType.DYNAMIC,
            merchant_info=merchant(),
            dynamic_url="pi.psp-ci.com/t/abc",
            amount=1000,
        )
    )
    tag36 = emv.fields_to_map(emv.parse_all_fields(qr))["36"]
    sub = emv.fields_to_map(emv.parse_sub_fields(tag36))

    assert sub["02"] == "pi.psp-ci.com/t/abc"
    assert "01" not in sub


def test_p2p_forces_channel_731() -> None:
    """Le canal P2P est impose meme si l'appelant en fournit un autre."""
    qr = generate(
        QRPaymentData(
            type=QRType.P2P,
            merchant_info=merchant(),
            merchant_channel=MerchantChannel.DYNAMIC_ONSITE,
        )
    )
    tag62 = emv.fields_to_map(emv.parse_all_fields(qr))["62"]
    assert emv.fields_to_map(emv.parse_sub_fields(tag62))["11"] == "731"


@pytest.mark.parametrize("name", ["", None, "xxx", "XXX"])
def test_p2p_masks_missing_name(name: str | None) -> None:
    qr = generate(
        QRPaymentData(type=QRType.P2P, merchant_info=merchant(name=name))
    )
    assert "5903XXX" in qr


def test_p2p_ignores_bill_and_subscription() -> None:
    """Ces champs n'ont pas de sens pour un transfert entre particuliers."""
    qr = generate(
        QRPaymentData(
            type=QRType.P2P,
            merchant_info=merchant(),
            bill_reference="FACT-1",
            subscription_id="SUB-1",
        )
    )
    tag62 = emv.fields_to_map(emv.parse_all_fields(qr))["62"]
    sub = emv.fields_to_map(emv.parse_sub_fields(tag62))

    assert "02" not in sub
    assert "03" not in sub


# --- Montant ---------------------------------------------------------------


def test_amount_is_omitted_when_absent() -> None:
    qr = generate(QRPaymentData(merchant_info=merchant()))
    assert "54" not in emv.fields_to_map(emv.parse_all_fields(qr))


def test_amount_avoids_scientific_notation() -> None:
    """``Decimal('5E+3')`` doit sortir ``5000``, comme ``toPlainString()``."""
    qr = generate(QRPaymentData(merchant_info=merchant(), amount=Decimal("5E+3")))
    assert "54045000" in qr


# --- Donnees additionnelles ------------------------------------------------


def test_named_fields_win_over_additional_data() -> None:
    """Une cle personnalisee ne doit pas ecraser un champ nomme."""
    qr = generate(
        QRPaymentData(
            merchant_info=merchant(),
            transaction_id="TX-VRAI",
            additional_data={"01": "TX-PIRATE"},
        )
    )
    tag62 = emv.fields_to_map(emv.parse_all_fields(qr))["62"]
    assert emv.fields_to_map(emv.parse_sub_fields(tag62))["01"] == "TX-VRAI"


def test_additional_data_is_sorted_by_id() -> None:
    qr = generate(
        QRPaymentData(
            merchant_info=merchant(),
            transaction_id="TX-1",
            merchant_channel=MerchantChannel.STATIC_ONSITE,
            additional_data={"09": "Z", "04": "A"},
        )
    )
    tag62 = emv.fields_to_map(emv.parse_all_fields(qr))["62"]
    assert [f.id for f in emv.parse_sub_fields(tag62)] == ["01", "04", "09", "11"]


def test_tag_62_absent_when_no_additional_data() -> None:
    qr = generate(QRPaymentData(merchant_info=merchant()))
    assert "62" not in emv.fields_to_map(emv.parse_all_fields(qr))


# --- Etat et configuration -------------------------------------------------


def test_generator_is_stateless() -> None:
    """Le core Java gardait les champs en attribut d'instance sur un singleton
    Spring : deux generations concurrentes se corrompaient. Ici, deux appels
    entrelaces doivent rester independants."""
    generator = StaticQRGenerator()

    first = generator.generate(QRPaymentData(merchant_info=merchant(), amount=1000))
    second = generator.generate(QRPaymentData(merchant_info=merchant(alias="autre")))
    first_again = generator.generate(
        QRPaymentData(merchant_info=merchant(), amount=1000)
    )

    assert first == first_again
    assert first != second


def test_custom_config_changes_output() -> None:
    config = UemoaQRConfig(bceao_prefix="int.test.pi", merchant_category_code="5411")
    qr = StaticQRGenerator(config).generate(QRPaymentData(merchant_info=merchant()))

    assert "int.test.pi" in qr
    assert "52045411" in qr
