## Context

In `canonical/tenant-service#208`, the `tenant-service` workload added support for `standalone` permission event publishing over the Authorization Service `PermissionIngestionService/IngestPermissionUpdate` gRPC endpoint, replacing `KAFKA_ENABLED` with `PERMISSIONS_PUBLISHING_MODE` (`noop`, `platform`, `standalone`). When `PERMISSIONS_PUBLISHING_MODE=standalone`, `tenant-service` requires:
- `AUTHORIZATION_SERVICE_GRPC_ADDRESS`: The `host:port` address of the Authorization Service Listener gRPC server (which registers `PermissionIngestionService/IngestPermissionUpdate` in `cmd/listen.go` on port `9091`).
- `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, `SERVICE_CLIENT_SECRET` (and optionally `SERVICE_TOKEN_SCOPES`): Ory Hydra OAuth2 client-credentials configuration used to obtain and refresh Bearer JWTs attached to outgoing gRPC `IngestPermissionUpdate` calls.
- Optional settings with built-in workload defaults: `AUTHORIZATION_SERVICE_GRPC_TIMEOUT` (`5s`), `AUTHORIZATION_SERVICE_GRPC_WORKERS` (`5`), and `AUTHORIZATION_SERVICE_TLS_ENABLED` (`false`).

In the Charmed Identity Platform architecture, `authorization-service-info` is an internal relation between `authorization-service-operator` (server) and its internal components (worker/listener) that carries sensitive PostgreSQL database credentials (`db_secret_id`, `db_user`, etc.). External services such as `tenant-service` must not consume `authorization-service-info`. Instead, `tenant-service-operator` obtains the Authorization Service Listener gRPC endpoint via a dedicated public relation: `authorization-service-public-info` (interface `authorization_service_public_info`, field `grpc_url` formatted as bare `host:port`, e.g. `authorization-service-listener.<model>.svc.cluster.local:9091`), defined in `authorization_service_public_info` (`interfaces/authorization_service_public_info` in `authorization-service-operator`) and provided by `authorization-service-listener-operator`.

## Goals / Non-Goals

**Goals:**
- Derive `PERMISSIONS_PUBLISHING_MODE` automatically from relations (`"standalone"` when `authorization-service-public-info` is integrated, `"noop"` otherwise) without requiring a redundant config option.
- Integrate with `authorization-service-listener-operator` via the `authorization-service-public-info` relation (`interface: authorization_service_public_info`) from `authorization_service_public_info` (`interfaces/authorization_service_public_info` in `authorization-service-operator`) to obtain `grpc_url` and set `AUTHORIZATION_SERVICE_GRPC_ADDRESS`.
- Reuse the existing `oauth` relation (`OAuthRequirer`) to populate `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, and `SERVICE_CLIENT_SECRET` in the workload environment only when in `standalone` mode.
- Enforce readiness and status checks in `standalone` mode so the charm reports `BlockedStatus` if the `oauth` relation is missing, `WaitingStatus` while waiting for `authorization-service-public-info` or `oauth` relation data, and stops the workload service if standalone prerequisites are not met.

**Non-Goals:**
- Supporting `"platform"` (Kafka) permission publishing mode in this change: because the charm does not yet integrate with Kafka (`KAFKA_BROKERS` / `KAFKA_PERMISSIONS_TOPIC`), `"platform"` mode will be derived once a `kafka` relation is added in a future PR.
- Consuming `authorization-service-info` (which exposes sensitive database credentials).
- Adding a separate OAuth relation for service-to-service client credentials.

## Decisions

### 1. Relation-Driven `PERMISSIONS_PUBLISHING_MODE` Selection
- **Decision**: Do not expose a `permissions_publishing_mode` config option in `charmcraft.yaml`. Instead, set `"PERMISSIONS_PUBLISHING_MODE": NOOP_PUBLISHING_MODE` (`"noop"`) in `DEFAULT_CONTAINER_ENV` and override it with `"PERMISSIONS_PUBLISHING_MODE": STANDALONE_PUBLISHING_MODE` (`"standalone"`) via `AuthorizationServicePublicInfoData` when the `authorization-service-public-info` relation exists.
- **Rationale**: In Juju, integrating `tenant-service:authorization-service-public-info` already expresses the operator's intent to publish permissions in `standalone` mode (and in the future, integrating `kafka` will select `platform` mode). Avoiding a separate config option prevents impossible combinations such as configuring `noop` while relating `authorization-service-public-info` or configuring `standalone` without the relation.

### 2. Obtaining `grpc_url` via `authorization-service-public-info` from `authorization-service-listener-operator` and In-Cluster Plaintext gRPC Transport
- **Decision**: Add `authorization-service-public-info` (`interface: authorization_service_public_info`, `limit: 1`, `optional: true`) under `requires` in `charmcraft.yaml` (and in `terraform/outputs.tf`). Consume the relation using `AuthorizationServicePublicInfoRequirer` from `authorization_service_public_info` wrapped in `AuthorizationServicePublicInfoData` (implementing `EnvVarConvertible`) in `src/integrations.py`, mapping `requirer.get_grpc_url()` to `AUTHORIZATION_SERVICE_GRPC_ADDRESS` (defaulting to `""` in `DEFAULT_CONTAINER_ENV`). Leave `AUTHORIZATION_SERVICE_TLS_ENABLED` at its upstream workload default (`false`).
- **Rationale**:
  - `PermissionIngestionService/IngestPermissionUpdate` is registered only in the listener binary (`cmd/listen.go`, run by `authorization-service-listener-operator` on port `9091`), whereas `authorization-service-operator` (`cmd/serve.go`) only serves `PermissionsService`, `ExternalAuthz`, and `RuleIngestionService`. Both charms provide `authorization-service-public-info`; `tenant-service` integrates with `authorization-service-listener` to publish permission updates.
  - **Transport security (`AUTHORIZATION_SERVICE_TLS_ENABLED`)**: Neither `tenant-service-operator`, `authorization-service-operator`, nor `authorization-service-listener-operator` integrates with a service mesh for mTLS, and the listener gRPC server on `:9091` is plaintext (`grpc.NewServer` without transport credentials). Therefore `AUTHORIZATION_SERVICE_TLS_ENABLED` must remain `false` (enabling it would cause the TLS handshake to fail against the plaintext listener). Sending OAuth2 bearer tokens in plaintext over the cluster pod network is an accepted risk until server-side TLS is added on the listener.

### 3. Reusing the `oauth` Relation for `SERVICE_TOKEN_*` Environment Variables Only in `standalone` Mode
- **Decision**: When `authorization-service-public-info` is integrated, `AuthorizationServicePublicInfoData.load(self.authz_public_info_requirer, self.oauth_requirer)` populates:
  - `PERMISSIONS_PUBLISHING_MODE`: `"standalone"`
  - `AUTHORIZATION_SERVICE_GRPC_ADDRESS`: `self.grpc_url`
  - `SERVICE_TOKEN_URL`: `self.token_endpoint`
  - `SERVICE_CLIENT_ID`: `self.client_id`
  - `SERVICE_CLIENT_SECRET`: `self.client_secret`
  When `authorization-service-public-info` is not integrated (`noop` mode), `AuthorizationServicePublicInfoData` is omitted from `_pebble_layer` so those variables remain at their `DEFAULT_CONTAINER_ENV` defaults (`"noop"` and `""`).
- **Rationale**:
  - Keeping `SERVICE_*` and `AUTHORIZATION_SERVICE_GRPC_ADDRESS` out of `_pebble_layer` in `noop` mode ensures that rotating the OAuth client secret in `noop` mode does not unnecessarily restart the workload (including Hydra/Kratos webhooks) and avoids placing the Hydra client secret in the Pebble plan when unused.
  - **Token endpoint URL (`SERVICE_TOKEN_URL`)**: `hydra-operator` constructs `token_endpoint` from Hydra's public URL (`public_url / "oauth2/token"`), so `tenant-service` reaches Hydra via the external ingress URL (requiring `receive-ca-cert` when signed by a private CA), matching `sso-service-operator`. Keeping internal token traffic cluster-internal is a platform-level enhancement for the `oauth` provider.
  - **Upstream listener token verification & scopes (`SERVICE_TOKEN_SCOPES`)**: Unlike `sso-service-operator` (which sets `SERVICE_TOKEN_SCOPES` and registers the target service's `allowed_scope` on its Hydra OAuth client), `tenant-service-operator` omits `SERVICE_TOKEN_SCOPES` because the listener does not check token scopes. Note that end-to-end token acceptance depends on an upstream `authorization-service-listener` update ([canonical/authorization-service-listener-operator#9](https://github.com/canonical/authorization-service-listener-operator/issues/9)) to verify Hydra `client_credentials` tokens (currently `cmd/listen.go` verifies bearer tokens against `EXTAUTHZ_JWK_SET_URL` from `sts-info`).
  - **Note on manual `authn_issuer` config**: When `authorization-service-public-info` is integrated (`standalone` mode), the `oauth` relation is strictly required because `tenant-service` needs OAuth2 client credentials (`SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, `SERVICE_CLIENT_SECRET`) to obtain Bearer tokens for outgoing gRPC requests; manual `authn_issuer` / `authn_jwks_url` configuration cannot be combined with `standalone` mode.

### 4. Holistic Handler & Status Gating in `standalone` Mode
- **Decision**:
  - **Ordering in `_holistic_handler`**: Run `self._ensure_standalone_mode` **just before** `self._ensure_tls` (and after `_ensure_database_migration`). This ensures database migrations still run even if `authorization-service-public-info` or `oauth` is not ready yet, while avoiding a bug where `_ensure_tls` updates the CA bundle in the container on a run that subsequently aborts in `_ensure_standalone_mode` (which would cause the next run to see `update_ca_certs() == False` and skip `force_restart=True`).
  - **Stopping the workload when standalone prerequisites are missing**: In `_ensure_standalone_mode`, if `standalone_mode_is_ready(self)` is `False`, call `self._stop_workload_service()` and return `False`. This stops any previously running `noop` workload when `authorization-service-public-info` is related without ready prerequisites (or when `oauth` is broken while in `standalone` mode), while breaking `authorization-service-public-info` transitions the charm back to `noop` mode and re-plans Pebble.
  - **Status reporting (`_collect_standalone_statuses`)**: When `authorization-service-public-info` relation exists:
    - If `authorization-service-public-info` is not yet ready (`grpc_url` not published) → `WaitingStatus("Waiting for authorization-service-public-info")`.
    - If the `oauth` relation does not exist → `BlockedStatus("Missing integration oauth")`.
    - If the `oauth` relation exists but client credentials (`is_ready()`) are not yet available → `WaitingStatus("Waiting for oauth integration")`.

## Risks / Trade-offs

- **[Risk] Plaintext bearer tokens over the pod network (`AUTHORIZATION_SERVICE_TLS_ENABLED=false`)** → Mitigation: Accepted risk for in-cluster communication until server-side TLS is supported on `authorization-service-listener`'s gRPC server.
- **[Risk] Upstream listener JWKS verification mismatch** → Mitigation: Documented cross-component dependency on `authorization-service` / `authorization-service-listener` ([canonical/authorization-service-listener-operator#9](https://github.com/canonical/authorization-service-listener-operator/issues/9)) to accept Hydra `client_credentials` tokens on `IngestPermissionUpdate`.
- **[Risk] Operator relates or removes `authorization-service-public-info` or `oauth` while workload is running** → Mitigation: `_ensure_standalone_mode` stops the workload whenever standalone prerequisites are incomplete, and breaking `authorization-service-public-info` cleanly re-plans the workload back into `noop` mode.
