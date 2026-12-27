#!/usr/bin/env bash
# effects.sh — effects recorder for sos backend evidence (Python: FastAPI + Testcontainers Postgres + WireMock).
# sos_effects.py runs it from a scratch copy of one commit (see ../README.md):
#   bash effects.sh --list          scenario names, one per line
#   bash effects.sh "<scenario>"    one effects JSON object on stdout, logs on stderr
# Exit 0 = recorded, 1 = the scenario failed, 2 = usage, unknown scenario or a missing tool.
# 시험용 데이터만 쓴다: 컨테이너는 실행마다 새로 뜨고, 운영 DB·실제 외부 서비스에 붙이지 않는다.
# Needs docker (or podman with DOCKER_HOST) and uv. The harness and its dependency versions are
# pinned here only; Renovate updates the *_VERSION lines.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HARNESS="$HERE/effects_harness.py"

# renovate: datasource=pypi depName=testcontainers
TESTCONTAINERS_VERSION="4.15.0"
# renovate: datasource=pypi depName=psycopg
PSYCOPG_VERSION="3.3.10"
# renovate: datasource=pypi depName=fastapi
FASTAPI_VERSION="0.168.3"
# renovate: datasource=pypi depName=httpx
HTTPX_VERSION="0.29.0"
# renovate: datasource=pypi depName=opentelemetry-sdk
OTEL_SDK_VERSION="1.46.2"
# renovate: datasource=docker depName=postgres
POSTGRES_VERSION="19.0-alpine@sha256:6b82e2d3451fb17269ec8993e3aaad8e02f8d729c8c207a0a3cb83a3e938b6b8"
# renovate: datasource=docker depName=wiremock/wiremock
WIREMOCK_VERSION="3.13.3@sha256:69813a9bda7dc3b9761d009a93bc7ea1cd716d148eb0616572faba9b6cc079a3"

usage() { echo "usage: effects.sh --list | effects.sh <scenario>" >&2; exit 2; }
[ "$#" -eq 1 ] || usage
[ -n "$1" ] || usage
if [ "$1" = "--list" ]; then
  exec python3 "$HARNESS" --list
fi
python3 "$HARNESS" --list | grep -qxF -- "$1" || { echo "effects.sh: no scenario named: $1" >&2; exit 2; }
command -v uv >/dev/null 2>&1 || { echo "effects.sh: uv is needed (https://docs.astral.sh/uv/)" >&2; exit 2; }

export SOS_FX_POSTGRES_IMAGE="postgres:${POSTGRES_VERSION}"
export SOS_FX_WIREMOCK_IMAGE="wiremock/wiremock:${WIREMOCK_VERSION}"
# In a project (pyproject.toml) the harness runs in the project's environment plus the packages
# below; drop fastapi and httpx from the list when the project already depends on them.
project=(--no-project)
[ -f pyproject.toml ] && project=()
exec uv run "${project[@]}" --quiet \
  --with "testcontainers[postgres]==${TESTCONTAINERS_VERSION}" \
  --with "psycopg[binary]==${PSYCOPG_VERSION}" \
  --with "fastapi==${FASTAPI_VERSION}" \
  --with "httpx==${HTTPX_VERSION}" \
  --with "opentelemetry-sdk==${OTEL_SDK_VERSION}" \
  python "$HARNESS" "$1" </dev/null
