"""Run normal synthetic logins over a private Unix socket, under a capped API container."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from math import ceil
import os
from pathlib import Path
from threading import Event
from time import monotonic, sleep

import httpx


ORIGIN = 'https://capacity.example.invalid'
BASE_URL = 'http://capacity.example.invalid'
METRICS_PATH = '/_capacity/metrics'
EMAIL = 'Student@example.invalid'
PASSWORD = 'synthetic capacity password'
CGROUP = Path('/sys/fs/cgroup')
WORKLOAD_SECONDS = 30
MIN_INTERVAL_SECONDS = 0.20
MAX_REQUESTS_PER_LANE = 160


def cgroup_values(file):
    return {key: int(value) for key, value in (
        line.split() for line in (CGROUP / file).read_text().splitlines()
    )}


def metrics():
    quota, period = (CGROUP / 'cpu.max').read_text().split()
    return {
        'service_pid': os.getpid(),
        'cpu_max': [quota, int(period)],
        'cpu_usage_usec': cgroup_values('cpu.stat')['usage_usec'],
        'memory_limit_bytes': int((CGROUP / 'memory.max').read_text()),
        'memory_peak_bytes': int((CGROUP / 'memory.peak').read_text()),
        'oom_events': cgroup_values('memory.events'),
    }


def serve(socket):
    from test_challenges import service
    from test_registration import confirmation_fixture
    from backend.api import create_app
    from backend.database import transaction
    import uvicorn

    # The runner provides a new PostgreSQL container and a dedicated socket for every run.
    with transaction() as conn:
        if conn.execute('SELECT count(*) FROM principals').fetchone()['count'] != 0:
            raise RuntimeError('Capacity probe requires a fresh synthetic schema')

    fixture = service.__wrapped__()
    challenges = fixture[0]
    challenges.clock = lambda: datetime.now(timezone.utc)
    registration, intent, payload, kdf = confirmation_fixture(fixture)
    assert registration.confirm(
        intent['intent_id'], {**payload, 'new_password': PASSWORD}, 'capacity-user', kdf,
    )['login_required']
    fixture[2].clear()
    app = create_app(challenges, registration, ORIGIN)
    app.get(METRICS_PATH)(metrics)
    uvicorn.run(app, uds=socket, workers=1, access_log=False, log_level='warning')


def make_client(socket):
    return httpx.Client(
        transport=httpx.HTTPTransport(uds=socket), base_url=BASE_URL, timeout=5.0,
        headers={'Origin': ORIGIN},
    )


def bounded_login_lane(socket, deadline, ready):
    samples = []
    with make_client(socket) as client:
        ready.wait()
        while monotonic() < deadline[0] and len(samples) < MAX_REQUESTS_PER_LANE:
            start = monotonic()
            response = client.post('/api/v1/auth/login', json={'identifier': EMAIL, 'password': PASSWORD})
            samples.append((response.status_code, (monotonic() - start) * 1000))
            client.cookies.clear()
            sleep(max(0, MIN_INTERVAL_SECONDS - (monotonic() - start)))
    return samples


def read_metrics(client):
    response = client.get(METRICS_PATH)
    response.raise_for_status()
    return response.json()


def describe(samples):
    durations = sorted(value for _, value in samples)
    if not durations:
        return None
    return {f'p{p}_ms': round(durations[ceil(len(durations) * p / 100) - 1], 2)
            for p in (50, 95, 99)}


def verify_limits(sample):
    quota, period = sample['cpu_max']
    if quota == 'max' or int(quota) != 2 * period or sample['memory_limit_bytes'] != 2 * 2**30:
        raise RuntimeError(
            f'Expected actual cgroup limits of 2 CPU and 2 GiB, found cpu.max={quota} {period}, '
            f'memory.max={sample["memory_limit_bytes"]}'
        )


def measure(socket, lanes):
    if lanes not in (1, 2):
        raise ValueError('Run only the approved one- and two-lane scenarios')
    with make_client(socket) as monitor, ThreadPoolExecutor(max_workers=lanes) as pool:
        before = read_metrics(monitor)
        verify_limits(before)
        ready = Event()
        deadline = [0.0]
        futures = [pool.submit(bounded_login_lane, socket, deadline, ready) for _ in range(lanes)]
        started = monotonic()
        deadline[0] = started + WORKLOAD_SECONDS
        ready.set()
        previous_time, previous = started, before
        cpu_samples = []
        sample = before
        while monotonic() < deadline[0]:
            sleep(0.25)
            sample = read_metrics(monitor)
            now = monotonic()
            cpu_samples.append((sample['cpu_usage_usec'] - previous['cpu_usage_usec']) / (now - previous_time))
            previous_time, previous = now, sample
        samples = [sample for future in futures for sample in future.result(timeout=6)]
        after = read_metrics(monitor)
        total_seconds = monotonic() - started
    verify_limits(after)
    counts = dict(sorted(Counter(status for status, _ in samples).items()))
    output = {
        'lanes': lanes,
        'workload_seconds': WORKLOAD_SECONDS,
        'elapsed_seconds': round(total_seconds, 3),
        'limits': {'cpu_max': after['cpu_max'], 'memory_bytes': after['memory_limit_bytes']},
        'service_pid_start': before['service_pid'],
        'service_pid_end': after['service_pid'],
        'peak_memory_bytes': after['memory_peak_bytes'],
        'peak_cpu_cores_sampled': round(max(cpu_samples) / 1_000_000, 3),
        'average_cpu_cores': round((after['cpu_usage_usec'] - before['cpu_usage_usec']) / total_seconds / 1_000_000, 3),
        'login_status_counts': counts,
        'successful_login_latency': describe([sample for sample in samples if sample[0] == 200]),
        'oom_events_before': before['oom_events'],
        'oom_events_after': after['oom_events'],
    }
    print(json.dumps(output, sort_keys=True), flush=True)
    if set(counts) != {200}:
        raise RuntimeError('Unexpected HTTP result under approved login concurrency')
    if before['service_pid'] != after['service_pid']:
        raise RuntimeError('Service process changed during measurement')
    if any(before['oom_events'].get(key, 0) != after['oom_events'].get(key, 0)
           for key in ('oom', 'oom_kill')):
        raise RuntimeError('API container recorded an OOM event')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('serve').add_argument('socket')
    load = commands.add_parser('measure')
    load.add_argument('socket')
    load.add_argument('lanes', type=int, choices=(1, 2))
    args = parser.parse_args()
    if args.command == 'serve':
        serve(args.socket)
    else:
        measure(args.socket, args.lanes)
