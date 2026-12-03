"""Build and exercise the actual Dockerfile using only disposable Docker resources."""
from pathlib import Path
import argparse
import os
import subprocess
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--postgres-major', type=int, choices=(17, 18), default=18)
parser.add_argument('--allow-local-services', action='store_true',
                    help='Only use after an explicit request to run local containers')
args = parser.parse_args()
if os.getenv('GITHUB_ACTIONS') != 'true' and not args.allow_local_services:
    parser.error('Container tests run in isolated GitHub Actions. Local execution requires explicit permission and --allow-local-services.')
POSTGRES_MAJOR = args.postgres_major
POSTGRES_IMAGE = f'postgres:{POSTGRES_MAJOR}-bookworm'
POSTGRES_VOLUME_PATH = '/var/lib/postgresql' if POSTGRES_MAJOR >= 18 else '/var/lib/postgresql/data'
PREFIX = 'kurs-smoke-' + uuid4().hex[:10]
IMAGE = PREFIX + ':test'
NETWORK, VOLUME = PREFIX + '-net', PREFIX + '-data'
DB, API, WORKER = (PREFIX + suffix for suffix in ('-db', '-api', '-worker'))
DSN = 'postgresql://smoke:isolated-test-password@db:5432/kurs_container_test'


def docker(*args, check=True, capture=False):
    return subprocess.run(['docker', *args], cwd=ROOT, check=check, text=True,
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.STDOUT if capture else None, timeout=600)


def app_args():
    return ['--network', NETWORK, '-e', 'KURS_DATABASE_URL=' + DSN,
            '-e', 'KURS_APP_ORIGINS=https://smoke.invalid',
            '--mount', f'type=bind,src={ROOT / "scripts/container_probe.py"},dst=/verify/probe.py,readonly']


def probe(phase):
    docker('run', '--rm', *app_args(), '-e', 'SMOKE_PHASE=' + phase, IMAGE,
           'python', '-c', "exec(compile(open('/verify/probe.py').read(), '/verify/probe.py', 'exec'))")


try:
    docker('build', '--tag', IMAGE, '--file', 'Dockerfile', '.')
    docker('network', 'create', '--internal', NETWORK)
    docker('volume', 'create', VOLUME)
    # Pull before using the isolated network. Application containers have no
    # external route, so even a regression cannot contact Telegram or banks.
    docker('pull', POSTGRES_IMAGE)
    docker('run', '-d', '--name', DB, '--network', NETWORK, '--network-alias', 'db',
           '-e', 'POSTGRES_USER=smoke', '-e', 'POSTGRES_PASSWORD=isolated-test-password',
           '-e', 'POSTGRES_DB=kurs_container_test', '-v', VOLUME + ':' + POSTGRES_VOLUME_PATH,
           POSTGRES_IMAGE)
    for _ in range(60):
        # The image's temporary initialization server accepts Unix sockets before
        # POSTGRES_DB exists. Require the final TCP server and a real database query.
        ready = docker('exec', '-e', 'PGPASSWORD=isolated-test-password', DB,
                       'psql', '-h', '127.0.0.1', '-U', 'smoke', '-d', 'kurs_container_test',
                       '-Atc', 'SHOW server_version_num', check=False, capture=True)
        if ready.returncode == 0:
            version = ready.stdout.strip()
            break
        time.sleep(1)
    else:
        raise RuntimeError('isolated PostgreSQL did not start')
    assert int(version) // 10000 == POSTGRES_MAJOR, version
    print(f'PostgreSQL server_version_num={version}', flush=True)
    docker('run', '-d', '--name', API, '--network-alias', 'api', *app_args(), '-e', 'PORT=8765', IMAGE)
    probe('before')
    failure = docker('run', '--rm', *app_args(), '-e', 'KURS_SCHEMA_WAIT_SECONDS=0', IMAGE,
                     'python', '-m', 'kurs.worker', '--once', check=False, capture=True)
    assert failure.returncode == 1 and 'schema_wait_timeout' in failure.stdout, failure.stdout
    print('PASS: worker fails clearly before migrations', flush=True)
    failure = docker('run', '--rm', *app_args(), '-e', 'KURS_SCHEMA_WAIT_SECONDS=0',
                     '-e', 'KURS_ALLOW_LIVE=1', IMAGE, 'python', '-m', 'kurs.collector',
                     '--pilot', 'smoke', '--sources', 'cbu', check=False, capture=True)
    assert failure.returncode == 2 and 'Pilot collection is retired' in failure.stdout, failure.stdout
    print('PASS: retired frequent collector cannot start', flush=True)
    failure = docker('run', '--rm', *app_args(), IMAGE, 'python', '-c',
                     'from kurs.daily import run; run()', check=False, capture=True)
    assert failure.returncode == 1 and 'SchemaNotReady' in failure.stdout, failure.stdout
    print('PASS: daily collection fails closed before migrations without network calls', flush=True)
    probe('before')  # worker must not have created even the migration table
    docker('run', '-d', '--name', WORKER, *app_args(), '-e', 'KURS_POLL_SECONDS=1', IMAGE, 'python', '-m', 'kurs.worker')
    for _ in range(30):
        if 'schema_not_ready' in docker('logs', WORKER, capture=True).stdout:
            break
        time.sleep(0.5)
    else:
        raise AssertionError('worker did not log its schema wait')
    # This is exactly the API pre-deploy command; worker never migrates.
    docker('run', '--rm', *app_args(), IMAGE, 'python', '-m', 'kurs.cli', 'migrate')
    probe('after')
    for _ in range(30):
        if 'schema_ready' in docker('logs', WORKER, capture=True).stdout:
            break
        time.sleep(0.5)
    else:
        raise AssertionError('worker did not resume after API migration')
    docker('restart', API)
    probe('restart')
    docker('exec', WORKER, 'python', '-m', 'kurs.worker', '--status')
    print('PASS: actual Docker image smoke test completed', flush=True)
finally:
    for name in (API, WORKER, DB):
        docker('logs', name, check=False)
        docker('rm', '-f', name, check=False, capture=True)
    docker('volume', 'rm', VOLUME, check=False, capture=True)
    docker('network', 'rm', NETWORK, check=False, capture=True)
    docker('image', 'rm', IMAGE, check=False, capture=True)
