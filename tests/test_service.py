from __future__ import annotations

import unittest

from pega_observability_pack.config import Settings
from pega_observability_pack.service import ObservabilityExporter


SAMPLE_PAYLOAD = {
    "summary": {
        "casesCompleted": 1821,
        "slaBreaches": 3,
        "queueDepth": 27,
    },
    "metrics": [
        {"name": "case_processing_rate", "value": 42.5},
    ],
}

SAMPLE_JMX = """# HELP jvm_memory_bytes_used Used bytes of a memory pool.
# TYPE jvm_memory_bytes_used gauge
jvm_memory_bytes_used{area="heap"} 4096
"""


class ObservabilityExporterTests(unittest.IsolatedAsyncioTestCase):
    async def test_scrape_renders_pdc_and_jmx_metrics_with_service_health(self) -> None:
        settings = Settings(
            environment="prod",
            instance="pega-prod-01",
            pdc_base_url="https://pega.example.com",
            jmx_exporter_url="http://localhost:5556/metrics",
        )

        exporter = ObservabilityExporter(
            settings=settings,
            pdc_fetcher=lambda: SAMPLE_PAYLOAD,
            jmx_fetcher=lambda: SAMPLE_JMX,
        )

        snapshot = await exporter.scrape(force=True)
        ready, payload = exporter.readiness()

        self.assertTrue(ready)
        self.assertEqual(payload["status"], "ready")
        self.assertIn('pega_observability_source_up{environment="prod",instance="pega-prod-01",source="pdc"} 1', snapshot.rendered_metrics)
        self.assertIn('pega_observability_source_up{environment="prod",instance="pega-prod-01",source="jmx"} 1', snapshot.rendered_metrics)
        self.assertIn('pega_pdc_case_processing_rate{environment="prod",instance="pega-prod-01"} 42.5', snapshot.rendered_metrics)
        self.assertIn('jvm_memory_bytes_used{area="heap",environment="prod",instance="pega-prod-01"} 4096', snapshot.rendered_metrics)


if __name__ == "__main__":
    unittest.main()
