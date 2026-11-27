import sys
from datetime import timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from report import collect,render_html

def test_html_sections_and_counts(tmp_path):
    (tmp_path/'health_test.log').write_text('2026-11-27 10:00:00 | cpu=OK(10%) | mem=WARN(90%)\n')
    (tmp_path/'logwatch.json').write_text('{"top_failed_ips": [], "top_errors": []}')
    (tmp_path/'secaudit.json').write_text('{"uid0": [], "unexpected_ports": []}')
    report=collect(tmp_path,timedelta(days=2))
    html=render_html(report)
    for section in ('Здоровье системы','Топ ошибок','Подозрительные учётки и файлы','Действия реагирования'):
        assert section in html
    assert report['counts']['OK']==1
    assert report['counts']['WARN']==1
