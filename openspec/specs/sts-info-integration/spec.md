# sts-info-integration Specification

## Purpose

Gives the key set of the Secure Token Service to the HTTP API of tenant-service through the optional `sts-info` relation (`sts_info`). When authentication is on, the HTTP API then admits only the tokens that the gateway forwards, and the gRPC API keeps the tokens of the `oauth` relation or of `authn_issuer`. The relation does not turn authentication on.

## Requirements

### Requirement: Charm declares the sts-info relation
The charm SHALL declare an optional `sts-info` relation with the interface `sts_info` and a limit of one provider. The `requires` output of the Terraform module SHALL contain `sts-info`.

#### Scenario: Relation in the metadata
- **WHEN** `charmcraft.yaml` is read
- **THEN** `requires` SHALL contain `sts-info` with interface `sts_info`, `limit: 1` and `optional: true`

### Requirement: The key set of the Secure Token Service goes to the HTTP API
The charm SHALL set `AUTHENTICATION_HTTP_JWKS_URL` to the `jwks_url` of the `sts-info` relation. When the relation is absent or has no valid data, the charm SHALL set `AUTHENTICATION_HTTP_JWKS_URL` to an empty string. The relation SHALL not change the other authentication settings. The charm SHALL plan the Pebble service again when the relation data changes and when the relation is broken.

#### Scenario: Relation with data
- **WHEN** `authn_issuer` and `authn_jwks_url` are set and the `sts-info` relation sends a `jwks_url`
- **THEN** the Pebble layer SHALL contain `AUTHENTICATION_HTTP_JWKS_URL` with that `jwks_url`
- **AND** `AUTHENTICATION_ISSUER` and `AUTHENTICATION_JWKS_URL` SHALL keep the values of the configuration

#### Scenario: Relation broken
- **WHEN** the `sts-info` relation is broken
- **THEN** the Pebble layer SHALL contain `AUTHENTICATION_HTTP_JWKS_URL` with an empty string

### Requirement: The charm reports the state of the sts-info relation
When the `sts-info` relation exists and has no valid data, the charm SHALL report `WaitingStatus("Waiting for sts-info data")`. When the `sts-info` relation exists, the `oauth` relation does not exist and `authn_issuer` is not set, the charm SHALL report `ActiveStatus("Ignoring sts-info integration: authentication is disabled")`. An `oauth` relation that has no client yet SHALL not cause this status.

#### Scenario: Relation with no data
- **WHEN** the `sts-info` relation exists and its provider has sent no data
- **THEN** the charm SHALL report `WaitingStatus("Waiting for sts-info data")`

#### Scenario: Authentication is off
- **WHEN** the `sts-info` relation exists, the `oauth` relation does not exist, `authn_issuer` is not set and no other status has priority
- **THEN** the charm SHALL report `ActiveStatus("Ignoring sts-info integration: authentication is disabled")`

#### Scenario: The oauth client is not created yet
- **WHEN** the `sts-info` relation and the `oauth` relation exist, the `oauth` provider has not created the client yet and no other status has priority
- **THEN** the charm SHALL report `ActiveStatus()`
