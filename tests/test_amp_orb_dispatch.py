"""Admission and lifecycle behavior through the dispatcher process interface."""

from array import array
from contextlib import redirect_stdout
import io
import json
from itertools import product
import math
import os
from pathlib import Path
import queue
import re
import runpy
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch


DISPATCH = Path(__file__).resolve().parents[1] / "config/amp-orbs/dispatch.sh"


class OrbDispatchTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'linux', 'Host cache recovery uses Linux flock')
    def test_memory_reclaim_requires_idle_orbs_headroom_and_unchanged_ha(self):
        import fcntl

        required = 10 * 1024 ** 2
        cases = (
            ('reclaimed', required - 1, required, False, False, False, True),
            ('already enough', required, required, False, False, False, True),
            ('still short', required - 1, required - 1, False, False, False, False),
            ('active orb', required - 1, required, True, False, False, False),
            ('active lifecycle', required - 1, required, False, True, False, False),
            ('HA changed', required - 1, required, False, False, True, False),
        )
        source = DISPATCH.parents[2] / 'scripts/amp-orb-pilot.sh'
        for name, before, after, running, locked, ha_changed, accepted in cases:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                home = root / 'home'
                lock = home / '.local/state/amp-orbs/dispatch.lock'
                lock.parent.mkdir(parents=True)
                lock.touch()
                disk = home / 'retained-disk'
                disk.write_text('uncommitted work')
                meminfo = root / 'meminfo'
                meminfo.write_text(f'MemAvailable: {before} kB\n')
                caches = root / 'drop_caches'
                caches.write_text('')
                tools = root / 'bin'
                tools.mkdir()
                scripts = {
                    'hostname': 'echo nuc',
                    'id': 'echo 1001',
                    'nixos-version': 'echo exact-revision',
                    'podman': 'test "$PWD" = "$HOME" || exit 1\n' +
                        ('echo running' if running else 'true'),
                    'sudo': 'shift; if [ "${1:-}" = -u ]; then shift 2; fi; exec "$@"',
                    'sync': f"printf 'MemAvailable: {after} kB\\n' > '{meminfo}'; touch '{root / 'synced'}'",
                    'systemctl': 'if [ "$1" = show ]; then\n'
                        f'  if [ "{int(ha_changed)}" = 1 ] && [ -f "{root / "synced"}" ]; then echo MainPID=9; else echo MainPID=8; fi\n'
                        'fi',
                }
                for tool, body in scripts.items():
                    path = tools / tool
                    path.write_text('#!/bin/sh\n' + body + '\n')
                    path.chmod(0o755)
                script = root / 'pilot.sh'
                script.write_text(source.read_text().replace('/var/lib/amp-orbs', str(home))
                    .replace('/proc/meminfo', str(meminfo))
                    .replace('/proc/sys/vm/drop_caches', str(caches)))
                with lock.open() as held:
                    if locked:
                        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    result = subprocess.run(['bash', str(script), 'memory-reclaim'],
                        env=dict(os.environ, PATH=f'{tools}:{os.environ["PATH"]}'),
                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                self.assertEqual(caches.read_text(),
                    '3\n' if before < required and not running and not locked else '')
                self.assertEqual(disk.read_text(), 'uncommitted work')
                self.assertEqual('PASS:' in result.stdout, accepted)

    @unittest.skipUnless(sys.platform == 'linux', 'Rootless Podman dispatcher uses Linux flock')
    def test_capacity_admission(self):
        gib = 1024 ** 3
        legacy = {"running": True, "memory": 3 * gib, "cpu": 2000000000, "used": gib // 2}
        small = dict(legacy, memory=2 * gib)
        # One legacy orb can still grow by 2.5 GiB. A new 2-GiB orb and
        # 2-GiB host reserve therefore require 6.5 GiB currently available.
        required_kib = 13 * gib // 2 // 1024
        cases = [
            ("second orb", {"amp-existing": legacy}, required_kib, 8, 20 * 1024 ** 2, True),
            ("headroom short by 1 KiB", {"amp-existing": legacy}, required_kib - 1, 8, 20 * 1024 ** 2, False),
            ("third orb", {"amp-one": small, "amp-two": small}, 20 * gib // 1024, 8, 20 * 1024 ** 2, False),
            ("resume resizes only stopped target", {"amp-existing": legacy, "amp-test": dict(legacy, running=False)}, required_kib, 8, 20 * 1024 ** 2, True),
            ("rejected resume leaves stopped target intact", {"amp-existing": legacy, "amp-test": dict(legacy, running=False)}, required_kib - 1, 8, 20 * 1024 ** 2, False),
            ("aggregate cap", {"amp-existing": dict(legacy, memory=4 * gib)}, 20 * gib // 1024, 8, 20 * 1024 ** 2, False),
            ("resume legacy with small", {"amp-existing": small, "amp-test": dict(legacy, running=False)}, required_kib, 8, 20 * 1024 ** 2, True),
            ("already running under pressure", {"amp-test": legacy, "amp-existing": small}, 1, 8, 20 * 1024 ** 2, True),
            ("unknown target state", {"amp-test": dict(legacy, running="unknown")}, required_kib, 8, 20 * 1024 ** 2, False),
            ("insufficient CPU headroom", {}, 20 * gib // 1024, 4, 20 * 1024 ** 2, False),
            ("storage short by 1 KiB", {}, 20 * gib // 1024, 8, 20 * 1024 ** 2 - 1, False),
            ("unknown usage", {"amp-existing": dict(legacy, used="unavailable")}, required_kib, 8, 20 * 1024 ** 2, False),
            ("unbounded container", {"amp-existing": dict(legacy, memory=0)}, required_kib, 8, 20 * 1024 ** 2, False),
        ]
        cases = [(2, *case) for case in cases] + [
            (1, "NAS first orb", {}, 4 * gib // 1024, 12, 20 * 1024 ** 2, True),
            (1, "NAS host reserve short by 1 KiB", {}, 4 * gib // 1024 - 1, 12, 20 * 1024 ** 2, False),
            (1, "NAS second orb", {"amp-existing": small}, 20 * gib // 1024, 12, 20 * 1024 ** 2, False),
            (1, "NAS stopped orb resumes", {"amp-test": dict(small, running=False)}, 4 * gib // 1024, 12, 20 * 1024 ** 2, True),
            (1, "NAS second orb resume rejected", {"amp-existing": small, "amp-test": dict(small, running=False)}, 20 * gib // 1024, 12, 20 * 1024 ** 2, False),
            (1, "NAS already running under pressure", {"amp-test": small}, 1, 12, 20 * 1024 ** 2, True),
        ]
        cases = [(2, *case) for case in cases]
        large = dict(small, memory=8 * gib)
        # A running 8-GiB orb using 0.5 GiB can still grow by 7.5 GiB.
        # Adding 8 GiB and the host reserve needs 17.5 GiB available.
        large_required_kib = 35 * gib // 2 // 1024
        cases += [(8, 2, name, containers, available, cpus, 20 * 1024 ** 2, accepted)
            for name, containers, available, cpus, accepted in (
                ("NUC first orb", {}, 10 * gib // 1024, 8, True),
                ("NUC first orb rounds down", {}, 10 * gib // 1024 - 1, 8, 7),
                ("NUC minimum short", {}, 4 * gib // 1024 - 1, 8, False),
                ("NUC second orb", {"amp-existing": large}, large_required_kib, 8, True),
                ("NUC second orb minimum", {"amp-existing": large}, 23 * gib // 2 // 1024, 8, 2),
                ("NUC second orb short", {"amp-existing": large}, 23 * gib // 2 // 1024 - 1, 8, False),
                ("NUC aggregate cap", {"amp-existing": dict(large, memory=8 * gib + 1)}, 30 * gib // 1024, 8, False),
                ("NUC third orb", {"amp-one": small, "amp-two": small}, 30 * gib // 1024, 8, False),
                ("NUC resume grows stopped target", {"amp-test": dict(small, running=False), "amp-existing": small}, 23 * gib // 2 // 1024, 8, True),
                ("NUC resume shrinks stopped target", {"amp-test": dict(large, running=False)}, 6 * gib // 1024, 8, 4),
                ("NUC rejected resume leaves target intact", {"amp-test": dict(small, running=False)}, 4 * gib // 1024 - 1, 8, False),
                ("NUC running target unchanged", {"amp-test": small}, 1, 8, True),
                ("NUC CPU reserve", {}, 30 * gib // 1024, 5, False),
                ("NUC aggregate CPU cap", {"amp-existing": dict(large, cpu=3000000000)}, 30 * gib // 1024, 12, False),
            )]
        for memory_gib, max_active, name, containers, available, cpus, disk, accepted in cases:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                tools = root / "bin"
                tools.mkdir()
                state = root / "containers.json"
                state.write_text(json.dumps(containers))
                scripts = {
                    "id": f"#!{sys.executable}\nprint(1000)\n",
                    "getconf": f"#!{sys.executable}\nprint({cpus})\n",
                    "df": f"#!{sys.executable}\nprint('Filesystem 1024-blocks Used Available Capacity Mounted\\nfixture 99999999 0 {disk} 0% /')\n",
                    "awk": f"#!{sys.executable}\n" + f"""
import sys
if sys.argv[-1] == '/proc/meminfo':
    print({available})
else:
    print(sys.stdin.read().splitlines()[-1].split()[3])
""",
                    "podman": f"#!{sys.executable}\n" + """
import json, os, sys
from pathlib import Path
root = Path(os.environ['FIXTURE_ROOT'])
path = root / 'containers.json'
containers = json.loads(path.read_text())
args = sys.argv[1:]
if args[0] == 'info':
    print('true' if 'Rootless' in args[-1] else root)
elif args[:2] == ['container', 'exists']:
    sys.exit(0 if args[-1] in containers else 1)
elif args[0] == 'inspect':
    container = containers[args[-1]]
    template = args[args.index('--format') + 1]
    if 'Labels' in template:
        print('true')
    elif 'Running' in template:
        print(str(container['running']).lower())
    else:
        print(container['memory'], container['cpu'])
elif args[0] == 'stats':
    print(containers[args[-1]]['used'])
elif args[0] == 'ps':
    for name, container in containers.items():
        if container['running']:
            print(name)
elif args[0] in ('create', 'update'):
    memory = args[args.index('--memory') + 1]
    assert memory == args[args.index('--memory-swap') + 1]
    if args[0] == 'update':
        assert not containers[os.environ['ORB_ID']]['running']
    containers[os.environ['ORB_ID']] = dict(running=False,
        memory=int(memory[:-1]) * 1024 ** 3,
        cpu=int(args[args.index('--cpus') + 1]) * 1000000000, used=0)
    path.write_text(json.dumps(containers))
elif args[0] == 'start':
    containers[args[-1]]['running'] = True
    path.write_text(json.dumps(containers))
elif args[0] != 'exec':
    sys.exit('Unexpected fixture command: ' + repr(args))
""",
                }
                for tool, source in scripts.items():
                    path = tools / tool
                    path.write_text(source)
                    path.chmod(0o755)
                result = subprocess.run(['bash', str(DISPATCH)],
                    env=dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}",
                        HOME=str(root), XDG_STATE_HOME=str(root / 'state'),
                        FIXTURE_ROOT=str(root), ORB_ID='amp-test',
                        AMP_ORB_MAX_ACTIVE=str(max_active),
                        DOTFILES_ORB_MEMORY_GIB=str(memory_gib),
                        ORB_OPERATION='spawn', ORB_IMAGE='fixture', ORB_TOKEN='fixture'),
                    capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode == 0, bool(accepted), result.stderr)
                after = json.loads(state.read_text())
                if accepted:
                    self.assertTrue(after['amp-test']['running'])
                    if not containers.get('amp-test', {}).get('running', False):
                        expected_gib = memory_gib if accepted is True else accepted
                        self.assertEqual(after['amp-test']['memory'], expected_gib * gib)
                        self.assertEqual(after['amp-test']['cpu'], 2000000000)
                    else:
                        self.assertEqual(after['amp-test'], containers['amp-test'])
                    for existing, config in containers.items():
                        if existing != 'amp-test':
                            self.assertEqual(after[existing], config)
                else:
                    self.assertEqual(after, containers)

    @unittest.skipUnless(sys.platform == 'linux', 'Rootless Podman dispatcher uses Linux flock')
    def test_serial_disk_preservation_and_isolation(self):
        # The fake backend models stopped container disks, including ignored
        # content, independently of the dispatcher's snapshot/name choices.
        disk = {'tracked': 'dirty', 'untracked/firmware': 'new', '.amp/ignored': 'evidence'}
        scenarios = ('migrate', 'other orb', 'running', 'mounted', 'absent',
                     'commit failure', 'create failure', 'unplug during create',
                     'interrupted rename', 'fresh target', 'fresh unrelated', 'fresh absent',
                     'missing export')
        cases = list(product(('note4c', 'dji-capture'), scenarios)) + [
            ('note4c', scenario) for scenario in
            ('fresh second target', 'fresh no policy', 'fresh unknown type')]
        for scope, scenario in cases:
            with self.subTest(scope=scope, scenario=scenario), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                tools = root / 'bin'
                tools.mkdir()
                scoped_orb = f'amp-{scope}'
                containers = {
                    scoped_orb: dict(running=scenario == 'running',
                        mounts=int(scenario == 'mounted'), disk=disk),
                    'amp-other': dict(running=True, mounts=0, disk={'other': 'untouched'}),
                }
                fresh = scenario.startswith('fresh')
                target = 'amp-other' if scenario in ('other orb', 'fresh unrelated') else scoped_orb
                if scenario == 'fresh second target':
                    target = 'amp-another-note4c-thread'
                if fresh:
                    containers = {}
                state = root / 'containers.json'
                state.write_text(json.dumps(containers))
                scripts = {
                    'id': f'#!{sys.executable}\nprint(1000)\n',
                    'getconf': f'#!{sys.executable}\nprint(8)\n',
                    'df': f"#!{sys.executable}\nprint('fixture 99999999 0 99999999 0% /')\n",
                    'awk': f"#!{sys.executable}\nimport sys\nprint(99999999 if sys.argv[-1] == '/proc/meminfo' else sys.stdin.read().split()[3])\n",
                    'cat': f"#!{sys.executable}\n" + """
import os, sys
if sys.argv[1] == '/etc/amp-orbs/note4c-type':
    if os.environ['SCENARIO'] == 'fresh no policy':
        sys.exit(1)
    print('note4c')
elif sys.argv[1] == '/etc/amp-orbs/dji-capture-orb':
    print('amp-dji-capture')
else:
    sys.exit(1)
""",
                    'podman': f'#!{sys.executable}\n' + """
import copy, json, os, sys
from pathlib import Path
root = Path(os.environ['FIXTURE_ROOT'])
path = root / 'containers.json'
containers = json.loads(path.read_text())
args = sys.argv[1:]
scenario = os.environ['SCENARIO']
if args[0] == 'info':
    print('true' if 'Rootless' in args[-1] else root)
elif args[:2] == ['container', 'exists']:
    sys.exit(0 if args[-1] in containers else 1)
elif args[0] == 'inspect':
    c = containers[args[-1]]
    template = args[args.index('--format') + 1]
    print('true' if 'Labels' in template else
        str(c['running']).lower() if 'Running' in template else c['mounts'])
elif args[0] == 'commit':
    if scenario == 'commit failure':
        sys.exit(42)
    # Podman rejects uppercase repository names before writing a snapshot.
    repository = args[-1].rsplit(':', 1)[0]
    if repository != repository.lower():
        sys.exit('repository name must be lowercase')
    assert not containers[args[-2]]['running']
    (root / 'snapshot.json').write_text(json.dumps({
        'image': args[-1], 'disk': containers[args[-2]]['disk']}))
    (root / 'committed').touch()
elif args[0] == 'rename':
    assert args[-1] not in containers
    containers[args[-1]] = containers.pop(args[-2])
    if scenario == 'interrupted rename':
        path.write_text(json.dumps(containers))
        sys.exit(42)
elif args[0] == 'create':
    name = args[args.index('--name') + 1]
    snapshot = json.loads((root / 'snapshot.json').read_text()) if not scenario.startswith('fresh') else None
    assert snapshot is None or args[-2] == snapshot['image']
    devices = [args[i+1] for i, arg in enumerate(args) if arg == '--device']
    mounts = [args[i+1] for i, arg in enumerate(args) if arg == '--mount']
    # A bind of the stable directory works without a USB node, but not without
    # the host export itself. --mount must not auto-create a missing host path.
    if mounts and scenario == 'missing export':
        sys.exit(42)
    containers[name] = dict(running=False, mounts=0,
        disk=copy.deepcopy(snapshot['disk']) if snapshot else {'clean': 'base'}, devices=devices, binds=mounts,
        groups=args[args.index('--group-add')+1] if '--group-add' in args else None,
        runtime=args[args.index('--runtime')+1] if '--runtime' in args else None)
    if scenario == 'create failure':
        path.write_text(json.dumps(containers))
        sys.exit(42)
elif args[0] == 'start':
    containers[args[-1]]['running'] = True
elif args[0] not in ('ps', 'exec'):
    sys.exit('Unexpected fixture command: ' + repr(args))
path.write_text(json.dumps(containers))
""",
                }
                for name, source in scripts.items():
                    tool = tools / name
                    tool.write_text(source)
                    tool.chmod(0o755)
                environment = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}",
                    HOME=str(root), XDG_STATE_HOME=str(root / 'state'),
                    FIXTURE_ROOT=str(root), SCENARIO=scenario, ORB_ID=target,
                    ORB_TYPE=('note4c-invalid' if scenario == 'fresh unknown type' else
                        'note4c' if scope == 'note4c' and scenario not in ('other orb', 'fresh unrelated') else 'small'),
                    ORB_OPERATION='spawn' if fresh else ('serial-enable' if scope == 'note4c' else 'dji-capture-enable'),
                    ORB_IMAGE='clean-base', ORB_TOKEN='non-secret-fixture')
                result = subprocess.run(['bash', str(DISPATCH)], env=environment,
                    capture_output=True, text=True, timeout=5)
                after = json.loads(state.read_text())
                accepted = scenario in ('migrate', 'fresh target', 'fresh unrelated',
                    'fresh second target', 'absent', 'fresh absent', 'unplug during create')
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                if accepted:
                    self.assertEqual(after[target]['devices'], [])
                    self.assertEqual(after[target]['binds'],
                        [] if scenario == 'fresh unrelated' else
                        ['type=bind,src=/dev/amp-note4c-port,dst=/dev/note4c,ro=true'] if scope == 'note4c' else
                        ['type=bind,src=/run/amp-dji-capture,dst=/run/dji-capture,ro=true'])
                    self.assertEqual(after[target]['groups'],
                        None if scenario == 'fresh unrelated' else 'keep-groups')
                    self.assertEqual(after[target]['runtime'],
                        None if scenario == 'fresh unrelated' else 'crun')
                    self.assertEqual(after[target]['running'], fresh)
                    if not fresh:
                        self.assertEqual(after[target]['disk'], disk)
                        backups = [c for name, c in after.items() if name.startswith(f'{scoped_orb}-pre-{scope}-')]
                        self.assertEqual(backups, [containers[target]])
                        self.assertEqual(after['amp-other'], containers['amp-other'])
                elif scenario == 'interrupted rename':
                    self.assertEqual(after['amp-other'], containers['amp-other'])
                    self.assertEqual([c['disk'] for name, c in after.items()
                        if name != 'amp-other'], [disk])
                    wake = subprocess.run(['bash', str(DISPATCH)],
                        env=dict(environment, ORB_OPERATION='spawn'),
                        capture_output=True, text=True, timeout=5)
                    self.assertNotEqual(wake.returncode, 0)
                    self.assertIn('incomplete serial migration' if scope == 'note4c' else
                        'incomplete DJI capture migration', wake.stderr)
                    self.assertEqual(json.loads(state.read_text()), after)
                else:
                    # A failed replacement may be retained, but the original
                    # stopped disk must be restored under the provider's name.
                    for name, original in containers.items():
                        self.assertEqual(after[name], original)
                    if scenario == 'fresh absent':
                        self.assertEqual(after, {})

    def test_serial_migration_requires_explicit_safe_target_before_host_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            hostname = root / 'hostname'
            hostname.write_text('#!/bin/sh\nprintf "nuc\\n"\n')
            hostname.chmod(0o755)
            sudo = root / 'sudo'
            sudo.write_text(f'#!{sys.executable}\nfrom pathlib import Path\n'
                f'Path({str(root / "host-write")!r}).touch()\n')
            sudo.chmod(0o755)
            for target in ([], [''], ['amp-bad;touch /tmp/forbidden'], ['other-thread']):
                with self.subTest(target=target):
                    result = subprocess.run(['bash', str(DISPATCH.parents[2] / 'scripts/amp-orb-pilot.sh'),
                        'serial-enable', 'a' * 40, *target],
                        env=dict(os.environ, PATH=f"{root}:{os.environ['PATH']}"),
                        capture_output=True, text=True, timeout=5)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('Name the exact approved existing orb', result.stderr)
                    self.assertFalse((root / 'host-write').exists())

    def test_dji_capture_identity_excludes_controls_playback_other_ports_and_products(self):
        source = DISPATCH.with_name('dji-capture-broker.py')
        capture_name = runpy.run_path(str(source))['capture_name']
        cases = [
            ('pcmC1D0c', '1-4', '2ca3', '4011', 116, '116:10', True),
            ('pcmC9D0c', '1-4', '2ca3', '4011', 116, '116:10', True),
            ('pcmC1D0p', '1-4', '2ca3', '4011', 116, '116:10', False),
            ('controlC1', '1-4', '2ca3', '4011', 116, '116:10', False),
            ('pcmC1D1c', '1-4', '2ca3', '4011', 116, '116:10', False),
            ('pcmC1D0c', '1-3', '2ca3', '4011', 116, '116:10', False),
            ('pcmC1D0c', '1-4', '303a', '4011', 116, '116:10', False),
            ('pcmC1D0c', '1-4', '2ca3', '831a', 116, '116:10', False),
            ('pcmC1D0c', '1-4', '2ca3', '4011', 166, '166:10', False),
            ('pcmC1D0c', '1-4', '2ca3', '4011', 116, '116:11', False),
        ]
        for name, port, vendor, product_id, major, reported, allowed in cases:
            with self.subTest(name=name, port=port, vendor=vendor, product=product_id, major=major, reported=reported):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    usb = root / f'devices/pci0000:00/0000:00:14.0/usb1/{port}'
                    pcm = usb / f'{port}:1.1/sound/card1/{name}'
                    pcm.mkdir(parents=True)
                    (usb / 'idVendor').write_text(vendor)
                    (usb / 'idProduct').write_text(product_id)
                    (pcm / 'dev').write_text(reported)
                    (root / 'dev/char').mkdir(parents=True)
                    (root / f'dev/char/{major}:10').symlink_to(pcm)
                    if allowed:
                        self.assertEqual(capture_name(root, major, 10), name)
                    else:
                        with self.assertRaises(ValueError):
                            capture_name(root, major, 10)

    def test_dji_capture_open_rejects_replaced_identity_and_closes_rejected_handles(self):
        open_capture = runpy.run_path(str(DISPATCH.with_name('dji-capture-broker.py')))['open_capture']
        real_open, real_fstat = os.open, os.fstat
        for scenario in ('stable', 'wrong device number', 'replaced metadata'):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                usb = root / 'devices/pci0000:00/0000:00:14.0/usb1/1-4'
                pcm = usb / '1-4:1.1/sound/card1/pcmC1D0c'
                pcm.mkdir(parents=True)
                (usb / 'idVendor').write_text('2ca3')
                (usb / 'idProduct').write_text('4011')
                (pcm / 'dev').write_text('116:10')
                (root / 'dev/char').mkdir(parents=True)
                (root / 'dev/char/116:10').symlink_to(pcm)
                (root / 'class/sound').mkdir(parents=True)
                (root / 'class/sound/pcmC1D0c').symlink_to(pcm)
                devices = root / 'audio-fixture'
                devices.mkdir()
                (devices / 'pcmC1D0c').write_text('synthetic, never an audio device')
                opened = []

                def fixture_open(path, flags):
                    fd = real_open(path, flags)
                    if path == devices / 'pcmC1D0c':
                        opened.append(fd)
                        if scenario == 'replaced metadata':
                            pcm.rename(pcm.with_name('removed'))
                            pcm.mkdir()
                            (pcm / 'dev').write_text('116:10')
                    return fd

                def fixture_fstat(fd):
                    if fd in opened:
                        return SimpleNamespace(st_mode=stat.S_IFCHR,
                            st_rdev=os.makedev(116, 11 if scenario == 'wrong device number' else 10))
                    return real_fstat(fd)

                with patch.object(os, 'open', fixture_open), patch.object(os, 'fstat', fixture_fstat):
                    if scenario == 'stable':
                        fd = open_capture(root, devices)
                        os.close(fd)
                    else:
                        with self.assertRaisesRegex(ValueError, 'changed during open'):
                            open_capture(root, devices)
                self.assertEqual(len(opened), 1)
                with self.assertRaises(OSError):
                    real_fstat(opened[0])

    def test_dji_broker_passes_a_handle_not_a_reusable_path(self):
        serve = runpy.run_path(str(DISPATCH.with_name('dji-capture-broker.py')))['serve']
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / 'approved'
            fixture.write_bytes(b'original fixture, not audio')
            server, client = socket.socketpair()
            with server, client, patch.dict(serve.__globals__,
                    open_capture=lambda: os.open(fixture, os.O_RDONLY)):
                client.sendall(b'NOTE4C_DJI_CAPTURE_FD_V1\n')
                serve(server)
                server.close()
                response, ancillary, flags, _ = client.recvmsg(64, socket.CMSG_SPACE(array('i').itemsize))
                self.assertEqual(response, b'OK capture-fd-v1\n')
                self.assertEqual(flags, 0)
                self.assertEqual(len(ancillary), 1)
                level, kind, data = ancillary[0]
                self.assertEqual((level, kind), (socket.SOL_SOCKET, socket.SCM_RIGHTS))
                descriptors = array('i')
                descriptors.frombytes(data)
                try:
                    self.assertEqual(len(descriptors), 1)
                    fixture.unlink()
                    fixture.write_bytes(b'replacement must not be read')
                    self.assertEqual(os.read(descriptors[0], 64), b'original fixture, not audio')
                finally:
                    for fd in descriptors:
                        os.close(fd)

    def test_dji_broker_rejects_caller_selected_targets(self):
        serve = runpy.run_path(str(DISPATCH.with_name('dji-capture-broker.py')))['serve']
        for request in (b'controlC1\n', b'/dev/snd/pcmC0D0p\n', b'NOTE4C_DJI_CAPTURE_FD_V2\n'):
            with self.subTest(request=request):
                server, client = socket.socketpair()
                with server, client, patch.dict(serve.__globals__,
                        open_capture=lambda: self.fail('Rejected request opened hardware')):
                    client.sendall(request)
                    serve(server)
                    self.assertEqual(client.recv(64), b'ERROR request\n')

    @unittest.skipUnless(sys.platform == 'linux', 'Rootless Podman dispatcher uses Linux flock')
    def test_pause_after_spawn_with_detached_helper(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "bin"
            tools.mkdir()
            scripts = {
                "id": f"#!{sys.executable}\nprint(1000)\n",
                "df": f"#!{sys.executable}\nprint('Filesystem 1024-blocks Used Available Capacity Mounted\\nfixture 99999999 0 99999999 0% /')\n",
                "podman": f"#!{sys.executable}\n" + """
import os
from pathlib import Path
import subprocess
import sys

root = Path(os.environ['FIXTURE_ROOT'])
args = sys.argv[1:]
if args[0] == 'info':
    print('true' if 'Rootless' in args[-1] else root)
elif args[:2] == ['container', 'exists']:
    pass
elif args[0] == 'inspect':
    print('true')
elif args[0] == 'ps':
    if (root / 'running').exists():
        print(os.environ['ORB_ID'])
elif args[0] == 'start':
    (root / 'running').touch()
    # Mimic a detached Podman helper retaining every inherited descriptor.
    child = subprocess.Popen(['sleep', '30'], close_fds=False,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    (root / 'helper-pid').write_text(str(child.pid))
elif args[0] == 'stop':
    (root / 'running').unlink()
elif args[0] != 'exec':
    sys.exit('Unexpected fixture command: ' + args[0])
""",
            }
            for name, source in scripts.items():
                path = tools / name
                path.write_text(source)
                path.chmod(0o755)
            environment = dict(
                os.environ,
                PATH=f"{tools}:{os.environ['PATH']}",
                HOME=str(root),
                XDG_STATE_HOME=str(root / 'state'),
                FIXTURE_ROOT=str(root),
                ORB_ID='amp-regression',
                ORB_IMAGE='fixture',
                ORB_TOKEN='non-secret-fixture',
            )
            try:
                subprocess.run(['bash', str(DISPATCH)],
                    env=dict(environment, ORB_OPERATION='spawn'), check=True, timeout=5)
                self.assertTrue((root / 'running').exists())
                pause = subprocess.Popen(['bash', str(DISPATCH)],
                    env=dict(environment, ORB_OPERATION='pause'), start_new_session=True)
                try:
                    pause.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(pause.pid, signal.SIGKILL)
                    pause.wait()
                    self.fail('Pause blocked after spawn while detached helper remained alive')
                self.assertEqual(pause.returncode, 0)
                self.assertFalse((root / 'running').exists())
                os.kill(int((root / 'helper-pid').read_text()), 0)
            finally:
                if (root / 'helper-pid').exists():
                    os.kill(int((root / 'helper-pid').read_text()), signal.SIGTERM)


class HeadsetStatusTests(unittest.TestCase):
    def probe_process_fixture(self, root):
        baseline = {
            'Capture Switch': 'on,off', 'Capture Source': '1',
            'Capture Volume': '12,17', 'Headset Mic Boost Volume': '1,2',
            'Master Playback Volume': '31,42', 'Master Playback Switch': 'off,on',
        }
        (root / 'controls.json').write_text(json.dumps(baseline))
        (root / 'state').mkdir()
        runner = root / 'probe.py'
        runner.write_text('''
import fcntl
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
from types import SimpleNamespace

root = Path(__file__).parent
action, scenario = sys.argv[1:3]
control_path = root / 'controls.json'

def write_controls(current):
    temporary = control_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(current))
    temporary.replace(control_path)

if action == 'arecord':
    if scenario == 'readiness_eof':
        sys.exit(2)
    if scenario == 'readiness_timeout':
        signal.pause()
    # Synthetic stereo PCM only. No sound endpoint is opened.
    sys.stdout.buffer.write(b'\\x11\\x00\\xf7\\xff' * 48000)
    sys.stdout.buffer.flush()
    if scenario in ('route_drift', 'path_rejection'):
        signal.pause()
    sys.stdout.buffer.write(b'\\x11\\x00\\xf7\\xff' * 240000)
    sys.stdout.buffer.flush()
    sys.exit(3 if scenario == 'capture_failure' else 0)
elif action == 'aplay':
    sys.stdin.buffer.read()
    if scenario == 'route_drift':
        current = json.loads(control_path.read_text())
        current['Capture Source'] = '1'
        write_controls(current)
        signal.pause()
    sys.exit(4 if scenario == 'playback_failure' else 0)

bench = runpy.run_path(sys.argv[3])
children = []

def inspect():
    gains = {
        'Master Playback Volume': (87, '-65.25dB,step=0.75dB'),
        'Capture Volume': (63, '-17.25dB,step=0.75dB'),
        'Headset Mic Boost Volume': (3, '0.00dB,step=10.00dB'),
    }
    controls = {}
    for number, (name, value) in enumerate(json.loads(control_path.read_text()).items(), 1):
        text = f': values={value}\\n'
        if name in gains:
            maximum, scale = gains[name]
            text += f'; values=2,min=0,max={maximum},step=0\\n| dBscale-min={scale}\\n'
        if name == 'Capture Source':
            text += "; Item #2 'Headset Mic'\\n"
        controls[str(number)] = {'name': name, 'index': 0, 'readback': text}
    controls['12'] = {'name': 'Headphone Jack', 'index': 0, 'readback': ': values=on'}
    return {'card_index': 3, 'controls': controls,
        'endpoints': {'c': {'status': 'closed'}, 'p': {'status': 'closed'}}}

def mixer(card, control, new_value=None):
    assert card == 3
    current = json.loads(control_path.read_text())
    if new_value is not None:
        current[control['name']] = new_value
        write_controls(current)
    return current[control['name']]

def capture_path(card, route):
    if scenario == 'path_rejection':
        raise ValueError('Fixture rejects physical capture path')
    return {'only_unmuted_input': '0x19'}

def launch(command, **options):
    assert command[0] in ('arecord', 'aplay'), command
    if scenario == 'crash':
        # The real probe has saved its snapshot and changed routing by now.
        os.kill(os.getpid(), signal.SIGKILL)
    process = subprocess.Popen([sys.executable, __file__, command[0], scenario], **options)
    children.append((command[0], process))
    return process

bench['capture_probe'].__globals__.update(inspect_headset=inspect, mixer=mixer,
    headset_capture_path=capture_path, subprocess=SimpleNamespace(Popen=launch,
        PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL, SubprocessError=subprocess.SubprocessError))
result = 0
try:
    with (root / 'state/bench.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == 'restore':
            bench['restore'](root / 'state')
        else:
            assert action in ('quiet', 'tone')
            bench['capture_probe'](root / 'state', stimulus=action == 'tone')
except (OSError, ValueError, subprocess.SubprocessError) as error:
    print(str(error), file=sys.stderr)
    result = 1
finally:
    # Observe production cleanup before cleaning up any leaked fixture children.
    (root / 'children.json').write_text(json.dumps([
        {'command': command, 'returncode': process.returncode} for command, process in children]))
    for _, process in children:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=2)
sys.exit(result)
''')
        return [sys.executable, str(runner)], baseline

    def test_probe_reaps_pcm_processes_and_restores_controls_on_success_and_failure(self):
        cases = (
            ('quiet', 'success', None),
            ('tone', 'success', None),
            ('tone', 'readiness_eof', 'Capture did not start'),
            ('tone', 'readiness_timeout', 'Capture readiness timed out'),
            ('tone', 'path_rejection', 'Fixture rejects physical capture path'),
            ('tone', 'route_drift', 'Headset routing changed during capture'),
            ('tone', 'capture_failure', 'Analog recording/playback failed'),
            ('tone', 'playback_failure', 'Analog recording/playback failed'),
        )
        for mode, scenario, error in cases:
            with self.subTest(mode=mode, scenario=scenario), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                command, baseline = self.probe_process_fixture(root)
                result = subprocess.run([*command, mode, scenario, str(DISPATCH.with_name('headset-bench.py'))],
                    capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
                if error:
                    self.assertIn(error, result.stderr)
                children = json.loads((root / 'children.json').read_text())
                expected = ['arecord'] if mode == 'quiet' or scenario in (
                    'readiness_eof', 'readiness_timeout', 'path_rejection') else ['arecord', 'aplay']
                self.assertEqual([child['command'] for child in children], expected)
                self.assertTrue(all(child['returncode'] is not None for child in children), children)
                if scenario == 'route_drift':
                    self.assertTrue(all(child['returncode'] < 0 for child in children), children)
                self.assertEqual(json.loads((root / 'controls.json').read_text()), baseline)
                self.assertFalse((root / 'state/restore.json').exists())
                receipt, = json.loads((root / 'state/ledger.json').read_text())
                self.assertEqual(receipt['result'], 'failed' if error else 'measured')
                self.assertTrue(receipt['controls_restored'])
                self.assertFalse(receipt['raw_audio_retained'])
                if not error:
                    self.assertEqual([channel['sample_count'] for channel in receipt['channels']], [288000, 288000])
                    self.assertEqual([channel['peak'] for channel in receipt['channels']], [17, 9])

    def test_probe_crash_restores_durable_routing_in_a_fresh_process_without_overwriting_conflicts(self):
        for mode, conflict in product(('quiet', 'tone'), (False, True)):
            with self.subTest(mode=mode, conflict=conflict), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                command, baseline = self.probe_process_fixture(root)
                source = str(DISPATCH.with_name('headset-bench.py'))
                crashed = subprocess.run([*command, mode, 'crash', source],
                    capture_output=True, text=True, timeout=10)
                self.assertEqual(crashed.returncode, -signal.SIGKILL, crashed.stderr)
                routed = dict(baseline, **{'Capture Source': '2', 'Capture Switch': 'on,on',
                    'Master Playback Switch': 'on,on' if mode == 'tone' else 'off,off'})
                self.assertEqual(json.loads((root / 'controls.json').read_text()), routed)
                self.assertTrue((root / 'state/restore.json').exists())
                reservation, = json.loads((root / 'state/ledger.json').read_text())
                self.assertEqual(reservation['result'], 'reserved')
                self.assertFalse(reservation['controls_restored'])

                # A crashed trial retains its budget and blocks another capture.
                blocked = subprocess.run([*command, mode, 'success', source],
                    capture_output=True, text=True, timeout=10)
                self.assertEqual(blocked.returncode, 1, blocked.stderr)
                self.assertIn('Previous routing restoration unresolved', blocked.stderr)
                self.assertEqual(json.loads((root / 'children.json').read_text()), [])
                if conflict:
                    routed['Master Playback Volume'] = '55,55'
                    (root / 'controls.json').write_text(json.dumps(routed))

                recovered = subprocess.run([*command, 'restore', 'success', source],
                    capture_output=True, text=True, timeout=10)
                self.assertEqual(recovered.returncode, 1 if conflict else 0, recovered.stderr)
                expected = dict(baseline, **{'Master Playback Volume': '55,55'}) if conflict else baseline
                self.assertEqual(json.loads((root / 'controls.json').read_text()), expected)
                self.assertEqual((root / 'state/restore.json').exists(), conflict)
                if conflict:
                    self.assertIn('Restoration conflict/failure: Master Playback Volume', recovered.stderr)
                    # The other actor resolves its setting before recovery retries.
                    (root / 'controls.json').write_text(json.dumps(baseline))

                again = subprocess.run([*command, 'restore', 'success', source],
                    capture_output=True, text=True, timeout=10)
                self.assertEqual(again.returncode, 0, again.stderr)
                self.assertEqual(json.loads((root / 'controls.json').read_text()), baseline)
                self.assertFalse((root / 'state/restore.json').exists())
                self.assertEqual(json.loads((root / 'state/ledger.json').read_text()), [reservation])
                self.assertEqual(json.loads((root / 'children.json').read_text()), [])
                self.assertEqual({path.name for path in (root / 'state').iterdir()}, {'ledger.json', 'bench.lock'})

    def test_readonly_status_tracks_controller_not_card_index_and_keeps_control_indices(self):
        inspect_headset = runpy.run_path(str(DISPATCH.with_name('headset-bench.py')))['inspect_headset']
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pci = root / 'sys/devices/pci0000:00/0000:00:1f.3'
            card = pci / 'sound/card2'
            card.mkdir(parents=True)
            (pci / 'vendor').write_text('0x8086\n')
            (pci / 'device').write_text('0x02c8\n')
            driver = root / 'sys/bus/pci/drivers/snd_hda_intel'
            driver.mkdir(parents=True)
            (pci / 'driver').symlink_to(driver)
            sound = root / 'sys/class/sound'
            sound.mkdir(parents=True)
            (sound / 'card2').symlink_to(card)
            proc = root / 'proc/asound/card2'
            proc.mkdir(parents=True)
            (proc / 'codec#0').write_text('Codec: Realtek ALC256\n')
            for direction, minor in (('c', 3), ('p', 2)):
                pcm = card / f'pcmC2D0{direction}'
                pcm.mkdir()
                (pcm / 'dev').write_text(f'116:{minor}\n')
                (sound / pcm.name).symlink_to(pcm)
                status = proc / f'pcm0{direction}/sub0'
                status.mkdir(parents=True)
                (status / 'status').write_text('closed\n')
            amixer = root / 'amixer'
            amixer.write_text(f'#!{sys.executable}\n' + """
import sys
assert sys.argv[1:3] == ['--card', '2']
if sys.argv[3:] == ['controls']:
    print("numid=1,iface=MIXER,name='Capture Volume'")
    print("numid=2,iface=MIXER,name='Capture Volume',index=1")
    print("numid=3,iface=CARD,name='Headphone Jack'")
    print("numid=4,iface=MIXER,name='IEC958 Playback Default'")
elif sys.argv[3] == 'cget' and sys.argv[4] in ('numid=1', 'numid=2', 'numid=3'):
    print({'numid=1': ': values=0,0', 'numid=2': ': values=17,19',
        'numid=3': ': values=on'}[sys.argv[4]])
else:
    sys.exit('Refusing nonallowlisted read or any write')
""")
            amixer.chmod(0o755)
            result = inspect_headset(root, str(amixer))
            self.assertEqual(result['card_index'], 2)
            self.assertEqual(result['endpoints']['p'],
                {'name': 'pcmC2D0p', 'dev': '116:2', 'status': 'closed'})
            self.assertEqual(result['controls'], {
                '1': {'name': 'Capture Volume', 'index': 0, 'readback': ': values=0,0'},
                '2': {'name': 'Capture Volume', 'index': 1, 'readback': ': values=17,19'},
                '3': {'name': 'Headphone Jack', 'index': 0, 'readback': ': values=on'},
            })
            self.assertFalse(result['pcm_opened'])
            self.assertFalse(result['settings_changed'])
            self.assertFalse(result['acoustic_signal_verified'])
            (pci / 'device').write_text('0x1234\n')
            with self.assertRaisesRegex(ValueError, 'controller'):
                inspect_headset(root, '/must-not-run-on-wrong-controller')

    def test_calibration_restores_asymmetric_baseline_on_success_and_recording_failure(self):
        bench = runpy.run_path(str(DISPATCH.with_name('headset-bench.py')))
        baseline = {
            'Capture Switch': 'on,off', 'Capture Source': '1',
            'Capture Volume': '12,17', 'Headset Mic Boost Volume': '1,2',
            'Master Playback Volume': '31,42', 'Master Playback Switch': 'off,on',
        }
        gains = {
            'Master Playback Volume': (87, '-65.25dB,step=0.75dB'),
            'Capture Volume': (63, '-17.25dB,step=0.75dB'),
            'Headset Mic Boost Volume': (3, '0.00dB,step=10.00dB'),
        }
        unit = (DISPATCH.parents[2] / 'hosts/nuc/amp-orbs.nix').read_text()
        stop_timeout = int(re.search(
            r'note4c-headset-calibration = .*?TimeoutStopSec = (\d+);', unit, re.DOTALL)[1])
        for mode, outcome in product(('calibrate', 'probe_quiet', 'probe_tone'),
                ('success', 'recording_failure', 'slow_restore', 'restoration_conflict')):
            with self.subTest(mode=mode, outcome=outcome), tempfile.TemporaryDirectory() as directory:
                state = Path(directory)
                current = dict(baseline)
                recovering = False
                elapsed = 0

                def inspect():
                    nonlocal recovering, elapsed
                    if (state / 'restore.json').exists():
                        recovering = True
                        # The evidenced host has thirteen serial control reads.
                        elapsed += 13 * 0.65
                    controls = {}
                    for number, (name, value) in enumerate(current.items(), 1):
                        text = f': values={value}\n'
                        if name in gains:
                            maximum, scale = gains[name]
                            text += f'; values=2,min=0,max={maximum},step=0\n| dBscale-min={scale}\n'
                        if name == 'Capture Source':
                            text += "; Item #0 'Internal Mic'\n; Item #1 'Internal Mic 1'\n; Item #2 'Headset Mic'\n"
                        controls[str(number)] = {'name': name, 'index': 0, 'readback': text.strip()}
                    controls['12'] = {'name': 'Headphone Jack', 'index': 0, 'readback': ': values=on'}
                    return {'card_index': 3, 'controls': controls,
                        'endpoints': {'c': {'status': 'closed'}, 'p': {'status': 'closed'}}}

                def mixer(card, control, new_value=None):
                    nonlocal elapsed
                    if recovering and outcome == 'slow_restore':
                        elapsed += 0.65
                        if elapsed > stop_timeout:
                            raise TimeoutError('Recovery killed at service stop deadline')
                    self.assertEqual(card, 3)
                    if new_value is not None:
                        current[control['name']] = new_value
                    return current[control['name']]

                def record(card, controls, reference, **options):
                    self.assertEqual(current['Capture Source'], '2')
                    self.assertEqual(current['Capture Switch'], 'on,on')
                    if mode != 'calibrate':
                        for name in ('Capture Volume', 'Headset Mic Boost Volume', 'Master Playback Volume'):
                            self.assertEqual(current[name], baseline[name])
                        self.assertEqual(current['Master Playback Switch'],
                            'on,on' if mode == 'probe_tone' else 'off,off')
                        self.assertEqual(reference is None, mode == 'probe_quiet')
                    self.assertEqual(len(json.loads((state / 'ledger.json').read_text())), 1)
                    self.assertTrue((state / 'restore.json').exists())
                    if outcome == 'recording_failure':
                        raise ValueError('Recording failed')
                    if outcome == 'restoration_conflict':
                        current['Master Playback Volume'] = '55,55'
                    return {'signal_detected': True}

                def run_measurement():
                    if mode == 'calibrate':
                        bench['calibrate'](state)
                    else:
                        bench['capture_probe'](state, stimulus=mode == 'probe_tone')

                with patch.dict(bench['calibrate'].__globals__,
                        inspect_headset=inspect, mixer=mixer, record_tones=record), redirect_stdout(io.StringIO()):
                    if outcome == 'recording_failure':
                        with self.assertRaisesRegex(ValueError, 'Recording failed'):
                            run_measurement()
                    elif outcome == 'restoration_conflict':
                        with self.assertRaisesRegex(ValueError, 'Restoration conflict'):
                            run_measurement()
                        with self.assertRaisesRegex(ValueError, 'Previous routing restoration unresolved'):
                            run_measurement()
                    else:
                        run_measurement()
                if outcome == 'restoration_conflict':
                    self.assertEqual(current, dict(baseline, **{'Master Playback Volume': '55,55'}))
                    self.assertTrue((state / 'restore.json').exists())
                    self.assertEqual(len(json.loads((state / 'ledger.json').read_text())), 1)
                    continue
                self.assertEqual(current, baseline)
                self.assertFalse((state / 'restore.json').exists())
                receipt = json.loads((state / 'ledger.json').read_text())[0]
                self.assertEqual(receipt['result'], 'failed' if outcome == 'recording_failure' else 'measured')
                self.assertTrue(receipt['controls_restored'])
                self.assertEqual({path.name for path in state.iterdir()}, {'ledger.json'})

    def test_capture_probe_separates_dc_from_variation_and_reports_quarter_second_windows(self):
        statistics = runpy.run_path(str(DISPATCH.with_name('headset-bench.py')))['capture_statistics']
        samples = array('h')
        for index in range(288000):
            samples.extend(((-3 if index % 2 == 0 else 5) if index < 12000 else 2, -7))
        if sys.byteorder != 'little':
            samples.byteswap()
        result = statistics(samples.tobytes())
        left, right = result['channels']
        self.assertEqual(left['sample_count'], 288000)
        self.assertEqual(left['peak'], 5)
        self.assertAlmostEqual(left['rms'], math.sqrt(109 / 24), places=5)
        self.assertAlmostEqual(left['ac_rms'], math.sqrt(407) / 24, places=5)
        self.assertEqual(left['peak_to_peak'], 8)
        self.assertEqual(len(left['windows']), 24)
        self.assertAlmostEqual(left['windows'][0]['rms'], math.sqrt(17), places=5)
        self.assertEqual(left['windows'][0]['ac_rms'], 4)
        self.assertEqual(left['windows'][1]['rms'], 2)
        self.assertEqual(left['windows'][-1]['start_seconds'], 5.75)
        self.assertAlmostEqual(left['window_rms_range'], math.sqrt(17) - 2, places=5)
        self.assertEqual((right['peak'], right['rms'], right['mean'], right['ac_rms']), (7, 7, -7, 0))
        self.assertEqual(right['window_rms_range'], 0)
        self.assertFalse(result['digital_silence'])
        self.assertFalse(result['acoustic_response_verified'])
        self.assertFalse(result['raw_audio_retained'])
        self.assertTrue(statistics(bytes(1152000))['digital_silence'])
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            statistics(b'\0' * 32)

    def test_capture_probe_requires_live_headset_pin_and_excludes_internal_mixer_inputs(self):
        verify = runpy.run_path(str(DISPATCH.with_name('headset-bench.py')))['headset_capture_path']
        text = '''Codec: Realtek ALC256
Node 0x08 [Audio Input]
  Amp-In vals: [0x0c 0x11]
  Converter: stream=1, channel=0
  Connection: 1
    0x23
Node 0x19 [Pin Complex]
  Amp-In vals: [0x00 0x00]
  Pin-ctls: 0x24: IN VREF_80
Node 0x23 [Audio Mixer]
  Amp-In vals: [0x80 0x80] [0x00 0x00] [0x80 0x80] [0x80 0x80] [0x80 0x80] [0x80 0x80]
  Connection: 6
    0x18 0x19 0x1a 0x1b 0x1d 0x12
'''
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proc = root / 'proc/asound/card2'
            (proc / 'pcm0c/sub0').mkdir(parents=True)
            (proc / 'pcm0c/sub0/hw_params').write_text('format: S16_LE\nchannels: 2\nrate: 48000 (48000/1)\n')
            route = {'Capture Volume': '12,17', 'Headset Mic Boost Volume': '0,0'}
            for old, new in (('stream=1', 'stream=0'), ('0x23\n', '0x24\n'),
                    ('[0x0c 0x11]', '[0x8c 0x91]'), ('IN VREF_80', 'OUT'),
                    ('[0x80 0x80] [0x00 0x00]', '[0x00 0x00] [0x80 0x80]')):
                with self.subTest(change=(old, new)):
                    (proc / 'codec#0').write_text(text.replace(old, new))
                    with self.assertRaises(ValueError):
                        verify(2, route, root)
            (proc / 'codec#0').write_text(text)
            self.assertEqual(verify(2, route, root)['only_unmuted_input'], '0x19')

    def test_durable_budget_survives_reload_and_reserves_before_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            for _ in range(10):
                bench = runpy.run_path(str(DISPATCH.with_name('headset-bench.py')))
                bench['claim_trials'](state, 10000, ['headset_calibration'])
            with self.assertRaisesRegex(ValueError, 'budget exhausted'):
                bench['claim_trials'](state, 12099.9, ['headset_calibration'])
            with self.assertRaisesRegex(ValueError, 'backwards'):
                bench['claim_trials'](state, 9999, ['headset_calibration'])
            ledger, trials = bench['claim_trials'](state, 12100, ['headset_calibration'])
            self.assertEqual(len(ledger), 1)
            self.assertEqual(trials[0]['result'], 'reserved')
            for _ in range(8):
                bench['claim_trials'](state, 12100, ['headset_calibration'])
            before = (state / 'ledger.json').read_bytes()
            with self.assertRaisesRegex(ValueError, 'budget exhausted'):
                bench['claim_trials'](state, 12100, ['output', 'input'])
            self.assertEqual((state / 'ledger.json').read_bytes(), before)

    def test_scoring_requires_both_reference_tones_above_background_in_same_channel(self):
        bench = runpy.run_path(str(DISPATCH.with_name('headset-bench.py')))
        rate = 48000
        for case, detected in (('reference', True), ('steady_noise', False),
                ('single_tone', False), ('split_channels', False), ('clipped', False)):
            with self.subTest(case=case):
                samples = array('h')
                for index in range(6 * rate):
                    frequency = 1000 if index < 2 * rate else 2000
                    active = rate <= index < 3 * rate
                    if case == 'steady_noise':
                        active = True
                    if case == 'single_tone':
                        frequency = 1000
                    amplitude = round(1500 * math.sin(2 * math.pi * frequency * index / rate)) if active else 0
                    left = amplitude if case == 'split_channels' and frequency == 1000 else 0
                    right = 0 if case == 'split_channels' and frequency == 1000 else amplitude
                    if case == 'clipped' and index == rate + 100:
                        right = 32767
                    samples.extend((left, right))
                if sys.byteorder != 'little':
                    samples.byteswap()
                result = bench['score'](samples.tobytes())
                self.assertEqual(result['signal_detected'], detected)
                self.assertFalse(result['raw_audio_retained'])
                self.assertFalse(result['intelligibility_verified'])
                self.assertFalse(result['note4c_path_verified'])
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            bench['score'](b'\0' * 64)

    def test_route_drift_kills_capture_before_waiting_for_collector(self):
        bench = runpy.run_path(str(DISPATCH.with_name('headset-bench.py')))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('arecord', 'aplay'):
                executable = root / name
                executable.write_text(f'#!{sys.executable}\n' + (
                    f'import os, time\nopen({str(root / "pid")!r}, "w").write(str(os.getpid()))\n'
                    'os.write(1, bytes(192000))\ntime.sleep(30)\n' if name == 'arecord' else
                    'import sys\nsys.stdin.buffer.read()\n'))
                executable.chmod(0o755)
            started = time.monotonic()
            with patch.dict(os.environ, PATH=str(root) + os.pathsep + os.environ['PATH']), \
                    patch.dict(bench['record_tones'].__globals__, mixer=lambda *args: 'wrong source'):
                with self.assertRaisesRegex(ValueError, 'routing changed'):
                    bench['record_tones'](0, {name: {} for name in bench['ROUTE']}, bench['tone']())
            self.assertLess(time.monotonic() - started, 4)
            with self.assertRaises(ProcessLookupError):
                os.kill(int((root / 'pid').read_text()), 0)

    def test_coordinator_probes_from_owner_home_before_reserving(self):
        import pwd

        controller = runpy.run_path(str(DISPATCH.with_name('shared-controller.py')))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / 'owner-home'
            home.mkdir()
            sudo = root / 'sudo'
            sudo.write_text(f'#!{sys.executable}\n' + '''
import json, os, sys
from pathlib import Path
home = next(arg.removeprefix('HOME=') for arg in sys.argv if arg.startswith('HOME='))
assert Path.cwd() == Path(home), 'inherited inaccessible caller directory'
if 'inspect' in sys.argv:
    print('true true')
else:
    assert not sys.stdin.buffer.read(), 'probe consumed its caller input'
    print(json.dumps({'event': 'owner_probe', 'ready': False}))
''')
            sudo.chmod(0o755)
            read_text = Path.read_text
            with patch.dict(os.environ, PATH=str(root) + os.pathsep + os.environ['PATH']), \
                    patch.object(os, 'geteuid', return_value=0), \
                    patch.object(socket, 'gethostname', return_value='nuc'), \
                    patch.object(pwd, 'getpwnam', return_value=SimpleNamespace(pw_uid=985, pw_dir=str(home))), \
                    patch.object(Path, 'read_text', lambda path, *args, **kwargs:
                        'note4c' if str(path) == '/etc/amp-orbs/note4c-type'
                        else read_text(path, *args, **kwargs)):
                with tempfile.TemporaryFile() as caller_input:
                    caller_input.write(b'caller readback and failure checks\n')
                    caller_input.seek(0)
                    saved_stdin = os.dup(0)
                    try:
                        os.dup2(caller_input.fileno(), 0)
                        with self.assertRaisesRegex(ValueError, 'Device-owner environment probe failed'):
                            controller['coordinate']()
                    finally:
                        os.dup2(saved_stdin, 0)
                        os.close(saved_stdin)
                    self.assertEqual(caller_input.tell(), 0, 'probe swallowed caller checks')

    def test_failed_coordinator_cannot_swallow_workflow_readback_or_exit(self):
        workflow = (DISPATCH.parents[2] / '.github/workflows/deploy-nuc.yml').read_text()
        command = re.search(r'          sudo -n nix shell [^\n]+ --command \\\n'
            r'            python3 /etc/note4c/shared-controller.py --coordinate[^\n]+', workflow)[0]
        script = ('set -euo pipefail\nset -- a b c pinned\nresult=0\n'
            f'sudo() {{ {sys.executable} -c "import sys; sys.stdin.read(); sys.exit(1)"; }}\n'
            + command + '\nprintf "cleanup-readback\\n"\nexit "$result"\n')
        result = subprocess.run(['bash'], input=script, text=True, capture_output=True, timeout=3)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, 'cleanup-readback\n')

    def test_acoustic_workflow_pins_active_host_sources_and_fixture_before_start(self):
        workflow = (DISPATCH.parents[2] / '.github/workflows/deploy-nuc.yml').read_text()
        step = workflow.split('      - name: Measure both Note4C acoustic directions', 1)[1]
        body = step.split('        run: |\n', 1)[1].split('      - name:', 1)[0]
        script = '\n'.join(line[10:] for line in body.splitlines())
        host = 'b' * 40
        fixture = 'f5ecdb7b1b898735ea7e29afdda7b1ed7d9d67444db074845627686233aeb0ba'
        for case in ('valid', 'probe only', 'probe fixture drift', 'invalid probe',
                'host drift', 'bench drift', 'controller drift', 'fixture drift',
                'missing host', 'invalid host', 'missing fixture', 'invalid fixture'):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                deployed = root / 'deployed'
                deployed.mkdir()
                for name in ('headset-bench.py', 'shared-controller.py'):
                    source = DISPATCH.with_name(name).read_text()
                    if case == ('bench drift' if name == 'headset-bench.py' else 'controller drift'):
                        source += '\n# changed deployed source\n'
                    (deployed / name).write_text(source)
                tools = root / 'bin'
                tools.mkdir()
                programs = {
                    'hostname': "print('nuc')",
                    'nixos-version': f"print('dotfiles={'c' * 40 if case == 'host drift' else host};agents-workspace=unchanged')",
                    'jq': f"print({'d' * 40!r})",
                    'tailscale': "os.execvp('bash', ['bash', '-c', sys.argv[3]])",
                    'sudo': "os.execvp(sys.argv[2], sys.argv[2:])",
                    'journalctl': "print('-- cursor: fixture')",
                    'nix': f"os.execv({sys.executable!r}, [{sys.executable!r}] + sys.argv[sys.argv.index('--command') + 2:])",
                    'systemctl': f"""
if sys.argv[1] == 'start':
    Path({str(root / 'started')!r}).write_text('started')
    sys.exit(73)  # Stop this harness before the coordinator or any real hardware.
print('no' if 'NeedDaemonReload' in sys.argv else 'inactive')
""",
                }
                for name, body in programs.items():
                    executable = tools / name
                    executable.write_text(f'#!{sys.executable}\nimport os, sys\nfrom pathlib import Path\n{body}\n')
                    executable.chmod(0o755)
                env = dict(os.environ, PATH=str(tools) + os.pathsep + os.environ['PATH'],
                    DEPLOY_SHA='a' * 40, NOTE4C_HOST_SHA=host, NOTE4C_FIXTURE_SHA256=fixture,
                    NOTE4C_PROBE_ONLY='true' if case.startswith('probe ') else 'false')
                if case == 'invalid probe':
                    env['NOTE4C_PROBE_ONLY'] = 'yes'
                if case in ('fixture drift', 'probe fixture drift'):
                    env['NOTE4C_FIXTURE_SHA256'] = '0' * 64
                for field, key in (('host', 'NOTE4C_HOST_SHA'), ('fixture', 'NOTE4C_FIXTURE_SHA256')):
                    if case == f'missing {field}':
                        env[key] = ''
                    elif case == f'invalid {field}':
                        env[key] = "'; exit 0; #"
                result = subprocess.run(['bash'],
                    input=script.replace('/etc/note4c', str(deployed)),
                    cwd=DISPATCH.parents[2], env=env, text=True, capture_output=True, timeout=10)
                if case == 'valid':
                    self.assertEqual(result.returncode, 73, result.stderr)
                    self.assertTrue((root / 'started').exists(), result.stderr)
                    self.assertIn(fixture, result.stdout)
                elif case == 'probe only':
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertFalse((root / 'started').exists(), result.stderr)
                    self.assertIn(fixture, result.stdout)
                else:
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertFalse((root / 'started').exists(), result.stderr)

    def test_actor_reports_admission_failure_without_opening_hardware(self):
        # EOF is rejected before the guard or any device access, regardless of
        # whether optional owner-only serial imports are installed here.
        result = subprocess.run([sys.executable, str(DISPATCH.with_name('shared-controller.py')), '--actor'],
            input='', text=True, capture_output=True, timeout=3)
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(report['event'], 'owner_error')
        self.assertTrue(report['detail'])

    def test_shared_protocol_records_separate_directions_and_restores_on_lost_board_reply(self):
        for outcome in ('measured', 'lost', 'clipped', 'undersampled'):
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                state = root / 'state'
                state.mkdir()
                bench = runpy.run_path(str(DISPATCH.with_name('headset-bench.py')))
                baseline = dict(bench['ROUTE'], **{'Capture Volume': '12,17',
                    'Master Playback Switch': 'off,on', 'Capture Source': '1'})
                current = dict(baseline)
                controls = {name: {'name': name, 'readback': f': values={value}'}
                    for name, value in baseline.items()}
                status = {'card_index': 3, 'endpoints': {'c': {'status': 'closed'}, 'p': {'status': 'closed'}},
                    'controls': {'9': {'name': 'Headphone Jack', 'index': 0, 'readback': ': values=on'}}}
                samples = array('h')
                for index in range(8 * 48000):
                    frequency = 1000 if index < 3 * 48000 else 2000
                    active = 2 * 48000 <= index < 4 * 48000
                    value = round(1200 * math.sin(2 * math.pi * frequency * index / 48000)) if active else 0
                    samples.extend((0, value))
                if sys.byteorder != 'little':
                    samples.byteswap()
                (root / 'fixture').write_bytes(samples.tobytes())
                for tool in ('arecord', 'aplay'):
                    executable = root / tool
                    executable.write_text(f'#!{sys.executable}\nimport sys,time\n' + (
                        f"assert sys.argv[-2:] == ['--duration', '8']\nsys.stdout.buffer.write(open({str(root / 'fixture')!r}, 'rb').read())\n"
                        if tool == 'arecord' else
                        'from array import array\n'
                        'raw = sys.stdin.buffer.read()\n'
                        'assert len(raw) == 3 * 48000 * 4\n'
                        'samples = array("h", raw)\n'
                        'if sys.byteorder != "little": samples.byteswap()\n'
                        'assert max(map(abs, samples[::2])) == 4096\n'
                        'assert not any(samples[1::2])\n'
                        'time.sleep(.4)\n'))
                    executable.chmod(0o755)
                events, incoming = [], queue.Queue()

                class Stream:
                    def write(inner, raw):
                        item = json.loads(raw)
                        events.append(item)
                        if item['event'] == 'reserved':
                            self.assertEqual(len(json.loads((state / 'ledger.json').read_text())), 2)
                            incoming.put({'event': 'board_ready', 'provenance': {'synthetic_fixture': True}})
                        elif item['event'] in ('capture_ready', 'reference_ready'):
                            now = time.monotonic()
                            stages = [{'stage': index, 'pa': int(index in (1, 3)),
                                'samples': 3840, 'rms': 20., 'hz1000': 1., 'hz2000': .1,
                                'clipped': 0} for index in range(5)]
                            if item['event'] == 'reference_ready':
                                stages[0].update(hz1000=200., rms=15.)
                            if outcome == 'clipped':
                                stages[1]['clipped'] = 1
                            elif outcome == 'undersampled':
                                stages[1]['samples'] = 3199
                            incoming.put({'event': 'wrong' if outcome == 'lost' else 'board_result', 'result': {
                                'trial_id': item['trial_id'], 'stages': stages,
                                'verdict': 'PASS' if item['event'] == 'capture_ready' else 'FAIL',
                                'muted': True, 'command_monotonic': now,
                                'codec_ready_monotonic': now + .001, 'complete_monotonic': now + .002}})
                        elif item['event'] == 'output_measured':
                            incoming.put({'event': 'run_input'})

                    def flush(inner):
                        pass

                    def readline(inner, limit):
                        return json.dumps(incoming.get(timeout=3)).encode() + b'\n'

                def mixer(card, control, new_value=None):
                    if new_value is not None:
                        current[control['name']] = new_value
                    return current[control['name']]

                real_read = Path.read_text
                with patch.dict(os.environ, PATH=str(root) + os.pathsep + os.environ['PATH']), \
                        patch.object(Path, 'read_text', lambda path, *args, **kwargs:
                            'state: RUNNING' if str(path) == '/proc/asound/card3/pcm0p/sub0/status'
                            else real_read(path, *args, **kwargs)), \
                        patch.dict(bench['independent_paths'].__globals__, inspect_headset=lambda: status,
                            selected_controls=lambda status: controls, mixer=mixer), redirect_stdout(io.StringIO()):
                    if outcome == 'lost':
                        with self.assertRaisesRegex(ValueError, 'Unexpected controller event'):
                            bench['independent_paths'](state, Stream(), SimpleNamespace(settimeout=lambda _: None))
                    elif outcome in ('clipped', 'undersampled'):
                        with self.assertRaisesRegex(ValueError, 'Invalid or clipped board measurements'):
                            bench['independent_paths'](state, Stream(), SimpleNamespace(settimeout=lambda _: None))
                    else:
                        bench['independent_paths'](state, Stream(), SimpleNamespace(settimeout=lambda _: None))
                self.assertEqual(current, baseline)
                self.assertFalse((state / 'restore.json').exists())
                receipts = json.loads((state / 'ledger.json').read_text())
                self.assertEqual(len(receipts), 2)
                self.assertTrue(all(trial['controls_restored'] for trial in receipts))
                self.assertFalse(any(trial['raw_audio_retained'] for trial in receipts))
                if outcome != 'measured':
                    self.assertNotIn('reference_ready', [event['event'] for event in events])
                    self.assertEqual(receipts[1]['result'], 'unknown_or_not_started')
                    if outcome == 'lost':
                        self.assertEqual(receipts[0]['result'], 'unknown_or_not_started')
                        self.assertNotIn('board_result', receipts[0])
                    else:
                        self.assertEqual(receipts[0]['result'], 'rejected_board_measurements')
                        self.assertTrue(receipts[0]['board_result']['muted'])
                        stage = receipts[0]['board_result']['stages'][1]
                        self.assertEqual(stage['clipped'], int(outcome == 'clipped'))
                        self.assertEqual(stage['samples'], 3199 if outcome == 'undersampled' else 3840)
                else:
                    self.assertTrue(all(trial['signal_detected'] for trial in receipts))
                    self.assertEqual(receipts[1]['board_result']['verdict'], 'FAIL')
                    self.assertEqual(events[-1]['event'], 'complete')

    def test_input_score_rejects_uncovered_wrong_frequency_and_loud_background(self):
        bench = runpy.run_path(str(DISPATCH.with_name('headset-bench.py')))
        quiet = {'stages': [{'hz1000': 2.}]}
        sample = {'stages': [{'hz1000': 200., 'hz2000': 1., 'rms': 15.}],
            'command_monotonic': 101., 'codec_ready_monotonic': 101.1, 'complete_monotonic': 103.}
        self.assertTrue(bench['input_score'](quiet, sample, {'started': 100., 'ended': 104.})['signal_detected'])
        self.assertFalse(bench['input_score'](quiet, sample, {'started': 100., 'ended': 102.9})['signal_detected'])
        self.assertFalse(bench['input_score']({'stages': [{'hz1000': 20.}]}, sample,
            {'started': 100., 'ended': 104.})['signal_detected'])
        wrong = dict(sample, stages=[{'hz1000': 200., 'hz2000': 60., 'rms': 15.}])
        self.assertFalse(bench['input_score'](quiet, wrong, {'started': 100., 'ended': 104.})['signal_detected'])

    def test_actor_never_replays_unknown_or_expired_commands_or_accepts_stored_results(self):
        actor = runpy.run_path(str(DISPATCH.with_name('shared-controller.py')))
        for case in ('valid', 'expired', 'partial_write', 'reboot', 'stored_result'):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                writes = []

                def write(data):
                    writes.append(data)
                    return 1 if case == 'partial_write' else len(data)

                good = ('NOTE4C selftest: local microphone plus two capped tones; maximum 5s; no saved audio\n'
                    'NOTE4C speaker volume=70 before_dac=0x00 before_mute=0x00 dac=0x2a muted=0\n'
                    'NOTE4C codec reg=0x44 value=0x00\n'
                    + ''.join(f'NOTE4C selftest stage={index} pa={int(index in (1, 3))} samples=3840 rms=15.0 hz1000=200.0 hz2000=1.0 clipped=0\n'
                        for index in range(5))
                    + 'NOTE4C selftest result=PASS; muted; no recording retained\n').encode()
                chunks = [good if case == 'valid' else b'ESP-ROM:esp32s3\n' if case == 'reboot' else
                    b'{"stored":"NOTE4C selftest result=PASS; muted; no recording retained"}\n']

                def read(_):
                    if not chunks:
                        raise TimeoutError('Synthetic serial deadline')
                    return chunks.pop()

                port = SimpleNamespace(write=write, flush=lambda: None, read=read)
                marker = Path(directory) / 'command'
                if case == 'valid':
                    result = actor['selftest'](port, 'a' * 32, time.monotonic() + 1, marker)
                    self.assertEqual(result['result']['verdict'], 'PASS')
                    self.assertEqual(len(result['result']['stages']), 5)
                else:
                    with self.assertRaises(TimeoutError if case == 'stored_result' else ValueError):
                        actor['selftest'](port, 'a' * 32,
                            time.monotonic() + (-1 if case == 'expired' else 1), marker)
                if case != 'expired':
                    with self.assertRaises(FileExistsError):
                        actor['selftest'](port, 'a' * 32, time.monotonic() + 1, marker)
                self.assertEqual(len(writes), 0 if case == 'expired' else 1)


class MeshifyPodsPolicyTests(unittest.TestCase):
    def test_headless_masks_are_persistent_and_leave_desktop_and_provider_untouched(self):
        setup = DISPATCH.parents[2] / 'hosts/meshify/omarchy/setup-amp-orbs'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / 'bin'
            tools.mkdir()
            units = {
                'podsd.service': {'active': True, 'mask': None},
                'pods-setup.service': {'active': False, 'mask': None},
                'amp-orb-provider.service': {'active': True, 'mask': None},
            }
            initial = {'amp-orbs': units, 'edmundmiller': units}
            state = root / 'units.json'
            state.write_text(json.dumps(initial))
            bash = f'#!{shutil.which("bash")}\n'
            scripts = {
                'hostname': bash + 'echo meshify\n',
                'id': bash + 'echo 0\n',
                'getent': bash + 'echo amp-orbs:x:955:955::/var/lib/amp-orbs:/bin/bash\n',
                # Fail closed if this mode accidentally enters storage provisioning.
                'stat': bash + 'exit 97\n',
                'systemctl': f'#!{sys.executable}\n' + '''
import json, os, sys
from pathlib import Path
if os.environ.get('FAIL_MASK') == '1':
    sys.exit(1)
args = sys.argv[1:]
path = Path(os.environ['TEST_STATE'])
state = json.loads(path.read_text())
account = next((arg.split('=', 1)[1].split('@')[0]
                for arg in args if arg.startswith('--machine=')), 'edmundmiller')
if '--user' not in args or 'mask' not in args:
    sys.exit(2)
for unit in (arg for arg in args if arg.endswith('.service')):
    state[account][unit]['mask'] = 'runtime' if '--runtime' in args else 'persistent'
    if '--now' in args:
        state[account][unit]['active'] = False
path.write_text(json.dumps(state))
''',
            }
            for name, body in scripts.items():
                path = tools / name
                path.write_text(body)
                path.chmod(0o755)
            env = os.environ | {
                'PATH': f'{tools}:{os.environ["PATH"]}',
                'TEST_STATE': str(state),
            }
            expected = json.loads(json.dumps(initial))
            for unit in ('podsd.service', 'pods-setup.service'):
                expected['amp-orbs'][unit] = {'active': False, 'mask': 'persistent'}
            for _ in range(2):
                result = subprocess.run(
                    ['bash', str(setup), '--pods-policy-only'], env=env,
                    capture_output=True, text=True, timeout=10, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(json.loads(state.read_text()), expected)
            result = subprocess.run(
                ['bash', str(setup), '--pods-policy-only'], env=env | {'FAIL_MASK': '1'},
                capture_output=True, text=True, timeout=10, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads(state.read_text()), expected)


if __name__ == '__main__':
    unittest.main()
