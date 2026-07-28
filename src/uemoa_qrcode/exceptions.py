"""Exceptions du SDK UEMOA QR Code.

Le core Java signale toutes ses erreurs avec ``IllegalArgumentException``, ce qui
empeche l'appelant de distinguer une donnee metier invalide d'un QR code
corrompu. Le portage separe les trois familles :

===========================  ==================================================
Situation                    Exception
===========================  ==================================================
Donnee d'entree invalide     :class:`QRValidationError`
QR code illisible/corrompu   :class:`QRParsingError`
Echec du rendu de l'image    :class:`QRImageGenerationError`
===========================  ==================================================

Les trois derivent de :class:`UemoaQRError`, elle-meme derivee de ``Exception``:
un appelant peut donc filtrer tout le SDK d'un seul ``except``.
"""

from __future__ import annotations

__all__ = [
    "QRImageGenerationError",
    "QRParsingError",
    "QRValidationError",
    "UemoaQRError",
]


class UemoaQRError(Exception):
    """Racine de toutes les erreurs levees par le SDK."""


class QRValidationError(UemoaQRError):
    """Une donnee d'entree ne respecte pas les regles EMVCo / BCEAO.

    :param message: description de la violation.
    :param field: nom du champ fautif, quand il est identifiable. Permet a un
        appelant de remonter l'erreur vers le bon champ de formulaire sans
        parser le message.
    """

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field

    def __str__(self) -> str:
        base = super().__str__()
        return f"{self.field}: {base}" if self.field else base


class QRParsingError(UemoaQRError):
    """La chaine fournie n'est pas un QR code EMVCo exploitable."""


class QRImageGenerationError(UemoaQRError):
    """Le rendu de l'image du QR code a echoue.

    Couvre aussi l'absence des dependances optionnelles : le SDK s'installe
    sans ``qrcode`` ni ``pillow``, qui ne sont requis que pour l'extra
    ``uemoa-qrcode-sdk[image]``.
    """
