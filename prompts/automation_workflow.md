# Automation workflow — weekly delivered-ROAS audit

Run once a week, after the previous week's parcels have mostly settled.

## Steps

1. **Export ads**: Ads Manager → select the week → Export. Keep campaign
   (and ad set / ad if you tag orders at that level), amount spent,
   purchases and purchase value columns.
2. **Export orders**: from your order sheet/CRM, one row per order with
   `campaign` (source recorded at intake), `status`, `order_value`, and
   where available `collected`, `cogs`, `courier_charge`, `return_charge`,
   `cod_fee`.
3. **Run the audit**:
   ```bash
   python3 -m delivered_roas_auditor ads.csv orders.csv \
     --json --csv-out audit-$(date +%F).csv --strict > audit-$(date +%F).json
   ```
   A non-zero exit means at least one campaign is KILL or NO ORDERS —
   route that to a human the same day.
4. **Decide**: SCALE within spend headroom in steps; FIX DELIVERY gets
   confirmation/address work before budget; KILL stops after checking the
   tracking-gap reason; UNATTRIBUTED triggers an intake-process fix.
5. **Archive** the dated CSV/JSON so week-over-week delivery rate and
   delivered ROAS trends are visible.

## Scheduling

Cron example (every Monday 10:00):

```cron
0 10 * * 1 cd /path/to/delivered-roas-auditor && python3 -m delivered_roas_auditor ads.csv orders.csv --strict --csv-out audit.csv
```

The same command drops into n8n, GitHub Actions, or an agent harness
unchanged; `--json` output feeds `prompts/system_agent.md`.
