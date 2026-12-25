"""Exercise the CS workflow through actual CSV import, search planning and report export."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

import anomaly_report as report
import kpi_anomaly as kpi
import platform_attribution
import research_context
import xlsx_source_test as crawler


def generate_sample(folder):
    path = folder / "指标.csv"
    path.write_text(
        "brand,question_id,label,segment,26Q3,26Q4,n,CS反馈\n"
        "Amazon,C4_1,商品价格有竞争力,Total,40,40.2,500,请解释\n"
        "Amazon,C7_1,退款到账快,Total,52,51.8,500,请解释\n"
        "Amazon,C2_1,商家正规可信,Total,51,50.8,500,请解释\n"
        "Amazon,C6_1,配送速度快,地区：九州,41,36,120,请解释\n"
        "Amazon,C6_1,配送速度快,地区：关东,46,45,130,请解释\n"
        "SHEIN,C4_1,商品价格有竞争力,Total,41,41,500,",
        encoding="utf-8-sig",
    )
    run = kpi.analyze_kpi_file(path).to_dict()
    run.update(
        country_code="japan",
        country_label="日本",
        field_start="2026-10-01",
        field_end="2026-10-31",
    )
    run["cs_focus"] = platform_attribution.initial_focus(run)
    plan = platform_attribution.keyword_plan(run)
    texts = [
        "进口关税调整后，这家零售商确认部分商品结账金额上涨。",
        "节后退货申请积压，公告未披露退款到账时间。",
        "监管部门处罚销售假冒商品的卖家，没有调查买家信任。",
        "SHEIN提高免邮门槛，普通订单的免邮门槛由三千日元提高至五千日元。",
        "受台风影响，九州部分地区快递已暂停派送。",
    ]
    articles = [
        dict(
            title=t,
            body_excerpt=t,
            article_body_excerpt=t,
            source_country_guess="JP",
            source_name="情景演示",
            platform_label="行业",
            published_at="2026-10-15",
            article_url=f"https://example.org/demo/{i}",
        )
        for i, t in enumerate(texts)
    ]
    with patch.object(report, "ANOMALY_REPORT_OUTPUT_DIR", folder):
        out = report.generate_anomaly_report(
            articles,
            run,
            country_code="japan",
            api_settings={},
            hydrate_article_body=False,
            call_api=lambda m: {"items": []},
        )
    return plan, out


class CausalResearchTest(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            plan, out = generate_sample(Path(tmp))
            kinds = {l["kind"] for l in out.stats["external_context"]}
            self.assertEqual(kinds, set(research_context.NAMES))
            tasks = crawler.build_promo_search_tasks(
                ["Amazon", "SHEIN"],
                "google",
                related_news_keywords_text=plan["keyword_text"],
                country_code="japan",
                recall_mode="global",
            )
            strategies = {t.get("query_strategy") for t in tasks}
            self.assertTrue(all("external_" + k in strategies for k in kinds))
            rival = next(
                l for l in out.stats["external_context"] if l["kind"] == "rival"
            )
            self.assertEqual(rival["targets"], ["Amazon"])
            c = next(
                c for c in out.stats["segment_comparisons"] if c["question"] == "C6_1"
            )
            self.assertEqual(c["spread"], 4)
            self.assertIn("-4 pt", c["references"][0])
            self.assertIn("120", c["values"])
            wb = load_workbook(out.excel_output_path, read_only=True)
            try:
                self.assertIn("地区与人群对照", wb.sheetnames)
                self.assertIn("外部与竞品事件", wb.sheetnames)
            finally:
                wb.close()
            briefs = str(out.platform_briefs)
            self.assertNotIn("example.org/demo/3", briefs)

    def test_different_periods_and_metrics_not_compared(self):
        row = dict(
            brand="A",
            question_id="C1",
            label="同题",
            prev_period="26Q1",
            curr_period="26Q2",
            prev=20,
            curr=30,
        )
        rows = [
            dict(row, segment="地区：九州"),
            dict(row, segment="地区：关东", prev_period="25Q4"),
            dict(row, question_id="C2", segment="地区：关东"),
        ]
        self.assertEqual(research_context.segment_comparisons(rows, []), [])
