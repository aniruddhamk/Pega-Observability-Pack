from __future__ import annotations

import asyncio
import time
import urllib.request
from collections import defaultdict
from typing import Any, Callable

from .config import Settings
from .models import MetricSample, ScrapeSnapshot, SourceSnapshot
from .pdc import fetch_pdc_payload, transform_pdc_payload
from .prometheus import inject_static_labels_into_prometheus_text, render_metrics

PayloadFetcher = Callable[[], Any]
TextFetcher = Callable[[], str]


class ObservabilityExporter:
    def __init__(
        self,
        settings: Settings,
        pdc_fetcher: PayloadFetcher | None = None,
        jmx_fetcher: TextFetcher | None = None,
    ) -> None:
        self.settings = settings
        self._pdc_fetcher = pdc_fetcher or (lambda: fetch_pdc_payload(settings) if settings.has_pdc else None)
        self._jmx_fetcher = jmx_fetcher or (lambda: _fetch_text(settings.jmx_exporter_url, settings.jmx_timeout_seconds) if settings.has_jmx else "")
        self._lock = asyncio.Lock()
        self._cache: ScrapeSnapshot | None = None
        self._error_counts: defaultdict[str, int] = defaultdict(int)

    async def scrape(self, force: bool = False) -> ScrapeSnapshot:
        now = time.time()
        if self._cache and not force and now - self._cache.collected_at < self.settings.cache_ttl_seconds:
            return self._cache

        async with self._lock:
            now = time.time()
            if self._cache and not force and now - self._cache.collected_at < self.settings.cache_ttl_seconds:
                return self._cache

            source_tasks: list[asyncio.Task[SourceSnapshot]] = []
            if self.settings.has_pdc:
                source_tasks.append(asyncio.create_task(self._scrape_pdc()))
            if self.settings.has_jmx:
                source_tasks.append(asyncio.create_task(self._scrape_jmx()))

            source_results = await asyncio.gather(*source_tasks)
            source_snapshots = {result.source: result for result in source_results}

            structured_samples: list[MetricSample] = []
            raw_blocks: list[str] = []

            for result in source_results:
                structured_samples.extend(result.samples)
                if result.raw_metrics:
                    raw_blocks.append(result.raw_metrics)

            structured_samples.extend(self._build_service_metrics(source_snapshots))

            snapshot = ScrapeSnapshot(
                rendered_metrics=render_metrics(structured_samples, raw_blocks),
                collected_at=time.time(),
                sources=source_snapshots,
            )
            self._cache = snapshot
            return snapshot

    def readiness(self) -> tuple[bool, dict[str, Any]]:
        if not self.settings.has_sources:
            return False, {
                "status": "not_ready",
                "reason": "no_sources_configured",
                "sources": {},
            }

        if not self._cache:
            return False, {
                "status": "not_ready",
                "reason": "no_completed_scrape_yet",
                "sources": {},
            }

        stale_after_seconds = max(self.settings.cache_ttl_seconds * 3, 30.0)
        age_seconds = time.time() - self._cache.collected_at
        failed_sources = [name for name, source in self._cache.sources.items() if not source.success]

        ready = age_seconds <= stale_after_seconds and not failed_sources
        status = "ready" if ready else "not_ready"

        return ready, {
            "status": status,
            "age_seconds": round(age_seconds, 3),
            "failed_sources": failed_sources,
            "sources": self._serialize_sources(self._cache.sources),
        }

    def status(self) -> dict[str, Any]:
        ready, readiness = self.readiness()
        return {
            "service": "pega-observability-pack",
            "version": "0.1.0",
            "ready": ready,
            "environment": self.settings.environment,
            "instance": self.settings.instance,
            "sources_configured": {
                "pdc": self.settings.has_pdc,
                "jmx": self.settings.has_jmx,
            },
            "readiness": readiness,
        }

    async def _scrape_pdc(self) -> SourceSnapshot:
        started = time.time()
        try:
            payload = await asyncio.to_thread(self._pdc_fetcher)
            if payload is None:
                raise RuntimeError("PDC fetcher returned no payload.")
            samples = transform_pdc_payload(payload, self.settings)
            return SourceSnapshot(
                source="pdc",
                success=True,
                duration_seconds=time.time() - started,
                collected_at=time.time(),
                samples=tuple(samples),
            )
        except Exception as exc:
            self._error_counts["pdc"] += 1
            return SourceSnapshot(
                source="pdc",
                success=False,
                duration_seconds=time.time() - started,
                collected_at=time.time(),
                error=str(exc),
            )

    async def _scrape_jmx(self) -> SourceSnapshot:
        started = time.time()
        try:
            text = await asyncio.to_thread(self._jmx_fetcher)
            if not text.strip():
                raise RuntimeError("JMX exporter returned an empty scrape payload.")
            decorated = inject_static_labels_into_prometheus_text(text, self.settings.static_labels)
            return SourceSnapshot(
                source="jmx",
                success=True,
                duration_seconds=time.time() - started,
                collected_at=time.time(),
                raw_metrics=decorated,
            )
        except Exception as exc:
            self._error_counts["jmx"] += 1
            return SourceSnapshot(
                source="jmx",
                success=False,
                duration_seconds=time.time() - started,
                collected_at=time.time(),
                error=str(exc),
            )

    def _build_service_metrics(self, source_snapshots: dict[str, SourceSnapshot]) -> list[MetricSample]:
        prefix = self.settings.metric_prefix
        samples = [
            MetricSample(
                name=f"{prefix}_observability_target_info",
                value=1.0,
                labels=self.settings.static_labels,
                kind="gauge",
                description="Static labels describing this exporter target.",
            ),
            MetricSample(
                name=f"{prefix}_observability_configured_sources",
                value=float(sum(1 for enabled in (self.settings.has_pdc, self.settings.has_jmx) if enabled)),
                labels=self.settings.static_labels,
                kind="gauge",
                description="Number of telemetry sources configured for scraping.",
            ),
        ]

        for source_name in ("pdc", "jmx"):
            source_enabled = getattr(self.settings, f"has_{source_name}")
            if not source_enabled:
                continue
            source = source_snapshots.get(source_name)
            labels = {
                **self.settings.static_labels,
                "source": source_name,
            }
            samples.append(
                MetricSample(
                    name=f"{prefix}_observability_source_up",
                    value=1.0 if source and source.success else 0.0,
                    labels=labels,
                    kind="gauge",
                    description="Whether the last scrape from a telemetry source succeeded.",
                )
            )
            samples.append(
                MetricSample(
                    name=f"{prefix}_observability_source_errors_total",
                    value=float(self._error_counts[source_name]),
                    labels=labels,
                    kind="counter",
                    description="Cumulative scrape failures by source.",
                )
            )
            if source:
                samples.append(
                    MetricSample(
                        name=f"{prefix}_observability_source_scrape_duration_seconds",
                        value=source.duration_seconds,
                        labels=labels,
                        kind="gauge",
                        description="Elapsed wall-clock time for a source scrape.",
                    )
                )
                samples.append(
                    MetricSample(
                        name=f"{prefix}_observability_source_last_scrape_timestamp_seconds",
                        value=source.collected_at,
                        labels=labels,
                        kind="gauge",
                        description="Unix timestamp for the last completed scrape.",
                    )
                )

        return samples

    @staticmethod
    def _serialize_sources(sources: dict[str, SourceSnapshot]) -> dict[str, Any]:
        return {
            name: {
                "success": source.success,
                "duration_seconds": round(source.duration_seconds, 4),
                "collected_at": round(source.collected_at, 3),
                "error": source.error,
            }
            for name, source in sources.items()
        }


def _fetch_text(url: str | None, timeout_seconds: float) -> str:
    if not url:
        raise ValueError("JMX_EXPORTER_URL is not configured.")
    with urllib.request.urlopen(url, timeout=timeout_seconds) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset)
