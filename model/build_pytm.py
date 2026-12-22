"""Build the threat graph and count rule matches."""
from pathlib import Path
import json
try:
    from pytm import TM, Boundary, Actor, Process, Datastore, Dataflow
except ModuleNotFoundError as exc:
    raise SystemExit("Missing optional dependency 'pytm'. Install with: pip install pytm==1.4.1") from exc

root=Path(__file__).resolve().parent
spec=json.loads((root / 'architecture.json').read_text(encoding='utf-8'))
model=TM("ReturnLab returns")
model.description="Local web application, scoped order reads, one full credit and audit."
boundaries={'app':Boundary("B1 Python application"),'db':Boundary("B2 SQLite file")}
classes={'actor':Actor,'process':Process,'store':Datastore}
nodes={}
for code, kind, label, domain in spec['nodes']:
    e=classes[kind](code+' '+label)
    if domain in boundaries:
        e.inBoundary=boundaries[domain]
    nodes[code]=e
flows=[]
for code,src,dst,label,detail in spec['flows']:
    f=Dataflow(nodes[src],nodes[dst],code+' '+label)
    f.note=detail
    if src in ('U1','U2'):
        f.protocol='HTTP'
    flows.append(f)
model.check()
model.resolve()
(root/'pytm.dot').write_text(model.dfd(), encoding='utf-8', newline='\n')
findings=[{'target':e.name,'candidates':len(e.findings)} for e in [*nodes.values(),*flows]]
(root/'candidate_counts.json').write_text(json.dumps(findings,indent=2)+'\n', encoding='utf-8', newline='\n')
print(f"{len(nodes)} elements, {len(flows)} flows, {sum(i['candidates'] for i in findings)} candidate matches")
