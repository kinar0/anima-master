import json
from pathlib import Path
import sys
BATCH=Path(__file__).resolve().parent
ROOT=BATCH.parents[1]
planned=json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))['planned_tags']
current=json.loads((BATCH/'current.json').read_text(encoding='utf-8'))
translated={r['tag']:r for r in json.loads((ROOT/'data/toolbox/review/translated.json').read_text(encoding='utf-8'))}
start=int(sys.argv[1]) if len(sys.argv)>1 else 0
end=int(sys.argv[2]) if len(sys.argv)>2 else 1000
selected=[]
for i,tag in enumerate(planned):
    if tag not in translated:continue
    selected.append(translated[tag])
    if start<=i<end:
        print(f"{i+1} {tag} | {'、'.join(current[tag]['aliases'])} => {'、'.join(translated[tag]['aliases'])}")
(BATCH/'translated.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('translated in scope:',len(selected))
