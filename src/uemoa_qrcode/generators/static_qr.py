"""Generateur de QR codes statiques pour marchands.

Portage de ``generator/StaticQRGenerator.java``.
"""

from __future__ import annotations

import logging

from ..models import QRPaymentData
from .base import BaseQRGenerator

__all__ = ["StaticQRGenerator"]

logger = logging.getLogger(__name__)


class StaticQRGenerator(BaseQRGenerator):
    """QR affiche en caisse ou imprime, reutilisable pour tout paiement.

    Le montant est optionnel : sans lui, le payeur le saisit lui-meme.
    """

    def generate(self, data: QRPaymentData) -> str:
        self._validate(data)
        assert data.merchant_info is not None  # garanti par la validation

        merchant = data.merchant_info
        fields = self._initialize_defaults()

        fields["01"] = "11"  # point d'initiation statique
        fields["36"] = self._merchant_account_info(merchant.alias)
        fields["58"] = merchant.country_code
        fields["59"] = merchant.name
        fields["60"] = merchant.city

        if data.amount is not None:
            fields["54"] = self._format_amount(data.amount)

        self._apply_additional_data(fields, self._collect_additional_data(data))

        logger.info("QR code statique genere pour %s", merchant.name)
        return self._build_qr_string(fields)
