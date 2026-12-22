# SPDX-License-Identifier: MIT
"""Human-readable EN/BN reports and CSV export for the ROAS audit."""

from __future__ import annotations

import csv
import io
from typing import List, Optional

from .core import CampaignAudit, totals

VERDICT_EN = {
    "scale": "SCALE",
    "fix_delivery": "FIX DELIVERY",
    "kill": "KILL",
    "watch": "WATCH",
    "no_orders": "NO ORDERS",
    "unattributed": "UNATTRIBUTED",
}
VERDICT_BN = {
    "scale": "বাজেট বাড়ানো যায়",
    "fix_delivery": "আগে ডেলিভারি ঠিক করুন",
    "kill": "বন্ধ করুন",
    "watch": "পর্যবেক্ষণে রাখুন",
    "no_orders": "অর্ডার নেই",
    "unattributed": "সোর্স মেলেনি",
}


def _fmt(value: Optional[float], suffix: str = "") -> str:
    return f"{value:,.2f}{suffix}" if value is not None else "—"


def render_en(audits: List[CampaignAudit]) -> str:
    t = totals(audits)
    lines = [
        "DELIVERED ROAS AUDIT",
        f"Spend {t['spend']:,.0f} | placed {t['placed']} | delivered {t['delivered']} "
        f"| returned {t['returned']} | delivery rate "
        f"{(t['delivery_rate'] or 0):.0%}",
        f"Placed ROAS {t['placed_roas']}x -> delivered ROAS {t['delivered_roas']}x "
        f"| contribution {t['contribution']:,.0f}",
        "",
    ]
    for a in audits:
        lines.append(f"[{VERDICT_EN[a.verdict]}] {a.name}")
        lines.append(
            f"  spend {a.spend:,.0f} | placed {a.placed} delivered {a.delivered} "
            f"returned {a.returned} cancelled {a.cancelled} pending {a.pending}")
        lines.append(
            f"  placed ROAS {_fmt(a.placed_roas, 'x')} -> delivered ROAS "
            f"{_fmt(a.delivered_roas, 'x')} (illusion {_fmt(a.roas_illusion_pct, '%')})")
        lines.append(
            f"  CPA placed {_fmt(a.cpa_placed)} -> CPA delivered {_fmt(a.cpa_delivered)} "
            f"| contribution {a.contribution:,.0f} | break-even spend {a.break_even_spend:,.0f}")
        for reason in a.reasons:
            lines.append(f"  - {reason}")
    return "\n".join(lines) + "\n"


def render_bn(audits: List[CampaignAudit]) -> str:
    t = totals(audits)
    lines = [
        "ডেলিভার্ড ROAS অডিট",
        f"খরচ {t['spend']:,.0f} টাকা | অর্ডার {t['placed']} | ডেলিভারি {t['delivered']} "
        f"| রিটার্ন {t['returned']} | ডেলিভারি রেট {(t['delivery_rate'] or 0):.0%}",
        f"অর্ডার-ভিত্তিক ROAS {t['placed_roas']}x -> আসল ডেলিভারি ROAS "
        f"{t['delivered_roas']}x | মোট অবদান {t['contribution']:,.0f} টাকা",
        "",
    ]
    for a in audits:
        lines.append(f"[{VERDICT_BN[a.verdict]}] {a.name}")
        lines.append(
            f"  খরচ {a.spend:,.0f} | অর্ডার {a.placed} ডেলিভারি {a.delivered} "
            f"রিটার্ন {a.returned} বাতিল {a.cancelled} বাকি {a.pending}")
        lines.append(
            f"  অর্ডার ROAS {_fmt(a.placed_roas, 'x')} -> ডেলিভারি ROAS "
            f"{_fmt(a.delivered_roas, 'x')} | অবদান {a.contribution:,.0f} টাকা")
    return "\n".join(lines) + "\n"


def render_csv(audits: List[CampaignAudit]) -> str:
    buffer = io.StringIO()
    rows = [a.to_dict() for a in audits]
    if not rows:
        return ""
    fields = [k for k in rows[0] if k != "reasons"] + ["reasons"]
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        row = dict(row)
        row["reasons"] = "; ".join(row["reasons"])
        writer.writerow(row)
    return buffer.getvalue()
