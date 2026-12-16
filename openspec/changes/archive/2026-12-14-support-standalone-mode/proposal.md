## Why

Upstream `tenant-service` ([canonical/tenant-service#208](https://github.com/canonical/tenant-service/pull/208)) introduces configurable permission-event publishing via `PERMISSIONS_PUBLISHING_MODE` (`noop` and `standalone` over gRPC, alongside `platform` for Kafka), authenticating outgoing `PermissionIngestionService/IngestPermissionUpdate` gRPC requests with OAuth2 client credentials (`SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, `SERVICE_CLIENT_SECRET`, `SERVICE_TOKEN_SCOPES`) against the target `AUTHORIZATION_SERVICE_GRPC_ADDRESS`. The `tenant-service-operator` charm needs to derive `PERMISSIONS_PUBLISHING_MODE` from its Juju relations, obtain the Authorization Service Listener gRPC address over a dedicated non-sensitive Juju relation (`permission-ingestion` using `authorization_service_listener_info`) rather than `authorization-service-info` (which carries sensitive database credentials), and publish its Hydra OAuth2 `client_id` to the listener.

## What Changes

- Add the `permission-ingestion` requires relation (`interface: authorization_service_listener_info`, `limit: 1`, `optional: true`) in `charmcraft.yaml` and `terraform/outputs.tf`, consumed via `AuthorizationServiceListenerInfoRequirer` from `authorization_service_listener_info` (`interfaces/authorization_service_listener_info` in `authorization-service-listener-operator`) to connect to `authorization-service-listener-operator` (which serves `PermissionIngestionService/IngestPermissionUpdate` on `:9091`) and publish this charm's Hydra `client_id`.
- Derive `PERMISSIONS_PUBLISHING_MODE` automatically from relation presence: `"noop"` by default in `DEFAULT_CONTAINER_ENV` when `permission-ingestion` is not integrated, and `"standalone"` when `permission-ingestion` is integrated.
- Add `OAuthServiceCredentials` and `PermissionIngestionData` in `src/integrations.py` (included in `_pebble_layer` only when `permission-ingestion` is integrated and standalone prerequisites are ready) to populate `PERMISSIONS_PUBLISHING_MODE="standalone"`, `AUTHORIZATION_SERVICE_GRPC_ADDRESS` (from the bare `host:port` `grpc_url`), and `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, and `SERVICE_CLIENT_SECRET` (from the `oauth` relation) without injecting them into the Pebble layer in `noop` mode.
- Report unit status via `standalone_mode_status` in `src/utils.py` and `src/charm.py` when `permission-ingestion` is integrated, blocking if `oauth` is missing and waiting until `permission-ingestion` (`grpc_url`) and `oauth` client credentials are ready, while falling back to `noop` mode in the Pebble layer without stopping the workload so webhooks, token hooks, the management API, and unrelated Pebble updates remain available.

## Capabilities

### New Capabilities
- `standalone-permission-publishing`: Relation-driven mode selection (`noop` vs `standalone`), relation wiring (`permission-ingestion` and `oauth` client credentials), environment variable mapping, and status/readiness gating for `standalone` permission event publishing mode.

### Modified Capabilities
<!-- None -->

## Impact

- **Charm metadata & Terraform**: `charmcraft.yaml` (`requires.permission-ingestion`) and `terraform/outputs.tf`.
- **Dependencies**: `pyproject.toml` and `uv.lock` (adding `authorization-service-listener-info` from `authorization-service-listener-operator`).
- **Charm source code**: `src/constants.py`, `src/env_vars.py`, `src/integrations.py`, `src/utils.py`, `src/charm.py`, and `src/services.py`.
- **Tests**: Unit tests in `tests/unit/` (`conftest.py`, `test_integrations.py`, `test_charm.py`).
