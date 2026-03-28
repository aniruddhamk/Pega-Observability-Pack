# Pega Observability Pack

Pega Observability Pack is a concrete starter implementation of the design in `Pega Observability Pack – Design & Implementation.docx`. It turns Pega runtime telemetry into Prometheus-scrapeable metrics, provides deployment assets for Kubernetes and Helm, includes a Grafana dashboard starter, and ships Splunk forwarding examples for log ingestion.

## What This Repo Now Contains

- A Python exporter that polls a PDC-style REST endpoint and exposes `/metrics`, `/healthz`, and `/readyz`
- Optional federation of a JMX exporter endpoint into the same Prometheus scrape target
- Helm assets for Kubernetes deployment with an optional `ServiceMonitor`
- A Grafana dashboard starter for Pega health, throughput, queue depth, and JVM visibility
- Splunk Universal Forwarder examples for on-prem log collection
- Architecture notes and sample runtime payloads

## Architecture Summary

The implementation keeps Pega responsible for workflow and telemetry ownership, while moving external observability concerns into a separate service boundary:

1. Pega Diagnostic Center or a PDC-style monitoring endpoint provides JSON telemetry.
2. This exporter polls that endpoint, normalizes numeric values into Prometheus samples, and exposes them at `/metrics`.
3. If a JMX exporter endpoint already exists, the service can federate those metrics into the same scrape response.
4. Prometheus scrapes one target, Grafana reads from Prometheus, and Splunk ingests Pega logs separately.

That keeps the integration pull-based and cloud-friendly, which matches the document's client-managed deployment guidance.

## Run Locally

The local environment already has FastAPI and Uvicorn installed, so you can run the service directly:

```bash
PYTHONPATH=src python3 -m pega_observability_pack
```

The exporter listens on `http://127.0.0.1:9464` by default.

Useful endpoints:

- `/metrics`
- `/healthz`
- `/readyz`

Use [`examples/runtime.env`](examples/runtime.env) as a starting point for PDC and JMX configuration.

## Test

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Deploy

The recommended shared deployment path is:

1. Publish the container image to GHCR with the GitHub Actions workflow in [`publish-image.yml`](.github/workflows/publish-image.yml).
2. Deploy the Helm chart to Kubernetes with the workflow in [`deploy-kubernetes.yml`](.github/workflows/deploy-kubernetes.yml).
3. Point Prometheus at the installed exporter and import the Grafana dashboard.

Detailed setup, required secrets, and rollout steps are in [`deployment.md`](docs/deployment.md).

## Repo Guide

- Exporter code: [`src/pega_observability_pack`](src/pega_observability_pack)
- Helm chart: [`helm/pega-observability-pack`](helm/pega-observability-pack)
- Grafana dashboard: [`grafana/dashboards/pega-observability-overview.json`](grafana/dashboards/pega-observability-overview.json)
- Splunk assets: [`splunk`](splunk)
- Architecture notes: [`docs/architecture.md`](docs/architecture.md)
- Static overview page: [`index.html`](index.html)

## Important Assumption

The supplied document describes the PDC integration shape but not a guaranteed payload contract. Because of that, the exporter intentionally uses a resilient numeric-flattening strategy instead of hard-coding one undocumented JSON schema. When you connect it to a real PDC endpoint, the most likely follow-up will be tightening the field naming and dashboard queries for your environment's exact payload.
