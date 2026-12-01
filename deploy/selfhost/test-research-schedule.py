#!/usr/bin/env python3
"""Exercise the locked research schedule without making network requests."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def main():
    # Bubblewrap's unshare-net setup uses NETLINK_ROUTE on Ubuntu; denying
    # AF_NETLINK at the service boundary prevents even sandbox startup.
    unit = (ROOT / 'deploy/selfhost/panopticon-research.service').read_text()
    families = [line for line in unit.splitlines() if line.startswith('RestrictAddressFamilies=')]
    assert len(families) == 1
    assert set(families[0].split('=', 1)[1].split()) == {'AF_UNIX', 'AF_INET', 'AF_INET6', 'AF_NETLINK'}
    with tempfile.TemporaryDirectory(prefix='panopticon-research-schedule-') as tmp:
        base = Path(tmp)
        mock = base / 'python3'
        mock.write_text('''#!/usr/bin/python3
import json, os, sys
if sys.argv[1].endswith('/locked-run.py'):
    os.execv('/usr/bin/python3', ['/usr/bin/python3', *sys.argv[1:]])
if sys.argv[1] != 'scripts/colorado-research.py':
    raise SystemExit('unexpected command')
if os.environ.get('PNUL_ALLOW_TOWNCLOUD_PUBLIC') != os.environ['PNUL_TEST_POLICY_EXPECTED']:
    raise SystemExit('TownCloud policy setting not forwarded')
if os.environ.get('PNUL_ALLOW_ARAPAHOE_PROFILE') != os.environ['PNUL_TEST_POLICY_EXPECTED']:
    raise SystemExit('Arapahoe profile policy setting not forwarded')
with open(os.environ['PNUL_TEST_LOG'], 'a', encoding='utf8') as output:
    output.write(json.dumps(sys.argv[1:]) + '\\n')
raise SystemExit(1 if sys.argv[4] == os.environ.get('PNUL_TEST_FAIL') else 0)
''')
        mock.chmod(0o755)
        data = base / 'private'
        data.mkdir()
        log = base / 'calls.jsonl'
        # research.sh refuses symlinked binaries. /usr/bin/true is a symlink on
        # newer merged-/usr images, so use a regular executable stub instead.
        stub = base / 'pnull-stub'
        stub.write_text('#!/bin/sh\nexit 0\n')
        stub.chmod(0o755)
        environment = {**os.environ, 'PATH': f'{base}:/usr/bin:/bin', 'PNUL_REPO_DIR': str(ROOT),
                       'PNUL_DATA_DIR': str(data), 'PNUL_BIN': str(stub), 'PNUL_TEST_LOG': str(log)}
        environment.pop('PNUL_HELD_LOCKS', None)
        environment.pop('PNUL_TEST_FAIL', None)
        environment.pop('PNUL_ALLOW_TOWNCLOUD_PUBLIC', None)
        environment.pop('PNUL_ALLOW_ARAPAHOE_PROFILE', None)
        environment['PNUL_TEST_POLICY_EXPECTED'] = '1'
        script = ROOT / 'deploy/selfhost/research.sh'

        def run():
            result = subprocess.run(['bash', str(script)], env=environment, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, timeout=30)
            if not log.exists():
                raise AssertionError(
                    'research schedule produced no calls: '
                    f'exit={result.returncode}, stdout={result.stdout!r}, stderr={result.stderr!r}')
            calls = [json.loads(line) for line in log.read_text().splitlines()]
            return result, calls

        result, calls = run()
        assert result.returncode == 0, result.stderr
        commands = [call[3] for call in calls]
        assert commands[:3] == ['discover', 'civic-history', 'scan']
        assert commands.count('scan') == 2
        assert commands.count('official-context') == 1
        history = calls[1]
        assert history[4:] == ['--limit', '20', '--per-place', '4', '--workers', '8']
        assert commands.count('screen-documents') == 3 and commands[-1] == 'portraits'

        log.unlink()
        environment['PNUL_ALLOW_TOWNCLOUD_PUBLIC'] = '0'
        environment['PNUL_ALLOW_ARAPAHOE_PROFILE'] = '0'
        environment['PNUL_TEST_POLICY_EXPECTED'] = '0'
        environment['PNUL_TEST_FAIL'] = 'civic-history'
        result, calls = run()
        assert result.returncode == 1
        assert any(call[3] == 'screen-documents' for call in calls)
        assert calls[-1][3] == 'portraits'
    print('Locked research schedule invokes historical discovery and isolates stage failure.')


if __name__ == '__main__':
    main()
