"""Snapshot a bounded 1,000-tag continuation before any paid requests."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

BATCH=Path(__file__).resolve().parent
ROOT=BATCH.parents[1]
CORE=ROOT.parents[2]
sys.path.insert(0,str(ROOT))
from config_defaults import flatten_config
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

if (BATCH/'baseline.json').exists():
    raise RuntimeError('Keep the existing baseline; resume from its planned tags')
config=flatten_config(json.loads((CORE/'data/config/astrbot_plugin_anima_master_config.json').read_text(encoding='utf-8-sig')))
directory=Path(config['toolbox_vocabulary_path'])
service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
current,_,revision=service.current(directory)
completed,pending=service.candidates(directory)
planned=pending[:1000]
assert len(planned)==1000
shutil.copyfile(directory/'local_overrides.json',BATCH/'before.json')
for name in ('translated.json','verified.json','decisions.json','removal_review.json'):
    if (service.root/name).exists():shutil.copyfile(service.root/name,BATCH/('before-'+name))
overlay=json.loads((BATCH/'before.json').read_text(encoding='utf-8'))['entries']
baseline={'state':'prepared','target':'toolbox','directory':str(directory),'base_revision':revision,
          'manual_before':len(overlay),'original_files_sha256':{name:hashlib.sha256((directory/name).read_bytes()).hexdigest() for name in ('tags_index_v2.json','tag_gloss.json','tag_browse.json','tag_deprecated.json')},
          'completed_tags':[r['tag'] for r in completed],'planned_tags':[r['tag'] for r in planned]}
(BATCH/'baseline.json').write_text(json.dumps(baseline,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(BATCH/'current.json').write_text(json.dumps({r['tag']:current[r['tag']] for r in planned},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'prepared':len(planned),'manual_before':len(overlay),'completed_before':len(completed),'first':planned[0]['tag'],'last':planned[-1]['tag']},ensure_ascii=False))
