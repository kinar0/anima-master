"""Snapshot current empty meanings; no provider call or live glossary writes."""
import argparse,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary
p=argparse.ArgumentParser();p.add_argument('--start',type=int,required=True);p.add_argument('--end',type=int,required=True);p.add_argument('--suffix',required=True);args=p.parse_args()
assert 1<=args.start<=args.end<=1000 and args.end-args.start<200
assert len(args.suffix)==2 and args.suffix.isdigit()
dest=HERE/f'next_definition_rows_{args.suffix}.json';assert not dest.exists(),'Reuse prior worklist; do not overwrite evidence'
b=json.loads((ROOT/'vocabulary_quality/toolbox_nodef_20261129_round2/baseline.json').read_text('utf-8'))
s=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review');current,_,_=s.current(Path(b['directory']));notes=s.read(s.review.decisions_path)
rows=[{'index':i,'tag':t,**{k:current[t][k] for k in ('aliases','definition','trap','contrasts','categories','disabled')},'review_state':notes.get(t,{}).get('state')} for i,t in enumerate(b['planned_tags'],1) if args.start<=i<=args.end and not current[t]['definition']]
dest.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n','utf-8')
print(json.dumps({'range':[args.start,args.end],'empty':len(rows),'worklist':str(dest)},ensure_ascii=False))
