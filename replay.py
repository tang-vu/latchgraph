"""Build the self-contained gallery from the actual offline runs."""
from latchgraph import assess
from bench import exercise
from pathlib import Path
import json

reports=[]
for path in sorted(Path('cases').glob('*.json'),key=lambda p:int(p.stem[2:])):
    case=json.loads(path.read_text())
    reports.append(dict(assess(case),work=exercise(case)))
case=json.loads(Path('sn1.json').read_text())
reports.extend([assess(case), assess(dict(case,scores=[[u,1] for u,_,_ in case['before']],
    source="Stress test • uniform simulated scores on the short capture"))])
payload=json.dumps(reports,separators=(',',':'),ensure_ascii=True).replace('<','\\u003c')
Path('index.html').write_text(Path('report.html').read_text().replace('/* REPORT */null',payload))
