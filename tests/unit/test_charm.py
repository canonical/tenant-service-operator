# Copyright 2025 Canonical Ltd.
# See LICENSE file for licensing details.

import json
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import ops
import pytest
from ops import StatusBase, testing
from ops.testing import ActionFailed
from pytest_mock import MockerFixture
from unit.conftest import create_state

from constants import (
    KRATOS_INFO_INTEGRATION_NAME,
    OAUTH_INTEGRATION_NAME,
    PERMISSION_INGESTION_INTEGRATION_NAME,
    WORKLOAD_CONTAINER,
)
from exceptions import MigrationCheckError, MigrationError


class TestPebbleReadyEvent:
    def test_when_event_emitted(
        self,
        context: testing.Context,
        mocked_open_port: MagicMock,
        mocked_charm_holistic_handler: MagicMock,
        mocked_workload_service_version: MagicMock,
        all_satisfied_conditions: None,
    ) -> None:
        state = create_state()

        state_out = context.run(
            context.on.pebble_ready(state.get_container(WORKLOAD_CONTAINER)), state
        )

        assert state_out.unit_status == testing.ActiveStatus()
        mocked_open_port.assert_called_once()
        mocked_charm_holistic_handler.assert_called_once()
        assert state_out.workload_version == mocked_workload_service_version.return_value


class TestAuthn:
    def test_when_oauth_relation_exists(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
    ) -> None:
        """Test that correct env vars are set when OAuth relation exists."""
        config = {
            "authn_allowed_subjects": "user1, user2",
            "authn_allowed_scope": "email",
        }

        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )

        state = create_state(
            relations=[
                oauth_relation,
                database_relation,
                peer_relation,
                kratos_info_relation,
            ],
            config=config,
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(
            context.on.pebble_ready(state.get_container(WORKLOAD_CONTAINER)), state
        )

        container_out = state_out.get_container(WORKLOAD_CONTAINER)
        layer = container_out.layers["tenant-service"]
        service = layer.services["tenant-service"]
        env = service.environment

        assert env["AUTHENTICATION_ENABLED"]
        assert env["AUTHENTICATION_ISSUER"] == "https://hydra.example.com"
        subjects = env["AUTHENTICATION_ALLOWED_SUBJECTS"].split(",")
        assert "tenant-service-client-id" in subjects
        assert "user1" in subjects
        assert "user2" in subjects
        assert env["AUTHENTICATION_REQUIRED_SCOPE"] == "email"
        assert env["AUTHENTICATION_JWKS_URL"] == ""

    def test_when_manual_config_exists(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
    ) -> None:
        """Test that correct env vars are set when manual config is provided."""
        config = {
            "authn_issuer": "https://manual.example.com",
            "authn_jwks_url": "https://manual.example.com/jwks",
            "authn_allowed_subjects": "manual_user",
            "authn_allowed_scope": "profile",
        }
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
            ],
            config=config,
            secrets=[api_token_secret],
        )

        state_out = context.run(
            context.on.pebble_ready(state.get_container(WORKLOAD_CONTAINER)), state
        )

        container_out = state_out.get_container(WORKLOAD_CONTAINER)
        layer = container_out.layers["tenant-service"]
        service = layer.services["tenant-service"]
        env = service.environment

        assert env["AUTHENTICATION_ENABLED"]
        assert env["AUTHENTICATION_ISSUER"] == "https://manual.example.com"
        assert env["AUTHENTICATION_JWKS_URL"] == "https://manual.example.com/jwks"
        assert env["AUTHENTICATION_ALLOWED_SUBJECTS"] == "manual_user"
        assert env["AUTHENTICATION_REQUIRED_SCOPE"] == "profile"


class TestTenantServiceInfo:
    @pytest.mark.parametrize("scope, published", [("tenant-service", "tenant-service"), ("", "")])
    def test_publishes_the_scope_callers_need(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        scope: str,
        published: str,
    ) -> None:
        info = testing.Relation(
            endpoint="tenant-service-info", interface="tenant_service_info", remote_app_name="sso"
        )
        client_secret = testing.Secret(
            id="tenant-service-client-secret", tracked_content={"secret": "supersecret"}
        )
        state = create_state(
            relations=[
                oauth_relation,
                database_relation,
                peer_relation,
                kratos_info_relation,
                info,
            ],
            config={"authn_allowed_scope": scope},
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(
            context.on.pebble_ready(state.get_container(WORKLOAD_CONTAINER)), state
        )

        data = state_out.get_relation(info.id).local_app_data
        assert data["grpc_url"]
        assert data.get("allowed_scope", "") == published


class TestTenantServiceInfoReadyEvent:
    def test_when_event_emitted(
        self,
        context: testing.Context,
        mocked_charm_holistic_handler: MagicMock,
    ) -> None:
        info = testing.Relation(
            endpoint="tenant-service-info", interface="tenant_service_info", remote_app_name="sso"
        )

        context.run(context.on.relation_created(info), create_state(relations=[info]))

        mocked_charm_holistic_handler.assert_called_once()


class TestConfigChangedEvent:
    def test_when_event_emitted(
        self,
        context: testing.Context,
        mocked_charm_holistic_handler: MagicMock,
        all_satisfied_conditions: None,
    ) -> None:
        state = create_state()

        state_out = context.run(context.on.config_changed(), state)

        assert state_out.unit_status == testing.ActiveStatus()
        mocked_charm_holistic_handler.assert_called_once()


class TestPublicRoute:
    def test_leader_submits_the_public_route(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
    ) -> None:
        public_route = testing.Relation(
            endpoint="public-route",
            interface="istio_ingress_route",
            remote_app_name="istio-ingress",
            remote_app_data={"external_host": "api.example.com", "tls_enabled": "True"},
        )
        state = create_state(
            relations=[database_relation, peer_relation, kratos_info_relation, public_route],
            secrets=[api_token_secret],
        )

        state_out = context.run(context.on.relation_changed(public_route), state)

        config = json.loads(state_out.get_relation(public_route.id).local_app_data["config"])
        assert config["listeners"][0]["port"] == 443
        (route,) = config["http_routes"]
        assert [(m["path"]["type"], m["path"]["value"]) for m in route["matches"]] == [
            ("PathPrefix", "/api/v0/tenants"),
            ("PathPrefix", "/api/v0/users"),
            ("PathPrefix", "/api/v0/me/tenants"),
        ]
        assert [b["port"] for b in route["backends"]] == [8080]


class TestIngressReadyEvent:
    def test_when_event_emitted(
        self,
        context: testing.Context,
        internal_route_integration: testing.Relation,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
    ) -> None:
        state = create_state(
            relations=[
                internal_route_integration,
                database_relation,
                peer_relation,
                kratos_info_relation,
            ],
            secrets=[api_token_secret],
        )

        state_out = context.run(context.on.relation_joined(internal_route_integration), state)

        assert state_out.unit_status == testing.ActiveStatus()


class TestIngressRevokedEvent:
    def test_when_event_emitted(
        self,
        context: testing.Context,
        internal_route_integration: testing.Relation,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
    ) -> None:
        state = create_state(
            relations=[
                internal_route_integration,
                database_relation,
                peer_relation,
                kratos_info_relation,
            ],
            secrets=[api_token_secret],
        )

        state_out = context.run(context.on.relation_broken(internal_route_integration), state)

        assert state_out.unit_status == testing.ActiveStatus()


class TestHolisticHandler:
    def test_when_container_not_connected(
        self,
        context: testing.Context,
        all_satisfied_conditions: None,
        mocker: MockerFixture,
    ) -> None:
        mocker.patch("charm.container_connectivity", return_value=False)
        state = create_state(can_connect=False)

        state_out = context.run(context.on.config_changed(), state)

        assert state_out.unit_status == testing.WaitingStatus("Container is not connected yet")

    def test_when_all_conditions_satisfied(
        self,
        context: testing.Context,
        internal_route_integration: testing.Relation,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        api_token: str,
    ) -> None:
        state = create_state(
            relations=[
                internal_route_integration,
                database_relation,
                peer_relation,
                kratos_info_relation,
            ],
            secrets=[api_token_secret],
        )

        state_out = context.run(context.on.config_changed(), state)

        layer = state_out.get_container("tenant-service").layers["tenant-service"]
        assert state_out.unit_status == testing.ActiveStatus()
        env = layer.services.get("tenant-service").environment
        assert env["WEBHOOKS_API_TOKEN"] == api_token
        assert env["KRATOS_ADMIN_URL"] == "http://kratos-admin:4434"
        assert env["INVITATION_LIFETIME"] == "24h"
        assert env["GRPC_PORT"] == str(50051)
        assert env["PORT"] == str(8080)
        assert env["DSN"].startswith("postgres://")
        assert "AUTHORIZATION_ENABLED" not in env

    def test_migration_needed_not_leader(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        mocked_cli: MagicMock,
    ) -> None:
        mocked_cli.return_value.migration_check.return_value = False

        state = create_state(
            leader=False,
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
            ],
            secrets=[api_token_secret],
        )

        context.run(context.on.config_changed(), state)

        mocked_cli.return_value.migrate_up.assert_not_called()

    def test_migration_needed_leader_success(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        mocked_cli: MagicMock,
    ) -> None:
        mocked_cli.return_value.migration_check.return_value = False

        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
            ],
            secrets=[api_token_secret],
        )

        context.run(context.on.config_changed(), state)

        mocked_cli.return_value.migrate_up.assert_called_once()

    def test_migration_needed_leader_failure(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        mocked_cli: MagicMock,
    ) -> None:
        mocked_cli.return_value.migration_check.return_value = False
        mocked_cli.return_value.migrate_up.side_effect = MigrationError("failed")

        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
            ],
            secrets=[api_token_secret],
        )

        context.run(context.on.config_changed(), state)

        mocked_cli.return_value.migrate_up.assert_called_once()

    def test_migration_check_failure(
        self,
        context: testing.Context,
        mocked_cli: MagicMock,
    ) -> None:
        mocked_cli.return_value.migration_check.side_effect = MigrationCheckError("failed")

        state = create_state(relations=[])

        context.run(context.on.config_changed(), state)

        mocked_cli.return_value.migrate_up.assert_not_called()


class TestCollectStatusEvent:
    def test_when_all_condition_satisfied(
        self,
        context: testing.Context,
        all_satisfied_conditions: MagicMock,
    ) -> None:
        state = create_state()

        state_out = context.run(context.on.collect_unit_status(), state)

        assert state_out.unit_status == testing.ActiveStatus()

    def test_status_when_valid_oauth_relation(
        self,
        context: testing.Context,
        all_satisfied_conditions: MagicMock,
        oauth_relation: testing.Relation,
    ) -> None:
        """Test that status is Active when OAuth relation is valid and no conflicting config."""
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        state = create_state(
            relations=[oauth_relation],
            secrets=[client_secret],
        )

        state_out = context.run(context.on.collect_unit_status(), state)

        assert state_out.unit_status == testing.ActiveStatus()

    def test_status_when_conflicting_config(
        self,
        context: testing.Context,
        all_satisfied_conditions: MagicMock,
        oauth_relation: testing.Relation,
    ) -> None:
        """Test behavior when both relation and manual issuer/jwks config are present."""
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )

        config = {
            "authn_issuer": "https://conflict.example.com",
        }
        state = create_state(
            relations=[oauth_relation],
            config=config,
            secrets=[client_secret],
        )

        state_out = context.run(context.on.collect_unit_status(), state)

        assert state_out.unit_status == testing.ActiveStatus(
            "Ignoring authentication config due to OAuth integration"
        )

    def test_status_when_partial_manual_config(
        self,
        context: testing.Context,
        all_satisfied_conditions: MagicMock,
    ) -> None:
        """Test BlockedStatus when manual config is missing issuer."""
        config = {
            "authn_allowed_subjects": "user1",
        }
        state = create_state(config=config)

        state_out = context.run(context.on.collect_unit_status(), state)

        assert isinstance(state_out.unit_status, testing.BlockedStatus)

    def test_status_when_sts_info_data_missing(
        self,
        context: testing.Context,
        all_satisfied_conditions: MagicMock,
    ) -> None:
        sts_info_relation = testing.Relation(endpoint="sts-info", interface="sts_info")
        state = create_state(relations=[sts_info_relation])

        state_out = context.run(context.on.collect_unit_status(), state)

        assert state_out.unit_status == testing.WaitingStatus("Waiting for sts-info data")

    @pytest.mark.parametrize(
        "oauth_relations, status",
        [
            pytest.param(
                [],
                testing.ActiveStatus("Ignoring sts-info integration: authentication is disabled"),
                id="authentication is disabled",
            ),
            pytest.param(
                [testing.Relation(endpoint=OAUTH_INTEGRATION_NAME, interface="oauth")],
                testing.ActiveStatus(),
                id="the oauth client is not created yet",
            ),
        ],
    )
    def test_status_when_sts_info_without_authentication(
        self,
        context: testing.Context,
        all_satisfied_conditions: MagicMock,
        sts_info_relation: testing.Relation,
        oauth_relations: list[testing.Relation],
        status: StatusBase,
    ) -> None:
        state = create_state(relations=[sts_info_relation, *oauth_relations])

        state_out = context.run(context.on.collect_unit_status(), state)

        assert state_out.unit_status == status

    @pytest.mark.parametrize(
        "condition, condition_value, status, message, leader",
        [
            (
                "container_connectivity",
                False,
                testing.WaitingStatus,
                "Container is not connected yet",
                True,
            ),
            (
                "WorkloadService.is_failing",
                True,
                testing.BlockedStatus,
                f"Failed to start the service, please check the "
                f"{WORKLOAD_CONTAINER} container logs",
                True,
            ),
            (
                "database_resource_is_created",
                False,
                testing.WaitingStatus,
                "Waiting for database creation",
                True,
            ),
            (
                "migration_is_ready",
                MigrationCheckError("failed"),
                testing.BlockedStatus,
                "Migration check failed: failed",
                True,
            ),
            (
                "migration_is_ready",
                False,
                testing.WaitingStatus,
                "Waiting for database migration",
                True,
            ),
            (
                "migration_is_ready",
                False,
                testing.WaitingStatus,
                "Waiting for leader unit to run the migration",
                False,
            ),
            (
                "kratos_info_integration_exists",
                False,
                testing.BlockedStatus,
                f"Missing integration {KRATOS_INFO_INTEGRATION_NAME}",
                True,
            ),
        ],
        ids=[
            "container_not_connected",
            "workload_service_failing",
            "database_resource_not_created",
            "migration_check_error",
            "migration_not_ready",
            "not_leader_waiting_for_migration",
            "kratos_info_missing",
        ],
    )
    def test_when_a_condition_failed(
        self,
        context: testing.Context,
        all_satisfied_conditions: MagicMock,
        condition: str,
        condition_value: bool | Exception,
        status: type[StatusBase],
        message: str,
        leader: bool,
    ) -> None:
        state = create_state(leader=leader)

        patch_kwargs: dict[str, Any] = {}
        if isinstance(condition_value, Exception):
            patch_kwargs["side_effect"] = condition_value
        else:
            patch_kwargs["return_value"] = condition_value

        with patch(f"charm.{condition}", **patch_kwargs):
            state_out = context.run(context.on.collect_unit_status(), state)

        assert isinstance(state_out.unit_status, status)
        assert state_out.unit_status.message == message


class TestDatabaseEvents:
    def test_on_database_created(
        self,
        context: testing.Context,
        mocked_charm_holistic_handler: MagicMock,
        database_relation: testing.Relation,
    ) -> None:
        state = create_state(relations=[database_relation])

        context.run(context.on.relation_changed(database_relation), state)

        mocked_charm_holistic_handler.assert_called_once()

    def test_on_database_integration_broken(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        mocker: MockerFixture,
    ) -> None:
        """Test that database relation-broken stops the workload service."""
        mock_stop = mocker.patch("ops.model.Container.stop")
        state = create_state(relations=[database_relation])

        context.run(context.on.relation_broken(database_relation), state)

        mock_stop.assert_called_once_with(WORKLOAD_CONTAINER)

    def test_on_database_integration_broken_container_not_connected(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
    ) -> None:
        """Test that database relation-broken handles disconnected container gracefully."""
        state = create_state(relations=[database_relation], can_connect=False)

        # Should not raise
        context.run(context.on.relation_broken(database_relation), state)


class TestGetAccessTokenAction:
    def test_when_oauth_integration_missing(
        self,
        context: testing.Context,
    ) -> None:
        """Test action failure when integration is missing."""
        state = create_state()

        with pytest.raises(ActionFailed, match="OAuth integration is not ready"):
            context.run(context.on.action("get-access-token"), state)

    def test_when_success(
        self,
        context: testing.Context,
        oauth_relation: testing.Relation,
        mocked_requests: MagicMock,
    ) -> None:
        """Test successful token retrieval."""
        mock_client = mocked_requests.return_value.__enter__.return_value
        mock_client.get_access_token.return_value = "my-token"

        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )

        state = create_state(
            relations=[oauth_relation],
            secrets=[client_secret],
        )

        context.run(context.on.action("get-access-token"), state)

        mock_client.get_access_token.assert_called_with(
            client_id="tenant-service-client-id",
            client_secret="supersecret",
        )


class TestCertificateEvents:
    def test_on_certificate_changed(
        self,
        context: testing.Context,
        certificate_transfer_relation: testing.Relation,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        mocked_subprocess_run: MagicMock,
        mocker: MockerFixture,
    ) -> None:
        mock_path = mocker.patch("charm.LOCAL_CHARM_CERTIFICATES_FILE")
        mock_path.exists.return_value = False
        mock_path.parent.mkdir.return_value = None

        mock_tls = mocker.patch("charm.TLSCertificates")
        mock_tls.load.return_value.ca_bundle = "some-ca-cert"

        state = create_state(
            relations=[
                certificate_transfer_relation,
                database_relation,
                peer_relation,
                kratos_info_relation,
            ],
            secrets=[api_token_secret],
        )

        context.run(context.on.relation_changed(certificate_transfer_relation), state)

        mock_path.write_text.assert_called_with("some-ca-cert")
        mocked_subprocess_run.assert_called()


class TestKratosInfoEvents:
    def test_on_kratos_info_changed(
        self,
        context: testing.Context,
        mocked_charm_holistic_handler: MagicMock,
        kratos_info_relation: testing.Relation,
    ) -> None:
        state = create_state(relations=[kratos_info_relation])

        context.run(context.on.relation_changed(kratos_info_relation), state)

        mocked_charm_holistic_handler.assert_called_once()

    def test_on_kratos_info_broken(
        self,
        context: testing.Context,
        mocked_charm_holistic_handler: MagicMock,
        kratos_info_relation: testing.Relation,
    ) -> None:
        state = create_state(relations=[kratos_info_relation])

        context.run(context.on.relation_broken(kratos_info_relation), state)

        mocked_charm_holistic_handler.assert_called_once()


class TestStsInfoEvents:
    def test_on_sts_info_changed(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        sts_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
    ) -> None:
        state = create_state(
            relations=[database_relation, peer_relation, kratos_info_relation, sts_info_relation],
            config={
                "authn_issuer": "https://hydra.example.com",
                "authn_jwks_url": "https://hydra.example.com/.well-known/jwks.json",
            },
            secrets=[api_token_secret],
        )

        state_out = context.run(context.on.relation_changed(sts_info_relation), state)

        layer = state_out.get_container("tenant-service").layers["tenant-service"]
        env = layer.services.get("tenant-service").environment
        assert env["AUTHENTICATION_ISSUER"] == "https://hydra.example.com"
        assert env["AUTHENTICATION_JWKS_URL"] == "https://hydra.example.com/.well-known/jwks.json"
        assert env["AUTHENTICATION_HTTP_JWKS_URL"] == "http://sts:8080/.well-known/jwks.json"

    def test_on_sts_info_broken(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        sts_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
    ) -> None:
        state = create_state(
            relations=[database_relation, peer_relation, kratos_info_relation, sts_info_relation],
            secrets=[api_token_secret],
        )

        state_out = context.run(context.on.relation_broken(sts_info_relation), state)

        layer = state_out.get_container("tenant-service").layers["tenant-service"]
        env = layer.services.get("tenant-service").environment
        assert env["AUTHENTICATION_HTTP_JWKS_URL"] == ""


class TestKratosLoginWebhookEvents:
    def test_on_kratos_login_webhook_ready(
        self,
        context: testing.Context,
        mocked_charm_holistic_handler: MagicMock,
    ) -> None:
        kratos_login_webhook_relation = testing.Relation(
            endpoint="kratos-login-webhook",
            interface="kratos_login_webhook",
            remote_app_name="kratos",
        )
        state = create_state(relations=[kratos_login_webhook_relation])

        context.run(context.on.relation_created(kratos_login_webhook_relation), state)

        mocked_charm_holistic_handler.assert_called_once()


class TestTLSFailure:
    def test_ensure_tls_subprocess_failure_blocks_plan(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        mocked_subprocess_run: MagicMock,
        mocker: MockerFixture,
    ) -> None:
        """Test that TLS CA update failure prevents pebble plan (returns False)."""
        mock_path = mocker.patch("charm.LOCAL_CHARM_CERTIFICATES_FILE")
        mock_path.exists.return_value = False
        mock_path.parent.mkdir.return_value = None

        mock_tls = mocker.patch("charm.TLSCertificates")
        mock_tls.load.return_value.ca_bundle = "new-ca-cert"

        mocked_subprocess_run.side_effect = subprocess.CalledProcessError(
            1, "update-ca-certificates"
        )

        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
            ],
            secrets=[api_token_secret],
        )

        state_out = context.run(context.on.config_changed(), state)

        mock_path.unlink.assert_called_with(missing_ok=True)
        # Service should NOT be planned since _ensure_tls returns False
        container_out = state_out.get_container(WORKLOAD_CONTAINER)
        assert "tenant-service" not in container_out.layers


class TestCABundle:
    @pytest.fixture
    def charm_copy(self, mocker: MockerFixture, tmp_path: Path) -> Path:
        """The charm's copy of the bundle it last applied."""
        return mocker.patch("charm.LOCAL_CHARM_CERTIFICATES_FILE", tmp_path / "ca.crt")

    @pytest.fixture
    def state(
        self,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
    ) -> testing.State:
        return create_state(
            relations=[database_relation, peer_relation, kratos_info_relation],
            secrets=[api_token_secret],
        )

    @pytest.mark.parametrize(
        "error",
        [
            pytest.param(ops.pebble.ConnectionError("pebble is down"), id="pebble is down"),
            pytest.param(TimeoutError("timed out"), id="pebble does not answer in time"),
        ],
    )
    def test_failed_push_is_retried(
        self,
        context: testing.Context,
        state: testing.State,
        charm_copy: Path,
        mocker: MockerFixture,
        error: Exception,
    ) -> None:
        mocker.patch("charm.TLSCertificates").load.return_value.ca_bundle = "new-ca-cert"
        push = mocker.patch(
            "charm.WorkloadService.update_ca_certs",
            side_effect=[error, True],
        )

        context.run(context.on.config_changed(), state)
        context.run(context.on.config_changed(), state)

        assert push.call_count == 2

    def test_failed_removal_is_retried(
        self,
        context: testing.Context,
        state: testing.State,
        charm_copy: Path,
        mocked_subprocess_run: MagicMock,
        mocker: MockerFixture,
    ) -> None:
        charm_copy.write_text("old-ca-cert")
        mocker.patch("charm.TLSCertificates").load.return_value.ca_bundle = ""
        mocked_subprocess_run.side_effect = subprocess.CalledProcessError(
            1, "update-ca-certificates"
        )

        context.run(context.on.config_changed(), state)

        assert charm_copy.read_text() == "old-ca-cert"

    def test_applied_bundle_with_crlf_line_endings_is_not_applied_again(
        self,
        context: testing.Context,
        state: testing.State,
        charm_copy: Path,
        mocked_subprocess_run: MagicMock,
        mocker: MockerFixture,
    ) -> None:
        bundle = "ca-cert-line-1\r\nca-cert-line-2"
        charm_copy.write_text(bundle)
        mocker.patch("charm.TLSCertificates").load.return_value.ca_bundle = bundle
        push = mocker.patch("charm.WorkloadService.update_ca_certs")

        context.run(context.on.config_changed(), state)

        mocked_subprocess_run.assert_not_called()
        push.assert_not_called()


class TestSecretMissing:
    def test_api_token_missing_raises_value_error(self) -> None:
        """Test that accessing api_token without secret raises ValueError."""
        from unittest.mock import MagicMock as MockModel

        from secret import Secrets

        mock_model = MockModel()
        mock_model.get_secret.side_effect = ops.SecretNotFoundError("not found")
        secrets = Secrets(mock_model)
        with pytest.raises(ValueError, match="API token secret is not available"):
            _ = secrets.api_token

    def test_to_env_vars_with_missing_secret_raises(self) -> None:
        """Test that to_env_vars raises when api_token is missing."""
        from unittest.mock import MagicMock as MockModel

        from secret import Secrets

        mock_model = MockModel()
        mock_model.get_secret.side_effect = ops.SecretNotFoundError("not found")
        secrets = Secrets(mock_model)
        with pytest.raises(ValueError, match="API token secret is not available"):
            secrets.to_env_vars()


class TestStandaloneMode:
    def test_standalone_mode_happy_path(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        permission_ingestion_relation: testing.Relation,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
                permission_ingestion_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(
            context.on.pebble_ready(state.get_container(WORKLOAD_CONTAINER)), state
        )

        assert state_out.unit_status == testing.ActiveStatus()
        assert state_out.get_relation(permission_ingestion_relation.id).local_app_data == {
            "client_id": "tenant-service-client-id"
        }
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["PERMISSIONS_PUBLISHING_MODE"] == "standalone"
        assert env["AUTHORIZATION_SERVICE_GRPC_ADDRESS"] == "authorization-service-listener:9091"
        assert env["SERVICE_TOKEN_URL"] == "https://hydra.example.com/oauth2/token"
        assert env["SERVICE_CLIENT_ID"] == "tenant-service-client-id"
        assert env["SERVICE_CLIENT_SECRET"] == "supersecret"

    def test_noop_mode_omits_service_credentials_even_when_oauth_present(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(
            context.on.pebble_ready(state.get_container(WORKLOAD_CONTAINER)), state
        )

        assert state_out.unit_status == testing.ActiveStatus()
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["PERMISSIONS_PUBLISHING_MODE"] == "noop"
        assert "AUTHORIZATION_SERVICE_GRPC_ADDRESS" not in env
        assert "SERVICE_TOKEN_URL" not in env
        assert "SERVICE_CLIENT_ID" not in env
        assert "SERVICE_CLIENT_SECRET" not in env

    def test_standalone_unready_permission_ingestion_relation_waits_and_plans_noop(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        mocker: MockerFixture,
    ) -> None:
        mocker.patch("charm.migration_is_ready", return_value=False)
        migrate_up_mock = mocker.patch("charm.CommandLine.migrate_up")
        mock_stop = mocker.patch("ops.model.Container.stop")
        unready_rel = testing.Relation(
            endpoint=PERMISSION_INGESTION_INTEGRATION_NAME,
            interface="authorization_service_listener_info",
            remote_app_name="authorization-service-listener",
            remote_app_data={},
        )
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
                unready_rel,
            ],
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(context.on.relation_created(unready_rel), state)

        migrate_up_mock.assert_called_once()
        mock_stop.assert_not_called()
        assert state_out.get_relation(unready_rel.id).local_app_data == {
            "client_id": "tenant-service-client-id"
        }
        assert state_out.unit_status == testing.WaitingStatus(
            f"Waiting for {PERMISSION_INGESTION_INTEGRATION_NAME}"
        )
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["PERMISSIONS_PUBLISHING_MODE"] == "noop"
        assert "AUTHORIZATION_SERVICE_GRPC_ADDRESS" not in env
        assert "SERVICE_CLIENT_SECRET" not in env

    def test_standalone_missing_oauth_relation_blocks_and_plans_noop(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        permission_ingestion_relation: testing.Relation,
        mocker: MockerFixture,
    ) -> None:
        mock_stop = mocker.patch("ops.model.Container.stop")
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                permission_ingestion_relation,
            ],
            secrets=[api_token_secret],
        )

        state_out = context.run(
            context.on.pebble_ready(state.get_container(WORKLOAD_CONTAINER)), state
        )

        mock_stop.assert_not_called()
        assert state_out.unit_status == testing.BlockedStatus(
            f"Missing integration {OAUTH_INTEGRATION_NAME}"
        )
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["PERMISSIONS_PUBLISHING_MODE"] == "noop"
        assert "AUTHORIZATION_SERVICE_GRPC_ADDRESS" not in env
        assert "SERVICE_CLIENT_SECRET" not in env

    def test_standalone_unready_oauth_relation_waits_and_plans_noop(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        permission_ingestion_relation: testing.Relation,
        mocker: MockerFixture,
    ) -> None:
        mock_stop = mocker.patch("ops.model.Container.stop")
        unready_oauth_rel = testing.Relation(
            endpoint=OAUTH_INTEGRATION_NAME,
            interface="oauth",
            remote_app_name="hydra",
            remote_app_data={},
        )
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                permission_ingestion_relation,
                unready_oauth_rel,
            ],
            secrets=[api_token_secret],
        )

        state_out = context.run(
            context.on.pebble_ready(state.get_container(WORKLOAD_CONTAINER)), state
        )

        mock_stop.assert_not_called()
        assert state_out.unit_status == testing.WaitingStatus(
            f"Waiting for {OAUTH_INTEGRATION_NAME} integration"
        )
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["PERMISSIONS_PUBLISHING_MODE"] == "noop"
        assert "AUTHORIZATION_SERVICE_GRPC_ADDRESS" not in env
        assert "SERVICE_CLIENT_SECRET" not in env

    def test_permission_ingestion_events_trigger_holistic_handler(
        self,
        context: testing.Context,
        mocked_charm_holistic_handler: MagicMock,
        permission_ingestion_relation: testing.Relation,
    ) -> None:
        empty_rel = testing.Relation(
            id=permission_ingestion_relation.id,
            endpoint=PERMISSION_INGESTION_INTEGRATION_NAME,
            interface="authorization_service_listener_info",
            remote_app_name="authorization-service-listener",
            remote_app_data={},
        )
        context.run(context.on.relation_created(empty_rel), create_state(relations=[empty_rel]))
        assert mocked_charm_holistic_handler.call_count == 1

        state = create_state(relations=[permission_ingestion_relation])
        context.run(context.on.relation_changed(permission_ingestion_relation), state)
        assert mocked_charm_holistic_handler.call_count == 2

        context.run(context.on.relation_broken(permission_ingestion_relation), state)
        assert mocked_charm_holistic_handler.call_count == 3

    def test_standalone_oauth_relation_broken_falls_back_to_noop(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        permission_ingestion_relation: testing.Relation,
        oauth_relation: testing.Relation,
        mocker: MockerFixture,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        initial_state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                permission_ingestion_relation,
                oauth_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )
        standalone_state = context.run(
            context.on.pebble_ready(initial_state.get_container(WORKLOAD_CONTAINER)),
            initial_state,
        )
        standalone_env = (
            standalone_state
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert standalone_env["PERMISSIONS_PUBLISHING_MODE"] == "standalone"
        assert standalone_env["SERVICE_CLIENT_SECRET"] == "supersecret"

        mock_stop = mocker.patch("ops.model.Container.stop")
        state_out = context.run(
            context.on.relation_broken(standalone_state.get_relation(oauth_relation.id)),
            standalone_state,
        )
        mock_stop.assert_not_called()
        assert state_out.get_relation(permission_ingestion_relation.id).local_app_data == {}
        assert state_out.unit_status == testing.BlockedStatus(
            f"Missing integration {OAUTH_INTEGRATION_NAME}"
        )
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["PERMISSIONS_PUBLISHING_MODE"] == "noop"
        assert "AUTHORIZATION_SERVICE_GRPC_ADDRESS" not in env
        assert "SERVICE_TOKEN_URL" not in env
        assert "SERVICE_CLIENT_ID" not in env
        assert "SERVICE_CLIENT_SECRET" not in env

    def test_permission_ingestion_relation_broken_switches_to_noop_mode(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        permission_ingestion_relation: testing.Relation,
        oauth_relation: testing.Relation,
        mocker: MockerFixture,
    ) -> None:
        mock_stop = mocker.patch("ops.model.Container.stop")
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                permission_ingestion_relation,
                oauth_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(context.on.relation_broken(permission_ingestion_relation), state)
        mock_stop.assert_not_called()
        assert state_out.unit_status == testing.ActiveStatus()
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["PERMISSIONS_PUBLISHING_MODE"] == "noop"
        assert "AUTHORIZATION_SERVICE_GRPC_ADDRESS" not in env
        assert "SERVICE_TOKEN_URL" not in env
        assert "SERVICE_CLIENT_ID" not in env
        assert "SERVICE_CLIENT_SECRET" not in env

    def test_noop_oauth_relation_broken_does_not_stop_workload_service(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        mocker: MockerFixture,
    ) -> None:
        mock_stop = mocker.patch("ops.model.Container.stop")
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
            ],
            secrets=[api_token_secret],
        )

        state_out = context.run(context.on.relation_broken(oauth_relation), state)
        mock_stop.assert_not_called()
        assert state_out.unit_status == testing.ActiveStatus()

    def test_standalone_preserves_running_noop_workload_when_unready(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        mocker: MockerFixture,
    ) -> None:
        noop_state = create_state(
            relations=[database_relation, peer_relation, kratos_info_relation],
            secrets=[api_token_secret],
        )
        running_state = context.run(
            context.on.pebble_ready(noop_state.get_container(WORKLOAD_CONTAINER)),
            noop_state,
        )
        assert running_state.unit_status == testing.ActiveStatus()

        unready_rel = testing.Relation(
            endpoint=PERMISSION_INGESTION_INTEGRATION_NAME,
            interface="authorization_service_listener_info",
            remote_app_name="authorization-service-listener",
            remote_app_data={},
        )
        mock_stop = mocker.patch("ops.model.Container.stop")
        state_with_rel = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                unready_rel,
            ],
            secrets=[api_token_secret],
            containers=list(running_state.containers),
        )
        state_out = context.run(context.on.relation_created(unready_rel), state_with_rel)

        mock_stop.assert_not_called()
        assert (
            state_out.get_container(WORKLOAD_CONTAINER).service_statuses[WORKLOAD_CONTAINER]
            == testing.pebble.ServiceStatus.ACTIVE
        )
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["PERMISSIONS_PUBLISHING_MODE"] == "noop"

    def test_standalone_oauth_changed_publishes_client_id_and_transitions(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        permission_ingestion_relation: testing.Relation,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
                permission_ingestion_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(context.on.relation_changed(oauth_relation), state)

        assert state_out.unit_status == testing.ActiveStatus()
        assert state_out.get_relation(permission_ingestion_relation.id).local_app_data == {
            "client_id": "tenant-service-client-id"
        }

    def test_standalone_provider_clears_grpc_url_falls_back_to_noop_and_waits(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        mocker: MockerFixture,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        cleared_rel = testing.Relation(
            endpoint=PERMISSION_INGESTION_INTEGRATION_NAME,
            interface="authorization_service_listener_info",
            remote_app_name="authorization-service-listener",
            remote_app_data={},
        )
        mock_stop = mocker.patch("ops.model.Container.stop")
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
                cleared_rel,
            ],
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(context.on.relation_changed(cleared_rel), state)

        mock_stop.assert_not_called()
        assert state_out.get_relation(cleared_rel.id).local_app_data == {
            "client_id": "tenant-service-client-id"
        }
        assert state_out.unit_status == testing.WaitingStatus(
            f"Waiting for {PERMISSION_INGESTION_INTEGRATION_NAME}"
        )
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["PERMISSIONS_PUBLISHING_MODE"] == "noop"
        assert "AUTHORIZATION_SERVICE_GRPC_ADDRESS" not in env
        assert "SERVICE_CLIENT_SECRET" not in env

    def test_standalone_non_leader_does_not_write_client_id(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        permission_ingestion_relation: testing.Relation,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        state = create_state(
            leader=False,
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
                permission_ingestion_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(
            context.on.pebble_ready(state.get_container(WORKLOAD_CONTAINER)), state
        )

        assert state_out.get_relation(permission_ingestion_relation.id).local_app_data == {}

    def test_standalone_transient_oauth_secret_error_fails_closed_and_keeps_client_id(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        permission_ingestion_relation: testing.Relation,
        mocker: MockerFixture,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        initial_state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
                permission_ingestion_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )
        running_state = context.run(
            context.on.pebble_ready(initial_state.get_container(WORKLOAD_CONTAINER)),
            initial_state,
        )

        mock_plan = mocker.patch("charm.PebbleService.plan")
        mocker.patch(
            "integrations.OAuthRequirer.get_provider_info",
            side_effect=ops.SecretNotFoundError("not granted yet"),
        )

        state_out = context.run(context.on.config_changed(), running_state)

        mock_plan.assert_not_called()
        assert state_out.get_relation(permission_ingestion_relation.id).local_app_data == {
            "client_id": "tenant-service-client-id"
        }
        assert state_out.unit_status == testing.WaitingStatus(
            f"Waiting for {OAUTH_INTEGRATION_NAME} integration"
        )
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["AUTHENTICATION_ENABLED"] is True

    def test_noop_transient_oauth_secret_error_fails_closed(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        mocker: MockerFixture,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        initial_state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )
        running_state = context.run(
            context.on.pebble_ready(initial_state.get_container(WORKLOAD_CONTAINER)),
            initial_state,
        )

        mock_plan = mocker.patch("charm.PebbleService.plan")
        mocker.patch(
            "integrations.OAuthRequirer.get_provider_info",
            side_effect=ops.SecretNotFoundError("not granted yet"),
        )

        state_out = context.run(context.on.config_changed(), running_state)

        mock_plan.assert_not_called()
        assert state_out.unit_status == testing.WaitingStatus(
            f"Waiting for {OAUTH_INTEGRATION_NAME} integration"
        )
        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["AUTHENTICATION_ENABLED"] is True

    def test_standalone_status_priority_missing_oauth_beats_unready_permission_ingestion(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
    ) -> None:
        unready_rel = testing.Relation(
            endpoint=PERMISSION_INGESTION_INTEGRATION_NAME,
            interface="authorization_service_listener_info",
            remote_app_name="authorization-service-listener",
            remote_app_data={},
        )
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                unready_rel,
            ],
            secrets=[api_token_secret],
        )

        state_out = context.run(context.on.relation_created(unready_rel), state)

        assert state_out.unit_status == testing.BlockedStatus(
            f"Missing integration {OAUTH_INTEGRATION_NAME}"
        )

    def test_standalone_non_leader_oauth_broken_does_not_clear_client_id(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        permission_ingestion_relation: testing.Relation,
        oauth_relation: testing.Relation,
    ) -> None:
        rel_with_client_id = testing.Relation(
            id=permission_ingestion_relation.id,
            endpoint=PERMISSION_INGESTION_INTEGRATION_NAME,
            interface="authorization_service_listener_info",
            remote_app_name="authorization-service-listener",
            local_app_data={"client_id": "tenant-service-client-id"},
            remote_app_data=permission_ingestion_relation.remote_app_data,
        )
        state = create_state(
            leader=False,
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                rel_with_client_id,
                oauth_relation,
            ],
            secrets=[api_token_secret],
        )

        state_out = context.run(context.on.relation_broken(oauth_relation), state)

        assert state_out.get_relation(rel_with_client_id.id).local_app_data == {
            "client_id": "tenant-service-client-id"
        }

    def test_standalone_leader_elected_publishes_client_id(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        permission_ingestion_relation: testing.Relation,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        state = create_state(
            leader=True,
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
                permission_ingestion_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(context.on.leader_elected(), state)

        assert state_out.get_relation(permission_ingestion_relation.id).local_app_data == {
            "client_id": "tenant-service-client-id"
        }

    def test_standalone_secret_changed_updates_client_secret_in_pebble_layer(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        oauth_relation: testing.Relation,
        permission_ingestion_relation: testing.Relation,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "old-secret"},
            latest_content={"secret": "new-secret"},
        )
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                oauth_relation,
                permission_ingestion_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )

        state_out = context.run(context.on.secret_changed(client_secret), state)

        env = (
            state_out
            .get_container(WORKLOAD_CONTAINER)
            .layers["tenant-service"]
            .services["tenant-service"]
            .environment
        )
        assert env["SERVICE_CLIENT_SECRET"] == "new-secret"

    def test_standalone_invalid_client_id_logs_validation_error(
        self,
        context: testing.Context,
        database_relation: testing.Relation,
        peer_relation: testing.PeerRelation,
        kratos_info_relation: testing.Relation,
        api_token_secret: testing.Secret,
        permission_ingestion_relation: testing.Relation,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        client_secret = testing.Secret(
            id="tenant-service-client-secret",
            tracked_content={"secret": "supersecret"},
            latest_content={"secret": "supersecret"},
        )
        whitespace_oauth_rel = testing.Relation(
            endpoint=OAUTH_INTEGRATION_NAME,
            interface="oauth",
            remote_app_name="hydra",
            remote_app_data={
                "issuer_url": "https://hydra.example.com",
                "authorization_endpoint": "https://hydra.example.com/oauth2/auth",
                "token_endpoint": "https://hydra.example.com/oauth2/token",
                "introspection_endpoint": "https://hydra.example.com/admin/oauth2/introspect",
                "userinfo_endpoint": "https://hydra.example.com/userinfo",
                "jwks_endpoint": "https://hydra.example.com/.well-known/jwks.json",
                "scope": "openid profile email",
                "client_id": "   ",
                "client_secret_id": "tenant-service-client-secret",
            },
        )
        state = create_state(
            relations=[
                database_relation,
                peer_relation,
                kratos_info_relation,
                whitespace_oauth_rel,
                permission_ingestion_relation,
            ],
            secrets=[client_secret, api_token_secret],
        )

        with caplog.at_level("WARNING", logger="charm"):
            state_out = context.run(
                context.on.pebble_ready(state.get_container(WORKLOAD_CONTAINER)), state
            )

        assert state_out.get_relation(permission_ingestion_relation.id).local_app_data == {}
        assert "Failed to publish client_id to permission-ingestion:" in caplog.text
