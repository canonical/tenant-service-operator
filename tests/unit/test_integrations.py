# Copyright 2025 Canonical Ltd.
# See LICENSE file for licensing details.

import base64
from unittest.mock import MagicMock, create_autospec, mock_open, patch

import pytest
from authorization_service_listener_info import (
    AuthorizationServiceListenerInfoRequirer,
)
from charms.data_platform_libs.v0.data_interfaces import DatabaseRequires
from charms.hydra.v0.hydra_token_hook import AuthIn, HydraHookProvider, ProviderData
from charms.kratos.v0.kratos_login_webhook import KratosLoginWebhookProvider
from charms.kratos.v0.kratos_registration_webhook import KratosRegistrationWebhookProvider
from charms.secure_token_service.v0.sts_info import StsInfoData as StsInfoRelationData
from charms.secure_token_service.v0.sts_info import (
    StsInfoRelationDataMissingError,
    StsInfoRelationMissingError,
    StsInfoRequirer,
)
from charms.tempo_coordinator_k8s.v0.tracing import TracingEndpointRequirer
from charms.tenant_service.v0.tenant_service_info import TenantServiceInfoProvider
from charms.traefik_k8s.v0.traefik_route import TraefikRouteRequirer
from ops.model import Model
from pydantic import AnyHttpUrl
from scenario import Relation

from constants import PORT
from integrations import (
    DatabaseConfig,
    HydraHookIntegration,
    InternalIngressData,
    KratosInfoData,
    KratosLoginWebhookIntegration,
    KratosRegistrationWebhookIntegration,
    OAuthIntegration,
    OAuthProviderData,
    OAuthServiceCredentials,
    PermissionIngestionData,
    StsInfoData,
    TenantServiceInfoIntegration,
    TracingData,
)


class TestInternalIngressData:
    @pytest.fixture
    def mocked_relation(self) -> MagicMock:
        mocked = MagicMock(spec=Relation)
        mocked.app = "app"
        mocked.data = {"app": {"external_host": "external.tenant-service.com", "scheme": "http"}}
        return mocked

    @pytest.fixture
    def mocked_requirer(self, mocked_relation: MagicMock) -> MagicMock:
        mocked = create_autospec(TraefikRouteRequirer)
        mocked._charm = MagicMock()
        mocked._charm.model.name = "model"
        mocked._charm.app.name = "app"
        mocked.scheme = "http"
        mocked._charm.model.get_relation = MagicMock(return_value=mocked_relation)

        return mocked

    @pytest.fixture
    def ingress_template(self) -> str:
        return (
            '{"model": "{{ model }}", '
            '"app": "{{ app }}", '
            '"port": {{ port }}, '
            '"external_host": "{{ external_host }}"}'
        )

    def test_load_with_external_host(
        self, mocked_requirer: MagicMock, ingress_template: str
    ) -> None:
        with patch("builtins.open", mock_open(read_data=ingress_template)):
            actual = InternalIngressData.load(mocked_requirer)

        expected_ingress_config = {
            "model": "model",
            "app": "app",
            "port": PORT,
            "external_host": "external.tenant-service.com",
        }
        assert actual == InternalIngressData(
            url=AnyHttpUrl("http://external.tenant-service.com/model-app"),
            config=expected_ingress_config,
        )

    def test_load_without_external_host(
        self, mocked_requirer: MagicMock, mocked_relation: MagicMock, ingress_template: str
    ) -> None:
        mocked_relation.data = {"app": {"external_host": "", "scheme": "http"}}

        with patch("builtins.open", mock_open(read_data=ingress_template)):
            actual = InternalIngressData.load(mocked_requirer)

        assert actual == InternalIngressData(
            url=None,
            config={},
        )


class TestDatabaseConfig:
    @pytest.fixture
    def mocked_requirer(self) -> MagicMock:
        mocked = create_autospec(DatabaseRequires)
        mocked.database = "test_db"
        mocked.relations = [MagicMock(id=1)]
        mocked.fetch_relation_data.return_value = {
            1: {
                "endpoints": "host:5432",
                "username": "user",
                "password": "password",
            }
        }
        return mocked

    def test_load(self, mocked_requirer: MagicMock) -> None:
        config = DatabaseConfig.load(mocked_requirer)
        assert config.endpoint == "host:5432"
        assert config.database == "test_db"
        assert config.username == "user"
        assert config.password == "password"

    def test_dsn(self, mocked_requirer: MagicMock) -> None:
        config = DatabaseConfig.load(mocked_requirer)
        assert config.dsn == "postgres://user:password@host:5432/test_db"

    def test_to_env_vars(self, mocked_requirer: MagicMock) -> None:
        config = DatabaseConfig.load(mocked_requirer)
        assert config.to_env_vars() == {"DSN": "postgres://user:password@host:5432/test_db"}


class TestTracingData:
    @pytest.fixture
    def mocked_requirer(self) -> MagicMock:
        mocked = create_autospec(TracingEndpointRequirer)
        mocked.is_ready.return_value = True
        mocked.get_endpoint.side_effect = lambda protocol: {
            "otlp_http": "http://tempo:4318",
            "otlp_grpc": "http://tempo:4317",
        }.get(protocol, "")
        return mocked

    def test_to_env_vars(self) -> None:
        data = TracingData(
            is_ready=True,
            http_endpoint="tempo:4318",
            grpc_endpoint="tempo:4317",
        )
        expected = {
            "TRACING_ENABLED": True,
            "OTEL_HTTP_ENDPOINT": "tempo:4318",
            "OTEL_GRPC_ENDPOINT": "tempo:4317",
        }
        assert data.to_env_vars() == expected

    def test_load(self, mocked_requirer: MagicMock) -> None:
        data = TracingData.load(mocked_requirer)
        assert data.is_ready is True
        assert data.http_endpoint == "tempo:4318"
        assert data.grpc_endpoint == "tempo:4317"

    def test_load_not_ready(self) -> None:
        mocked = create_autospec(TracingEndpointRequirer)
        mocked.is_ready.return_value = False
        data = TracingData.load(mocked)
        assert data == TracingData()


class TestKratosInfoData:
    @pytest.fixture
    def mocked_model(self) -> MagicMock:
        mocked = create_autospec(Model)
        relation = MagicMock()
        relation.app = MagicMock()
        relation.data = {relation.app: {"admin_endpoint": "http://kratos-admin:4434"}}
        mocked.get_relation.return_value = relation
        return mocked

    def test_load(self, mocked_model: MagicMock) -> None:
        data = KratosInfoData.load(mocked_model, "kratos-info")
        assert data.admin_url == "http://kratos-admin:4434"

    def test_load_no_relation(self) -> None:
        mocked = create_autospec(Model)
        mocked.get_relation.return_value = None
        data = KratosInfoData.load(mocked, "kratos-info")
        assert data == KratosInfoData()

    def test_to_env_vars(self) -> None:
        data = KratosInfoData(admin_url="http://kratos-admin:4434")
        assert data.to_env_vars() == {"KRATOS_ADMIN_URL": "http://kratos-admin:4434"}


class TestStsInfoData:
    def test_load(self) -> None:
        requirer = create_autospec(StsInfoRequirer)
        requirer.get_sts_info.return_value = StsInfoRelationData(
            http_address="http://sts:8080",
            grpc_address="sts:9090",
            jwks_url="http://sts:8080/.well-known/jwks.json",
            tls_enabled=False,
        )

        data = StsInfoData.load(requirer)

        assert data.to_env_vars() == {
            "AUTHENTICATION_HTTP_JWKS_URL": "http://sts:8080/.well-known/jwks.json"
        }

    def test_load_no_relation(self) -> None:
        requirer = create_autospec(StsInfoRequirer)
        requirer.get_sts_info.side_effect = StsInfoRelationMissingError()

        assert StsInfoData.load(requirer).to_env_vars() == {"AUTHENTICATION_HTTP_JWKS_URL": ""}

    def test_load_data_missing(self, caplog: pytest.LogCaptureFixture) -> None:
        requirer = create_autospec(StsInfoRequirer)
        requirer.get_sts_info.side_effect = StsInfoRelationDataMissingError(
            "Missing relation data"
        )

        data = StsInfoData.load(requirer)

        assert data.to_env_vars() == {"AUTHENTICATION_HTTP_JWKS_URL": ""}
        assert "The sts-info integration has no valid data yet" in caplog.text


class TestHydraHookIntegration:
    @pytest.fixture
    def mocked_provider(self) -> MagicMock:
        mocked = create_autospec(HydraHookProvider)
        mocked._charm = MagicMock()
        return mocked

    def test_is_ready_true(self, mocked_provider: MagicMock) -> None:
        relation = MagicMock()
        relation.active = True
        mocked_provider._charm.model.get_relation.return_value = relation
        integration = HydraHookIntegration(mocked_provider)
        assert integration.is_ready()

    def test_is_ready_false_no_relation(self, mocked_provider: MagicMock) -> None:
        mocked_provider._charm.model.get_relation.return_value = None
        integration = HydraHookIntegration(mocked_provider)
        assert not integration.is_ready()

    def test_is_ready_false_inactive(self, mocked_provider: MagicMock) -> None:
        relation = MagicMock()
        relation.active = False
        mocked_provider._charm.model.get_relation.return_value = relation
        integration = HydraHookIntegration(mocked_provider)
        assert not integration.is_ready()

    def test_update_relation_data(self, mocked_provider: MagicMock) -> None:
        integration = HydraHookIntegration(mocked_provider)
        integration.update_relation_data("http://hook-url", "api-token")
        mocked_provider.update_relations_app_data.assert_called_once_with(
            ProviderData(
                url="http://hook-url",
                auth_config_name="Authorization",
                auth_config_value="api-token",
                auth_config_in=AuthIn.header,
            )
        )


class TestKratosRegistrationWebhookIntegration:
    @pytest.fixture
    def mocked_provider(self) -> MagicMock:
        mocked = create_autospec(KratosRegistrationWebhookProvider)
        mocked._charm = MagicMock()
        return mocked

    def test_is_ready_true(self, mocked_provider: MagicMock) -> None:
        relation = MagicMock()
        relation.active = True
        mocked_provider._charm.model.get_relation.return_value = relation
        integration = KratosRegistrationWebhookIntegration(mocked_provider)
        assert integration.is_ready()

    def test_is_ready_false_no_relation(self, mocked_provider: MagicMock) -> None:
        mocked_provider._charm.model.get_relation.return_value = None
        integration = KratosRegistrationWebhookIntegration(mocked_provider)
        assert not integration.is_ready()

    def test_update_relation_data(self, mocked_provider: MagicMock) -> None:
        integration = KratosRegistrationWebhookIntegration(mocked_provider)
        integration.update_relation_data("http://webhook-url", "api-token")
        mocked_provider.update_relations_app_data.assert_called_once()
        call_args = mocked_provider.update_relations_app_data.call_args[0][0]
        assert call_args.url == "http://webhook-url"
        assert call_args.auth_config_value == "api-token"
        assert call_args.method == "POST"
        assert call_args.response_ignore is True

    def test_body_cancels_byo_sso_registrations(self, mocked_provider: MagicMock) -> None:
        integration = KratosRegistrationWebhookIntegration(mocked_provider)
        integration.update_relation_data("http://webhook-url", "api-token")

        body = mocked_provider.update_relations_app_data.call_args[0][0].body
        assert body.startswith("base64://")
        jsonnet = base64.b64decode(body.removeprefix("base64://")).decode()
        # Only a URL whose path ends with the provider's callback path cancels,
        # with or without the trailing slash Kratos v25 also routes.
        assert (
            'if std.endsWith(std.rstripChars(std.split(std.get(ctx, "request_url", ""), "?")[0], "/"), '
            '"/self-service/methods/oidc/callback/byo-sso") then\n'
            '    error "cancel"\n'
            "  else {\n"
            "    identity_id: ctx.identity.id,"
        ) in jsonnet


class TestKratosLoginWebhookIntegration:
    @pytest.fixture
    def mocked_provider(self) -> MagicMock:
        mocked = create_autospec(KratosLoginWebhookProvider)
        mocked._charm = MagicMock()
        return mocked

    def test_is_ready_true(self, mocked_provider: MagicMock) -> None:
        relation = MagicMock()
        relation.active = True
        mocked_provider._charm.model.get_relation.return_value = relation
        integration = KratosLoginWebhookIntegration(mocked_provider)
        assert integration.is_ready()

    def test_is_ready_false_no_relation(self, mocked_provider: MagicMock) -> None:
        mocked_provider._charm.model.get_relation.return_value = None
        integration = KratosLoginWebhookIntegration(mocked_provider)
        assert not integration.is_ready()

    def test_update_relation_data(self, mocked_provider: MagicMock) -> None:
        integration = KratosLoginWebhookIntegration(mocked_provider)
        integration.update_relation_data("http://login-webhook-url", "login-token")
        mocked_provider.update_relations_app_data.assert_called_once()
        call_args = mocked_provider.update_relations_app_data.call_args[0][0]
        assert call_args.url == "http://login-webhook-url"
        assert call_args.auth_config_value == "login-token"
        assert call_args.method == "POST"
        assert call_args.response_ignore is True


class TestTenantServiceInfoIntegration:
    @pytest.fixture
    def mocked_provider(self) -> MagicMock:
        return create_autospec(TenantServiceInfoProvider)

    def test_update_relations_app_data(self, mocked_provider: MagicMock) -> None:
        integration = TenantServiceInfoIntegration(mocked_provider)
        integration.update_relations_app_data(
            "http://tenant-service:8080", "grpc://tenant-service:50051", "tenant-service"
        )
        mocked_provider.update_relations_app_data.assert_called_once_with(
            service_url="http://tenant-service:8080",
            grpc_url="grpc://tenant-service:50051",
            allowed_scope="tenant-service",
        )


class TestOAuthProviderData:
    def test_to_env_vars(self) -> None:
        data = OAuthProviderData(
            auth_enabled=True,
            oidc_issuer_url="https://hydra.example.com",
            allowed_subjects="sub1",
            allowed_scope="tenant-service",
            client_id="client-id",
        )
        env = data.to_env_vars()
        assert env["AUTHENTICATION_ENABLED"] is True
        assert env["AUTHENTICATION_ISSUER"] == "https://hydra.example.com"
        assert env["AUTHENTICATION_ALLOWED_SUBJECTS"] == "sub1,client-id"
        assert env["AUTHENTICATION_REQUIRED_SCOPE"] == "tenant-service"
        assert "SERVICE_TOKEN_URL" not in env
        assert "SERVICE_CLIENT_ID" not in env
        assert "SERVICE_CLIENT_SECRET" not in env


class TestOAuthServiceCredentials:
    def test_is_ready_true_when_all_fields_present(self) -> None:
        creds = OAuthServiceCredentials(
            token_endpoint="https://hydra.example.com/oauth2/token",
            client_id="client-id",
            client_secret="client-secret",
        )
        assert creds.is_ready is True

    @pytest.mark.parametrize(
        "creds",
        [
            OAuthServiceCredentials(),
            OAuthServiceCredentials(token_endpoint="https://hydra.example.com/oauth2/token"),
            OAuthServiceCredentials(
                token_endpoint="https://hydra.example.com/oauth2/token",
                client_id="client-id",
            ),
            OAuthServiceCredentials(
                token_endpoint="https://hydra.example.com/oauth2/token",
                client_secret="client-secret",
            ),
        ],
    )
    def test_is_ready_false_when_missing_fields(self, creds: OAuthServiceCredentials) -> None:
        assert creds.is_ready is False


class TestOAuthIntegration:
    def test_transient_provider_error_returns_empty_data_and_caches(self) -> None:
        import ops

        requirer = MagicMock()
        requirer.is_client_created.return_value = True
        requirer.get_provider_info.side_effect = ops.SecretNotFoundError("not granted")
        integration = OAuthIntegration(requirer)

        assert integration.has_provider_info() is False
        assert integration.get_service_credentials() == OAuthServiceCredentials()
        assert integration.get_oauth_provider_data() == OAuthProviderData()
        requirer.get_provider_info.assert_called_once()

    def test_provider_info_is_cached_across_accessors(self) -> None:
        provider_info = MagicMock(
            issuer_url="https://hydra.example.com",
            token_endpoint="https://hydra.example.com/oauth2/token",
            client_id="client-id",
            client_secret="client-secret",
        )
        requirer = MagicMock()
        requirer.is_client_created.return_value = True
        requirer.get_provider_info.return_value = provider_info
        integration = OAuthIntegration(requirer)

        assert integration.has_provider_info() is True
        assert integration.get_service_credentials() == OAuthServiceCredentials(
            token_endpoint="https://hydra.example.com/oauth2/token",
            client_id="client-id",
            client_secret="client-secret",
        )
        assert integration.get_oauth_provider_data().oidc_issuer_url == "https://hydra.example.com"
        requirer.get_provider_info.assert_called_once()


class TestPermissionIngestionData:
    @pytest.fixture
    def mocked_requirer(self) -> MagicMock:
        return create_autospec(AuthorizationServiceListenerInfoRequirer)

    def test_load_with_grpc_url_and_oauth(self, mocked_requirer: MagicMock) -> None:
        mocked_requirer.get_grpc_url.return_value = "authorization-service-listener:9091"
        credentials = OAuthServiceCredentials(
            token_endpoint="https://hydra.example.com/oauth2/token",
            client_id="client-id",
            client_secret="client-secret",
        )
        data = PermissionIngestionData.load(mocked_requirer, credentials)
        assert data.grpc_url == "authorization-service-listener:9091"
        assert data.to_env_vars() == {
            "PERMISSIONS_PUBLISHING_MODE": "standalone",
            "AUTHORIZATION_SERVICE_GRPC_ADDRESS": "authorization-service-listener:9091",
            "SERVICE_TOKEN_URL": "https://hydra.example.com/oauth2/token",
            "SERVICE_CLIENT_ID": "client-id",
            "SERVICE_CLIENT_SECRET": "client-secret",
        }

    def test_load_empty(self, mocked_requirer: MagicMock) -> None:
        mocked_requirer.get_grpc_url.return_value = None
        data = PermissionIngestionData.load(mocked_requirer, OAuthServiceCredentials())
        assert data.grpc_url == ""
        assert data.to_env_vars() == {
            "PERMISSIONS_PUBLISHING_MODE": "standalone",
            "AUTHORIZATION_SERVICE_GRPC_ADDRESS": "",
            "SERVICE_TOKEN_URL": "",
            "SERVICE_CLIENT_ID": "",
            "SERVICE_CLIENT_SECRET": "",
        }

    def test_client_secret_redacted_in_repr(self) -> None:
        creds = OAuthServiceCredentials(
            token_endpoint="https://hydra.example.com/oauth2/token",
            client_id="client-id",
            client_secret="super-secret-value",
        )
        data = PermissionIngestionData(
            grpc_url="authorization-service-listener:9091",
            token_endpoint=creds.token_endpoint,
            client_id=creds.client_id,
            client_secret=creds.client_secret,
        )
        assert "super-secret-value" not in repr(creds)
        assert "super-secret-value" not in repr(data)
