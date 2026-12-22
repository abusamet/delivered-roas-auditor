<p align="center"><img src="assets/banner.svg" alt="Delivered ROAS Auditor" width="880"></p>

<h1 align="center">Delivered ROAS Auditor</h1>

<p align="center"><strong>Ads Manager reports ROAS on orders placed. Your bank account only sees orders delivered. This audits the gap.</strong></p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-d4af37">
  <img alt="CI" src="https://img.shields.io/badge/CI-GitHub%20Actions-0b1f3a">
  <img alt="Version" src="https://img.shields.io/badge/version-0.1.0-d4af37">
  <img alt="Python" src="https://img.shields.io/badge/python-3.9%2B-0b1f3a">
  <img alt="PRs Welcome" src="https://img.shields.io/badge/PRs-welcome-d4af37">
</p>

## Why this exists

In cash-on-delivery markets — Bangladesh F-commerce above all — a "purchase" in Ads Manager is just a form submission. The customer may refuse at the door, give a wrong address, or never pick up the phone. Rejection rates of 15–40% are commonly reported, and every returned parcel still costs you the courier charge plus a return fee.

So a campaign showing **4.29× ROAS** in the dashboard can be a **3.21×** campaign in cash — or a losing one once COGS, courier, return and COD fees are counted. Worse, optimising on placed orders teaches the platform to find more people who place orders and never pay.

Delivered ROAS Auditor joins two files you already have — your ads export and your order outcomes — and recomputes every campaign on delivered cash, offline, with no platform API and no invented rates.

## Key features

- **Placed vs delivered ROAS** per campaign / ad set / ad, plus the "ROAS illusion" percentage that evaporates before cash lands
- **True CPA**: cost per placed order vs cost per delivered order
- **Contribution** after COGS, courier charges, return charges, COD fees and ad spend — the number that decides scale vs kill
- **Break-even spend** and spend headroom: how far budget can rise before the campaign loses money at current delivery rates
- **Break-even delivery rate**: the delivery rate needed to break even, holding order mix constant
- **Verdicts**: `SCALE`, `FIX DELIVERY` (placed ROAS fine, delivery eating profit), `KILL`, `WATCH` (not enough settled data), `NO ORDERS` (spend, zero matched orders), `UNATTRIBUTED` (orders with no matched spend)
- **Tracking-gap flags**: platform-reported purchases vs orders in your sheet
- Column-alias tolerant CSV parsing (Ads Manager export headers work as-is), case-insensitive campaign join, cancelled orders excluded from placed counts, partial collections respected
- English and Bangla reports, JSON output, CSV export, `--strict` exit code for automation
- Pure Python standard library — runs anywhere, no dependencies

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="Architecture" width="880"></p>

Flow: ads CSV + orders CSV → alias-tolerant parsers → join on campaign/adset/ad → per-bucket metrics → verdict engine → EN/BN/JSON/CSV report.

## Quick start

```bash
git clone https://github.com/abusamet/delivered-roas-auditor.git
cd delivered-roas-auditor
python3 -m delivered_roas_auditor examples/ads.csv examples/orders.csv
```

Output (fictional sample data):

```text
DELIVERED ROAS AUDIT
Spend 68,000 | placed 225 | delivered 160 | returned 65 | delivery rate 71%
Placed ROAS 4.21x -> delivered ROAS 2.97x | contribution 9,533

[SCALE] Eid Kurti - Broad
  spend 35,000 | placed 100 delivered 75 returned 25 cancelled 0 pending 0
  placed ROAS 4.29x -> delivered ROAS 3.21x (illusion 25.00%)
  CPA placed 350.00 -> CPA delivered 466.67 | contribution 15,125 | break-even spend 50,125
  - positive contribution and delivered ROAS at or above target

[FIX DELIVERY] Sneaker Video - Lookalike
  spend 20,000 | placed 80 delivered 44 returned 36 cancelled 0 pending 0
  placed ROAS 4.80x -> delivered ROAS 2.64x (illusion 45.00%)
  CPA placed 250.00 -> CPA delivered 454.55 | contribution -9,488 | break-even spend 10,512
  - placed ROAS looks fine but delivery rate 55% eats the profit; fix confirmation/address/fake orders before more budget
```

### Your own data

**ads.csv** — export from Ads Manager, or any CSV with: `campaign` (and optionally `adset`, `ad`), `spend`, and optionally `reported_purchases`, `reported_value`, `impressions`, `clicks`.

**orders.csv** — one row per order: `order_id`, `campaign` (the source you recorded — UTM or manual tag), `status` (`delivered` / `returned` / `cancelled` / `pending`), `order_value`, and optionally `collected`, `cogs`, `courier_charge`, `return_charge`, `cod_fee`.

```bash
python3 -m delivered_roas_auditor ads.csv orders.csv --level adset --target-roas 3.5
python3 -m delivered_roas_auditor ads.csv orders.csv --lang bn
python3 -m delivered_roas_auditor ads.csv orders.csv --json --csv-out audit.csv --strict
```

As a library:

```python
from delivered_roas_auditor import audit, parse_ads_csv, parse_orders_csv

audits = audit(parse_ads_csv(open("ads.csv").read()),
               parse_orders_csv(open("orders.csv").read()))
for a in audits:
    print(a.name, a.verdict, a.delivered_roas, a.contribution)
```

## Agentic prompts & automation

The [`prompts/`](prompts/) directory ships ready-to-use structured prompts:

- [`prompts/system_agent.md`](prompts/system_agent.md) — system prompt for an agent that runs this audit weekly and explains verdicts without inventing numbers
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) — step-by-step weekly workflow (export → audit → act) suitable for cron, n8n, or an agent harness; `--strict` makes KILL/NO ORDERS campaigns fail the job so a human looks

## Honest limitations

- Attribution is only as good as the campaign/source column in your order sheet; orders without it land in `UNATTRIBUTED`, by design.
- This is an offline audit of your own exports. It does not call the Meta API, send Conversions API events, or change any campaign — decisions stay with you.
- Break-even delivery rate assumes the current order mix; changing price, product or audience changes it.
- Pending orders can move a verdict; re-run after parcels settle.

## Roadmap

- Date-window comparison (this week vs last week per campaign)
- Creative-level fatigue signal from daily exports
- Optional delayed-purchase event file export for server-side tracking setups

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Tests: `python3 -m unittest discover -s tests -v`.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Abu Samet Ibna Haque.
