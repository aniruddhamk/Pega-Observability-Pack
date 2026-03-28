from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


MetricKind = Literal["gauge", "counter", "histogram", "summary", "untyped"]


@dataclass(slots=True)
class MetricSample:
    name: str
    value: float
    labels: dict[str, str] = field(default_factory=dict)
    kind: MetricKind = "gauge"
    description: str = ""


@dataclass(slots=True)
class SourceSnapshot:
    source: str
    success: bool
    duration_seconds: float
    collected_at: float
    samples: tuple[MetricSample, ...] = ()
    raw_metrics: str = ""
    error: str | None = None


@dataclass(slots=True)
class ScrapeSnapshot:
    rendered_metrics: str
    collected_at: float
    sources: dict[str, SourceSnapshot]
