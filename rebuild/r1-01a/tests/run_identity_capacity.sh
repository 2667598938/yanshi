#!/usr/bin/env bash
# Run only in a local Docker environment with no existing identity migration container.
set -euo pipefail

tests=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(cd -- "$tests/../../.." && pwd)
python_bin=${PYTHON:-python3}
docker=(docker --host=unix:///var/run/docker.sock)
pg_name=yanshi-a1-pg-local

"${docker[@]}" info --format 'Docker server={{.ServerVersion}}'
if "${docker[@]}" container inspect "$pg_name" >/dev/null 2>&1; then
  echo "A disposable migration container named $pg_name already exists" >&2
  exit 1
fi

scratch=$(mktemp -d /tmp/yanshi-capacity.XXXXXX)
image="yanshi-identity-capacity:${scratch##*.}"
api_id=
pg_id=
image_built=
cleanup() {
  local status=$?
  if [[ -n $api_id ]]; then
    "${docker[@]}" stop "$api_id" >/dev/null || true
    "${docker[@]}" inspect --format 'API final state={{json .State}} restarts={{.RestartCount}}' "$api_id" || true
    "${docker[@]}" rm -f "$api_id" >/dev/null || true
  fi
  if [[ -n $pg_id ]]; then
    "${docker[@]}" stop "$pg_id" >/dev/null || true
    "${docker[@]}" rm -f "$pg_id" >/dev/null || true
  fi
  if [[ -n $image_built ]]; then
    "${docker[@]}" image rm "$image" >/dev/null || true
  fi
  rm -rf -- "$scratch" || echo "Could not remove local fixture directory $scratch" >&2
  echo "capacity harness exit=$status"
}
trap cleanup EXIT

contract=docs/specification-baseline/review-archives/R1-01A-admission/contracts/ten-operation-contracts.candidate.json
mkdir -p "$scratch/build" "$scratch/pg" "$scratch/api" \
  "$scratch/source/rebuild/r1-01a/tests" "$scratch/source/$(dirname "$contract")"
chmod 1777 "$scratch/pg"
cp "$root/rebuild/r1-01a/requirements.txt" "$scratch/build/"
cp -R "$root/rebuild/r1-01a/backend" "$scratch/source/rebuild/r1-01a/"
cp "$tests"/{identity_capacity_probe,test_challenges,test_registration,test_login_authority}.py \
  "$scratch/source/rebuild/r1-01a/tests/"
cp "$root/$contract" "$scratch/source/$contract"

build_secrets=()
if [[ -n ${CODEX_PROXY_CERT:-} ]]; then
  build_secrets+=(--secret "id=proxy_ca,src=$CODEX_PROXY_CERT")
fi
"${docker[@]}" build "${build_secrets[@]}" -t "$image" -f - "$scratch/build" <<'DOCKERFILE'
FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
COPY requirements.txt /tmp/requirements.txt
RUN --mount=type=secret,id=proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then \
        cat /etc/ssl/certs/ca-certificates.crt /run/secrets/proxy_ca > /tmp/pip-ca.pem; \
        export PIP_CERT=/tmp/pip-ca.pem; \
    fi; \
    pip install -r /tmp/requirements.txt && pip check && rm -f /tmp/pip-ca.pem
DOCKERFILE
image_built=1

pg_id=$("${docker[@]}" run -d --name "$pg_name" --network none --label yanshi.scope=synthetic-a1 \
  -e POSTGRES_USER=yanshi_a1 -e POSTGRES_DB=yanshi_a1_synthetic -e POSTGRES_HOST_AUTH_METHOD=trust \
  --tmpfs /var/lib/postgresql/data:rw,nosuid,size=512m \
  --mount "type=bind,source=$scratch/pg,target=/var/run/postgresql" \
  postgres:17 -c listen_addresses=)
for ((attempt=0; attempt<30; attempt++)); do
  if "${docker[@]}" exec "$pg_id" pg_isready -q -U yanshi_a1 -d yanshi_a1_synthetic &&
     "${docker[@]}" exec "$pg_id" sh -c 'test "$(head -1 /var/lib/postgresql/data/postmaster.pid)" = 1'; then
    break
  fi
  sleep 2
done
if ((attempt == 30)); then
  echo "Disposable PostgreSQL did not become ready" >&2
  exit 1
fi
"$python_bin" "$root/rebuild/r1-01a/tools/migrate.py" up

isolation=(--network none --cpus 2 --memory 2g --memory-swap 2g --init --read-only
  --tmpfs /tmp:rw,noexec,nosuid,size=64m,mode=1777 --cap-drop ALL
  --security-opt no-new-privileges --user "$(id -u):$(id -g)"
  --mount "type=bind,source=$scratch/source,target=/source,readonly"
  --mount "type=bind,source=$scratch/pg,target=/tmp/yanshi-a1-pg-socket,readonly"
  --workdir /source)
api_id=$("${docker[@]}" run -d "${isolation[@]}" \
  --mount "type=bind,source=$scratch/api,target=/run/identity-capacity" \
  "$image" python rebuild/r1-01a/tests/identity_capacity_probe.py serve /run/identity-capacity/api.sock)
"${docker[@]}" inspect --format 'API config NanoCpus={{.HostConfig.NanoCpus}} Memory={{.HostConfig.Memory}} MemorySwap={{.HostConfig.MemorySwap}} Network={{.HostConfig.NetworkMode}}' "$api_id"
for ((attempt=0; attempt<30; attempt++)); do
  [[ -S "$scratch/api/api.sock" ]] && break
  sleep 1
done
if ((attempt == 30)); then
  echo "Private API socket did not become ready" >&2
  "${docker[@]}" logs "$api_id" >&2 || true
  exit 1
fi
for lanes in 1 2; do
  "$python_bin" "$tests/identity_capacity_probe.py" measure "$scratch/api/api.sock" "$lanes"
  test "$("${docker[@]}" inspect --format '{{.State.Running}} {{.State.OOMKilled}} {{.RestartCount}}' "$api_id")" = "true false 0"
done
"${docker[@]}" top "$api_id" -o pid,comm
"${docker[@]}" stop "$api_id" >/dev/null
read -r exit_code oom_killed restarts < <("${docker[@]}" inspect \
  --format '{{.State.ExitCode}} {{.State.OOMKilled}} {{.RestartCount}}' "$api_id")
# Uvicorn can propagate the intentional SIGTERM from docker stop as exit 143.
[[ $exit_code == 0 || $exit_code == 143 ]]
[[ $oom_killed == false && $restarts == 0 ]]

"${docker[@]}" run --rm "${isolation[@]}" "$image" python -m pytest -q \
  rebuild/r1-01a/tests/test_login_authority.py \
  -k 'shared_across_service_instances or known_and_unknown_receive_same_failure_budget or disabled_principal'
