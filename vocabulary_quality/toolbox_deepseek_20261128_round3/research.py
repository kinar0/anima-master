import concurrent.futures
import json
from pathlib import Path
import sys
BATCH=Path(__file__).resolve().parent
ROOT=BATCH.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_wiki_translation import fetch_definition
tags=sys.argv[1:]
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
    rows=list(pool.map(fetch_definition,tags))
path=BATCH/('wiki-'+str(len(list(BATCH.glob('wiki-*.json'))))+'.json')
path.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for row in rows: print(json.dumps(row,ensure_ascii=False))
