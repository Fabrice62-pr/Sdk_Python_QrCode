"""Calcul et verification du CRC16-CCITT des QR codes EMVCo.

Portage de ``utils/CRCCalculator.java``. Module pur : aucune dependance.

L'encodage est **ISO-8859-1**, fixe et non negociable. Le core Java utilisait
``String.getBytes()``, donc le charset par defaut de la plateforme : le meme QR
code produisait des CRC differents selon la JVM des qu'un nom contenait un
accent. Le Latin-1 a par ailleurs une propriete precieuse ici : un caractere
occupe exactement un octet, donc les longueurs TLV calculees en caracteres
restent justes en octets (cf. :mod:`uemoa_qrcode.emv`).
"""

from __future__ import annotations

from .exceptions import QRValidationError

__all__ = ["CHARSET", "INITIAL_VALUE", "POLYNOMIAL", "calculate", "validate"]

CHARSET = "iso-8859-1"
POLYNOMIAL = 0x1021
INITIAL_VALUE = 0xFFFF

_MASK_16 = 0xFFFF


def calculate(data: str) -> str:
    """Calcule le CRC16-CCITT de ``data``.

    :param data: chaine a couvrir, CRC exclu (elle se termine donc par ``6304``).
    :return: le CRC sur 4 caracteres hexadecimaux majuscules.
    :raises QRValidationError: si ``data`` est vide, ou contient un caractere
        non representable en ISO-8859-1.
    """
    if not data:
        raise QRValidationError("Les donnees ne peuvent pas etre nulles ou vides")

    try:
        raw = data.encode(CHARSET)
    except UnicodeEncodeError as exc:
        # Le Java remplace silencieusement le caractere fautif par '?', et calcule
        # donc le CRC sur une chaine differente de la charge utile reellement
        # encodee dans l'image : le QR est structurellement invalide. On refuse.
        culprit = data[exc.start : exc.end]
        raise QRValidationError(
            f"Caractere non representable en {CHARSET} : {culprit!r} "
            f"(position {exc.start}). Les QR codes UEMOA sont limites au "
            f"jeu Latin-1."
        ) from exc

    crc = INITIAL_VALUE
    for byte in raw:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ POLYNOMIAL) & _MASK_16
            else:
                crc = (crc << 1) & _MASK_16

    return f"{crc:04X}"


def validate(qr_data: str | None) -> bool:
    """Verifie que les 4 derniers caracteres de ``qr_data`` sont son propre CRC.

    Retourne ``False`` plutot que de lever, y compris sur une entree vide ou
    trop courte : c'est un predicat, l'echec de validation n'est pas une erreur
    de programmation. La comparaison est insensible a la casse.
    """
    if not qr_data or len(qr_data) < 8:
        return False

    provided = qr_data[-4:]
    try:
        expected = calculate(qr_data[:-4])
    except QRValidationError:
        return False

    return provided.upper() == expected.upper()
