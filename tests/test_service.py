"""Tests de la facade UemoaQRService."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

import corpus
from uemoa_qrcode import UemoaQRService
from uemoa_qrcode.config import UemoaQRConfig
from uemoa_qrcode.exceptions import QRParsingError, QRValidationError
from uemoa_qrcode.models import MerchantInfo, QRPaymentData, QRType

service = UemoaQRService()


def merchant(**overrides: Any) -> MerchantInfo:
    base = {
        "alias": "test-123",
        "name": "TEST SHOP",
        "city": "Abidjan",
        "country_code": "CI",
    }
    base.update(overrides)
    return MerchantInfo(**base)  # type: ignore[arg-type]


# --- Generation ------------------------------------------------------------


@pytest.mark.parametrize("vector", corpus.COMPLIANT, ids=corpus.ids(corpus.COMPLIANT))
def test_service_matches_corpus(vector: dict[str, Any]) -> None:
    """La facade doit produire exactement ce que produisent les generateurs."""
    assert service.generate_qr_data(corpus.to_payment_data(vector)) == vector["qr"]


def test_none_data_is_rejected() -> None:
    with pytest.raises(QRValidationError):
        service.generate_qr_data(None)  # type: ignore[arg-type]


def test_unsupported_type_is_rejected() -> None:
    data = QRPaymentData(merchant_info=merchant())
    data.type = "AUTRE"  # type: ignore[assignment]
    with pytest.raises(QRValidationError, match="Type"):
        service.generate_qr_data(data)


# --- Forcage du type sans effet de bord ------------------------------------


@pytest.mark.parametrize(
    ("method", "expected_initiation"),
    [("generate_static_qr", "010211"), ("generate_dynamic_qr", "010212")],
)
def test_type_forcing_methods(method: str, expected_initiation: str) -> None:
    data = QRPaymentData(merchant_info=merchant(), amount=1000)
    assert expected_initiation in getattr(service, method)(data)


def test_type_forcing_does_not_mutate_caller_data() -> None:
    """Le core Java appelait data.setType() : l'objet de l'appelant changeait.

    Un meme objet reutilise pour deux appels aurait garde le type du premier.
    """
    data = QRPaymentData(type=QRType.STATIC, merchant_info=merchant(), amount=1000)

    service.generate_dynamic_qr(data)
    assert data.type is QRType.STATIC

    service.generate_p2p_qr(data)
    assert data.type is QRType.STATIC

    assert service.generate_qr_data(data) == service.generate_static_qr(data)


def test_p2p_forcing_produces_channel_731() -> None:
    qr = service.generate_p2p_qr(QRPaymentData(merchant_info=merchant()))
    assert "1103731" in qr


# --- Lecture ---------------------------------------------------------------


def test_parse_qr_code() -> None:
    parsed = service.parse_qr_code(corpus.by_name("static-with-amount")["qr"])
    assert parsed.amount == Decimal(5000)


def test_parse_propagates_errors() -> None:
    with pytest.raises(QRParsingError):
        service.parse_qr_code("nimporte quoi")


@pytest.mark.parametrize("vector", corpus.LATIN1, ids=corpus.ids(corpus.LATIN1))
def test_validate_accepts_corpus(vector: dict[str, Any]) -> None:
    assert service.validate_qr_code(vector["qr"]) is True


@pytest.mark.parametrize("value", ["", "abc", "000201630400000"])
def test_validate_rejects_garbage(value: str) -> None:
    assert service.validate_qr_code(value) is False


def test_validate_never_raises() -> None:
    """Le predicat doit absorber toutes les erreurs du SDK."""
    assert service.validate_qr_code(None) is False  # type: ignore[arg-type]


# --- Details ---------------------------------------------------------------


def test_details_of_valid_qr() -> None:
    details = service.get_qr_code_details(
        corpus.by_name("static-full-additional-data")["qr"]
    )

    assert details["valid"] is True
    assert details["type"] == "STATIC"
    assert details["amount"] == "3500"
    assert details["transactionId"] == "TX-000123"
    assert details["billReference"] == "FACT-2026-777"
    assert details["subscriptionId"] == "SUB-42"
    assert details["merchant"]["name"] == "PHARMACIE PLATEAU"
    assert details["channel"] == {"code": 131, "description": "QR statique sur facture"}


def test_details_of_invalid_qr_do_not_raise() -> None:
    details = service.get_qr_code_details("chaine invalide")

    assert details["valid"] is False
    assert "error" in details


def test_details_amount_is_a_string() -> None:
    """Un Decimal ne passe pas tel quel dans une reponse JSON."""
    details = service.get_qr_code_details(corpus.by_name("static-with-amount")["qr"])
    assert isinstance(details["amount"], str)


def test_details_omit_absent_fields() -> None:
    details = service.get_qr_code_details(corpus.by_name("static-minimal")["qr"])

    assert "amount" not in details
    assert "transactionId" not in details
    assert "channel" not in details


# --- Image -----------------------------------------------------------------


def test_image_accepts_payment_data() -> None:
    pytest.importorskip("qrcode")
    rendered = service.generate_qr_image_bytes(
        QRPaymentData(merchant_info=merchant(), amount=1000)
    )
    assert rendered.startswith(b"\x89PNG\r\n\x1a\n")


def test_image_accepts_raw_string() -> None:
    """Passer les donnees ou la chaine deja generee doit donner la meme image."""
    pytest.importorskip("qrcode")
    vector = corpus.by_name("static-minimal")

    from_data = service.generate_qr_image_bytes(corpus.to_payment_data(vector))
    from_string = service.generate_qr_image_bytes(vector["qr"])

    assert from_data == from_string


def test_image_base64() -> None:
    pytest.importorskip("qrcode")
    import base64

    encoded = service.generate_qr_image(QRPaymentData(merchant_info=merchant()))
    assert base64.b64decode(encoded).startswith(b"\x89PNG\r\n\x1a\n")


def test_save_image(tmp_path: Any) -> None:
    pytest.importorskip("qrcode")
    destination = service.save_qr_image(
        QRPaymentData(merchant_info=merchant()), tmp_path / "qr.png"
    )
    assert destination.exists()


# --- Configuration ---------------------------------------------------------


def test_config_is_propagated_to_all_components() -> None:
    custom = UemoaQRConfig(bceao_prefix="int.test.pi", validate_crc=False)
    configured = UemoaQRService(custom)

    qr = configured.generate_qr_data(QRPaymentData(merchant_info=merchant()))
    assert "int.test.pi" in qr

    # validate_crc desactive : un CRC faux ne bloque plus la lecture
    assert configured.validate_qr_code(qr[:-4] + "0000") is True
    assert service.validate_qr_code(qr[:-4] + "0000") is False


def test_service_is_stateless_across_calls() -> None:
    data = QRPaymentData(merchant_info=merchant(), amount=1000)
    assert service.generate_qr_data(data) == service.generate_qr_data(data)
