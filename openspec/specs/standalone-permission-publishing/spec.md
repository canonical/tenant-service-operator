# standalone-permission-publishing Specification

## Purpose

Governs relation-driven `noop` vs `standalone` permission event publishing in `tenant-service-operator`, wiring `permission-ingestion` (`authorization_service_listener_info`) and `oauth` client credentials while keeping the `noop` workload online when standalone prerequisites are unready.

## Requirements

### Requirement: Relation-Driven Permissions Publishing Mode
The charm SHALL derive the `PERMISSIONS_PUBLISHING_MODE` workload environment variable from relation presence: `"noop"` by default when the `permission-ingestion` relation is absent, and `"standalone"` when the `permission-ingestion` relation is present.

#### Scenario: Default noop mode when permission-ingestion is not integrated
- **WHEN** the `permission-ingestion` relation does not exist
- **THEN** the rendered Pebble layer environment contains `"PERMISSIONS_PUBLISHING_MODE": "noop"` and omits `AUTHORIZATION_SERVICE_GRPC_ADDRESS`, `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, and `SERVICE_CLIENT_SECRET`
- **AND** the charm does not require the `permission-ingestion` or `oauth` relations to start the workload

#### Scenario: Standalone mode when permission-ingestion is integrated
- **WHEN** the `permission-ingestion` relation exists and all standalone prerequisites are satisfied
- **THEN** the rendered Pebble layer environment includes `"PERMISSIONS_PUBLISHING_MODE": "standalone"`

### Requirement: Permission Ingestion Relation Integration
The charm SHALL declare an optional `permission-ingestion` requires relation (`interface: authorization_service_listener_info`, `limit: 1`, `optional: true`) in `charmcraft.yaml` and `terraform/outputs.tf`, set `AUTHORIZATION_SERVICE_GRPC_ADDRESS` from `grpc_url`, and publish its Hydra OAuth2 `client_id`.

#### Scenario: Relation provides grpc_url to workload environment
- **WHEN** the `permission-ingestion` relation is established and publishes a valid `grpc_url` (in `host:port` format, e.g. `authorization-service-listener.testing.svc:9091`)
- **THEN** the rendered Pebble layer environment contains `"AUTHORIZATION_SERVICE_GRPC_ADDRESS": "<grpc_url>"`

#### Scenario: Unready permission-ingestion relation puts charm in waiting status and falls back to noop
- **WHEN** the `permission-ingestion` relation exists but `grpc_url` has not been published yet (or was cleared by the provider)
- **THEN** the charm reports `WaitingStatus("Waiting for permission-ingestion")`
- **AND** the charm runs preparation steps (such as database migrations and TLS updates), plans the Pebble service in `"noop"` mode (omitting `AUTHORIZATION_SERVICE_GRPC_ADDRESS` and `SERVICE_*` credentials) without stopping the workload, and publishes `client_id` if `oauth` is ready

### Requirement: OAuth2 Service Client Credentials for Standalone Mode
When the `permission-ingestion` relation is present, the charm SHALL require the `oauth` relation and SHALL populate `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, and `SERVICE_CLIENT_SECRET` in the Pebble workload environment from the `oauth` relation.

#### Scenario: OAuth relation populates SERVICE_TOKEN_URL, SERVICE_CLIENT_ID, and SERVICE_CLIENT_SECRET in standalone mode
- **WHEN** the `permission-ingestion` relation is present and the `oauth` relation has created a client with non-empty `token_endpoint`, `client_id`, and `client_secret`
- **THEN** the rendered Pebble layer environment includes `"SERVICE_TOKEN_URL": "<token_endpoint>"`, `"SERVICE_CLIENT_ID": "<client_id>"`, and `"SERVICE_CLIENT_SECRET": "<client_secret>"`
- **AND** the leader unit publishes `client_id` to the `permission-ingestion` application databag

#### Scenario: Missing oauth relation when permission-ingestion is integrated blocks the charm and falls back to noop
- **WHEN** the `permission-ingestion` relation exists and the `oauth` relation does not exist
- **THEN** the charm reports `BlockedStatus("Missing integration oauth")`
- **AND** the charm plans the Pebble service in `"noop"` mode without stopping the workload

#### Scenario: Unready oauth relation when permission-ingestion is integrated puts charm in waiting status and falls back to noop
- **WHEN** the `permission-ingestion` relation exists and the `oauth` relation exists but OAuth client credentials are not yet ready or incomplete
- **THEN** the charm reports `WaitingStatus("Waiting for oauth integration")`
- **AND** the charm plans the Pebble service in `"noop"` mode without stopping the workload

#### Scenario: Breaking oauth relation while permission-ingestion is integrated clears client_id and falls back to noop
- **WHEN** the `permission-ingestion` relation exists and the `oauth` relation is broken
- **THEN** the leader unit clears `client_id` from `permission-ingestion`, re-plans the Pebble service in `"noop"` mode (clearing stale `SERVICE_*` credentials) without stopping the workload, and reports `BlockedStatus("Missing integration oauth")`

#### Scenario: Breaking permission-ingestion relation transitions workload back to noop mode
- **WHEN** the `permission-ingestion` relation is broken while other charm prerequisites are satisfied
- **THEN** the charm re-plans the Pebble service with `"PERMISSIONS_PUBLISHING_MODE": "noop"` and omits `AUTHORIZATION_SERVICE_GRPC_ADDRESS` and `SERVICE_*` environment variables
- **AND** the charm reports `ActiveStatus()`

#### Scenario: All standalone prerequisites ready plans the Pebble service
- **WHEN** `permission-ingestion` provides `grpc_url`, `oauth` provides non-empty client credentials, and all other charm prerequisites are satisfied
- **THEN** the charm plans the Pebble service with `PERMISSIONS_PUBLISHING_MODE="standalone"`, `AUTHORIZATION_SERVICE_GRPC_ADDRESS`, `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, and `SERVICE_CLIENT_SECRET`
- **AND** the charm reports `ActiveStatus()`
