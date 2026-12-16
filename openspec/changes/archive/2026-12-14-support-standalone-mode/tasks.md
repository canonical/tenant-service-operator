## 1. Metadata, Dependencies, and Constants

- [x] 1.1 Add `permission-ingestion` requires relation (`interface: authorization_service_listener_info`, `limit: 1`, `optional: true`) in `charmcraft.yaml`, and add `permission-ingestion` to `requires` in `terraform/outputs.tf`.
- [x] 1.2 Add `authorization-service-listener-info` to `pyproject.toml` and update `uv.lock`.
- [x] 1.3 In `src/constants.py` and `src/env_vars.py`, add `PERMISSION_INGESTION_INTEGRATION_NAME = "permission-ingestion"`, `NOOP_PUBLISHING_MODE = "noop"`, `STANDALONE_PUBLISHING_MODE = "standalone"`, and `"PERMISSIONS_PUBLISHING_MODE": NOOP_PUBLISHING_MODE` in `DEFAULT_CONTAINER_ENV` (omitting standalone-only `AUTHORIZATION_SERVICE_GRPC_ADDRESS` and `SERVICE_*` keys in `noop` mode).

## 2. Integrations

- [x] 2.1 In `src/integrations.py`, add `OAuthServiceCredentials` (cached via `OAuthIntegration._cached_provider_info`) and `PermissionIngestionData` implementing `EnvVarConvertible` (`to_env_vars()` returning `PERMISSIONS_PUBLISHING_MODE="standalone"`, `AUTHORIZATION_SERVICE_GRPC_ADDRESS`, `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, `SERVICE_CLIENT_SECRET`) loaded from `AuthorizationServiceListenerInfoRequirer` (`host:port`) and `OAuthServiceCredentials`.

## 3. Charm Orchestration and Status Reporting

- [x] 3.1 In `src/utils.py`, add relation existence and readiness helpers (`permission_ingestion_integration_exists`, `oauth_integration_exists`, `standalone_mode_status`, and `standalone_mode_is_ready`).
- [x] 3.2 In `src/charm.py` and `src/services.py`, instantiate `AuthorizationServiceListenerInfoRequirer` on `permission-ingestion`, observe its `ready`/`changed`/`removed` events, publish/clear `client_id` from `oauth` (leader-only), include `PermissionIngestionData` in `_pebble_layer` only when `permission-ingestion` is integrated and `standalone_mode_is_ready(self)` is true (falling back to `noop` mode when prerequisites are unmet), and report `standalone_mode_status(self)` in `_collect_integration_statuses()`.

## 4. Unit Tests, Verification, and Archive

- [x] 4.1 In `tests/unit/test_integrations.py`, add unit tests for `OAuthProviderData`, `OAuthServiceCredentials`, `OAuthIntegration`, and `PermissionIngestionData`.
- [x] 4.2 In `tests/unit/conftest.py` and `tests/unit/test_charm.py`, add Scenario unit tests covering `noop` mode, `standalone` mode happy path (including `client_id` publishing), missing/unready `permission-ingestion` and `oauth` relations in `standalone` mode (verifying `noop` fallback without stopping the workload), clearing `client_id` and `SERVICE_*` env vars when `oauth` breaks, and transitioning back to `noop` mode when `permission-ingestion` is broken.
- [x] 4.3 Run `tox -e fmt`, `tox -e lint`, `tox -e unit`, and `openspec validate --all --strict` to verify all checks pass.
- [x] 4.4 Archive `support-standalone-mode` with `openspec archive support-standalone-mode --yes`.
