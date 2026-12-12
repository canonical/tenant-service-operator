## 1. Metadata, Dependencies, and Constants

- [x] 1.1 Add `authorization-service-public-info` requires relation (`interface: authorization_service_public_info`, `limit: 1`, `optional: true`) to `charmcraft.yaml`, and add `authorization-service-public-info` to `requires` in `terraform/outputs.tf`.
- [x] 1.2 Add `authorization-service-public-info` (`git+https://github.com/canonical/authorization-service-operator@6347ee5ef43c2a61a59121fdf18875739bb586da#subdirectory=interfaces/authorization_service_public_info`) to `pyproject.toml` and update `uv.lock`.
- [x] 1.3 In `src/constants.py` and `src/env_vars.py`, add `AUTHORIZATION_SERVICE_PUBLIC_INFO_INTEGRATION_NAME = "authorization-service-public-info"`, `NOOP_PUBLISHING_MODE = "noop"`, `STANDALONE_PUBLISHING_MODE = "standalone"`, and default environment variables (`PERMISSIONS_PUBLISHING_MODE: NOOP_PUBLISHING_MODE`, `AUTHORIZATION_SERVICE_GRPC_ADDRESS`, `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, `SERVICE_CLIENT_SECRET`) in `DEFAULT_CONTAINER_ENV`.

## 2. Integrations

- [x] 2.1 In `src/integrations.py`, add `AuthorizationServicePublicInfoData` implementing `EnvVarConvertible` (`to_env_vars()` returning `PERMISSIONS_PUBLISHING_MODE="standalone"`, `AUTHORIZATION_SERVICE_GRPC_ADDRESS`, `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, `SERVICE_CLIENT_SECRET`) loaded from `AuthorizationServicePublicInfoRequirer` (`host:port`) and `OAuthRequirer`.

## 3. Charm Orchestration and Status Gating

- [x] 3.1 In `src/utils.py`, add relation existence and readiness conditions (`authorization_service_public_info_integration_exists`, `oauth_integration_exists`, and `standalone_mode_is_ready`).
- [x] 3.2 In `src/charm.py` and `src/services.py`, instantiate the `authorization-service-public-info` requirer, observe its updated/removed events, include `AuthorizationServicePublicInfoData` in `_pebble_layer` only when `authorization-service-public-info` is integrated, gate Pebble planning via `_ensure_standalone_mode` (just before `_ensure_tls` in `_holistic_handler`, stopping the workload service when standalone prerequisites are not met), and update `_collect_integration_statuses()` / `_collect_standalone_statuses()` to report `BlockedStatus` or `WaitingStatus` when `authorization-service-public-info` is integrated and prerequisites (`authorization-service-public-info` or `oauth`) are missing or not ready.

## 4. Unit Tests and Verification

- [x] 4.1 In `tests/unit/test_integrations.py`, add unit tests for `OAuthProviderData` and `AuthorizationServicePublicInfoData` environment variable mapping.
- [x] 4.2 In `tests/unit/conftest.py` and `tests/unit/test_charm.py`, add Scenario unit tests covering `noop` mode (omitting `SERVICE_*` credentials), `standalone` mode happy path, missing/unready `authorization-service-public-info` and `oauth` relations in `standalone` mode, stopping the workload service when `oauth` is missing/broken in `standalone` mode, and transitioning back to `noop` mode when `authorization-service-public-info` is broken.
- [x] 4.3 Run `tox -e fmt`, `tox -e lint`, `tox -e unit`, and `openspec validate --all --strict` to verify all checks pass.
