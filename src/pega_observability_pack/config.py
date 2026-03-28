from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    return float(raw)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    return int(raw)


def _env_json_object(name: str) -> dict[str, str]:
    raw = os.getenv(name)
    if not raw:
        return {}
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError(f"{name} must contain a JSON object.")
    return {str(key): str(value) for key, value in parsed.items()}


@dataclass(slots=True)
class Settings:
    metric_prefix: str = "pega"
    environment: str = "dev"
    instance: str = "pega"
    listen_host: str = "0.0.0.0"
    listen_port: int = 9464
    cache_ttl_seconds: float = 15.0
    pdc_base_url: str | None = None
    pdc_metrics_path: str = "/prweb/api/v1/monitoring"
    pdc_timeout_seconds: float = 10.0
    pdc_verify_tls: bool = True
    pdc_auth_mode: str = "none"
    pdc_username: str | None = None
    pdc_password: str | None = None
    pdc_bearer_token: str | None = None
    pdc_extra_headers: dict[str, str] = field(default_factory=dict)
    jmx_exporter_url: str | None = None
    jmx_timeout_seconds: float = 5.0

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            metric_prefix=os.getenv("METRIC_PREFIX", "pega"),
            environment=os.getenv("EXPORTER_ENVIRONMENT", "dev"),
            instance=os.getenv("EXPORTER_INSTANCE", "pega"),
            listen_host=os.getenv("LISTEN_HOST", "0.0.0.0"),
            listen_port=_env_int("LISTEN_PORT", 9464),
            cache_ttl_seconds=_env_float("CACHE_TTL_SECONDS", 15.0),
            pdc_base_url=os.getenv("PDC_BASE_URL"),
            pdc_metrics_path=os.getenv("PDC_METRICS_PATH", "/prweb/api/v1/monitoring"),
            pdc_timeout_seconds=_env_float("PDC_TIMEOUT_SECONDS", 10.0),
            pdc_verify_tls=_env_bool("PDC_VERIFY_TLS", True),
            pdc_auth_mode=os.getenv("PDC_AUTH_MODE", "none").lower(),
            pdc_username=os.getenv("PDC_USERNAME"),
            pdc_password=os.getenv("PDC_PASSWORD"),
            pdc_bearer_token=os.getenv("PDC_BEARER_TOKEN"),
            pdc_extra_headers=_env_json_object("PDC_EXTRA_HEADERS_JSON"),
            jmx_exporter_url=os.getenv("JMX_EXPORTER_URL"),
            jmx_timeout_seconds=_env_float("JMX_TIMEOUT_SECONDS", 5.0),
        )

    @property
    def static_labels(self) -> dict[str, str]:
        return {
            "environment": self.environment,
            "instance": self.instance,
        }

    @property
    def has_pdc(self) -> bool:
        return bool(self.pdc_base_url)

    @property
    def has_jmx(self) -> bool:
        return bool(self.jmx_exporter_url)

    @property
    def has_sources(self) -> bool:
        return self.has_pdc or self.has_jmx
