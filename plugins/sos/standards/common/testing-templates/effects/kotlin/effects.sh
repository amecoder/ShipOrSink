#!/usr/bin/env bash
# effects.sh — effects recorder for sos backend evidence (Kotlin/JVM: Testcontainers Postgres + Kafka + WireMock).
# sos_effects.py runs it from a scratch copy of one commit (see ../README.md):
#   bash effects.sh --list          scenario names, one per line
#   bash effects.sh "<scenario>"    one effects JSON object on stdout, logs on stderr
# Exit 0 = recorded, 1 = the scenario failed (an unknown scenario too: Gradle reports the harness's 2 as 1),
# 2 = usage or a missing tool.
# 시험용 데이터만 쓴다: 컨테이너는 실행마다 새로 뜨고, 운영 DB·운영 Kafka·실제 외부 서비스에 붙이지 않는다.
# Needs docker (or podman with DOCKER_HOST) and the project's Gradle wrapper with the Kotlin JVM plugin;
# build.gradle.kts applies effects/effects.gradle.kts and EffectsHarness.kt sits in src/effects/kotlin/.
# Dependency versions are pinned here only (passed to Gradle as -Psos.*); Renovate updates the *_VERSION lines.
set -euo pipefail

# renovate: datasource=maven depName=org.testcontainers:testcontainers
TESTCONTAINERS_VERSION="2.0.5"
# renovate: datasource=maven depName=org.apache.kafka:kafka-clients
KAFKA_CLIENTS_VERSION="4.4.0"
# renovate: datasource=maven depName=org.postgresql:postgresql
POSTGRESQL_VERSION="42.7.15"
# renovate: datasource=maven depName=com.fasterxml.jackson.core:jackson-databind
JACKSON_VERSION="2.23.1"
# renovate: datasource=maven depName=io.opentelemetry:opentelemetry-sdk
OPENTELEMETRY_VERSION="1.69.1"
# renovate: datasource=docker depName=postgres
POSTGRES_VERSION="19.0-alpine@sha256:6b82e2d3451fb17269ec8993e3aaad8e02f8d729c8c207a0a3cb83a3e938b6b8"
# renovate: datasource=docker depName=apache/kafka
KAFKA_VERSION="4.4.0@sha256:833b867a9585a141da455dc2b57431c65cbccb27f11c91f694444cca9f777e0f"
# renovate: datasource=docker depName=wiremock/wiremock
WIREMOCK_VERSION="3.13.3@sha256:69813a9bda7dc3b9761d009a93bc7ea1cd716d148eb0616572faba9b6cc079a3"

usage() { echo "usage: effects.sh --list | effects.sh <scenario>" >&2; exit 2; }
[ "$#" -eq 1 ] || usage
[ -n "$1" ] || usage
[ -x ./gradlew ] || { echo "effects.sh: ./gradlew is needed at the project root" >&2; exit 2; }

export SOS_FX_POSTGRES_IMAGE="postgres:${POSTGRES_VERSION}"
export SOS_FX_KAFKA_IMAGE="apache/kafka:${KAFKA_VERSION}"
export SOS_FX_WIREMOCK_IMAGE="wiremock/wiremock:${WIREMOCK_VERSION}"
# the scenario name goes in the environment: Gradle's --args would split it on spaces.
# "--list" is handled by the harness as well (SOS_FX_ARG=--list).
export SOS_FX_ARG="$1"
exec ./gradlew -q --console=plain effectsRun \
  "-Psos.testcontainers=${TESTCONTAINERS_VERSION}" \
  "-Psos.kafka-clients=${KAFKA_CLIENTS_VERSION}" \
  "-Psos.postgresql=${POSTGRESQL_VERSION}" \
  "-Psos.jackson=${JACKSON_VERSION}" \
  "-Psos.opentelemetry=${OPENTELEMETRY_VERSION}" </dev/null
