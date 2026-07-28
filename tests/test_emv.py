"""Tests du formatage et de la lecture TLV."""

from __future__ import annotations

from typing import Any

import pytest

import corpus
from uemoa_qrcode import crc, emv
from uemoa_qrcode.exceptions import QRValidationError

# --- Formatage -------------------------------------------------------------


@pytest.mark.parametrize(
    ("field_id", "value", "expected"),
    [
        ("00", "01", "000201"),
        ("52", "0000", "52040000"),
        ("53", "952", "5303952"),
        ("58", "CI", "5802CI"),
        ("54", "5000", "54045000"),
    ],
)
def test_format_field(field_id: str, value: str, expected: str) -> None:
    """Memes assertions que ``EMVFormatterTest`` cote Java."""
    assert emv.format_field(field_id, value) == expected


@pytest.mark.parametrize("value", ["", None])
def test_format_field_omits_empty_values(value: str | None) -> None:
    """Un champ vide disparait du QR au lieu d'emettre une longueur 00."""
    assert emv.format_field("59", value) == ""


@pytest.mark.parametrize("field_id", ["", "0", "003", "abc"])
def test_format_field_rejects_bad_id(field_id: str) -> None:
    with pytest.raises(QRValidationError):
        emv.format_field(field_id, "valeur")


def test_format_field_rejects_oversized_value() -> None:
    with pytest.raises(QRValidationError, match="99"):
        emv.format_field("59", "A" * 100)


def test_format_field_accepts_exactly_99_bytes() -> None:
    assert emv.format_field("59", "A" * 99).startswith("5999")


def test_format_field_counts_bytes_not_characters() -> None:
    """'CAFÉ' fait 4 octets en Latin-1 : la longueur annoncee doit etre 04."""
    assert emv.format_field("59", "CAFÉ") == "5904CAFÉ"


def test_format_field_rejects_non_latin1() -> None:
    with pytest.raises(QRValidationError, match="Latin-1"):
        emv.format_field("59", "БОУТИК")


def test_oversized_check_uses_byte_length() -> None:
    """99 caracteres accentues restent 99 octets en Latin-1, donc acceptes."""
    assert emv.format_field("59", "É" * 99).startswith("5999")


# --- Lecture ---------------------------------------------------------------


def test_parse_field() -> None:
    field = emv.parse_field("5303952", 0)
    assert field is not None
    assert (field.id, field.value) == ("53", "952")


@pytest.mark.parametrize("offset", [-1, 4, 100])
def test_parse_field_out_of_bounds(offset: int) -> None:
    assert emv.parse_field("5303952", offset) is None


@pytest.mark.parametrize("raw", ["53XX952", "53+5952", "53 3952"])
def test_parse_field_rejects_non_numeric_length(raw: str) -> None:
    """La longueur est strictement deux chiffres ASCII.

    Le Java acceptait '+5' via Integer.parseInt et Python accepterait ' 3' :
    deux tolerances qui feraient diverger les portages sur une entree malformee.
    """
    assert emv.parse_field(raw, 0) is None


def test_parse_field_rejects_truncated_value() -> None:
    assert emv.parse_field("5310952", 0) is None


def test_parse_all_fields_stops_after_crc() -> None:
    qr = corpus.by_name("static-minimal")["qr"]
    fields = emv.parse_all_fields(qr)

    assert [f.id for f in fields] == ["00", "01", "36", "52", "53", "58", "59", "60", "63"]
    assert fields[-1].value == qr[-4:]


def test_parse_sub_fields_of_merchant_account() -> None:
    qr = corpus.by_name("static-minimal")["qr"]
    tag36 = emv.fields_to_map(emv.parse_all_fields(qr))["36"]

    sub = emv.fields_to_map(emv.parse_sub_fields(tag36))
    assert sub == {"00": "int.bceao.pi", "01": "test-123"}


def test_fields_to_map_is_sorted_by_id() -> None:
    qr = corpus.by_name("static-full-additional-data")["qr"]
    keys = list(emv.fields_to_map(emv.parse_all_fields(qr)))
    assert keys == sorted(keys)


def test_additional_data_uses_canonical_order() -> None:
    """Le tag 62 sort en ordre croissant, canal 11 en dernier.

    C'est le point ou le core Java divergeait : sa HashMap placait le sous-champ
    11 en tete par effet de bucket, ordre irreproductible hors JVM.
    """
    qr = corpus.by_name("static-full-additional-data")["qr"]
    tag62 = emv.fields_to_map(emv.parse_all_fields(qr))["62"]

    assert [f.id for f in emv.parse_sub_fields(tag62)] == ["01", "02", "03", "11"]


# --- Invariant global ------------------------------------------------------


@pytest.mark.parametrize("vector", corpus.LATIN1, ids=corpus.ids(corpus.LATIN1))
def test_parse_then_rebuild_is_identity(vector: dict[str, Any]) -> None:
    """Relire puis reconstruire un QR du corpus doit redonner la meme chaine.

    Verifie d'un coup le decoupage TLV, l'ordre canonique des tags et le CRC.
    """
    qr = vector["qr"]

    fields = emv.fields_to_map(emv.parse_all_fields(qr))
    rebuilt = emv.build_emv_string(fields, exclude_crc=True) + "6304"

    assert rebuilt + crc.calculate(rebuilt) == qr


def test_build_emv_string_sorts_tags() -> None:
    built = emv.build_emv_string({"53": "952", "00": "01", "52": "0000"})
    assert built == "000201" + "52040000" + "5303952"


def test_build_emv_string_can_exclude_crc() -> None:
    fields = {"00": "01", "63": "ABCD"}
    assert emv.build_emv_string(fields, exclude_crc=True) == "000201"
    assert emv.build_emv_string(fields, exclude_crc=False) == "000201" + "6304ABCD"


@pytest.mark.parametrize("value", [None, {}])
def test_build_emv_string_on_empty(value: dict[str, str] | None) -> None:
    assert emv.build_emv_string(value) == ""
