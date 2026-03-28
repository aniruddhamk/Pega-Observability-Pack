from __future__ import annotations

import json
import math
import re
import ssl
import urllib.request
from typing import Any

from .config import Settings
from .models import MetricSample

NAME_FIELDS = ("metric", "metricName", "metric_name", "name", "id")
VALUE_FIELDS = ("value", "current", "count", "total", "rate", "avg", "mean", "min", "max", "percent", "percentage")
LABEL_FIELDS = {
    "application",
    "cluster",
    "environment",
    "flow",
    "host",
    "instance",
    "name",
    "node",
    "queue",
    "service",
    "stage",
    "status",
    "stream",
    "threadpool",
    "type",
    "workpool",
}


def fetch_pdc_payload(settings: Settings) -> Any:
    if not settings.pdc_base_url:
        raise ValueError("PDC_BASE_URL is not configured.")

    base_url = settings.pdc_base_url.rstrip("/")
    metrics_path = settings.pdc_metrics_path
    if not metrics_path.startswith("/"):
        metrics_path = f"/{metrics_path}"

    request = urllib.request.Request(
        f"{base_url}{metrics_path}",
        headers=_build_pdc_headers(settings),
        method="GET",
    )

    context: ssl.SSLContext | None = None
    if request.full_url.startswith("https://") and not settings.pdc_verify_tls:
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

    with urllib.request.urlopen(request, timeout=settings.pdc_timeout_seconds, context=context) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        body = response.read().decode(charset)
        return json.loads(body)


def transform_pdc_payload(payload: Any, settings: Settings) -> list[MetricSample]:
    deduped: dict[tuple[str, tuple[tuple[str, str], ...]], MetricSample] = {}
    _walk_payload(
        value=payload,
        path=[],
        inherited_labels=settings.static_labels,
        deduped=deduped,
        metric_prefix=f"{_normalize_token(settings.metric_prefix)}_pdc",
    )
    return sorted(deduped.values(), key=lambda sample: (sample.name, tuple(sorted(sample.labels.items()))))


def _build_pdc_headers(settings: Settings) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    headers.update(settings.pdc_extra_headers)

    if settings.pdc_auth_mode == "basic" and settings.pdc_username and settings.pdc_password:
        import base64

        token = base64.b64encode(f"{settings.pdc_username}:{settings.pdc_password}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    elif settings.pdc_auth_mode == "bearer" and settings.pdc_bearer_token:
        headers["Authorization"] = f"Bearer {settings.pdc_bearer_token}"

    return headers


def _walk_payload(
    value: Any,
    path: list[str],
    inherited_labels: dict[str, str],
    deduped: dict[tuple[str, tuple[tuple[str, str], ...]], MetricSample],
    metric_prefix: str,
) -> None:
    if isinstance(value, dict):
        name_field = _find_string_field(value, NAME_FIELDS)
        value_field = _find_numeric_field(value, VALUE_FIELDS)
        local_labels = dict(inherited_labels)
        local_labels.update(_extract_labels(value))

        if name_field and value_field:
            metric_base = _normalize_token(str(value[name_field]))
            primary_name = _build_named_metric_name(metric_prefix, metric_base, value_field)
            primary_labels = dict(local_labels)
            if name_field in primary_labels and primary_labels[name_field] == str(value[name_field]):
                primary_labels.pop(name_field)
            _store_sample(
                deduped,
                MetricSample(
                    name=primary_name,
                    value=float(value[value_field]),
                    labels=primary_labels,
                    kind=_infer_metric_kind(primary_name, value_field),
                    description=_extract_description(value),
                ),
            )

            for sibling_key, sibling_value in value.items():
                if sibling_key in {name_field, value_field} or not _is_number(sibling_value):
                    continue
                extra_name = f"{metric_prefix}_{metric_base}_{_normalize_token(sibling_key)}"
                _store_sample(
                    deduped,
                    MetricSample(
                        name=extra_name,
                        value=float(sibling_value),
                        labels=primary_labels,
                        kind=_infer_metric_kind(extra_name, sibling_key),
                        description=_extract_description(value),
                    ),
                )
            return

        for key, child in value.items():
            if _is_scalar_label_candidate(key, child):
                continue
            _walk_payload(
                value=child,
                path=[*path, key],
                inherited_labels=local_labels,
                deduped=deduped,
                metric_prefix=metric_prefix,
            )
        return

    if isinstance(value, list):
        for item in value:
            _walk_payload(
                value=item,
                path=path,
                inherited_labels=inherited_labels,
                deduped=deduped,
                metric_prefix=metric_prefix,
            )
        return

    if _is_number(value) and path:
        metric_name = f"{metric_prefix}_{_normalize_path(path)}"
        _store_sample(
            deduped,
            MetricSample(
                name=metric_name,
                value=float(value),
                labels=dict(inherited_labels),
                kind=_infer_metric_kind(metric_name, path[-1]),
            ),
        )


def _find_string_field(payload: dict[str, Any], field_names: tuple[str, ...]) -> str | None:
    for field_name in field_names:
        value = payload.get(field_name)
        if isinstance(value, str) and value.strip():
            return field_name
    return None


def _find_numeric_field(payload: dict[str, Any], field_names: tuple[str, ...]) -> str | None:
    for field_name in field_names:
        value = payload.get(field_name)
        if _is_number(value):
            return field_name
    return None


def _extract_labels(payload: dict[str, Any]) -> dict[str, str]:
    labels: dict[str, str] = {}
    for key, value in payload.items():
        if key not in LABEL_FIELDS:
            continue
        if isinstance(value, (str, int, bool)):
            labels[key] = str(value)
    return labels


def _extract_description(payload: dict[str, Any]) -> str:
    for key in ("description", "help", "summary"):
        value = payload.get(key)
        if isinstance(value, str):
            return value
    return ""


def _normalize_path(path: list[str]) -> str:
    return "_".join(_normalize_token(part) for part in path if part)


def _normalize_token(raw: str) -> str:
    expanded = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", raw)
    expanded = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", expanded)
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", expanded).strip("_").lower()
    return re.sub(r"_+", "_", cleaned) or "value"


def _build_named_metric_name(metric_prefix: str, metric_base: str, value_field: str) -> str:
    normalized_field = _normalize_token(value_field)
    if normalized_field in {"count", "total"} and not metric_base.endswith("total"):
        return f"{metric_prefix}_{metric_base}_total"
    if normalized_field in {"percent", "percentage"} and not metric_base.endswith("percent"):
        return f"{metric_prefix}_{metric_base}_percent"
    return f"{metric_prefix}_{metric_base}"


def _infer_metric_kind(metric_name: str, source_key: str) -> str:
    normalized_key = _normalize_token(source_key)
    if metric_name.endswith("_total") or normalized_key in {"count", "total"}:
        return "counter"
    return "gauge"


def _store_sample(deduped: dict[tuple[str, tuple[tuple[str, str], ...]], MetricSample], sample: MetricSample) -> None:
    fingerprint = (sample.name, tuple(sorted(sample.labels.items())))
    deduped[fingerprint] = sample


def _is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    return False


def _is_scalar_label_candidate(key: str, value: Any) -> bool:
    if isinstance(value, (dict, list)):
        return False
    if _is_number(value):
        return False
    return key in LABEL_FIELDS or isinstance(value, str)
