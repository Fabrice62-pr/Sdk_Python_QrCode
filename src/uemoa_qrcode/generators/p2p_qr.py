"""Generateur de QR codes de transfert entre particuliers.

Portage de ``generator/P2PQRGenerator.java``.
"""

from __future__ import annotations

import logging

from ..models import MerchantChannel, QRPaymentData
from .base import BaseQRGenerator

__all__ = ["MASKED_NAME", "P2PQRGenerator"]

logger = logging.getLogger(__name__)

MASKED_NAME = "XXX"
"""Nom substitue quand le beneficiaire ne souhaite pas etre identifie."""


class P2PQRGenerator(BaseQRGenerator):
    """QR de reception entre particuliers, toujours statique (canal 731).

    Le nom du beneficiaire est facultatif : absent, il est masque par
    ``XXX``. La reference de facture et l'ID d'abonnement n'ont pas de sens
    ici et ne sont pas emis, conformement au core Java.
    """

    def generate(self, data: QRPaymentData) -> str:
        self._validate(data)
        assert data.merchant_info is not None  # garanti par la validation

        beneficiary = data.merchant_info
        fields = self._initialize_defaults()

        fields["01"] = "11"  # les QR P2P sont toujours statiques
        fields["36"] = self._merchant_account_info(beneficiary.alias)
        fields["58"] = beneficiary.country_code
        fields["59"] = self._mask_name(beneficiary.name)
        fields["60"] = beneficiary.city

        if data.amount is not None:
            fields["54"] = self._format_amount(data.amount)

        additional = self._collect_additional_data(
            data, bill_reference=False, subscription_id=False
        )
        # Le canal 731 est impose, meme si l'appelant en a fourni un autre :
        # un transfert entre particuliers n'a pas d'autre canal possible.
        additional["11"] = str(MerchantChannel.P2P_STATIC.code)
        self._apply_additional_data(fields, additional)

        logger.info("QR code P2P genere pour %s", beneficiary.alias)
        return self._build_qr_string(fields)

    @staticmethod
    def _mask_name(name: str | None) -> str:
        if not name or name.upper() == MASKED_NAME:
            return MASKED_NAME
        return name
