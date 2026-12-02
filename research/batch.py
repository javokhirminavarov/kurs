import json
import sys
from concurrent.futures import ThreadPoolExecutor
from fetch import ROOT, capture
from discover import inspect

targets=json.loads((ROOT/(sys.argv[1] if len(sys.argv)>1 else 'targets.json')).read_text(encoding='utf-8'))
def work(item):
    key,url=item
    m=capture(key,url)
    inspect(key)
    print(key,m.get('status'),m.get('error',''),flush=True)
with ThreadPoolExecutor(max_workers=4) as ex:
    list(ex.map(work,targets.items()))
