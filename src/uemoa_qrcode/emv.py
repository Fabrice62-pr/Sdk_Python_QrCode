"""Formatage et lecture des champs EMVCo au format TLV.

Portage de ``utils/EMVFormatter.java``. Module pur : aucune dependance.

Un champ TLV s'ecrit ``ID(2) + LONGUEUR(2) + VALEUR``. La longueur est un
nombre d'**octets** ; le Java la calculait en caracteres UTF-16, ce qui
produisait une longueur fausse des qu'un caractere depassait un octet. Ici elle
est mesuree sur l'encodage ISO-8859-1 reel, ou 1 caractere = 1 octet : le
resultat est identique au Java sur tout le jeu Latin-1, et les caracteres
au-dela sont refuses plutot que silencieusement corrompus.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from .crc import CHARSET
from .exceptions import QRValidationError
from .models import EMVField

__all__ = [
    "build_emv_string",
    "fields_to_map",
    "format_field",
    "format_sub_field",
    "parse_all_fields",
    "parse_field",
    "parse_sub_fields",
]

MAX_FIELD_LENGTH = 99

# La longueur TLV est strictement deux chiffres decimaux. Le Java s'appuyait sur
# Integer.parseInt, qui accepte "+5" ; Python accepterait en plus les espaces de
# tete et les chiffres Unicode non-ASCII. Les deux tolerances ouvrent la porte a
# des chaines malformees interpretees differemment selon le portage.
_LENGTH_PATTERN = re.compile(r"^[0-9]{2}$")


def _byte_length(value: str) -> int:
    """Longueur de ``value`` en octets ISO-8859-1."""
    try:
        return len(value.encode(CHARSET))
    except UnicodeEncodeError as exc:
        culprit = value[exc.start : exc.end]
        raise QRValidationError(
            f"Caractere non representable en {CHARSET} : {culprit!r}. "
            f"Les QR codes UEMOA sont limites au jeu Latin-1."
        ) from exc


def format_field(field_id: str, value: str | None) -> str:
    """Formate un champ EMV.

    Retourne une chaine vide si ``value`` est vide ou ``None`` : le champ est
    alors simplement absent du QR code, comportement du core Java dont
    dependent les generateurs (un ``country_code`` absent n'emet pas de tag 58).

    :raises QRValidationError: ID mal dimensionne, valeur de plus de 99 octets,
        ou caractere hors ISO-8859-1.
    """
    if field_id is None or len(field_id) != 2:
        raise QRValidationError(
            "L'ID du champ doit faire exactement 2 caracteres", field=str(field_id)
        )

    if not value:
        return ""

    length = _byte_length(value)
    if length > MAX_FIELD_LENGTH:
        raise QRValidationError(
            f"La valeur du champ ne peut pas depasser {MAX_FIELD_LENGTH} octets "
            f"(recu {length})",
            field=field_id,
        )

    return f"{field_id}{length:02d}{value}"


def format_sub_field(field_id: str, value: str | None) -> str:
    """Alias de :func:`format_field` : un sous-champ suit le meme format TLV."""
    return format_field(field_id, value)


def parse_field(data: str | None, offset: int) -> EMVField | None:
    """Lit un champ TLV a partir de ``offset``.

    Retourne ``None`` si aucun champ complet ne peut etre lu a cette position.
    """
    if data is None or offset < 0 or offset + 4 > len(data):
        return None

    field_id = data[offset : offset + 2]
    raw_length = data[offset + 2 : offset + 4]
    if not _LENGTH_PATTERN.match(raw_length):
        return None

    length = int(raw_length)
    if offset + 4 + length > len(data):
        return None

    return EMVField(id=field_id, value=data[offset + 4 : offset + 4 + length])


def parse_all_fields(data: str | None) -> list[EMVField]:
    """Lit la suite des champs TLV de ``data``.

    S'arrete au premier champ illisible, et apres le tag 63 (le CRC, toujours
    terminal). Le tag 63 est inclus dans le resultat.
    """
    fields: list[EMVField] = []
    if not data:
        return fields

    offset = 0
    # La borne "- 4" vient du core Java : elle reserve les 4 caracteres du CRC.
    # Elle est conservee telle quelle pour les sous-champs, ou elle est sans
    # effet en pratique (un sous-champ fait au minimum 5 caracteres).
    while offset < len(data) - 4:
        field = parse_field(data, offset)
        if field is None:
            break

        fields.append(field)
        offset += 4 + len(field.value)

        if field.id == "63":
            break

    return fields


def parse_sub_fields(composite_value: str | None) -> list[EMVField]:
    """Lit les sous-champs d'une valeur composite (tags 36 et 62)."""
    return parse_all_fields(composite_value)


def build_emv_string(fields: Mapping[str, str] | None, exclude_crc: bool = False) -> str:
    """Assemble une chaine EMV a partir d'un dictionnaire ``ID -> valeur``.

    Les champs sortent dans l'ordre croissant de leur ID. Cet ordre est
    normatif : il est partage par les portages Java, Python et JavaScript, et
    c'est lui qui rend le CRC reproductible d'une implementation a l'autre.
    """
    if not fields:
        return ""

    parts = [
        format_field(field_id, fields[field_id])
        for field_id in sorted(fields)
        if not (exclude_crc and field_id == "63")
    ]
    return "".join(parts)


def fields_to_map(fields: Iterable[EMVField] | None) -> dict[str, str]:
    """Convertit des champs en dictionnaire ``ID -> valeur``, trie par ID.

    En cas d'ID repete, la derniere occurrence gagne (semantique du ``Map.put``
    du core Java).
    """
    if not fields:
        return {}

    collected = {field.id: field.value for field in fields}
    return {field_id: collected[field_id] for field_id in sorted(collected)}
