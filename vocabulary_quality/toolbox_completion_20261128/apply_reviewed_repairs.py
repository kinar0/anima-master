"""Apply a manually reviewed, bounded repair plan with explicit deletion reasons."""
import argparse,hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_alias_review import merge_aliases
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    path=args.plan.resolve();assert path.is_relative_to(HERE)
    plan=json.loads(path.read_text(encoding='utf-8'));assert plan['state']=='manually_curated'
    for name in plan.get('requires',[]):assert json.loads((HERE/name).read_text(encoding='utf-8'))['state']=='applied_verified'
    targets=plan['entries'];assert 1<=len(targets)<=500
    scope=json.loads((HERE/'scope_existing_tags.json').read_text(encoding='utf-8'));assert set(targets)<=set(scope['tags'])
    baseline=json.loads((ROOT/'vocabulary_quality/toolbox_nodef_20261129_round1/baseline.json').read_text(encoding='utf-8'));directory=Path(baseline['directory'])
    manifest=path.with_name(path.stem.replace('_plan_','_applied_')+'.json');assert not manifest.exists(),'Inspect existing recovery record'
    service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review');current,_,revision=service.current(directory)
    fields=('aliases','definition','trap','contrasts','categories','disabled');before={};changes=[]
    for tag,item in targets.items():
        assert current[tag]['aliases']==item['expected_aliases'],f'Protect later aliases: {tag}'
        for field in ('definition','trap'):
            if 'expected_'+field in item:assert current[tag][field]==item['expected_'+field],f'Protect later {field}: {tag}'
            assert field not in item or 'expected_'+field in item,f'{field} changes need explicit expected value'
        before[tag]={k:current[tag][k] for k in fields}
        entry={**before[tag],'aliases':merge_aliases(before[tag]['aliases'],item['additions'],item.get('removals',{}))}
        for field in ('definition','trap'):
            if field in item:entry[field]=item[field]
        assert item['note'].strip();changes.append({'tag':tag,'entry':entry})
    assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==h for n,h in scope['original_files_sha256'].items())
    write(path.with_name(path.stem+'_preview.json'),{'base_revision':revision,'before':before,'changes':changes})
    if not args.apply:print(json.dumps({'reviewed':len(changes),'apply':False}));return
    removals_path=path.parent/'removal_review.json';removals=json.loads(removals_path.read_text(encoding='utf-8')) if removals_path.exists() else {}
    for tag,item in targets.items():
        if item.get('removals'):removals.setdefault(tag,{}).update(item['removals'])
    write(removals_path,removals)
    old_overlay=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    saved=service.library.save_many(directory,changes,base_revision=revision)
    record={'state':'applied_pending_notes_and_verification','before':before,'changes':changes,'history_file':saved['history_file'],'plan':plan};write(manifest,record)
    notes=service.read(service.review.decisions_path);review_revision=service.review_snapshot(directory)['revision']
    for tag,item in targets.items():
        note=notes.get(tag,{}).get('note','')+' 后续定向修订：'+item['note']
        result=service.review.decide({'base_revision':review_revision,'tag':tag,'state':'modified','aliases':item['additions'],'note':note});review_revision=result['revision']
    cold=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),service.root);after,_,_=cold.current(directory)
    assert all(all(after[c['tag']][k]==c['entry'][k] for k in fields) for c in changes)
    new_overlay=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert set(new_overlay)==set(old_overlay)|set(targets)
    assert all(new_overlay[t]==v for t,v in old_overlay.items() if t not in targets)
    assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==h for n,h in scope['original_files_sha256'].items())
    record.update(state='applied_verified',updated=len(changes),manual_after=len(new_overlay),preserved_other_entries=len(set(old_overlay)-set(targets)),source_files_unchanged=True);write(manifest,record);cold.publish(directory)
    print(json.dumps({k:record[k] for k in ['state','updated','manual_after','preserved_other_entries','source_files_unchanged']}))

if __name__=='__main__':main()
