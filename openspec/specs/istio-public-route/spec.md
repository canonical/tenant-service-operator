# istio-public-route Specification

## Purpose

Exposes the management API of tenant-service on a public Istio gateway through the optional `public-route` relation (`istio_ingress_route`). The gateway checks each request with the Authorization Service; the charm does not.

## Requirements

### Requirement: Charm declares the public-route relation
The charm SHALL declare an optional `public-route` relation with the interface `istio_ingress_route` and a limit of one provider. The `internal-route` relation to Traefik SHALL not change.

#### Scenario: Relation in the metadata
- **WHEN** `charmcraft.yaml` is read
- **THEN** `requires` SHALL contain `public-route` with interface `istio_ingress_route`, `limit: 1` and `optional: true`

### Requirement: Leader submits the public route
When the `public-route` relation is ready, the leader unit SHALL submit one HTTP route on every reconciliation. The route SHALL have a prefix match for each of `/api/v0/tenants`, `/api/v0/users` and `/api/v0/me/tenants`. The route SHALL send the requests to the HTTP port of the service (8080) with no path rewrite. The listener port SHALL be 443 when the gateway has TLS, and 80 when it does not.

#### Scenario: Route on a gateway with TLS
- **WHEN** the leader reconciles and the `public-route` provider sends `tls_enabled` as `True`
- **THEN** the relation data SHALL contain one HTTP route on a listener at port 443
- **AND** the route SHALL match the three path prefixes and send the requests to port 8080

#### Scenario: Non-leader unit
- **WHEN** a unit that is not the leader reconciles
- **THEN** the unit SHALL not write to the `public-route` relation

### Requirement: The gateway authorizes the API requests
The charm SHALL not authorize the requests on the route. The operator SHALL relate `public-route` to a gateway endpoint that checks each request with the Authorization Service.

#### Scenario: Requests checked at the gateway
- **WHEN** `public-route` is related to a gateway endpoint that has the Authorization Service check
- **THEN** the gateway SHALL send only the requests that the Authorization Service allows to tenant-service

