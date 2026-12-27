#!/usr/bin/env bash
# effects.sh — effects recorder for sos backend evidence (TypeScript: Testcontainers Postgres + Kafka + WireMock).
# sos_effects.py runs it from a scratch copy of one commit (see ../README.md):
#   bash effects.sh --list          scenario names, one per line
#   bash effects.sh "<scenario>"    one effects JSON object on stdout, logs on stderr
# Exit 0 = recorded, 1 = the scenario failed, 2 = usage, unknown scenario or a missing tool.
# 시험용 데이터만 쓴다: 컨테이너는 실행마다 새로 뜨고, 운영 DB·운영 Kafka·실제 외부 서비스에 붙이지 않는다.
# Needs docker (or podman with DOCKER_HOST), Node 22.18+ (runs .ts by stripping types) and npm.
# The harness dependency versions are pinned here only; Renovate updates the *_VERSION lines.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HARNESS="$HERE/effects-harness.ts"

# renovate: datasource=npm depName=testcontainers
TESTCONTAINERS_VERSION="12.2.3"
# renovate: datasource=npm depName=@testcontainers/postgresql
TC_POSTGRESQL_VERSION="12.2.3"
# renovate: datasource=npm depName=@testcontainers/kafka
TC_KAFKA_VERSION="12.2.3"
# renovate: datasource=npm depName=kafkajs
KAFKAJS_VERSION="2.2.4"
# renovate: datasource=npm depName=pg
PG_VERSION="8.23.1"
# renovate: datasource=docker depName=postgres
POSTGRES_VERSION="19.0-alpine@sha256:6b82e2d3451fb17269ec8993e3aaad8e02f8d729c8c207a0a3cb83a3e938b6b8"
# renovate: datasource=docker depName=confluentinc/cp-kafka
CP_KAFKA_VERSION="8.4.1@sha256:aacc720b6b59b90ca1e27676dc4524e45e1cf60ae23fe6a149c7958eac2af3f5"
# renovate: datasource=docker depName=wiremock/wiremock
WIREMOCK_VERSION="3.13.3@sha256:69813a9bda7dc3b9761d009a93bc7ea1cd716d148eb0616572faba9b6cc079a3"

usage() { echo "usage: effects.sh --list | effects.sh <scenario>" >&2; exit 2; }
[ "$#" -eq 1 ] || usage
[ -n "$1" ] || usage
command -v node >/dev/null 2>&1 || { echo "effects.sh: node is needed" >&2; exit 2; }
if [ "$1" = "--list" ]; then
  exec node "$HARNESS" --list
fi
node "$HARNESS" --list | grep -qxF -- "$1" || { echo "effects.sh: no scenario named: $1" >&2; exit 2; }
command -v npm >/dev/null 2>&1 || { echo "effects.sh: npm is needed" >&2; exit 2; }

# The copy has no node_modules: install the project's locked dependencies, then the harness's.
# npm's cache (~/.npm) keeps this fast after the first run; nothing is written to $SOS_EFFECTS_REPO.
{
  if [ -f package-lock.json ]; then npm ci --no-audit --no-fund --prefer-offline; fi
  npm install --no-save --no-audit --no-fund --prefer-offline \
    "testcontainers@${TESTCONTAINERS_VERSION}" "@testcontainers/postgresql@${TC_POSTGRESQL_VERSION}" \
    "@testcontainers/kafka@${TC_KAFKA_VERSION}" "kafkajs@${KAFKAJS_VERSION}" "pg@${PG_VERSION}"
} >&2 </dev/null

export SOS_FX_POSTGRES_IMAGE="postgres:${POSTGRES_VERSION}"
export SOS_FX_KAFKA_IMAGE="confluentinc/cp-kafka:${CP_KAFKA_VERSION}"
export SOS_FX_WIREMOCK_IMAGE="wiremock/wiremock:${WIREMOCK_VERSION}"
# run from the copy root: node finds ./node_modules by walking up from the harness's folder
exec node "$HARNESS" "$1" </dev/null
