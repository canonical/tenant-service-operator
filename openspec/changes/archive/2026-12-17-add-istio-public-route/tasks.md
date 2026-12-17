## 1. Relation

- [x] 1.1 Add the optional `public-route` relation (`istio_ingress_route`, limit 1) to `charmcraft.yaml` and to `terraform/outputs.tf`
- [x] 1.2 Add `charmlibs-interfaces-istio-ingress-route` 1.0.2 to `pyproject.toml` and `uv.lock`

## 2. Route

- [x] 2.1 Add `PUBLIC_ROUTE_INTEGRATION_NAME`, `API_PATH_PREFIXES` and the ingress listener ports to `src/constants.py`
- [x] 2.2 Add `PublicRouteData` to `src/integrations.py`
- [x] 2.3 Observe the relation and add `_ensure_public_route()` to the reconciliation in `src/charm.py`

## 3. Tests

- [x] 3.1 Check the route that the leader submits on a gateway with TLS
