"""Acces au corpus de vecteurs de reference exporte depuis le core Java.

``golden.json`` est la specification executable partagee par les portages. Il
n'est pas edite a la main : il est regenere par ``GoldenVectorExporter`` cote
Java.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from uemoa_qrcode.models import MerchantChannel, MerchantInfo, QRPaymentData, QRType

CORPUS_PATH = Path(__file__).parent / "vectors" / "golden.json"

CORPUS: dict[str, Any] = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))

CONFIG: dict[str, str] = CORPUS["config"]
VECTORS: list[dict[str, Any]] = CORPUS["vectors"]

#: Vecteurs que les portages doivent reproduire a l'identique.
COMPLIANT: list[dict[str, Any]] = [v for v in VECTORS if v["specCompliant"]]

#: Vecteurs documentant une divergence assumee : le Java produit la chaine
#: enregistree, les portages doivent la refuser.
DIVERGENT: list[dict[str, Any]] = [v for v in VECTORS if not v["specCompliant"]]


def _is_latin1(vector: dict[str, Any]) -> bool:
    try:
        vector["qr"].encode("iso-8859-1")
    except UnicodeEncodeError:
        return False
    return True


#: Vecteurs dont la charge utile tient dans le jeu Latin-1. Exclut le cas
#: ``static-non-latin1-name``, que le Java n'aurait jamais du produire.
LATIN1: list[dict[str, Any]] = [v for v in VECTORS if _is_latin1(v)]


def to_payment_data(vector: dict[str, Any]) -> QRPaymentData:
    """Reconstruit l'entree Java d'un vecteur en objet Python.

    C'est le pivot de la conformite : les deux SDK doivent partir de la meme
    entree pour que la comparaison des chaines produites ait un sens.
    """
    source = vector["input"]
    merchant = source["merchantInfo"]
    channel = source["merchantChannel"]

    return QRPaymentData(
        type=QRType[vector["type"]],
        merchant_info=None
        if merchant is None
        else MerchantInfo(
            alias=merchant["alias"],
            name=merchant["name"],
            city=merchant["city"],
            country_code=merchant["countryCode"],
            category_code=merchant["categoryCode"],
        ),
        amount=source["amount"],
        transaction_id=source["transactionId"],
        bill_reference=source["billReference"],
        subscription_id=source["subscriptionId"],
        merchant_channel=None if channel is None else MerchantChannel.from_code(channel),
        dynamic_url=source["dynamicUrl"],
        additional_data=dict(source["additionalData"]),
    )


def by_name(name: str) -> dict[str, Any]:
    for vector in VECTORS:
        if vector["name"] == name:
            return vector
    raise KeyError(f"Vecteur inconnu dans le corpus : {name}")


def ids(vectors: list[dict[str, Any]]) -> list[str]:
    """Identifiants lisibles pour ``pytest.mark.parametrize``."""
    return [v["name"] for v in vectors]
