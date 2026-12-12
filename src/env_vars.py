# Copyright 2025 Canonical Ltd.
# See LICENSE file for licensing details.

"""Helper class with the application's default env vars."""

from typing import Mapping, Protocol, TypeAlias, Union

from constants import GRPC_PORT, NOOP_PUBLISHING_MODE, PORT

EnvVars: TypeAlias = Mapping[str, Union[str, bool]]

DEFAULT_CONTAINER_ENV = {
    "OTEL_HTTP_ENDPOINT": "",
    "OTEL_GRPC_ENDPOINT": "",
    "TRACING_ENABLED": False,
    "LOG_LEVEL": "info",
    "PORT": str(PORT),
    "GRPC_PORT": str(GRPC_PORT),
    "WEBHOOKS_API_TOKEN": "",
    "KRATOS_ADMIN_URL": "",
    "INVITATION_LIFETIME": "24h",
    "AUTHENTICATION_ENABLED": False,
    "PERMISSIONS_PUBLISHING_MODE": NOOP_PUBLISHING_MODE,
    "AUTHORIZATION_SERVICE_GRPC_ADDRESS": "",
    "SERVICE_TOKEN_URL": "",
    "SERVICE_CLIENT_ID": "",
    "SERVICE_CLIENT_SECRET": "",
}


class EnvVarConvertible(Protocol):
    """An interface enforcing the contribution to workload service environment variables."""

    def to_env_vars(self) -> EnvVars:
        """Get default env vars."""
        ...
