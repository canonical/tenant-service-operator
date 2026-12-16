## Context

In `canonical/tenant-service#208`, the `tenant-service` workload added support for `standalone` permission event publishing over the Authorization Service `PermissionIngestionService/IngestPermissionUpdate` gRPC endpoint, replacing `KAFKA_ENABLED` with `PERMISSIONS_PUBLISHING_MODE` (`noop`, `platform`, `standalone`). When `PERMISSIONS_PUBLISHING_MODE=standalone`, `tenant-service` requires:
- `AUTHORIZATION_SERVICE_GRPC_ADDRESS`: The `host:port` address of the Authorization Service Listener gRPC server (which registers `PermissionIngestionService/IngestPermissionUpdate` in `cmd/listen.go` on port `9091`).
- `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, `SERVICE_CLIENT_SECRET` (and optionally `SERVICE_TOKEN_SCOPES`): Ory Hydra OAuth2 client-credentials configuration used to obtain and refresh Bearer JWTs attached to outgoing gRPC `IngestPermissionUpdate` calls.
- Optional settings with built-in workload defaults: `AUTHORIZATION_SERVICE_GRPC_TIMEOUT` (`5s`), `AUTHORIZATION_SERVICE_GRPC_WORKERS` (`5`), and `AUTHORIZATION_SERVICE_TLS_ENABLED` (`false`).

In the Charmed Identity Platform architecture, `authorization-service-info` is an internal relation between `authorization-service-operator` (server) and its internal components (worker/listener) that carries sensitive PostgreSQL database credentials (`db_secret_id`, `db_user`, etc.). External services such as `tenant-service` must not consume `authorization-service-info`. Instead, `tenant-service-operator` obtains the Authorization Service Listener gRPC endpoint via a dedicated relation: `permission-ingestion` (interface `authorization_service_listener_info`, field `grpc_url` formatted as bare `host:port`, e.g. `authorization-service-listener.<model>.svc:9091`), defined in `authorization_service_listener_info` (`interfaces/authorization_service_listener_info` in `authorization-service-listener-operator`) and provided by `authorization-service-listener-operator`. `tenant-service-operator` also publishes its Hydra OAuth2 `client_id` on this relation so the listener can enforce known-client caller verification.

## Goals / Non-Goals

**Goals:**
- Derive `PERMISSIONS_PUBLISHING_MODE` automatically from relations (`"standalone"` when `permission-ingestion` is integrated, `"noop"` otherwise) without requiring a redundant config option.
- Integrate with `authorization-service-listener-operator` via the `permission-ingestion` relation (`interface: authorization_service_listener_info`) to obtain `grpc_url`, set `AUTHORIZATION_SERVICE_GRPC_ADDRESS`, and publish this charm's Hydra `client_id`.
- Reuse the existing `oauth` relation (`OAuthRequirer`) to populate `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, and `SERVICE_CLIENT_SECRET` in the workload environment only when in `standalone` mode.
- Enforce readiness and status checks in `standalone` mode so the charm reports `BlockedStatus` if the `oauth` relation is missing and `WaitingStatus` while waiting for `permission-ingestion` or `oauth` relation data, falling back to `noop` mode in the Pebble layer without stopping the workload.

**Non-Goals:**
- Supporting `"platform"` (Kafka) permission publishing mode in this change: because the charm does not yet integrate with Kafka (`KAFKA_BROKERS` / `KAFKA_PERMISSIONS_TOPIC`), `"platform"` mode will be derived once a `kafka` relation is added in a future PR.
- Consuming `authorization-service-info` (which exposes sensitive database credentials).
- Adding a separate OAuth relation for service-to-service client credentials.

## Decisions

### 1. Relation-Driven `PERMISSIONS_PUBLISHING_MODE` Selection
- **Decision**: Do not expose a `permissions_publishing_mode` config option in `charmcraft.yaml`. Instead, set `"PERMISSIONS_PUBLISHING_MODE": NOOP_PUBLISHING_MODE` (`"noop"`) in `DEFAULT_CONTAINER_ENV` and override it with `"PERMISSIONS_PUBLISHING_MODE": STANDALONE_PUBLISHING_MODE` (`"standalone"`) via `PermissionIngestionData` when the `permission-ingestion` relation exists.
- **Rationale**: In Juju, integrating `tenant-service:permission-ingestion` already expresses the operator's intent to publish permissions in `standalone` mode (and in the future, integrating `kafka` will select `platform` mode). Avoiding a separate config option prevents impossible combinations such as configuring `noop` while relating `permission-ingestion` or configuring `standalone` without the relation.

### 2. Obtaining `grpc_url` via `permission-ingestion` (`authorization_service_listener_info`) and In-Cluster Plaintext gRPC Transport
- **Decision**: Add `permission-ingestion` (`interface: authorization_service_listener_info`, `limit: 1`, `optional: true`) under `requires` in `charmcraft.yaml` (and in `terraform/outputs.tf`). Consume the relation using `AuthorizationServiceListenerInfoRequirer` from `authorization_service_listener_info` wrapped in `PermissionIngestionData` (implementing `EnvVarConvertible`) in `src/integrations.py`, mapping `requirer.get_grpc_url()` to `AUTHORIZATION_SERVICE_GRPC_ADDRESS` (defaulting to `""` in `DEFAULT_CONTAINER_ENV`). Publish `client_id` into `permission-ingestion` application data whenever `oauth` client credentials are ready. Leave `AUTHORIZATION_SERVICE_TLS_ENABLED` at its upstream workload default (`false`).
- **Rationale**:
  - `PermissionIngestionService/IngestPermissionUpdate` is registered only in the listener binary (`cmd/listen.go`, run by `authorization-service-listener-operator` on port `9091`), whereas `authorization-service-operator` (`cmd/serve.go`) only serves `PermissionsService`, `ExternalAuthz`, and `RuleIngestionService`. Using a dedicated `authorization_service_listener_info` interface prevents Juju from accepting `juju integrate tenant-service authorization-service` by mistake.
  - **Transport security (`AUTHORIZATION_SERVICE_TLS_ENABLED`)**: Neither `tenant-service-operator`, `authorization-service-operator`, nor `authorization-service-listener-operator` integrates with a service mesh for mTLS, and the listener gRPC server on `:9091` is plaintext (`grpc.NewServer` without transport credentials). Therefore `AUTHORIZATION_SERVICE_TLS_ENABLED` must remain `false` (enabling it would cause the TLS handshake to fail against the plaintext listener). Sending OAuth2 bearer tokens in plaintext over the cluster pod network is an accepted risk until server-side TLS is added on the listener.

### 3. Reusing the `oauth` Relation for `SERVICE_TOKEN_*` Environment Variables Only in `standalone` Mode
- **Decision**: When `permission-ingestion` is integrated and standalone prerequisites are ready, `PermissionIngestionData.load(self.permission_ingestion_requirer, self.oauth_integration.get_service_credentials())` populates:
  - `PERMISSIONS_PUBLISHING_MODE`: `"standalone"`
  - `AUTHORIZATION_SERVICE_GRPC_ADDRESS`: `self.grpc_url`
  - `SERVICE_TOKEN_URL`: `self.token_endpoint`
  - `SERVICE_CLIENT_ID`: `self.client_id`
  - `SERVICE_CLIENT_SECRET`: `self.client_secret`
  When `permission-ingestion` is not integrated (`noop` mode) or standalone prerequisites are not yet ready, `PermissionIngestionData` is omitted from `_pebble_layer` so `PERMISSIONS_PUBLISHING_MODE` remains `"noop"` from `DEFAULT_CONTAINER_ENV` and `AUTHORIZATION_SERVICE_GRPC_ADDRESS` / `SERVICE_*` are omitted from the Pebble layer.
- **Rationale**:
  - Keeping `SERVICE_*` and `AUTHORIZATION_SERVICE_GRPC_ADDRESS` out of `_pebble_layer` in `noop` mode ensures that rotating the OAuth client secret in `noop` mode does not unnecessarily restart the workload (including Hydra/Kratos webhooks) and avoids placing the Hydra client secret in the Pebble plan when unused.
  - **Token endpoint URL (`SERVICE_TOKEN_URL`)**: `hydra-operator` constructs `token_endpoint` from Hydra's public URL (`public_url / "oauth2/token"`), so `tenant-service` reaches Hydra via the external ingress URL (requiring `receive-ca-cert` when signed by a private CA), matching `sso-service-operator`. Keeping internal token traffic cluster-internal is tracked in `canonical/hydra-operator#714`.
  - **Upstream listener dependencies**: End-to-end standalone publishing depends on `canonical/authorization-service-listener-operator#8` (providing `authorization_service_listener_info`), `canonical/authorization-service-listener-operator#9` / `#10` (switching the listener from `sts-info` to `oauth` JWKS verification), and extending `#9` + `canonical/authorization-service` `cmd/listen.go` to enforce the known-client (`sub == client_id`) check.
  - **Note on manual `authn_issuer` config**: When `permission-ingestion` is integrated (`standalone` mode), the `oauth` relation is strictly required because `tenant-service` needs OAuth2 client credentials (`SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, `SERVICE_CLIENT_SECRET`) to obtain Bearer tokens for outgoing gRPC requests; `oauth` overrides manual `authn_issuer` / `authn_jwks_url` configuration.

### 4. Holistic Handler & Status Reporting in `standalone` Mode
- **Decision**:
  - **Fallback to `noop` when standalone prerequisites are unmet**: `_holistic_handler` always runs `_sync_permission_ingestion_client_id()` (leader-only) and does **not** gate `_ensure_tls` or `plan()` on standalone readiness. Instead, `_pebble_layer` includes `PermissionIngestionData` only when `permission_ingestion_integration_exists(self) and standalone_mode_is_ready(self)`. When prerequisites are missing or unready, Pebble plans in `"noop"` mode (clearing any stale `SERVICE_*` credentials and `AUTHORIZATION_SERVICE_GRPC_ADDRESS`) while keeping the management API, Hydra token hook, Kratos webhooks, DB/config/TLS updates, and migrations running.
  - **Status reporting (`standalone_mode_status`)**: When `permission-ingestion` relation exists (checked in priority order):
    - If the `oauth` relation does not exist → `BlockedStatus("Missing integration oauth")`.
    - If `permission-ingestion` is not yet ready (`grpc_url` not published) → `WaitingStatus("Waiting for permission-ingestion")`.
    - If the `oauth` relation exists but client credentials (`OAuthServiceCredentials.is_ready`) are not yet available → `WaitingStatus("Waiting for oauth integration")`.

## Risks / Trade-offs

- **[Risk] Plaintext bearer tokens over the pod network (`AUTHORIZATION_SERVICE_TLS_ENABLED=false`)** → Mitigation: Accepted risk for in-cluster communication until server-side TLS is supported on `authorization-service-listener`'s gRPC server.
- **[Risk] Upstream listener dependencies not yet landed** → Mitigation: Documented cross-component dependencies on `canonical/authorization-service-listener-operator#8`, `#9` (`#10`), and `canonical/authorization-service` (`cmd/listen.go` known-client check). Until those land, relating `permission-ingestion` yields an Active unit whose events are rejected by the listener.
- **[Risk] Permission events are not published while degraded in `noop` fallback** → Mitigation: Falling back to `noop` preserves the management API, Hydra token hook, Kratos webhooks, and unrelated Pebble updates (DB credentials, TLS certs, auth config) while immediately clearing stale `SERVICE_*` credentials and reporting `BlockedStatus`/`WaitingStatus`.
