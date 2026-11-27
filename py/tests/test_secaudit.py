import stat
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from secaudit import parse_passwd,is_suid,audit

def test_passwd_uid0():
    text='root:x:0:0:root:/root:/bin/bash\nbad:x:0:0:bad:/home/bad:/bin/bash\n'
    r=audit(text,roots=([],[]))
    assert r['uid0']==['bad']

def test_suid_bits(tmp_path):
    f=tmp_path/'hello'
    f.write_text('ok')
    f.chmod(0o4755)
    assert is_suid(f.stat().st_mode)
    f.chmod(0o755)
    assert not is_suid(f.stat().st_mode)
