# Copyright 2025 Canonical Ltd.
# See LICENSE file for licensing details.

"""Utility functions."""

import logging
from collections.abc import Callable
from functools import wraps
from typing import TYPE_CHECKING, Any, TypeVar

from ops import ActiveStatus, BlockedStatus, StatusBase, WaitingStatus

from constants import (
    DATABASE_INTEGRATION_NAME,
    KRATOS_INFO_INTEGRATION_NAME,
    OAUTH_INTEGRATION_NAME,
    PERMISSION_INGESTION_INTEGRATION_NAME,
    STS_INFO_INTEGRATION_NAME,
    WORKLOAD_CONTAINER,
)
from exceptions import MigrationCheckError

if TYPE_CHECKING:
    from charm import TenantServiceOperatorCharm

logger = logging.getLogger(__name__)

CharmEventHandler = TypeVar("CharmEventHandler", bound=Callable[..., Any])
Condition = Callable[["TenantServiceOperatorCharm"], bool]


def leader_unit(func: CharmEventHandler) -> CharmEventHandler:
    """Decorator that ensures the handler only runs on the leader unit."""

    @wraps(func)
    def wrapper(charm: "TenantServiceOperatorCharm", *args: Any, **kwargs: Any) -> Any | None:
        if not charm.unit.is_leader():
            return None
        return func(charm, *args, **kwargs)

    return wrapper  # type: ignore[return-value]  # wrapper signature is compatible but mypy can't prove it for the generic TypeVar


def integration_existence(integration_name: str) -> Condition:
    """Create a condition that checks whether a relation exists."""

    def wrapped(charm: "TenantServiceOperatorCharm") -> bool:
        return bool(charm.model.relations[integration_name])

    return wrapped


database_integration_exists = integration_existence(DATABASE_INTEGRATION_NAME)
kratos_info_integration_exists = integration_existence(KRATOS_INFO_INTEGRATION_NAME)
oauth_integration_exists = integration_existence(OAUTH_INTEGRATION_NAME)
permission_ingestion_integration_exists = integration_existence(
    PERMISSION_INGESTION_INTEGRATION_NAME
)
sts_info_integration_exists = integration_existence(STS_INFO_INTEGRATION_NAME)


def container_connectivity(charm: "TenantServiceOperatorCharm") -> bool:
    """Check if the workload container is reachable."""
    return charm.unit.get_container(WORKLOAD_CONTAINER).can_connect()


def database_resource_is_created(charm: "TenantServiceOperatorCharm") -> bool:
    """Check if the database resource has been created."""
    return charm.database_requirer.is_resource_created()


def migration_is_ready(charm: "TenantServiceOperatorCharm") -> bool:
    """Check if database migrations are up to date."""
    try:
        return not charm.migration_needed
    except MigrationCheckError:
        return False


def authentication_config_status(charm: "TenantServiceOperatorCharm") -> StatusBase:
    """Evaluate the authentication configuration and return the appropriate status."""
    oauth_config = charm._config.get_oauth_config()
    oauth_relation_ready = charm.oauth_integration.is_ready()

    if oauth_relation_ready and not charm.oauth_integration.has_provider_info():
        return WaitingStatus(f"Waiting for {OAUTH_INTEGRATION_NAME} integration")

    if oauth_relation_ready and (
        oauth_config.get("authn_issuer") or oauth_config.get("authn_jwks_url")
    ):
        logger.error(
            "OAuth integration cannot be used with authn_issuer and authn_jwks_url config keys."
        )
        return ActiveStatus("Ignoring authentication config due to OAuth integration")

    if not oauth_relation_ready and (
        any(oauth_config.values()) and not oauth_config.get("authn_issuer")
    ):
        logger.error("authn_issuer config key must be set when using authentication config.")
        return BlockedStatus("Invalid authentication configuration")

    if (
        not oauth_integration_exists(charm)
        and not oauth_config.get("authn_issuer")
        and sts_info_integration_exists(charm)
    ):
        logger.warning("The sts-info integration is ignored: authentication is disabled.")
        return ActiveStatus("Ignoring sts-info integration: authentication is disabled")

    return ActiveStatus()


def authentication_config_is_valid(charm: "TenantServiceOperatorCharm") -> bool:
    """Check if the authentication configuration is valid."""
    status = authentication_config_status(charm)
    return isinstance(status, ActiveStatus)


def standalone_mode_status(charm: "TenantServiceOperatorCharm") -> StatusBase:
    """Evaluate standalone permission publishing prerequisites and return the status."""
    if not permission_ingestion_integration_exists(charm):
        return ActiveStatus()

    if not oauth_integration_exists(charm):
        return BlockedStatus(f"Missing integration {OAUTH_INTEGRATION_NAME}")

    if not charm.permission_ingestion_requirer.is_ready():
        return WaitingStatus(f"Waiting for {PERMISSION_INGESTION_INTEGRATION_NAME}")

    if not charm.oauth_integration.get_service_credentials().is_ready:
        return WaitingStatus(f"Waiting for {OAUTH_INTEGRATION_NAME} integration")

    return ActiveStatus()


def standalone_mode_is_ready(charm: "TenantServiceOperatorCharm") -> bool:
    """Check if standalone permission publishing prerequisites are satisfied."""
    return isinstance(standalone_mode_status(charm), ActiveStatus)


NOOP_CONDITIONS: tuple[Condition, ...] = (
    container_connectivity,
    database_integration_exists,
    database_resource_is_created,
    authentication_config_is_valid,
)
