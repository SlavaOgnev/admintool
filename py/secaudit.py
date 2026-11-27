#!/usr/bin/env python3
"""Read-only security audit of local Linux accounts, files and sockets."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
WHITELIST = {'/usr/bin/sudo', '/usr/bin/passwd', '/usr/bin/su', '/usr/bin/mount', '/usr/bin/umount', '/usr/bin/chsh', '/usr/bin/chfn', '/usr/bin/newgrp', '/usr/bin/gpasswd'}


def parse_passwd(data):
    entries = []
    for row in data.splitlines():
        fields = row.split(':')
        if len(fields) != 7:
            continue
        try:
            entries.append({'name': fields[0], 'uid': int(fields[2]), 'shell': fields[6]})
        except ValueError:
            continue
    return entries


def is_suid(mode):
    return bool(mode & (stat.S_ISUID | stat.S_ISGID))


def walk_files(paths, result, fn):
    for root in paths:
        if not root.exists():
            continue
        for base, dirs, files in os.walk(root, followlinks=False, onerror=lambda e: result.__setitem__('skipped', result['skipped'] + 1)):
            for name in files:
                path = Path(base) / name
                try:
                    st = path.lstat()
                    if stat.S_ISREG(st.st_mode):
                        fn(path, st)
                except (PermissionError, FileNotFoundError, OSError):
                    result['skipped'] += 1


def audit(passwd_text, shadow_text=None, roots=None, port_output=None):
    entries = parse_passwd(passwd_text)
    uids = {e['uid'] for e in entries}
    res = {'uid0': [e['name'] for e in entries if e['uid'] == 0 and e['name'] != 'root'],
           'nologin': [e['name'] for e in entries if 'nologin' in e['shell'] or 'false' in e['shell']],
           'empty_passwords': [], 'bash_without_password': [], 'password_expired': [],
           'suid_suspicious': [], 'world_writable': [], 'executable_in_home': [],
           'orphan': [], 'unexpected_ports': [], 'skipped': 0, 'shadow_readable': shadow_text is not None}
    if shadow_text is not None:
        shells = {e['name']: e['shell'] for e in entries}
        for row in shadow_text.splitlines():
            parts = row.split(':')
            if len(parts)>1 and parts[1] == '':
                res['empty_passwords'].append(parts[0])
                if shells.get(parts[0], '').endswith('/bash'):
                    res['bash_without_password'].append(parts[0])
    scan_roots = roots if roots is not None else ([Path('/usr'), Path('/bin'), Path('/sbin'), Path('/opt')], [Path('/etc'), Path('/home')])
    def suid_callback(path, st):
        if is_suid(st.st_mode) and str(path.resolve()) not in WHITELIST:
            res['suid_suspicious'].append(str(path))
    walk_files(scan_roots[0], res, suid_callback)
    def permissions_callback(path, st):
        perm = stat.S_IMODE(st.st_mode)
        if perm == 0o777 or perm == 0o666:
            res['world_writable'].append(str(path))
        if str(path).startswith('/home/') and (perm & 0o111) == 0o111:
            res['executable_in_home'].append(str(path))
        if st.st_uid not in uids:
            res['orphan'].append(str(path))
    walk_files(scan_roots[1], res, permissions_callback)
    if port_output:
        allowed = {22, 2222, 80, 443, 445, 53, 123, 25}
        ports = set()
        for line in port_output.splitlines():
            if not line.startswith(('tcp ', 'udp ')):
                continue
            fields = line.split()
            if len(fields) < 5:
                continue
            m = re.search(r':(\d+)$', fields[4])
            if m:
                port = int(m[1])
                if port not in allowed:
                    ports.add(port)
        res['unexpected_ports'] = sorted(ports)
    return res


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT/'logs/secaudit.json')
    args = parser.parse_args(argv)
    try:
        passwd_text = Path('/etc/passwd').read_text(encoding='utf8')
    except OSError as e:
        print(f'Cannot read /etc/passwd: {e}', file=sys.stderr)
        return 3
    try:
        shadow_text = Path('/etc/shadow').read_text(encoding='utf8')
    except (PermissionError, OSError):
        shadow_text = None
        print('INFO: /etc/shadow unavailable; auditing /etc/passwd only', file=sys.stderr)
    try:
        ports = subprocess.run(['ss', '-tulpn'], capture_output=True, text=True, errors='replace', check=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f'Cannot read listening ports: {exc}', file=sys.stderr)
        ports = ''
    res = audit(passwd_text, shadow_text, port_output=ports)
    for item in parse_passwd(passwd_text):
        if item['uid'] < 1000 or not item['shell'].endswith(('/bash','/zsh','/sh')):
            continue
        proc = subprocess.run(['chage', '-l', item['name']], text=True, capture_output=True, errors='replace')
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                if line.lower().startswith('password expires') and 'never' not in line.lower():
                    import datetime
                    try:
                        exp = datetime.datetime.strptime(line.split(':',1)[1].strip(), '%b %d, %Y').date()
                        if exp < datetime.date.today():
                            res['password_expired'].append(item['name'])
                    except ValueError:
                        pass
    try:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf8')
    except OSError as e:
        print(f'Cannot write report: {e}',file=sys.stderr)
        return 3
    critical = ('uid0', 'empty_passwords', 'suid_suspicious', 'world_writable', 'orphan', 'unexpected_ports')
    print(' '.join(f'{k}={len(res[k])}' for k in critical), f"skipped={res['skipped']}")
    return 2 if any(res[k] for k in critical) else 0


if __name__ == '__main__':
    sys.exit(main())
