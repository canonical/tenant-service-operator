## Why

Behind the gateway, tenant-service gets the tokens of the Secure Token Service on its HTTP API. On its gRPC API, it gets the tokens of the `oauth` integration (or of `authn_issuer`) from other services and from the actions of this charm. The charm can give only one key set to the workload.

## What Changes

- **Add** the optional relation `sts-info` (interface `sts_info`, limit 1), with the library `charms.secure_token_service.v0.sts_info`.
- **Add** `StsInfoData` in `src/integrations.py`: the `jwks_url` of the relation becomes `AUTHENTICATION_HTTP_JWKS_URL`. The other authentication settings do not change.
- **Add** two statuses: one when the relation has no valid data, and one when authentication is off and the charm ignores the relation.
- **Add** `sts-info` to the `requires` output of the Terraform module.
- **Change** the workload image to tenant-service v0.7.0, the first release that reads `AUTHENTICATION_HTTP_JWKS_URL`. From v0.7.0, the caller of `CreateTenant` becomes the tenant admin. Thus the `create-tenant` action adds `--skip-membership` and creates a tenant with no member, as before.

Without `sts-info`, the workload does not change. The relation does not turn authentication on: that needs `oauth` or `authn_issuer`, as before.

## Capabilities

### New Capabilities

- `sts-info-integration`: the key set of the Secure Token Service for the HTTP API.

### Modified Capabilities

*(none)*

## Impact

- **`charmcraft.yaml`**, **`terraform/outputs.tf`**: the new relation and the image.
- **`lib/charms/secure_token_service/v0/sts_info.py`**: the library.
- **`src/constants.py`**, **`src/integrations.py`**, **`src/utils.py`**, **`src/charm.py`**: the relation, the environment variable and the statuses.
- **`src/cli.py`**: `--skip-membership` on `tenant create`.
- **`docs/spec/CHARM_SPECIFICATION.md`**: the relation and the environment variable.
- **`tests/unit/`**: the data class, the events of the relation, the statuses and the `create-tenant` flag.
