from __future__ import annotations

import unittest

from pega_observability_pack.config import Settings
from pega_observability_pack.pdc import transform_pdc_payload


SAMPLE_PAYLOAD = {
    "summary": {
        "casesCompleted": 1821,
        "slaBreaches": 3,
        "queueDepth": 27,
    },
    "nodes": [
        {
            "node": "pega-app-1",
            "cpuPercent": 62.3,
            "heapUsedBytes": 2147483648,
        },
        {
            "node": "pega-app-2",
            "cpuPercent": 51.1,
            "heapUsedBytes": 1984000000,
        },
    ],
    "metrics": [
        {
            "name": "case_processing_rate",
            "value": 42.5,
            "unit": "per_second",
            "description": "Cases completed per second.",
        },
        {
            "metric": "active_threads",
            "value": 18,
            "type": "engine",
        },
    ],
}


class TransformPdcPayloadTests(unittest.TestCase):
    def test_generates_named_and_path_based_metrics(self) -> None:
        settings = Settings(environment="prod", instance="pega-west-01")
        samples = transform_pdc_payload(SAMPLE_PAYLOAD, settings)

        metric_names = {sample.name for sample in samples}

        self.assertIn("pega_pdc_summary_cases_completed", metric_names)
        self.assertIn("pega_pdc_summary_sla_breaches", metric_names)
        self.assertIn("pega_pdc_summary_queue_depth", metric_names)
        self.assertIn("pega_pdc_case_processing_rate", metric_names)
        self.assertIn("pega_pdc_active_threads", metric_names)

        node_sample = next(sample for sample in samples if sample.name == "pega_pdc_nodes_cpu_percent" and sample.labels["node"] == "pega-app-1")
        self.assertEqual(node_sample.labels["environment"], "prod")
        self.assertEqual(node_sample.labels["instance"], "pega-west-01")
        self.assertAlmostEqual(node_sample.value, 62.3)

        named_sample = next(sample for sample in samples if sample.name == "pega_pdc_case_processing_rate")
        self.assertEqual(named_sample.description, "Cases completed per second.")
        self.assertEqual(named_sample.labels["environment"], "prod")


if __name__ == "__main__":
    unittest.main()
