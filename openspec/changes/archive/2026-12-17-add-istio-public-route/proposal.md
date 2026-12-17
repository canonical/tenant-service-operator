## Why

The management API of tenant-service must be reachable through an Istio gateway that sends each request to the Authorization Service for a check. The charm can expose the API only through Traefik (`internal-route`).

## What Changes

- **Add** the optional relation `public-route` (interface `istio_ingress_route`, limit 1).
- **Add** `PublicRouteData` in `src/integrations.py`: one HTTP route with a prefix match for `/api/v0/tenants`, `/api/v0/users` and `/api/v0/me/tenants`, to the HTTP port of the service, with no path rewrite. The listener port is 443 when the gateway has TLS, else 80.
- **Add** `_ensure_public_route()` to the reconciliation: the leader submits the route when the relation is ready.
- **Add** `public-route` to the `requires` output of the Terraform module.

The relation to Traefik does not change.

## Capabilities

### New Capabilities

- `istio-public-route`: the management API on a public Istio gateway.

### Modified Capabilities

*(none)*

## Impact

- **`charmcraft.yaml`**, **`terraform/outputs.tf`**: the new relation.
- **`pyproject.toml`**, **`uv.lock`**: `charmlibs-interfaces-istio-ingress-route` 1.0.2.
- **`src/constants.py`**, **`src/integrations.py`**, **`src/charm.py`**: the route.
- **`tests/unit/test_charm.py`**: the route that the leader submits.
- The charm does not authorize requests. The operator relates `public-route` to a gateway endpoint that checks each request with the Authorization Service.
