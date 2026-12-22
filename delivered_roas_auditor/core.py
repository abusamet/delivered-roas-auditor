# SPDX-License-Identifier: MIT
"""Delivered ROAS auditor core.

Ads Manager reports ROAS on orders *placed*. In a cash-on-delivery market
the money only exists when the parcel is *delivered and paid for* — and
returned parcels still cost courier and return charges. This module joins
an ads export to real order outcomes and recomputes every campaign on
delivered cash.

All inputs are the seller's own CSV exports. Nothing is scraped, no
platform API is called, and no rate is invented: courier charges, COD
fees and COGS come from the order file the seller supplies.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

DELIVERED = {"delivered", "paid", "completed", "success", "successful"}
RETURNED = {"returned", "return", "rejected", "refused", "rts", "failed"}
CANCELLED = {"cancelled", "canceled", "cancel", "fake", "duplicate"}
PENDING = {"pending", "in_transit", "in transit", "shipped", "processing", "confirmed", ""}

ADS_ALIASES = {
    "campaign": ("campaign", "campaign_name", "campaign name"),
    "adset": ("adset", "ad_set", "ad set name", "adset_name"),
    "ad": ("ad", "ad_name", "ad name"),
    "spend": ("spend", "amount_spent", "amount spent (bdt)", "amount spent", "cost"),
    "impressions": ("impressions",),
    "clicks": ("clicks", "link_clicks", "link clicks"),
    "reported_purchases": ("reported_purchases", "purchases", "results", "conversions"),
    "reported_value": ("reported_value", "purchase_value", "conversion_value", "revenue"),
}

ORDER_ALIASES = {
    "order_id": ("order_id", "order id", "id", "invoice"),
    "campaign": ("campaign", "campaign_name", "source_campaign", "utm_campaign"),
    "adset": ("adset", "ad_set", "utm_medium", "source_adset"),
    "ad": ("ad", "ad_name", "utm_content", "source_ad"),
    "status": ("status", "delivery_status", "outcome"),
    "order_value": ("order_value", "value", "total", "amount", "price"),
    "collected": ("collected", "collected_amount", "cash_collected", "paid_amount"),
    "cogs": ("cogs", "product_cost", "cost_of_goods"),
    "courier_charge": ("courier_charge", "delivery_charge", "shipping_charge", "courier"),
    "return_charge": ("return_charge", "return_fee"),
    "cod_fee": ("cod_fee", "cod_charge"),
}

LEVELS = ("campaign", "adset", "ad")


def _norm_key(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())


def _num(value: object) -> float:
    if value is None:
        return 0.0
    text = str(value).strip().replace(",", "").replace("৳", "").replace("Tk", "").strip()
    if text in ("", "-", "—"):
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def _pick(row: Dict[str, str], aliases: Dict[str, tuple], field_name: str) -> str:
    lowered = {_norm_key(k): v for k, v in row.items() if k is not None}
    for alias in aliases[field_name]:
        if alias in lowered and str(lowered[alias]).strip() != "":
            return str(lowered[alias]).strip()
    return ""


@dataclass
class AdRow:
    campaign: str
    adset: str
    ad: str
    spend: float
    impressions: float = 0.0
    clicks: float = 0.0
    reported_purchases: float = 0.0
    reported_value: float = 0.0

    def key(self, level: str) -> str:
        return _norm_key(getattr(self, level))

    def label(self, level: str) -> str:
        return getattr(self, level) or "(unnamed)"


@dataclass
class OrderRow:
    order_id: str
    campaign: str
    adset: str
    ad: str
    status: str
    order_value: float
    collected: Optional[float] = None
    cogs: float = 0.0
    courier_charge: float = 0.0
    return_charge: float = 0.0
    cod_fee: float = 0.0

    @property
    def outcome(self) -> str:
        s = _norm_key(self.status)
        if s in DELIVERED:
            return "delivered"
        if s in RETURNED:
            return "returned"
        if s in CANCELLED:
            return "cancelled"
        return "pending"

    def key(self, level: str) -> str:
        return _norm_key(getattr(self, level))

    @property
    def cash(self) -> float:
        """Cash actually collected; only delivered orders collect."""
        if self.outcome != "delivered":
            return 0.0
        return self.collected if self.collected is not None else self.order_value


def parse_ads_csv(text: str) -> List[AdRow]:
    rows = []
    for raw in csv.DictReader(io.StringIO(text)):
        if not any(str(v or "").strip() for v in raw.values()):
            continue
        rows.append(AdRow(
            campaign=_pick(raw, ADS_ALIASES, "campaign"),
            adset=_pick(raw, ADS_ALIASES, "adset"),
            ad=_pick(raw, ADS_ALIASES, "ad"),
            spend=_num(_pick(raw, ADS_ALIASES, "spend")),
            impressions=_num(_pick(raw, ADS_ALIASES, "impressions")),
            clicks=_num(_pick(raw, ADS_ALIASES, "clicks")),
            reported_purchases=_num(_pick(raw, ADS_ALIASES, "reported_purchases")),
            reported_value=_num(_pick(raw, ADS_ALIASES, "reported_value")),
        ))
    return rows


def parse_orders_csv(text: str) -> List[OrderRow]:
    rows = []
    for raw in csv.DictReader(io.StringIO(text)):
        if not any(str(v or "").strip() for v in raw.values()):
            continue
        collected_raw = _pick(raw, ORDER_ALIASES, "collected")
        rows.append(OrderRow(
            order_id=_pick(raw, ORDER_ALIASES, "order_id"),
            campaign=_pick(raw, ORDER_ALIASES, "campaign"),
            adset=_pick(raw, ORDER_ALIASES, "adset"),
            ad=_pick(raw, ORDER_ALIASES, "ad"),
            status=_pick(raw, ORDER_ALIASES, "status"),
            order_value=_num(_pick(raw, ORDER_ALIASES, "order_value")),
            collected=_num(collected_raw) if collected_raw != "" else None,
            cogs=_num(_pick(raw, ORDER_ALIASES, "cogs")),
            courier_charge=_num(_pick(raw, ORDER_ALIASES, "courier_charge")),
            return_charge=_num(_pick(raw, ORDER_ALIASES, "return_charge")),
            cod_fee=_num(_pick(raw, ORDER_ALIASES, "cod_fee")),
        ))
    return rows


@dataclass
class CampaignAudit:
    name: str
    spend: float = 0.0
    impressions: float = 0.0
    clicks: float = 0.0
    reported_purchases: float = 0.0
    reported_value: float = 0.0
    placed: int = 0
    delivered: int = 0
    returned: int = 0
    cancelled: int = 0
    pending: int = 0
    placed_value: float = 0.0
    delivered_cash: float = 0.0
    cogs_delivered: float = 0.0
    courier_total: float = 0.0
    return_total: float = 0.0
    cod_fee_total: float = 0.0
    verdict: str = "watch"
    reasons: List[str] = field(default_factory=list)

    @property
    def settled(self) -> int:
        return self.delivered + self.returned

    @property
    def delivery_rate(self) -> Optional[float]:
        return self.delivered / self.settled if self.settled else None

    @property
    def placed_roas(self) -> Optional[float]:
        return self.placed_value / self.spend if self.spend > 0 else None

    @property
    def delivered_roas(self) -> Optional[float]:
        return self.delivered_cash / self.spend if self.spend > 0 else None

    @property
    def reported_roas(self) -> Optional[float]:
        if self.spend > 0 and self.reported_value > 0:
            return self.reported_value / self.spend
        return None

    @property
    def roas_illusion_pct(self) -> Optional[float]:
        """How much of the placed ROAS evaporates before cash lands."""
        if self.placed_roas and self.delivered_roas is not None and self.placed_roas > 0:
            return (1 - self.delivered_roas / self.placed_roas) * 100
        return None

    @property
    def cpa_placed(self) -> Optional[float]:
        return self.spend / self.placed if self.placed else None

    @property
    def cpa_delivered(self) -> Optional[float]:
        return self.spend / self.delivered if self.delivered else None

    @property
    def fulfilment_cost(self) -> float:
        return self.courier_total + self.return_total + self.cod_fee_total

    @property
    def contribution(self) -> float:
        """Delivered cash minus COGS, courier/return/COD fees and ad spend."""
        return self.delivered_cash - self.cogs_delivered - self.fulfilment_cost - self.spend

    @property
    def break_even_spend(self) -> float:
        """Max ad spend at which this campaign would exactly break even."""
        return self.contribution + self.spend

    @property
    def spend_headroom_pct(self) -> Optional[float]:
        if self.spend > 0:
            return (self.break_even_spend / self.spend - 1) * 100
        return None

    @property
    def break_even_delivery_rate(self) -> Optional[float]:
        """Delivery rate needed to break even, holding order mix constant.

        Assumes each extra delivered order adds the average delivered cash
        minus average delivered COGS, and removes the average return charge.
        """
        if not self.settled:
            return None
        avg_cash = self.delivered_cash / self.delivered if self.delivered else (
            self.placed_value / self.placed if self.placed else 0.0)
        avg_cogs = self.cogs_delivered / self.delivered if self.delivered else 0.0
        avg_return = self.return_total / self.returned if self.returned else 0.0
        gain_per_flip = avg_cash - avg_cogs + avg_return
        if gain_per_flip <= 0:
            return None
        needed_delivered = self.delivered + max(0.0, -self.contribution) / gain_per_flip
        rate = needed_delivered / self.settled
        return rate if rate <= 1.0 else None  # None: cannot break even by delivery alone

    def to_dict(self) -> Dict[str, object]:
        def r(value: Optional[float], digits: int = 2) -> Optional[float]:
            return round(value, digits) if value is not None else None

        return {
            "name": self.name,
            "spend": round(self.spend, 2),
            "reported_purchases": self.reported_purchases,
            "reported_roas": r(self.reported_roas),
            "placed": self.placed,
            "delivered": self.delivered,
            "returned": self.returned,
            "cancelled": self.cancelled,
            "pending": self.pending,
            "delivery_rate": r(self.delivery_rate, 4),
            "placed_value": round(self.placed_value, 2),
            "delivered_cash": round(self.delivered_cash, 2),
            "placed_roas": r(self.placed_roas),
            "delivered_roas": r(self.delivered_roas),
            "roas_illusion_pct": r(self.roas_illusion_pct, 1),
            "cpa_placed": r(self.cpa_placed),
            "cpa_delivered": r(self.cpa_delivered),
            "fulfilment_cost": round(self.fulfilment_cost, 2),
            "contribution": round(self.contribution, 2),
            "break_even_spend": round(self.break_even_spend, 2),
            "spend_headroom_pct": r(self.spend_headroom_pct, 1),
            "break_even_delivery_rate": r(self.break_even_delivery_rate, 4),
            "verdict": self.verdict,
            "reasons": list(self.reasons),
        }


@dataclass
class AuditConfig:
    level: str = "campaign"
    target_delivered_roas: float = 3.0
    min_spend_for_verdict: float = 1000.0
    min_settled_for_verdict: int = 10
    weak_delivery_rate: float = 0.70


def _judge(audit: CampaignAudit, cfg: AuditConfig) -> None:
    reasons: List[str] = []
    if audit.spend > 0 and audit.placed == 0:
        audit.verdict = "no_orders"
        reasons.append("spend with zero matched orders — check tracking or kill")
        audit.reasons = reasons
        return
    if audit.spend == 0 and audit.placed > 0:
        audit.verdict = "unattributed"
        reasons.append("orders with no matched ad spend — organic or missing UTM/source")
        audit.reasons = reasons
        return
    enough = audit.spend >= cfg.min_spend_for_verdict and audit.settled >= cfg.min_settled_for_verdict
    rate = audit.delivery_rate
    if not enough:
        audit.verdict = "watch"
        reasons.append(
            f"not enough settled data for a firm verdict "
            f"(spend {audit.spend:.0f}, settled {audit.settled})")
    elif audit.contribution < 0 and rate is not None and rate < cfg.weak_delivery_rate \
            and (audit.placed_roas or 0) >= cfg.target_delivered_roas:
        audit.verdict = "fix_delivery"
        reasons.append(
            f"placed ROAS looks fine but delivery rate {rate:.0%} eats the profit; "
            "fix confirmation/address/fake orders before more budget")
    elif audit.contribution < 0:
        audit.verdict = "kill"
        reasons.append("negative contribution after COGS, courier, returns, COD fees and spend")
    elif rate is not None and rate < cfg.weak_delivery_rate:
        audit.verdict = "fix_delivery"
        reasons.append(f"profitable despite weak delivery rate {rate:.0%}; fix delivery to unlock scale")
    elif (audit.delivered_roas or 0) >= cfg.target_delivered_roas:
        audit.verdict = "scale"
        reasons.append("positive contribution and delivered ROAS at or above target")
    else:
        audit.verdict = "watch"
        reasons.append("profitable but delivered ROAS below target; scale carefully")
    if audit.reported_purchases and audit.placed:
        gap = abs(audit.reported_purchases - audit.placed) / max(audit.placed, 1)
        if gap > 0.25:
            reasons.append(
                f"platform reported {audit.reported_purchases:.0f} purchases vs "
                f"{audit.placed} orders in your sheet ({gap:.0%} gap)")
    if audit.pending:
        reasons.append(f"{audit.pending} orders still pending — verdict may move")
    audit.reasons = reasons


def audit(ads: Iterable[AdRow], orders: Iterable[OrderRow],
          config: Optional[AuditConfig] = None) -> List[CampaignAudit]:
    cfg = config or AuditConfig()
    if cfg.level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, got {cfg.level!r}")
    buckets: Dict[str, CampaignAudit] = {}

    def bucket(key: str, label: str) -> CampaignAudit:
        if key not in buckets:
            buckets[key] = CampaignAudit(name=label)
        return buckets[key]

    for ad in ads:
        entry = bucket(ad.key(cfg.level) or "(unnamed)", ad.label(cfg.level))
        entry.spend += ad.spend
        entry.impressions += ad.impressions
        entry.clicks += ad.clicks
        entry.reported_purchases += ad.reported_purchases
        entry.reported_value += ad.reported_value

    for order in orders:
        key = order.key(cfg.level)
        label = getattr(order, cfg.level) or "(unattributed)"
        entry = bucket(key or "(unattributed)", label)
        outcome = order.outcome
        if outcome != "cancelled":
            entry.placed += 1
            entry.placed_value += order.order_value
        if outcome == "delivered":
            entry.delivered += 1
            entry.delivered_cash += order.cash
            entry.cogs_delivered += order.cogs
        elif outcome == "returned":
            entry.returned += 1
        elif outcome == "cancelled":
            entry.cancelled += 1
        else:
            entry.pending += 1
        entry.courier_total += order.courier_charge
        entry.return_total += order.return_charge
        entry.cod_fee_total += order.cod_fee

    results = sorted(buckets.values(), key=lambda a: a.spend, reverse=True)
    for entry in results:
        _judge(entry, cfg)
    return results


def totals(audits: List[CampaignAudit]) -> Dict[str, object]:
    spend = sum(a.spend for a in audits)
    placed_value = sum(a.placed_value for a in audits)
    delivered_cash = sum(a.delivered_cash for a in audits)
    delivered = sum(a.delivered for a in audits)
    settled = sum(a.settled for a in audits)
    return {
        "campaigns": len(audits),
        "spend": round(spend, 2),
        "placed": sum(a.placed for a in audits),
        "delivered": delivered,
        "returned": sum(a.returned for a in audits),
        "delivery_rate": round(delivered / settled, 4) if settled else None,
        "placed_roas": round(placed_value / spend, 2) if spend else None,
        "delivered_roas": round(delivered_cash / spend, 2) if spend else None,
        "contribution": round(sum(a.contribution for a in audits), 2),
        "verdicts": {v: sum(1 for a in audits if a.verdict == v)
                     for v in ("scale", "fix_delivery", "kill", "watch", "no_orders", "unattributed")},
    }
