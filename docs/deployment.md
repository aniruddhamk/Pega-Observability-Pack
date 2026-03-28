# Deployment Guide

## Recommended Rollout

This project is meant to be shared through your observability stack, not by exposing the exporter directly on the public internet.

Recommended topology:

1. Run the exporter in Kubernetes using the Helm chart.
2. Let Prometheus scrape the exporter service.
3. Let Grafana read from Prometheus.
4. Let Splunk ingest logs from Pega separately.
5. Give users access to Grafana and Splunk through your normal SSO, VPN, or ingress controls.

## GitHub Actions Path

The repo now includes two workflows:

- [`publish-image.yml`](../.github/workflows/publish-image.yml): tests the code and publishes `ghcr.io/<owner>/pega-observability-pack`
- [`deploy-kubernetes.yml`](../.github/workflows/deploy-kubernetes.yml): installs or upgrades the Helm chart in your cluster

## Required GitHub Secrets

Add these repository secrets before running the deploy workflow:

- `KUBE_CONFIG`: full kubeconfig content for the target cluster
- `PDC_BASE_URL`: base URL for the Pega or PDC monitoring endpoint
- `PDC_BEARER_TOKEN`: bearer token for the monitoring endpoint

Alternative auth instead of bearer token:

- `PDC_USERNAME`
- `PDC_PASSWORD`

Optional secrets:

- `GHCR_PULL_USERNAME`: username for a package pull token if your GHCR image stays private
- `GHCR_PULL_TOKEN`: token with `read:packages` for the Kubernetes image pull secret

## Publish The Image

Push to `main`, or run the `Publish Image` workflow manually.

The workflow publishes these tags:

- `latest` on the default branch
- `sha-<commit>`
- `v*` tags when you create Git tags

If you want the cluster to pull the image without an image pull secret, make the GHCR package public after the first push.

## Deploy To Kubernetes

Run the `Deploy Kubernetes` workflow manually and provide:

- `namespace`: usually `pega-observability`
- `environment`: for exporter labels such as `prod`
- `instance`: exporter instance label, for example `pega-prod`
- `image_tag`: `latest` or a specific `sha-...` tag
- `pdc_metrics_path`: defaults to `/prweb/api/v1/monitoring`
- `pdc_verify_tls`: `true` unless your endpoint requires relaxed verification
- `enable_service_monitor`: `true` if you use Prometheus Operator
- `jmx_exporter_url`: optional existing JMX exporter endpoint

The workflow will:

1. Create the namespace if missing.
2. Create or update the PDC auth secret.
3. Optionally create a GHCR image pull secret.
4. Run `helm upgrade --install`.
5. Print pod and service status.

## Manual Helm Path

Use [`values-prod.yaml`](../examples/values-prod.yaml) as a starter and deploy with:

```bash
helm upgrade --install pega-observability ./helm/pega-observability-pack \
  -n pega-observability \
  -f examples/values-prod.yaml
```

## After Deploy

1. Import [`pega-observability-overview.json`](../grafana/dashboards/pega-observability-overview.json) into Grafana.
2. Confirm Prometheus is scraping `/metrics`.
3. Check `/readyz` returns HTTP `200`.
4. Configure Splunk with the starter files in [`splunk`](../splunk).

## Important Constraint

The exporter is deployable as-is, but the exact PDC metric naming may still need refinement once you confirm the real payload contract in your environment.
