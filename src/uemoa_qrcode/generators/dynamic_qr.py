"""Generateur de QR codes dynamiques.

Portage de ``generator/DynamicQRGenerator.java``.
"""

from __future__ import annotations

import logging

from ..models import MerchantChannel, QRPaymentData
from .base import BaseQRGenerator

__all__ = ["DynamicQRGenerator"]

logger = logging.getLogger(__name__)


class DynamicQRGenerator(BaseQRGenerator):
    """QR genere pour une transaction unique.

    Le compte est designe soit par une URL de PSP, soit par un alias. En
    l'absence de canal explicite, le canal 500 (« QR dynamique sur site ») est
    injecte.
    """

    def generate(self, data: QRPaymentData) -> str:
        self._validate(data)

        if data.amount is None:
            logger.warning("Aucun montant specifie pour le QR dynamique")

        fields = self._initialize_defaults()
        fields["01"] = "12"  # point d'initiation dynamique

        if data.dynamic_url:
            fields["36"] = self._dynamic_merchant_info(data.dynamic_url)
        else:
            assert data.merchant_info is not None  # garanti par la validation
            fields["36"] = self._merchant_account_info(data.merchant_info.alias)

        if data.merchant_info is not None:
            fields["58"] = data.merchant_info.country_code
            fields["59"] = data.merchant_info.name
            fields["60"] = data.merchant_info.city

        if data.amount is not None:
            fields["54"] = self._format_amount(data.amount)

        additional = self._collect_additional_data(
            data, default_channel_code=MerchantChannel.DYNAMIC_ONSITE.code
        )
        self._apply_additional_data(fields, additional)

        logger.info("QR code dynamique genere (transaction %s)", data.transaction_id)
        return self._build_qr_string(fields)
