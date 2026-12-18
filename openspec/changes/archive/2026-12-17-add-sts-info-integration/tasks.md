## 1. Relation

- [x] 1.1 Add the optional `sts-info` relation (`sts_info`, limit 1) to `charmcraft.yaml` and to `terraform/outputs.tf`
- [x] 1.2 Add the library `charms.secure_token_service.v0.sts_info` to `lib/`

## 2. Workload

- [x] 2.1 Add `StsInfoData` to `src/integrations.py` and to the sources of the Pebble layer
- [x] 2.2 Observe the `sts_info_relation_updated` and `sts_info_relation_broken` events
- [x] 2.3 Pin tenant-service v0.7.0 and add `--skip-membership` to the `create-tenant` action

## 3. Status

- [x] 3.1 Wait for the data of a related `sts-info`
- [x] 3.2 Tell that the charm ignores `sts-info` when authentication is off

## 4. Tests

- [x] 4.1 Unit tests for `StsInfoData`, the events of the relation, the statuses and the `create-tenant` flag
