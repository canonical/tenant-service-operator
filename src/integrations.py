# Copyright 2025 Canonical Ltd.
# See LICENSE file for licensing details.

"""Helper classes for managing the charm's integrations."""

import base64
import json
import logging
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any
from urllib.parse import urlparse

import ops
from authorization_service_listener_info import (
    AuthorizationServiceListenerInfoRequirer,
)
from charmlibs.interfaces.istio_ingress_route import (
    BackendRef,
    HTTPPathMatch,
    HTTPPathMatchType,
    HTTPRoute,
    HTTPRouteMatch,
    IstioIngressRouteConfig,
    IstioIngressRouteRequirer,
    Listener,
    ProtocolType,
)
from charms.certificate_transfer_interface.v1.certificate_transfer import (
    CertificateTransferRequires,
)
from charms.data_platform_libs.v0.data_interfaces import DatabaseRequires
from charms.hydra.v0.hydra_token_hook import (
    AuthIn,
    HydraHookProvider,
    ProviderData,
)
from charms.hydra.v0.oauth import (
    ClientConfig,
    DataValidationError,
    OauthProviderConfig,
    OAuthRequirer,
)
from charms.kratos.v0.kratos_login_webhook import (
    KratosLoginWebhookProvider,
)
from charms.kratos.v0.kratos_login_webhook import ProviderData as KratosLoginProviderData
from charms.kratos.v0.kratos_registration_webhook import (
    KratosRegistrationWebhookProvider,
)
from charms.kratos.v0.kratos_registration_webhook import (
    ProviderData as KratosRegistrationProviderData,
)
from charms.secure_token_service.v0.sts_info import (
    StsInfoRelationDataMissingError,
    StsInfoRelationMissingError,
    StsInfoRequirer,
)
from charms.tempo_coordinator_k8s.v0.tracing import TracingEndpointRequirer
from charms.tenant_service.v0.tenant_service_info import (
    TenantServiceInfoProvider,
)
from charms.traefik_k8s.v0.traefik_route import TraefikRouteRequirer
from jinja2 import Template
from ops.model import Model
from pydantic import AnyHttpUrl

from constants import (
    API_PATH_PREFIXES,
    CERTIFICATE_TRANSFER_INTEGRATION_NAME,
    HYDRA_TOKEN_HOOK_INTEGRATION_NAME,
    INGRESS_HTTP_PORT,
    INGRESS_HTTPS_PORT,
    INTERNAL_ROUTE_INTEGRATION_NAME,
    KRATOS_LOGIN_WEBHOOK_INTEGRATION_NAME,
    KRATOS_REGISTRATION_WEBHOOK_INTEGRATION_NAME,
    OAUTH_GRANT_TYPES,
    OAUTH_SCOPES,
    PEER_INTEGRATION_NAME,
    PORT,
    POSTGRESQL_DSN_TEMPLATE,
    STANDALONE_PUBLISHING_MODE,
)
from env_vars import EnvVars

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class InternalIngressData:
    """The data source from the internal-ingress integration."""

    url: AnyHttpUrl | None = None
    config: dict = field(default_factory=dict)

    @classmethod
    def _external_host(cls, requirer: TraefikRouteRequirer) -> str | None:
        if not (relation := requirer._charm.model.get_relation(INTERNAL_ROUTE_INTEGRATION_NAME)):
            return
        if not relation.app:
            return
        return relation.data[relation.app].get("external_host", "")

    @classmethod
    def _scheme(cls, requirer: TraefikRouteRequirer) -> str | None:
        if not (relation := requirer._charm.model.get_relation(INTERNAL_ROUTE_INTEGRATION_NAME)):
            return
        if not relation.app:
            return
        return relation.data[relation.app].get("scheme", "")

    @classmethod
    def load(cls, requirer: TraefikRouteRequirer) -> "InternalIngressData":
        """Load the internal ingress data from the relation."""
        model, app = requirer._charm.model.name, requirer._charm.app.name
        external_host = cls._external_host(requirer)
        scheme = cls._scheme(requirer)

        external_endpoint = f"{scheme}://{external_host}/{model}-{app}"
        with open("templates/internal-route.json.j2", "r") as file:
            template = Template(file.read())

        ingress_config = json.loads(
            template.render(
                model=model,
                app=app,
                port=PORT,
                external_host=external_host,
            )
        )

        if not external_host:
            logger.error("External hostname is not set on the ingress provider")
            return cls()

        return cls(
            url=AnyHttpUrl(external_endpoint),
            config=ingress_config,
        )

    @property
    def secured(self) -> bool:
        """Check if the ingress URL uses HTTPS."""
        return self.url is not None and self.url.scheme == "https"


@dataclass(frozen=True, slots=True)
class PublicRouteData:
    """The data source from the public-route integration.

    The management API on a public Istio gateway, which the Authorization Service must guard:
    the charm cannot tell whether it does. One route with a prefix match per
    API_PATH_PREFIXES, the paths as the service has them.
    """

    config: IstioIngressRouteConfig

    @classmethod
    def load(cls, requirer: IstioIngressRouteRequirer) -> "PublicRouteData":
        """Load the route from the relation."""
        model, app = requirer._charm.model.name, requirer._charm.app.name
        port = INGRESS_HTTPS_PORT if requirer.tls_enabled else INGRESS_HTTP_PORT
        listener = Listener(port=port, protocol=ProtocolType.HTTP)
        return cls(
            config=IstioIngressRouteConfig(
                model=model,
                listeners=[listener],
                http_routes=[
                    HTTPRoute(
                        name=f"{app}-api",
                        listener=listener,
                        matches=[
                            HTTPRouteMatch(
                                path=HTTPPathMatch(type=HTTPPathMatchType.PathPrefix, value=prefix)
                            )
                            for prefix in API_PATH_PREFIXES
                        ],
                        backends=[BackendRef(service=app, port=PORT)],
                    )
                ],
            )
        )


@dataclass(frozen=True)
class TracingData:
    """The data source from the tracing integration."""

    is_ready: bool = False
    http_endpoint: str = ""
    grpc_endpoint: str = ""

    def to_env_vars(self) -> EnvVars:
        """Get tracing env vars."""
        return {
            "TRACING_ENABLED": self.is_ready,
            "OTEL_HTTP_ENDPOINT": self.http_endpoint,
            "OTEL_GRPC_ENDPOINT": self.grpc_endpoint,
        }

    @classmethod
    def load(cls, requirer: TracingEndpointRequirer) -> "TracingData":
        """Load the tracing data."""
        if not (is_ready := requirer.is_ready()):
            return TracingData()

        http_endpoint = urlparse(requirer.get_endpoint("otlp_http"))

        grpc_endpoint_raw = requirer.get_endpoint("otlp_grpc")
        grpc_endpoint = ""
        if grpc_endpoint_raw:
            parsed = urlparse(grpc_endpoint_raw)
            grpc_endpoint = parsed.geturl().replace(f"{parsed.scheme}://", "", 1)

        return TracingData(
            is_ready=is_ready,
            http_endpoint=http_endpoint.geturl().replace(f"{http_endpoint.scheme}://", "", 1),  # type: ignore[arg-type]  # urlparse may return empty scheme; safe here since we parse a valid URL
            grpc_endpoint=grpc_endpoint,
        )


class HydraHookIntegration:
    """Wraps the HydraHookProvider library."""

    def __init__(self, provider: HydraHookProvider) -> None:
        self._provider = provider

    def is_ready(self) -> bool:
        """Check if the hydra-token-hook integration is ready."""
        rel = self._provider._charm.model.get_relation(HYDRA_TOKEN_HOOK_INTEGRATION_NAME)
        return bool(rel and rel.active)

    def update_relation_data(self, hook_url: str, api_token: str) -> None:
        """Update the hydra-token-hook relation data."""
        self._provider.update_relations_app_data(
            ProviderData(
                url=hook_url,
                auth_config_name="Authorization",
                auth_config_value=api_token,
                auth_config_in=AuthIn.header,
            )
        )


@dataclass(frozen=True)
class KratosInfoData:
    """The data source from the kratos-info integration."""

    admin_url: str = ""

    def to_env_vars(self) -> EnvVars:
        """Get Kratos info env vars."""
        return {"KRATOS_ADMIN_URL": self.admin_url}

    @classmethod
    def load(cls, charm_model: Model, integration_name: str) -> "KratosInfoData":
        """Load Kratos info from the relation databag."""
        if not (relation := charm_model.get_relation(integration_name)):
            return cls()
        if not relation.app:
            return cls()
        return cls(admin_url=relation.data[relation.app].get("admin_endpoint", ""))


@dataclass(frozen=True)
class StsInfoData:
    """The data source from the sts-info integration."""

    jwks_url: str = ""

    def to_env_vars(self) -> EnvVars:
        """Get the Secure Token Service env vars."""
        return {"AUTHENTICATION_HTTP_JWKS_URL": self.jwks_url}

    @classmethod
    def load(cls, requirer: StsInfoRequirer) -> "StsInfoData":
        """Load the Secure Token Service's key set URL from the relation databag."""
        try:
            return cls(jwks_url=requirer.get_sts_info().jwks_url)
        except StsInfoRelationMissingError:
            return cls()
        except StsInfoRelationDataMissingError:
            logger.warning("The sts-info integration has no valid data yet")
            return cls()


class KratosRegistrationWebhookIntegration:
    """Wraps the KratosRegistrationWebhookProvider library."""

    def __init__(self, provider: KratosRegistrationWebhookProvider) -> None:
        self._provider = provider

    def is_ready(self) -> bool:
        """Check if the kratos-registration-webhook integration is ready."""
        rel = self._provider._charm.model.get_relation(
            KRATOS_REGISTRATION_WEBHOOK_INTEGRATION_NAME
        )
        return bool(rel and rel.active)

    def update_relation_data(self, webhook_url: str, api_token: str) -> None:
        """Update the kratos-registration-webhook relation data."""
        # A registration through the byo-sso provider is of an invited or
        # auto-joined user, who gets no personal tenant: the body cancels the
        # call and Kratos skips the hook.
        # The body recognizes it by Kratos's callback path for the provider,
        # which is best effort: Kratos also completes a sign-in on its generic
        # callback path, on a percent-escaped one, and on an organization's.
        _body = b"""function(ctx)
  if std.endsWith(std.rstripChars(std.split(std.get(ctx, "request_url", ""), "?")[0], "/"), "/self-service/methods/oidc/callback/byo-sso") then
    error "cancel"
  else {
    identity_id: ctx.identity.id,
    email: ctx.identity.traits.email,
    tenant_id: if std.objectHas(ctx, "flow") && std.objectHas(ctx.flow, "transient_payload") && std.objectHas(ctx.flow.transient_payload, "tenant_id") then ctx.flow.transient_payload.tenant_id else "",
  }"""
        self._provider.update_relations_app_data(
            KratosRegistrationProviderData(
                url=webhook_url,
                body=f"base64://{base64.b64encode(_body).decode()}",
                method="POST",
                weight=1,
                response_ignore=True,
                response_parse=False,
                auth_config_value=api_token,
            )
        )


class KratosLoginWebhookIntegration:
    """Wraps the KratosLoginWebhookProvider library."""

    def __init__(self, provider: KratosLoginWebhookProvider) -> None:
        self._provider = provider

    def is_ready(self) -> bool:
        """Check if the kratos-login-webhook integration is ready."""
        rel = self._provider._charm.model.get_relation(KRATOS_LOGIN_WEBHOOK_INTEGRATION_NAME)
        return bool(rel and rel.active)

    def update_relation_data(self, webhook_url: str, api_token: str) -> None:
        """Update the kratos-login-webhook relation data."""
        _body = b"""function(ctx) {
  identity_id: ctx.identity.id,
  email: ctx.identity.traits.email,
  tenant_id: if std.objectHas(ctx, "flow") && std.objectHas(ctx.flow, "transient_payload") && std.objectHas(ctx.flow.transient_payload, "tenant_id") then ctx.flow.transient_payload.tenant_id else "",
}"""
        self._provider.update_relations_app_data(
            KratosLoginProviderData(
                url=webhook_url,
                body=f"base64://{base64.b64encode(_body).decode()}",
                method="POST",
                response_ignore=True,
                response_parse=False,
                auth_config_value=api_token,
            )
        )


class TenantServiceInfoIntegration:
    """Wraps the TenantServiceInfoProvider library."""

    def __init__(self, provider: TenantServiceInfoProvider) -> None:
        self._provider = provider

    def update_relations_app_data(
        self, service_url: str, grpc_url: str, allowed_scope: str = ""
    ) -> None:
        """Publish the URLs and the scope callers need into all active relation databags."""
        self._provider.update_relations_app_data(
            service_url=service_url, grpc_url=grpc_url, allowed_scope=allowed_scope
        )


@dataclass(frozen=True, slots=True)
class DatabaseConfig:
    """The data source from the database integration."""

    endpoint: str = ""
    database: str = ""
    username: str = ""
    password: str = ""

    @property
    def dsn(self) -> str:
        """The PostgreSQL DSN."""
        return POSTGRESQL_DSN_TEMPLATE.substitute(
            username=self.username,
            password=self.password,
            endpoint=self.endpoint,
            database=self.database,
        )

    def to_env_vars(self) -> EnvVars:
        """Get database env vars."""
        return {
            "DSN": self.dsn,
        }

    @classmethod
    def load(cls, requirer: DatabaseRequires) -> "DatabaseConfig":
        """Load the database config from the relation."""
        if not (database_integrations := requirer.relations):
            return cls()

        integration_id = database_integrations[0].id
        integration_data: dict[str, str] = requirer.fetch_relation_data()[integration_id]

        return cls(
            endpoint=integration_data.get("endpoints", "").split(",")[0],
            database=requirer.database,
            username=integration_data.get("username", ""),
            password=integration_data.get("password", ""),
        )


class PeerData:
    """Access peer relation app-level data.

    The leader writes the workload version that it migrated the database to, under
    ``migration_completed``; the change makes the other units reconcile. Values are
    JSON-encoded. Only app-level data is used, and the leader is the sole writer.
    """

    def __init__(self, model: "Model") -> None:
        self._model = model
        self._app = model.app

    def __getitem__(self, key: str) -> dict[str, Any]:
        """Get a value from the peer relation data."""
        if not (peers := self._model.get_relation(PEER_INTEGRATION_NAME)):
            return {}

        value = peers.data[self._app].get(key)
        return json.loads(value) if value else {}

    def __setitem__(self, key: str, value: Any) -> None:
        """Set a value in the peer relation data."""
        if not (peers := self._model.get_relation(PEER_INTEGRATION_NAME)):
            return

        peers.data[self._app][key] = json.dumps(value)


@dataclass(frozen=True)
class OAuthProviderData:
    """The data source from the oauth integration."""

    auth_enabled: bool = False
    oidc_issuer_url: str = ""
    allowed_subjects: str = ""
    allowed_scope: str = ""
    client_id: str = ""
    jwks_url: str = ""

    def to_env_vars(self) -> EnvVars:
        """Get OAuth env vars."""
        additional_subjects = [s.strip() for s in self.allowed_subjects.split(",") if s.strip()]
        if self.client_id:
            additional_subjects.append(self.client_id)

        return {
            "AUTHENTICATION_ENABLED": self.auth_enabled,
            "AUTHENTICATION_ISSUER": self.oidc_issuer_url,
            "AUTHENTICATION_ALLOWED_SUBJECTS": ",".join(additional_subjects),
            "AUTHENTICATION_REQUIRED_SCOPE": self.allowed_scope,
            "AUTHENTICATION_JWKS_URL": self.jwks_url,
        }


@dataclass(frozen=True, slots=True)
class OAuthServiceCredentials:
    """OAuth2 client-credentials data from the oauth relation."""

    token_endpoint: str = ""
    client_id: str = ""
    client_secret: str = field(default="", repr=False)

    @property
    def is_ready(self) -> bool:
        """Whether all credential fields are populated."""
        return bool(self.token_endpoint and self.client_id and self.client_secret)


class OAuthIntegration:
    """Wraps the OAuth integration library."""

    def __init__(self, requirer: OAuthRequirer) -> None:
        self._requirer = requirer
        self._requirer.update_client_config(self.oauth_client_config)

    def is_ready(self) -> bool:
        """Check if the oauth integration is ready."""
        return True if self._requirer.is_client_created() else False

    def has_provider_info(self) -> bool:
        """Check if OAuth provider info (including its client secret) can be loaded."""
        return self._cached_provider_info is not None

    @cached_property
    def _cached_provider_info(self) -> OauthProviderConfig | None:
        """OAuth provider info, fetched and cached once per charm instance."""
        if not self._requirer.is_client_created():
            return None
        try:
            return self._requirer.get_provider_info()
        except (DataValidationError, ops.ModelError, KeyError) as exc:
            logger.warning("OAuth provider info unavailable: %s", exc)
            return None

    def get_service_credentials(self) -> OAuthServiceCredentials:
        """Return OAuth2 service client credentials, or empty credentials if unavailable."""
        info = self._cached_provider_info
        if not info:
            return OAuthServiceCredentials()
        return OAuthServiceCredentials(
            token_endpoint=info.token_endpoint or "",
            client_id=info.client_id or "",
            client_secret=info.client_secret or "",
        )

    def get_oauth_provider_data(
        self,
        allowed_subjects: str = "",
        allowed_scope: str = "",
        jwks_url: str = "",
        issuer: str = "",
    ) -> OAuthProviderData:
        """Get the OAuth provider data."""
        if info := self._cached_provider_info:
            return OAuthProviderData(
                auth_enabled=True,
                oidc_issuer_url=info.issuer_url,
                allowed_subjects=allowed_subjects,
                allowed_scope=allowed_scope,
                client_id=info.client_id or "",
            )

        if issuer:
            return OAuthProviderData(
                auth_enabled=True,
                oidc_issuer_url=issuer,
                jwks_url=jwks_url,
                allowed_subjects=allowed_subjects,
                allowed_scope=allowed_scope,
            )

        return OAuthProviderData()

    @property
    def oauth_client_config(self) -> ClientConfig:
        """The OAuth client config."""
        client = ClientConfig(
            redirect_uri="https://example.com",
            scope=OAUTH_SCOPES,
            grant_types=OAUTH_GRANT_TYPES,
        )

        return client


@dataclass(frozen=True)
class TLSCertificates:
    """The data source from the certificate transfer integration."""

    ca_bundle: str

    @classmethod
    def load(cls, requirer: CertificateTransferRequires) -> "TLSCertificates":
        """Fetch the CA certificates from all receive-ca-cert integrations."""
        # deal with v1 relations
        ca_certs = requirer.get_all_certificates()

        # deal with v0 relations
        cert_transfer_integrations = requirer.charm.model.relations[
            CERTIFICATE_TRANSFER_INTEGRATION_NAME
        ]

        for integration in cert_transfer_integrations:
            ca = {
                integration.data[unit]["ca"]
                for unit in integration.units
                if "ca" in integration.data.get(unit, {})
            }
            ca_certs.update(ca)

        ca_bundle = "\n".join(sorted(ca_certs))

        return cls(ca_bundle=ca_bundle)


@dataclass(frozen=True, slots=True)
class PermissionIngestionData:
    """The data source for standalone permission event publishing.

    ``grpc_url`` published by ``authorization_service_listener_info`` (from
    ``authorization-service-listener``) is a scheme-free ``host:port`` string
    (matching ``sso_service_info`` and ``tenant_service_info``), as required by
    ``AUTHORIZATION_SERVICE_GRPC_ADDRESS`` for ``google.golang.org/grpc.NewClient``.
    """

    grpc_url: str = ""
    token_endpoint: str = ""
    client_id: str = ""
    client_secret: str = field(default="", repr=False)

    def to_env_vars(self) -> EnvVars:
        """Get standalone permission publishing env vars."""
        return {
            "PERMISSIONS_PUBLISHING_MODE": STANDALONE_PUBLISHING_MODE,
            "AUTHORIZATION_SERVICE_GRPC_ADDRESS": self.grpc_url,
            "SERVICE_TOKEN_URL": self.token_endpoint,
            "SERVICE_CLIENT_ID": self.client_id,
            "SERVICE_CLIENT_SECRET": self.client_secret,
        }

    @classmethod
    def load(
        cls,
        requirer: AuthorizationServiceListenerInfoRequirer,
        credentials: OAuthServiceCredentials,
    ) -> "PermissionIngestionData":
        """Load the authorization-service-listener gRPC URL and OAuth client credentials."""
        return cls(
            grpc_url=requirer.get_grpc_url() or "",
            token_endpoint=credentials.token_endpoint,
            client_id=credentials.client_id,
            client_secret=credentials.client_secret,
        )
