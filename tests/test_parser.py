"""Tests de la lecture des QR codes."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

import corpus
from uemoa_qrcode import crc
from uemoa_qrcode.config import UemoaQRConfig
from uemoa_qrcode.exceptions import QRParsingError
from uemoa_qrcode.models import MerchantChannel, QRType
from uemoa_qrcode.parser import QRParser

parser = QRParser()


def with_crc(payload: str) -> str:
    """Complete une charge utile avec son tag 63 et son CRC."""
    full = payload + "6304"
    return full + crc.calculate(full)


# --- Lecture du corpus -----------------------------------------------------


@pytest.mark.parametrize("vector", corpus.LATIN1, ids=corpus.ids(corpus.LATIN1))
def test_every_corpus_vector_is_readable(vector: dict[str, Any]) -> None:
    assert parser.parse(vector["qr"]) is not None


@pytest.mark.parametrize("vector", corpus.COMPLIANT, ids=corpus.ids(corpus.COMPLIANT))
def test_round_trip_preserves_payment_data(vector: dict[str, Any]) -> None:
    """Generer puis relire doit redonner les donnees d'origine.

    Les champs non transportes par le format (l'URL sans prefixe ``pi.``) sont
    exclus : le vecteur ``dynamic-url-without-pi-prefix`` documente cette
    asymetrie heritee du core Java.
    """
    original = corpus.to_payment_data(vector)
    parsed = parser.parse(vector["qr"])

    assert parsed.amount == original.amount
    assert parsed.transaction_id == original.transaction_id
    if original.merchant_info is not None:
        assert parsed.merchant_info is not None
        assert parsed.merchant_info.alias == original.merchant_info.alias
        assert parsed.merchant_info.country_code == original.merchant_info.country_code


def test_static_qr_is_detected() -> None:
    parsed = parser.parse(corpus.by_name("static-with-amount")["qr"])

    assert parsed.type is QRType.STATIC
    assert parsed.amount == Decimal(5000)
    assert parsed.merchant_info is not None
    assert parsed.merchant_info.name == "RESTO TEST"
    assert parsed.merchant_info.city == "Yamoussoukro"


def test_dynamic_qr_is_detected() -> None:
    parsed = parser.parse(corpus.by_name("dynamic-with-alias")["qr"])

    assert parsed.type is QRType.DYNAMIC
    assert parsed.merchant_channel is MerchantChannel.DYNAMIC_ONSITE
    assert parsed.transaction_id == "TX-DYN-9981"


def test_p2p_is_detected_from_channel() -> None:
    """Le type P2P ne se lit pas dans le tag 01, mais dans le canal 731."""
    parsed = parser.parse(corpus.by_name("p2p-named")["qr"])

    assert parsed.type is QRType.P2P
    assert parsed.merchant_channel is MerchantChannel.P2P_STATIC


def test_dynamic_url_is_recovered() -> None:
    parsed = parser.parse(corpus.by_name("dynamic-with-url")["qr"])
    assert parsed.dynamic_url == "pi.psp-ci.com/t/9f3a2b"


def test_url_without_pi_prefix_is_not_recovered() -> None:
    """Asymetrie heritee du core Java, documentee par le corpus."""
    parsed = parser.parse(corpus.by_name("dynamic-url-without-pi-prefix")["qr"])

    assert parsed.dynamic_url is None
    assert parsed.merchant_info is not None
    assert parsed.merchant_info.alias == "https://psp-ci.com/t/9f3a2b"


def test_all_additional_subfields_are_extracted() -> None:
    parsed = parser.parse(corpus.by_name("static-full-additional-data")["qr"])

    assert parsed.transaction_id == "TX-000123"
    assert parsed.bill_reference == "FACT-2026-777"
    assert parsed.subscription_id == "SUB-42"
    assert parsed.merchant_channel is MerchantChannel.STATIC_INVOICE


def test_custom_additional_data_is_preserved() -> None:
    parsed = parser.parse(corpus.by_name("static-custom-additional-keys")["qr"])
    assert parsed.additional_data == {"05": "VALEUR-05", "07": "VALEUR-07"}


# --- Verification du CRC ---------------------------------------------------


def test_tampered_crc_is_rejected() -> None:
    qr = corpus.by_name("static-minimal")["qr"]
    with pytest.raises(QRParsingError, match="CRC invalide"):
        parser.parse(qr[:-4] + "0000")


def test_tampered_payload_is_rejected() -> None:
    """Modifier le montant sans recalculer le CRC doit etre detecte."""
    qr = corpus.by_name("static-with-amount")["qr"]
    with pytest.raises(QRParsingError, match="CRC invalide"):
        parser.parse(qr.replace("54045000", "54049999"))


def test_missing_crc_field_is_rejected() -> None:
    """Le durcissement : le Java sautait silencieusement la verification."""
    with pytest.raises(QRParsingError, match="tag 63"):
        parser.parse("00020101021152040000530395258021CI")


def test_crc_field_not_in_terminal_position_is_rejected() -> None:
    """Un '6304' present ailleurs ne doit pas etre pris pour le champ CRC."""
    qr = with_crc("000201010211") + "5802CI"
    with pytest.raises(QRParsingError, match="tag 63"):
        parser.parse(qr)


def test_crc_check_can_be_disabled() -> None:
    lenient = QRParser(UemoaQRConfig(validate_crc=False))
    qr = corpus.by_name("static-minimal")["qr"]

    assert lenient.parse(qr[:-4] + "0000") is not None


@pytest.mark.parametrize("value", ["", None])
def test_empty_input_is_rejected(value: str | None) -> None:
    with pytest.raises(QRParsingError, match="vides"):
        parser.parse(value)  # type: ignore[arg-type]


# --- Tolerance aux QR imparfaits -------------------------------------------


def test_unreadable_amount_does_not_break_parsing() -> None:
    """Comme le core Java : un montant illisible est ignore, pas fatal."""
    parsed = parser.parse(with_crc("000201010211" + "5404ABCD" + "5802CI"))
    assert parsed.amount is None


def test_unknown_channel_is_ignored() -> None:
    parsed = parser.parse(with_crc("000201010211" + "62071103999"))
    assert parsed.merchant_channel is None


def test_qr_without_merchant_account_yields_no_merchant_info() -> None:
    parsed = parser.parse(with_crc("000201010211" + "5802CI"))
    assert parsed.merchant_info is None
