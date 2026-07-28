"""Tests du calcul CRC16-CCITT."""

from __future__ import annotations

from typing import Any

import pytest

import corpus
from uemoa_qrcode import crc
from uemoa_qrcode.exceptions import QRValidationError


def test_reference_vector_ccitt_false() -> None:
    """Vecteur canonique CRC-16/CCITT-FALSE, independant du core Java.

    Prouve que l'algorithme lui-meme est correct : si ce test passe et que le
    corpus echoue, le probleme est dans l'encodage, pas dans le polynome.
    """
    assert crc.calculate("123456789") == "29B1"


@pytest.mark.parametrize("vector", corpus.LATIN1, ids=corpus.ids(corpus.LATIN1))
def test_crc_matches_java(vector: dict[str, Any]) -> None:
    """Le CRC recalcule doit etre identique a celui produit par le Java."""
    qr = vector["qr"]
    assert crc.calculate(qr[:-4]) == vector["crc"]


@pytest.mark.parametrize("vector", corpus.LATIN1, ids=corpus.ids(corpus.LATIN1))
def test_validate_accepts_corpus(vector: dict[str, Any]) -> None:
    assert crc.validate(vector["qr"]) is True


def test_accented_payload_uses_latin1_bytes() -> None:
    """Le CRC doit couvrir 15 octets Latin-1, pas 16 octets UTF-8.

    C'est le cas qui distingue le portage correct du bug d'origine : en UTF-8,
    le 'E accent aigu' compte deux octets et le CRC diverge.
    """
    vector = corpus.by_name("static-accented-name")
    payload = vector["qr"][:-4]

    assert "CAFÉ DE LA PAIX" in payload
    assert crc.calculate(payload) == vector["crc"]
    assert crc.calculate(payload) != _crc_utf8(payload)


def _crc_utf8(data: str) -> str:
    """Reimplemente le calcul en UTF-8, pour prouver que les deux different."""
    value = crc.INITIAL_VALUE
    for byte in data.encode("utf-8"):
        value ^= byte << 8
        for _ in range(8):
            value = ((value << 1) ^ crc.POLYNOMIAL) & 0xFFFF if value & 0x8000 else (value << 1) & 0xFFFF
    return f"{value:04X}"


def test_non_latin1_payload_is_rejected() -> None:
    """Le Java remplace le caractere par '?' ; le portage refuse."""
    vector = corpus.by_name("static-non-latin1-name")

    with pytest.raises(QRValidationError, match="Latin-1"):
        crc.calculate(vector["qr"][:-4])


def test_validate_returns_false_on_non_latin1() -> None:
    """``validate`` reste un predicat : il ne propage pas l'erreur."""
    vector = corpus.by_name("static-non-latin1-name")
    assert crc.validate(vector["qr"]) is False


def test_crc_is_four_uppercase_hex_digits() -> None:
    value = crc.calculate("00020101021138")
    assert len(value) == 4
    assert all(char in "0123456789ABCDEF" for char in value)


def test_round_trip_validate() -> None:
    payload = "000201010211" + "6304"
    assert crc.validate(payload + crc.calculate(payload)) is True


def test_validate_is_case_insensitive() -> None:
    payload = "000201010211" + "6304"
    assert crc.validate(payload + crc.calculate(payload).lower()) is True


def test_validate_detects_tampering() -> None:
    assert crc.validate("000201010211" + "6304" + "XXXX") is False


@pytest.mark.parametrize("value", ["", None])
def test_calculate_rejects_empty(value: str | None) -> None:
    with pytest.raises(QRValidationError):
        crc.calculate(value)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", ["", None, "0002", "0002010"])
def test_validate_rejects_too_short(value: str | None) -> None:
    assert crc.validate(value) is False
