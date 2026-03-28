# Pega Observability Pack Architecture

## Problem Framing

The source document describes a cross-platform observability requirement:

- Pega remains the system producing runtime telemetry and logs.
- Prometheus and Grafana should consume metrics without embedding Prometheus-specific behavior into Pega internals.
- Splunk should ingest Pega logs through operationally supported paths.
- The deployment model must work for client-managed Kubernetes first, with on-prem and hybrid variants still possible.

## Boundary Decisions

- Pega owns workflow, case processing, and native telemetry generation.
- The exporter owns telemetry normalization, Prometheus exposition, source health reporting, and deployment packaging.
- JMX is treated as an optional adjunct source, not the primary contract, because cloud restrictions often make direct JMX customization harder than PDC-style API access.
- Splunk log shipping stays operationally separate from the metrics path.

## Sequence

```mermaid
flowchart LR
    P["Pega Platform"] --> PDC["PDC REST Endpoint"]
    P --> JMX["JMX Exporter Endpoint (Optional)"]
    P --> LOGS["Pega Log Files"]
    PDC --> EXP["Observability Exporter"]
    JMX --> EXP
    EXP --> PROM["Prometheus"]
    PROM --> GRAF["Grafana"]
    LOGS --> SPLUNK["Splunk"]
```

## Exporter Behavior

The exporter intentionally uses a generic transformation strategy:

1. Poll the configured PDC endpoint on scrape with short-lived caching.
2. Walk the JSON payload recursively.
3. Convert numeric leaves into Prometheus metrics with a `pega_pdc_` prefix.
4. When the payload contains `name` or `metric` plus `value`, prefer that semantic name over a raw JSON path.
5. Attach static labels for `environment` and `instance`.
6. Merge optional JMX exporter text into the same response.
7. Expose exporter-native source health metrics such as `pega_observability_source_up`.

This is deliberate because the document specified an integration pattern, but not a frozen PDC response schema.

## Deployment Shape

- Local and VM mode: run the Python process directly, point Prometheus at the host and port, and use Splunk Universal Forwarder for logs.
- Kubernetes mode: deploy the service with Helm, expose it through a ClusterIP Service, and optionally create a `ServiceMonitor`.
- Optional JMX mode: run a JMX exporter separately or as a sidecar and set `JMX_EXPORTER_URL`.

## Operational Notes

- `/healthz` confirms the process is alive.
- `/readyz` requires at least one configured source and a recent successful scrape.
- `/metrics` always includes exporter status metrics so Prometheus can alert on telemetry loss itself.
- Splunk examples are intentionally on-prem oriented because Pega Cloud log export patterns vary by managed environment controls.

## Main Assumption To Validate In A Real Rollout

The next concrete environment task is confirming the exact PDC payload contract and authentication model. Once that is known, the only likely code refinement is tightening the metric naming and dashboard queries around that real schema.
