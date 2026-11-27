#!/usr/bin/env python3
"""Build HTML/JSON report from prior admintool runs."""
import argparse
from datetime import datetime, timedelta
from html import escape
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def load_json(path):
    try:
        return json.loads(path.read_text(encoding='utf8'))
    except (OSError, ValueError):
        return None


def top_processes():
    out = subprocess.run(['ps','-eo','pid,ppid,pcpu,pmem,comm','--sort=-pcpu'], text=True, capture_output=True, check=True).stdout
    return [dict(zip(('pid','ppid','cpu','mem','command'),line.split(maxsplit=4))) for line in out.splitlines()[1:6]]


def collect(logdir, delta):
    cutoff = datetime.now().timestamp() - delta.total_seconds()
    health = []
    for f in sorted(logdir.glob('health_*.log')):
        if f.stat().st_mtime >= cutoff:
            health.extend(f.read_text(encoding='utf8', errors='replace').splitlines())
    lw = load_json(logdir/'logwatch.json')
    sa = load_json(logdir/'secaudit.json')
    for name,data in [('logwatch.json',lw),('secaudit.json',sa)]:
        fp = logdir/name
        if data is not None and fp.stat().st_mtime < cutoff:
            if name == 'logwatch.json':
                lw = None
            else:
                sa = None
    action_file = logdir/'actions.log'
    actions = []
    if action_file.exists():
        for line in action_file.read_text(encoding='utf8',errors='replace').splitlines():
            try:
                stamp = datetime.strptime(line[:19],'%Y-%m-%d %H:%M:%S').timestamp()
            except ValueError:
                continue
            if stamp >= cutoff:
                actions.append(line)
    if not health and not lw and not sa and not actions:
        return None
    counts = {'OK':0,'WARN':0,'CRIT':0}
    for entry in health:
        for label in counts:
            counts[label] += entry.count('='+label+'(')
    if sa and any(sa.get(x) for x in ('uid0','empty_passwords','suid_suspicious','world_writable','orphan','unexpected_ports')):
        counts['CRIT'] += 1
    if lw and lw.get('top_failed_ips'):
        counts['WARN'] += 1
    return {'generated_at':datetime.now().astimezone().isoformat(), 'counts':counts,
            'health':health, 'logwatch':lw, 'secaudit':sa, 'actions':actions}


def render_html(data):
    def section(title,obj):
        return '<section><h2>'+escape(title)+'</h2><pre>'+escape(json.dumps(obj,ensure_ascii=False,indent=2))+'</pre></section>'
    return '<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>AdminTool</title><style>body{font:16px Arial;max-width:900px;margin:auto;padding:2em}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f4f6;padding:1em}section{margin:2em 0}</style></head><body><h1>Отчёт AdminTool</h1>'+section('Сводные счётчики',data['counts'])+section('Здоровье системы',data['health'])+section('Топ ошибок',data['logwatch'])+section('Подозрительные учётки и файлы',data['secaudit'])+section('Действия реагирования',data['actions'])+'</body></html>'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--since',default='7d')
    parser.add_argument('--format',choices=['json','html'],default='json')
    parser.add_argument('--out',type=Path)
    parser.add_argument('--top-processes',action='store_true')
    args = parser.parse_args(argv)
    if args.top_processes:
        try:
            data = {'top_processes':top_processes()}
        except (OSError,subprocess.CalledProcessError) as exc:
            print(f'Error: {exc}',file=sys.stderr)
            return 3
    else:
        import re
        m = re.fullmatch(r'([1-9]\d*)([hd])',args.since)
        if not m:
            parser.error('--since must be e.g. 7d or 24h')
        duration = timedelta(days=int(m[1])) if m[2]=='d' else timedelta(hours=int(m[1]))
        data = collect(ROOT/'logs',duration)
        if data is None:
            print('No data within requested period',file=sys.stderr)
            return 2
    output = json.dumps(data,ensure_ascii=False,indent=2) if args.format=='json' else render_html(data)
    if args.out:
        try:
            args.out.parent.mkdir(parents=True,exist_ok=True)
            args.out.write_text(output,encoding='utf8')
        except OSError as exc:
            print(f'Cannot write report: {exc}',file=sys.stderr)
            return 3
    else:
        print(output)
    return 0


if __name__=='__main__':
    sys.exit(main())
