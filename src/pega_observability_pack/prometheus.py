from __future__ import annotations

import re
from collections import OrderedDict

from .models import MetricSample


def render_metrics(samples: list[MetricSample], raw_blocks: list[str] | None = None) -> str:
    lines: list[str] = []
    emitted: OrderedDict[str, tuple[str, str]] = OrderedDict()

    for sample in sorted(samples, key=lambda item: (item.name, tuple(sorted(item.labels.items())))):
        emitted.setdefault(sample.name, (sample.kind, sample.description))

    for metric_name, (metric_kind, description) in emitted.items():
        if description:
            lines.append(f"# HELP {metric_name} {_escape_help(description)}")
        lines.append(f"# TYPE {metric_name} {metric_kind}")
        for sample in sorted(
            (item for item in samples if item.name == metric_name),
            key=lambda item: tuple(sorted(item.labels.items())),
        ):
            lines.append(_render_sample(sample))

    for raw_block in raw_blocks or []:
        text = raw_block.strip()
        if text:
            lines.append(text)

    return "\n".join(lines) + "\n"


def inject_static_labels_into_prometheus_text(text: str, static_labels: dict[str, str]) -> str:
    if not text.strip() or not static_labels:
        return text.strip()

    lines: list[str] = []
    rendered_static = ",".join(f'{key}="{_escape_label_value(value)}"' for key, value in sorted(static_labels.items()))

    for line in text.splitlines():
        if not line or line.startswith("#"):
            lines.append(line)
            continue

        metric_part, separator, value_part = line.partition(" ")
        if not separator:
            lines.append(line)
            continue

        existing_label_names = set(re.findall(r'([a-zA-Z_:][a-zA-Z0-9_:]*)=', metric_part))
        labels_to_add = ",".join(
            f'{key}="{_escape_label_value(value)}"'
            for key, value in sorted(static_labels.items())
            if key not in existing_label_names
        )

        if not labels_to_add:
            lines.append(line)
            continue

        if "{" in metric_part and metric_part.endswith("}"):
            metric_name, label_part = metric_part.split("{", 1)
            label_body = label_part[:-1]
            merged = f"{label_body},{labels_to_add}" if label_body else labels_to_add
            lines.append(f"{metric_name}{{{merged}}} {value_part}")
            continue

        lines.append(f"{metric_part}{{{labels_to_add}}} {value_part}")

    return "\n".join(lines)


def _render_sample(sample: MetricSample) -> str:
    labels = ""
    if sample.labels:
        rendered_labels = ",".join(
            f'{key}="{_escape_label_value(value)}"'
            for key, value in sorted(sample.labels.items())
        )
        labels = f"{{{rendered_labels}}}"
    return f"{sample.name}{labels} {_render_value(sample.value)}"


def _render_value(value: float) -> str:
    return f"{value:g}"


def _escape_help(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n")


def _escape_label_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
