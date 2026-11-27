#!/usr/bin/env python3
"""Read syslog/journal, group errors and report failed login source IPs."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ERROR_RE = re.compile(r"error|fail|denied|crit|panic", re.I)
IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
FAILED_RE = re.compile(r"(?:Failed password for (?:invalid user )?|Invalid user )[^\n]*? from ((?:\d{1,3}\.){3}\d{1,3})", re.I)
ISO_RE = re.compile(r"^(?P<date>\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d+)?(?:[+-]\d{2}:?\d{2}|Z)?)\s+(?P<host>\S+)\s+(?P<proc>[\w.@/:-]+(?:\[\d+\])?):\s*(?P<text>.*)$")
SYSLOG_RE = re.compile(r"^(?P<date>[A-Z][a-z]{2}\s+\d{1,2}\s+\d\d:\d\d:\d\d)\s+(?P<host>\S+)\s+(?P<proc>[\w.@/:-]+(?:\[\d+\])?):\s*(?P<text>.*)$")


def parse_since(value):
    m = re.fullmatch(r"([1-9]\d*)([hd])", value)
    if not m:
        raise argparse.ArgumentTypeError("--since: expected 24h, 7d or 2h")
    return timedelta(hours=int(m[1])) if m[2] == "h" else timedelta(days=int(m[1]))


def parse_line(line):
    m = ISO_RE.match(line) or SYSLOG_RE.match(line)
    if not m:
        return None
    d = m.groupdict()
    raw = d['date']
    try:
        if raw[:4].isdigit():
            parsed = datetime.fromisoformat(raw.replace('Z', '+00:00'))
        else:
            parsed = datetime.strptime(f"{datetime.now().year} {raw}", "%Y %b %d %H:%M:%S")
        if parsed.tzinfo is None:
            parsed = parsed.astimezone()
        d['timestamp'] = parsed
    except ValueError:
        return None
    level_match = re.search(r"\b(DEBUG|INFO|NOTICE|WARNING|ERROR|CRIT|ALERT|EMERG)\b", d['text'], re.I)
    d['level'] = level_match.group(1).upper() if level_match else None
    return d


def normalize(text):
    text = IP_RE.sub('IP', text)
    text = re.sub(r"(?:/[\w.\-]+)+", "PATH", text)
    text = re.sub(r"\d+", 'N', text)
    return text.strip()


def analyze(lines, start=None, end=None, top=5, failed_limit=10):
    errors, examples, ips = Counter(), {}, Counter()
    total = unparsed = matched = 0
    for line in lines:
        d = parse_line(line.rstrip('\n'))
        if d is None:
            unparsed += 1
            continue
        if start and d['timestamp'] < start:
            continue
        if end and d['timestamp'] > end:
            continue
        total += 1
        msg = d['text']
        if ERROR_RE.search(msg):
            matched += 1
            key = normalize(msg)
            errors[key] += 1
            examples.setdefault(key, msg)
        fm = FAILED_RE.search(msg)
        if fm:
            try:
                ip = str(ipaddress.IPv4Address(fm[1]))
                ips[ip] += 1
            except ipaddress.AddressValueError:
                pass
    result = {
        'period': {'from': start.isoformat() if start else None, 'to': end.isoformat() if end else None},
        'counts': {'total': total, 'matched_errors': matched, 'unparsed': unparsed},
        'top_errors': [{'pattern': k, 'count': n, 'example': examples[k]} for k, n in errors.most_common(top)],
        'top_failed_ips': [{'ip': ip, 'count': n} for ip, n in ips.most_common(5)],
    }
    return result, int(any(n > failed_limit for n in ips.values()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--since', type=parse_since, default=timedelta(hours=24))
    parser.add_argument('--top', type=int, default=5)
    parser.add_argument('--log', type=Path)
    parser.add_argument('--source', choices=['journal', 'file'], default='journal')
    parser.add_argument('--out', type=Path, default=ROOT / 'logs/logwatch.json')
    args = parser.parse_args(argv)
    if args.top < 1:
        parser.error('--top must be positive')
    if args.log:
        args.source = 'file'
    end = datetime.now().astimezone()
    start = end - args.since
    try:
        if args.source == 'file':
            if not args.log:
                parser.error('--log is required for --source file')
            lines = args.log.read_text(encoding='utf8', errors='replace').splitlines()
        else:
            cmd = ['journalctl', '--since', start.strftime('%Y-%m-%d %H:%M:%S'), '-o', 'short-iso', '--no-pager']
            run = subprocess.run(cmd, text=True, capture_output=True, errors='replace')
            if run.returncode:
                raise OSError(run.stderr.strip() or 'journalctl failed')
            lines = run.stdout.splitlines()
        config = json.loads((ROOT / 'conf/thresholds.json').read_text(encoding='utf8'))
        report, code = analyze(lines, start, end, args.top, config['failed_logins'])
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    except (OSError, KeyError, ValueError) as exc:
        print(f'Ошибка чтения или записи: {exc}', file=sys.stderr)
        return 2
    print('Топ ошибок:')
    for item in report['top_errors']:
        print(f"{item['count']:5d} | {item['pattern']}")
    print('Топ IP с неудачными входами:')
    for item in report['top_failed_ips']:
        print(f"{item['count']:5d} | {item['ip']}")
    print('Статистика:', report['counts'])
    return code


if __name__ == '__main__':
    sys.exit(main())
