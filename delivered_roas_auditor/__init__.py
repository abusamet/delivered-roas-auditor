# SPDX-License-Identifier: MIT
"""Delivered ROAS Auditor — ad ROAS recomputed on delivered COD cash."""

from .core import (
    AdRow,
    AuditConfig,
    CampaignAudit,
    OrderRow,
    audit,
    parse_ads_csv,
    parse_orders_csv,
    totals,
)

__version__ = "0.1.0"
__author__ = "Abu Samet Ibna Haque"

__all__ = [
    "AdRow", "AuditConfig", "CampaignAudit", "OrderRow", "audit",
    "parse_ads_csv", "parse_orders_csv", "totals", "__version__",
]
