## Why

Upstream `tenant-service` ([canonical/tenant-service#208](https://github.com/canonical/tenant-service/pull/208)) introduces configurable permission-event publishing via `PERMISSIONS_PUBLISHING_MODE` (`noop` and `standalone` over gRPC, alongside `platform` for Kafka), authenticating outgoing `PermissionIngestionService/IngestPermissionUpdate` gRPC requests with OAuth2 client credentials (`SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, `SERVICE_CLIENT_SECRET`, `SERVICE_TOKEN_SCOPES`) against the target `AUTHORIZATION_SERVICE_GRPC_ADDRESS`. The `tenant-service-operator` charm needs to derive `PERMISSIONS_PUBLISHING_MODE` from its Juju relations and obtain the Authorization Service Listener gRPC address over a dedicated non-sensitive Juju relation (`authorization-service-public-info`) rather than `authorization-service-info` (which carries sensitive database credentials).

## What Changes

- Add the `authorization-service-public-info` requires relation (`interface: authorization_service_public_info`, `limit: 1`, `optional: true`) in `charmcraft.yaml` and `terraform/outputs.tf`, consumed via `AuthorizationServicePublicInfoRequirer` from `authorization_service_public_info` (`interfaces/authorization_service_public_info` in `authorization-service-operator`) to connect to `authorization-service-listener-operator` (which serves `PermissionIngestionService/IngestPermissionUpdate` on `:9091`).
- Derive `PERMISSIONS_PUBLISHING_MODE` automatically from relation presence: `"noop"` by default in `DEFAULT_CONTAINER_ENV` when `authorization-service-public-info` is not integrated, and `"standalone"` when `authorization-service-public-info` is integrated.
- Add `AuthorizationServicePublicInfoData` in `src/integrations.py` (included in `_pebble_layer` only when `authorization-service-public-info` is integrated) to populate `PERMISSIONS_PUBLISHING_MODE="standalone"`, `AUTHORIZATION_SERVICE_GRPC_ADDRESS` (from the bare `host:port` `grpc_url`), and `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, and `SERVICE_CLIENT_SECRET` (from the `oauth` relation) without polluting the Pebble layer in `noop` mode.
- Gate Pebble planning via `_ensure_standalone_mode` (just before `_ensure_tls` in `_holistic_handler`) and report unit status in `src/charm.py` and `src/utils.py` when `authorization-service-public-info` is integrated, blocking if `oauth` is missing, waiting until `authorization-service-public-info` (`grpc_url`) and `oauth` client credentials are ready, and stopping the workload service if standalone prerequisites are not satisfied.

## Capabilities

### New Capabilities
- `standalone-permission-publishing`: Relation-driven mode selection (`noop` vs `standalone`), relation wiring (`authorization-service-public-info` and `oauth` client credentials), environment variable mapping, and status/readiness gating for `standalone` permission event publishing mode.

### Modified Capabilities
<!-- None -->

## Impact

- **Charm metadata & Terraform**: `charmcraft.yaml` (`requires.authorization-service-public-info`) and `terraform/outputs.tf`.
- **Dependencies**: `pyproject.toml` and `uv.lock` (adding `authorization-service-public-info` (`interfaces/authorization_service_public_info` in `authorization-service-operator`) for the `authorization-service-public-info` relation interface).
- **Charm source code**: `src/constants.py`, `src/env_vars.py`, `src/integrations.py`, `src/utils.py`, `src/charm.py`, and `src/services.py`.
- **Tests**: Unit tests in `tests/unit/` (`conftest.py`, `test_integrations.py`, `test_charm.py`).
