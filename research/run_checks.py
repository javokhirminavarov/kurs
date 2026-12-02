"""Run offline milestone checks and save a UTF-8 report without shell stderr quirks."""
import io
import json
import re
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parent
suite=unittest.defaultTestLoader.discover(str(ROOT),pattern='test_*.py')
stream=io.StringIO()
result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
extra=[]
missing=[]
for path in ROOT.glob('*.md'):
    for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
        if not target.startswith(('http:','https:','#')) and not (path.parent/target.split('#')[0]).exists():
            missing.append(str(path.name)+': '+target)
extra.append('Local Markdown links: '+('PASS' if not missing else 'FAIL '+repr(missing)))
for path in ROOT.rglob('*.json'):
    json.loads(path.read_text(encoding='utf-8'))
extra.append('All saved JSON files: parse successfully')
report=stream.getvalue()+'\n'+'\n'.join(extra)+'\n'
(ROOT/'test-results.txt').write_text(report,encoding='utf-8')
print(report)
sys.exit(0 if result.wasSuccessful() and not missing else 1)
