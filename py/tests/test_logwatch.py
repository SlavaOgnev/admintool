import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from logwatch import analyze, normalize, parse_line

SAMPLE=(Path(__file__).parent/'fixtures/sample.log').read_text().splitlines()

def test_failed_ips():
    report, code=analyze(SAMPLE,failed_limit=1)
    assert report['top_failed_ips'][0] == {'ip':'203.0.113.5','count':2}
    assert code==1

def test_normalized_errors():
    report,_=analyze(SAMPLE)
    assert any(item['count']==2 and 'error reading' in item['pattern'] for item in report['top_errors'])

def test_unparsed():
    report,_=analyze(SAMPLE)
    assert report['counts']['unparsed']==1
    assert report['counts']['total']==4

def test_normalization_order():
    assert normalize('from 1.2.3.4 in /tmp/123')=='from IP in PATH'
