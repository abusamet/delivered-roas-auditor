# SPDX-License-Identifier: MIT
import unittest

from delivered_roas_auditor import (
    AuditConfig,
    audit,
    parse_ads_csv,
    parse_orders_csv,
    totals,
)
from delivered_roas_auditor.cli import main
from delivered_roas_auditor.report import render_bn, render_csv, render_en

ADS = """campaign,spend,reported_purchases,reported_value
Kurti Broad,35000,100,150000
Sneaker Lookalike,20000,80,96000
Dead Test,5000,0,0
"""


def orders_csv():
    lines = ["order_id,campaign,status,order_value,collected,cogs,courier_charge,return_charge,cod_fee"]
    n = 0
    for campaign, count, delivered, value, cogs in (
            ("Kurti Broad", 100, 75, 1500, 650),
            ("Sneaker Lookalike", 80, 44, 1200, 700)):
        for i in range(count):
            n += 1
            if i < delivered:
                lines.append(f"O{n},{campaign},delivered,{value},{value},{cogs},110,0,{value // 100}")
            else:
                lines.append(f"O{n},{campaign},returned,{value},0,{cogs},110,60,0")
    return "\n".join(lines) + "\n"


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.audits = audit(parse_ads_csv(ADS), parse_orders_csv(orders_csv()))
        self.by_name = {a.name: a for a in self.audits}

    def test_placed_vs_delivered_roas(self):
        kurti = self.by_name["Kurti Broad"]
        self.assertAlmostEqual(kurti.placed_roas, 150000 / 35000, places=4)
        self.assertAlmostEqual(kurti.delivered_roas, 112500 / 35000, places=4)
        self.assertAlmostEqual(kurti.roas_illusion_pct, 25.0, places=4)

    def test_delivery_rate_and_cpa(self):
        kurti = self.by_name["Kurti Broad"]
        self.assertAlmostEqual(kurti.delivery_rate, 0.75)
        self.assertAlmostEqual(kurti.cpa_placed, 350.0)
        self.assertAlmostEqual(kurti.cpa_delivered, 35000 / 75, places=4)

    def test_contribution_subtracts_everything(self):
        kurti = self.by_name["Kurti Broad"]
        expected = 112500 - 75 * 650 - (100 * 110 + 25 * 60 + 75 * 15) - 35000
        self.assertAlmostEqual(kurti.contribution, expected)
        self.assertAlmostEqual(kurti.break_even_spend, expected + 35000)

    def test_verdicts(self):
        self.assertEqual(self.by_name["Kurti Broad"].verdict, "scale")
        self.assertEqual(self.by_name["Sneaker Lookalike"].verdict, "fix_delivery")
        self.assertEqual(self.by_name["Dead Test"].verdict, "no_orders")

    def test_kill_verdict_when_placed_roas_also_weak(self):
        ads = parse_ads_csv("campaign,spend\nWeak,10000\n")
        lines = ["order_id,campaign,status,order_value,cogs,courier_charge"]
        for i in range(20):
            status = "delivered" if i < 16 else "returned"
            lines.append(f"O{i},Weak,{status},500,400,110")
        result = audit(ads, parse_orders_csv("\n".join(lines)))
        self.assertEqual(result[0].verdict, "kill")

    def test_watch_when_data_thin(self):
        ads = parse_ads_csv("campaign,spend\nTiny,200\n")
        orders = parse_orders_csv(
            "order_id,campaign,status,order_value\nO1,Tiny,delivered,900\n")
        self.assertEqual(audit(ads, orders)[0].verdict, "watch")

    def test_unattributed_orders_bucket(self):
        orders = parse_orders_csv(
            "order_id,campaign,status,order_value\nO1,,delivered,800\n")
        result = audit([], orders)
        self.assertEqual(result[0].verdict, "unattributed")
        self.assertEqual(result[0].delivered_cash, 800)

    def test_cancelled_orders_not_placed(self):
        orders = parse_orders_csv(
            "order_id,campaign,status,order_value\n"
            "O1,X,cancelled,1000\nO2,X,delivered,1000\nO3,X,pending,1000\n")
        result = audit(parse_ads_csv("campaign,spend\nX,500\n"), orders)[0]
        self.assertEqual((result.placed, result.cancelled, result.pending), (2, 1, 1))

    def test_collected_defaults_to_order_value(self):
        orders = parse_orders_csv(
            "order_id,campaign,status,order_value\nO1,X,delivered,1200\n")
        self.assertEqual(orders[0].cash, 1200)

    def test_partial_collection_respected(self):
        orders = parse_orders_csv(
            "order_id,campaign,status,order_value,collected\nO1,X,delivered,1200,1000\n")
        self.assertEqual(orders[0].cash, 1000)

    def test_returned_order_collects_nothing(self):
        orders = parse_orders_csv(
            "order_id,campaign,status,order_value,collected\nO1,X,returned,1200,1200\n")
        self.assertEqual(orders[0].cash, 0)

    def test_column_aliases_and_currency(self):
        ads = parse_ads_csv("Campaign Name,Amount Spent (BDT)\nKurti,\"35,000\"\n")
        self.assertEqual(ads[0].campaign, "Kurti")
        self.assertEqual(ads[0].spend, 35000)

    def test_case_insensitive_join(self):
        ads = parse_ads_csv("campaign,spend\nKurti Broad,1000\n")
        orders = parse_orders_csv(
            "order_id,campaign,status,order_value\nO1,  kurti   broad ,delivered,900\n")
        result = audit(ads, orders)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].delivered, 1)

    def test_adset_level(self):
        ads = parse_ads_csv("campaign,adset,spend\nC,A1,1000\nC,A2,2000\n")
        orders = parse_orders_csv(
            "order_id,campaign,adset,status,order_value\nO1,C,A2,delivered,900\n")
        result = audit(ads, orders, AuditConfig(level="adset"))
        self.assertEqual({a.name for a in result}, {"A1", "A2"})

    def test_invalid_level_rejected(self):
        with self.assertRaises(ValueError):
            audit([], [], AuditConfig(level="account"))

    def test_break_even_delivery_rate(self):
        sneaker = self.by_name["Sneaker Lookalike"]
        rate = sneaker.break_even_delivery_rate
        self.assertIsNotNone(rate)
        self.assertGreater(rate, sneaker.delivery_rate)
        self.assertLessEqual(rate, 1.0)

    def test_reported_gap_flagged(self):
        ads = parse_ads_csv("campaign,spend,reported_purchases\nX,5000,50\n")
        lines = ["order_id,campaign,status,order_value"]
        lines += [f"O{i},X,delivered,1000" for i in range(20)]
        result = audit(ads, parse_orders_csv("\n".join(lines)))[0]
        self.assertTrue(any("platform reported" in r for r in result.reasons))

    def test_totals(self):
        t = totals(self.audits)
        self.assertEqual(t["spend"], 60000)
        self.assertEqual(t["delivered"], 119)
        self.assertEqual(t["verdicts"]["scale"], 1)

    def test_reports_render(self):
        self.assertIn("DELIVERED ROAS AUDIT", render_en(self.audits))
        self.assertIn("ডেলিভার্ড ROAS অডিট", render_bn(self.audits))
        self.assertIn("verdict", render_csv(self.audits).splitlines()[0])

    def test_to_dict_json_friendly(self):
        import json
        json.dumps([a.to_dict() for a in self.audits])


class CliTests(unittest.TestCase):
    def test_cli_on_examples_and_strict(self):
        self.assertEqual(main(["examples/ads.csv", "examples/orders.csv"]), 0)
        # examples contain a NO ORDERS campaign, so strict must fail
        self.assertEqual(main(["examples/ads.csv", "examples/orders.csv", "--strict"]), 1)

    def test_cli_json_and_bn(self):
        self.assertEqual(main(["examples/ads.csv", "examples/orders.csv", "--json"]), 0)
        self.assertEqual(main(["examples/ads.csv", "examples/orders.csv", "--lang", "bn"]), 0)


if __name__ == "__main__":
    unittest.main()
