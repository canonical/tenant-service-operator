## ADDED Requirements

### Requirement: Relation-Driven Permissions Publishing Mode
The charm SHALL derive the `PERMISSIONS_PUBLISHING_MODE` workload environment variable from relation presence: `"noop"` by default (`DEFAULT_CONTAINER_ENV`) when the `authorization-service-public-info` relation is absent, and `"standalone"` when the `authorization-service-public-info` relation is present.

#### Scenario: Default noop mode when authorization-service-public-info is not integrated
- **WHEN** the `authorization-service-public-info` relation does not exist
- **THEN** the rendered Pebble layer environment contains `"PERMISSIONS_PUBLISHING_MODE": "noop"`, `"AUTHORIZATION_SERVICE_GRPC_ADDRESS": ""`, `"SERVICE_TOKEN_URL": ""`, `"SERVICE_CLIENT_ID": ""`, and `"SERVICE_CLIENT_SECRET": ""`
- **AND** the charm does not require the `authorization-service-public-info` or `oauth` relations to start the workload

#### Scenario: Standalone mode when authorization-service-public-info is integrated
- **WHEN** the `authorization-service-public-info` relation exists
- **THEN** `AuthorizationServicePublicInfoData.to_env_vars()` includes `"PERMISSIONS_PUBLISHING_MODE": "standalone"`

### Requirement: Authorization Service Public Info Relation Integration
The charm SHALL declare an optional `authorization-service-public-info` requires relation (`interface: authorization_service_public_info`, `limit: 1`, `optional: true`) in `charmcraft.yaml` and `terraform/outputs.tf`, and consume it using `AuthorizationServicePublicInfoRequirer` from `authorization_service_public_info` to set `AUTHORIZATION_SERVICE_GRPC_ADDRESS` in the workload environment from the published scheme-free `host:port` `grpc_url`.

#### Scenario: Relation provides grpc_url to workload environment
- **WHEN** the `authorization-service-public-info` relation is established and publishes a valid `grpc_url` (in `host:port` format, e.g. `authorization-service-listener.testing.svc.cluster.local:9091`)
- **THEN** the rendered Pebble layer environment contains `"AUTHORIZATION_SERVICE_GRPC_ADDRESS": "<grpc_url>"`

#### Scenario: Unready authorization-service-public-info relation puts charm in waiting status without blocking database migrations
- **WHEN** the `authorization-service-public-info` relation exists but `grpc_url` has not been published yet
- **THEN** `_on_collect_status` reports `WaitingStatus("Waiting for authorization-service-public-info")`
- **AND** `_holistic_handler` still executes preceding preparation steps (such as database migrations) but stops the workload service if running and does not plan the Pebble service

### Requirement: OAuth2 Service Client Credentials for Standalone Mode
When the `authorization-service-public-info` relation is present, the charm SHALL require the `oauth` relation and SHALL populate `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, and `SERVICE_CLIENT_SECRET` in the Pebble workload environment from the `oauth` relation (`AuthorizationServicePublicInfoData.load`).

#### Scenario: OAuth relation populates SERVICE_TOKEN_URL, SERVICE_CLIENT_ID, and SERVICE_CLIENT_SECRET in standalone mode
- **WHEN** the `authorization-service-public-info` relation is present and the `oauth` relation has created a client with `token_endpoint`, `client_id`, and `client_secret`
- **THEN** `AuthorizationServicePublicInfoData.to_env_vars()` includes `"SERVICE_TOKEN_URL": "<token_endpoint>"`, `"SERVICE_CLIENT_ID": "<client_id>"`, and `"SERVICE_CLIENT_SECRET": "<client_secret>"`

#### Scenario: Missing oauth relation when authorization-service-public-info is integrated blocks the charm and stops the workload
- **WHEN** the `authorization-service-public-info` relation exists and the `oauth` relation does not exist
- **THEN** `_ensure_standalone_mode` stops the `tenant-service` Pebble service
- **AND** `_on_collect_status` reports `BlockedStatus("Missing integration oauth")`
- **AND** `_holistic_handler` does not plan the Pebble service

#### Scenario: Unready oauth relation when authorization-service-public-info is integrated puts charm in waiting status
- **WHEN** the `authorization-service-public-info` relation exists and the `oauth` relation exists but OAuth client credentials are not yet ready
- **THEN** `_ensure_standalone_mode` stops the `tenant-service` Pebble service
- **AND** `_on_collect_status` reports `WaitingStatus("Waiting for oauth integration")`
- **AND** `_holistic_handler` does not plan the Pebble service

#### Scenario: Breaking oauth relation while authorization-service-public-info is integrated stops the workload
- **WHEN** the `authorization-service-public-info` relation exists and the `oauth` relation is broken
- **THEN** the charm stops the `tenant-service` Pebble service
- **AND** `_on_collect_status` reports `BlockedStatus("Missing integration oauth")`

#### Scenario: Breaking authorization-service-public-info relation transitions workload back to noop mode
- **WHEN** the `authorization-service-public-info` relation is broken while other charm prerequisites are satisfied
- **THEN** `_holistic_handler` re-plans the Pebble service with `"PERMISSIONS_PUBLISHING_MODE": "noop"` and empty `AUTHORIZATION_SERVICE_GRPC_ADDRESS` and `SERVICE_*` environment variables
- **AND** `_on_collect_status` reports `ActiveStatus()`

#### Scenario: All standalone prerequisites ready plans the Pebble service
- **WHEN** `authorization-service-public-info` provides `grpc_url`, `oauth` provides client credentials, and all other charm prerequisites are satisfied
- **THEN** `_holistic_handler` plans the Pebble service with `PERMISSIONS_PUBLISHING_MODE="standalone"`, `AUTHORIZATION_SERVICE_GRPC_ADDRESS`, `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID`, and `SERVICE_CLIENT_SECRET`
- **AND** `_on_collect_status` reports `ActiveStatus()`
