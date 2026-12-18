# Changelog

## [1.3.0](https://github.com/canonical/tenant-service-operator/compare/v1.2.0...v1.3.0) (2026-12-18)


### Features

* add the sts-info integration ([8cb5e7e](https://github.com/canonical/tenant-service-operator/commit/8cb5e7eb9fcc14860c16278a45fc114f9475941b))
* add the sts-info integration ([#108](https://github.com/canonical/tenant-service-operator/issues/108)) ([6ba6b99](https://github.com/canonical/tenant-service-operator/commit/6ba6b99fe2e5eb48a5b0bfa1e0bef95e91e698b3))
* expose the management API on a public Istio route ([a611388](https://github.com/canonical/tenant-service-operator/commit/a611388bab1c60fb90a91eee4e8e1e61a9155bc2))
* expose the management API on a public Istio route ([#122](https://github.com/canonical/tenant-service-operator/issues/122)) ([bb4388b](https://github.com/canonical/tenant-service-operator/commit/bb4388b34028ff8447cd802a09dbaae33e563f87))
* integrate with `authorization-service-listener-info` to support standalone mode ([#111](https://github.com/canonical/tenant-service-operator/issues/111)) ([d8ab6f2](https://github.com/canonical/tenant-service-operator/commit/d8ab6f2f8aabb44ed2355f31d3b158f6eefa08cb))
* integrate with authorization-service-listener-info to support standalone mode ([9d02c66](https://github.com/canonical/tenant-service-operator/commit/9d02c66724dbbd0f2c7e7c4bb77f3a753a7deb40))


### Bug Fixes

* report sts-info data that is missing or ignored ([2126112](https://github.com/canonical/tenant-service-operator/commit/21261125e9c4240b026b59b2c271b589559a7974))
* run tenant-service v0.7.0 ([03ad152](https://github.com/canonical/tenant-service-operator/commit/03ad1525d8c5d1d5f976fc42441f1ee8809b9a9e))
* tell a pending oauth client from disabled authentication ([60bfbfc](https://github.com/canonical/tenant-service-operator/commit/60bfbfcd1d3aa6401c38847da9607337377b0670))

## [1.2.0](https://github.com/canonical/tenant-service-operator/compare/v1.1.2...v1.2.0) (2026-12-07)


### Features

* publish the scope that admits a caller in tenant-service-info ([13ee40f](https://github.com/canonical/tenant-service-operator/commit/13ee40f38b7aab15c22b9236f652fca322abb367))
* publish the scope that admits a caller in tenant-service-info ([#63](https://github.com/canonical/tenant-service-operator/issues/63)) ([dbc41c1](https://github.com/canonical/tenant-service-operator/commit/dbc41c10c9cf8aa95f3179c94ee75d7804f13716))
* skip the registration webhook for the byo-sso provider ([23e58f7](https://github.com/canonical/tenant-service-operator/commit/23e58f7025d9dfa0b45e2c18f4ff6ca29a721308))
* skip the registration webhook for the byo-sso provider ([#64](https://github.com/canonical/tenant-service-operator/issues/64)) ([6101f09](https://github.com/canonical/tenant-service-operator/commit/6101f09d08cb91488f95e6c28f2d87f6622e3be5))


### Bug Fixes

* ask for the management token through the workload's proxy ([58c2ba8](https://github.com/canonical/tenant-service-operator/commit/58c2ba87be595852b2ff53321ceab588ae4e2e81)), closes [#68](https://github.com/canonical/tenant-service-operator/issues/68)
* ask for the management token through the workload's proxy ([#69](https://github.com/canonical/tenant-service-operator/issues/69)) ([0bd2fac](https://github.com/canonical/tenant-service-operator/commit/0bd2facbe7d5859b4e9f231cc4972e643755825f))
* **ci:** let the Terraform job comment on the pull request ([67f7424](https://github.com/canonical/tenant-service-operator/commit/67f74247077da62b6a0763c1ed61175a07a8ae4b))
* **ci:** let the Terraform job comment on the pull request ([#101](https://github.com/canonical/tenant-service-operator/issues/101)) ([b2f17f5](https://github.com/canonical/tenant-service-operator/commit/b2f17f506540ea3b1bacc03a3dfa95f26dd7fe0f))
* **deps:** update dependency cosl to ~=1.12.1 ([55ffbee](https://github.com/canonical/tenant-service-operator/commit/55ffbeeab851b25cfde81ab13e5554a268c1a8eb))
* **deps:** update dependency cosl to ~=1.12.1 ([#92](https://github.com/canonical/tenant-service-operator/issues/92)) ([d166033](https://github.com/canonical/tenant-service-operator/commit/d166033a58bcbe0f2a99df97f39cfd9a70f9138f))
* invite and provision users without a role, remove update-user-role ([473f3b5](https://github.com/canonical/tenant-service-operator/commit/473f3b5e4d5ef7d1e2d95a41698f1dd9f44c88e3))
* retry a failed CA bundle update and compare the bundle byte for byte ([c3651bf](https://github.com/canonical/tenant-service-operator/commit/c3651bf034b89d288e3bbb361348f0155efc5f67))
* retry a failed CA bundle update and compare the bundle byte for byte ([#65](https://github.com/canonical/tenant-service-operator/issues/65)) ([26fa056](https://github.com/canonical/tenant-service-operator/commit/26fa056c32e6f94fa955e2b8518fa75dbc7a2feb))
* run tenant-service v0.5.0 ([#97](https://github.com/canonical/tenant-service-operator/issues/97)) ([72835bc](https://github.com/canonical/tenant-service-operator/commit/72835bcfc10514a976c8bbf710d6cd5aae9dd433))
* stop configuring OpenFGA, which the service no longer uses ([980b786](https://github.com/canonical/tenant-service-operator/commit/980b786ced1d33a58b03446896bc56a185dba1f4))
* stop creating an OpenFGA model, which the service no longer has ([d184dcb](https://github.com/canonical/tenant-service-operator/commit/d184dcbe6169a8098f4d759742c4549e454eb702))
* update oci-image to ghcr.io/canonical/tenant-service:v0.5.0 ([83060d4](https://github.com/canonical/tenant-service-operator/commit/83060d4d039adc90084ddac6cb496ac620076f2b))

## [1.1.2](https://github.com/canonical/tenant-service-operator/compare/v1.1.1...v1.1.2) (2026-10-13)


### Bug Fixes

* **deps:** update dependency cosl to ~=1.10.2 ([b35e1d7](https://github.com/canonical/tenant-service-operator/commit/b35e1d726fbc517573ea4c1c75a1498848baa6de))
* **deps:** update dependency cosl to ~=1.10.2 ([#30](https://github.com/canonical/tenant-service-operator/issues/30)) ([a42c054](https://github.com/canonical/tenant-service-operator/commit/a42c054dd0bad9bbd4485cb2182eb2bec47859f0))
* **deps:** update dependency cosl to ~=1.11.2 ([31911f3](https://github.com/canonical/tenant-service-operator/commit/31911f3aa3230b07058d10875ce8415740188805))
* **deps:** update dependency cosl to ~=1.11.2 ([#58](https://github.com/canonical/tenant-service-operator/issues/58)) ([f5a21ce](https://github.com/canonical/tenant-service-operator/commit/f5a21cea995d3968f3fc88c65276940a85e20c9d))
* **deps:** update dependency lightkube to ~=0.22.0 ([2f7dd00](https://github.com/canonical/tenant-service-operator/commit/2f7dd0010978f25eed30a74a81e14d4f305f6f4d))
* **deps:** update dependency lightkube to ~=0.22.0 ([#29](https://github.com/canonical/tenant-service-operator/issues/29)) ([af9f870](https://github.com/canonical/tenant-service-operator/commit/af9f8707287ae6faea42289ded81dfdfb6648e6e))
* **deps:** update dependency lightkube to v1 ([ad5c112](https://github.com/canonical/tenant-service-operator/commit/ad5c11248866b608a9c564ab798353ffd3079685))
* **deps:** update dependency lightkube to v1 ([#41](https://github.com/canonical/tenant-service-operator/issues/41)) ([48ba41f](https://github.com/canonical/tenant-service-operator/commit/48ba41fefbb3ca4b2a23544a1b8a10878bea973a))
* **deps:** update dependency lightkube-models to ~=1.36.3.8 ([dcb583a](https://github.com/canonical/tenant-service-operator/commit/dcb583acebcaa66f0f5714d79eb1fa9bec142b33))
* **deps:** update dependency lightkube-models to ~=1.36.3.8 ([#32](https://github.com/canonical/tenant-service-operator/issues/32)) ([a37404b](https://github.com/canonical/tenant-service-operator/commit/a37404b8860f444ba52cacf2a344124d5a26d39a))
* **deps:** update dependency lightkube-models to ~=1.37.0.8 ([d4d09e1](https://github.com/canonical/tenant-service-operator/commit/d4d09e193e254a1008de46e40fd56bc261e0b889))
* **deps:** update dependency lightkube-models to ~=1.37.0.8 ([#48](https://github.com/canonical/tenant-service-operator/issues/48)) ([d53148e](https://github.com/canonical/tenant-service-operator/commit/d53148e4ce8524a56830b3f3689d8256a2ef3f3f))
* **deps:** update dependency pydantic to ~=2.14.0 ([acd3735](https://github.com/canonical/tenant-service-operator/commit/acd373511849b46db7c941a0dad43ca4ead13646))
* **deps:** update dependency pydantic to ~=2.14.0 ([#61](https://github.com/canonical/tenant-service-operator/issues/61)) ([7b384f8](https://github.com/canonical/tenant-service-operator/commit/7b384f854cda099eb7aa652b380c5cf4e16f6037))
* **deps:** update dependency requests to ~=2.34.2 ([55fb90a](https://github.com/canonical/tenant-service-operator/commit/55fb90a9c3373cf36a8d4e7762458408a1c26497))
* **deps:** update dependency requests to ~=2.34.2 ([#36](https://github.com/canonical/tenant-service-operator/issues/36)) ([79a9fcc](https://github.com/canonical/tenant-service-operator/commit/79a9fccbed6aea4ca5ad2da2c5722471107c058b))

## [1.1.1](https://github.com/canonical/tenant-service-operator/compare/v1.1.0...v1.1.1) (2026-05-28)


### Bug Fixes

* **deps:** update dependency cosl to ~=1.9.1 ([a70ed74](https://github.com/canonical/tenant-service-operator/commit/a70ed74eec2e67e606e629925220190da4f64c4b))
* **deps:** update dependency cosl to ~=1.9.1 ([#9](https://github.com/canonical/tenant-service-operator/issues/9)) ([049c6c9](https://github.com/canonical/tenant-service-operator/commit/049c6c90842a1191139288f32c5c9f24d93ac86f))
* **deps:** update dependency lightkube to ~=0.21.0 ([3db4a97](https://github.com/canonical/tenant-service-operator/commit/3db4a97bc7a91e437069cb39ffb44235b1d059b5))
* **deps:** update dependency lightkube to ~=0.21.0 ([#10](https://github.com/canonical/tenant-service-operator/issues/10)) ([403a443](https://github.com/canonical/tenant-service-operator/commit/403a4430c98fe6de60919b5e4abc4140fd167cdb))
* **deps:** update dependency lightkube-models to ~=1.35.0.8 ([852e8b7](https://github.com/canonical/tenant-service-operator/commit/852e8b755320735c8a9822c6d8e51d493cbd424a))
* **deps:** update dependency lightkube-models to ~=1.35.0.8 ([#11](https://github.com/canonical/tenant-service-operator/issues/11)) ([4caef76](https://github.com/canonical/tenant-service-operator/commit/4caef76f318457dbead9b0bf64cba81e1097b9ec))
* **deps:** update dependency pydantic to ~=2.13.4 ([0554fa2](https://github.com/canonical/tenant-service-operator/commit/0554fa2463a3ac6ab2264f43161c866ee097c103))
* **deps:** update dependency pydantic to ~=2.13.4 ([#12](https://github.com/canonical/tenant-service-operator/issues/12)) ([47c1541](https://github.com/canonical/tenant-service-operator/commit/47c1541e4d28c63bd98e6733874717f2791fbfd3))

## [1.1.0](https://github.com/canonical/tenant-service-operator/compare/v1.0.6...v1.1.0) (2026-05-28)


### Features

* add tenant-service-info charm library ([7521b40](https://github.com/canonical/tenant-service-operator/commit/7521b40a4dde8a9c751ad5e634ffeb3645c8dfda))
* add tenant-service-info relation and fix integrations ([f87eee0](https://github.com/canonical/tenant-service-operator/commit/f87eee054760199919a34a179287a77405abcd93))
* implement charm source modules ([8f5e56e](https://github.com/canonical/tenant-service-operator/commit/8f5e56e5d23790f78935194f7cc538b847516f18))
* update terraform module with resources variable and provides outputs ([e828aff](https://github.com/canonical/tenant-service-operator/commit/e828aff086f06929b4cba46db38085fce8d2d613))


### Bug Fixes

* add weight to kratos lib ([d78463f](https://github.com/canonical/tenant-service-operator/commit/d78463f08f2d16a558a711719facc3b77702c1bb))
* integrate with hook-service ([23f3545](https://github.com/canonical/tenant-service-operator/commit/23f35450e643f6828d5ed052fd7c60f423e6c4e1))
* integration tests, improve performance ([8b19153](https://github.com/canonical/tenant-service-operator/commit/8b191535e764fdf7f5924cc5832f993becfb4441))
* peer relation types, CLI pagination, management token, CA cert idempotency ([a9fc942](https://github.com/canonical/tenant-service-operator/commit/a9fc942e0e77a92ccf6d17a141e50157d648c43b))
