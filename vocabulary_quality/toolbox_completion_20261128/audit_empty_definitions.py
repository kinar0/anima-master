"""Reconcile manually saved definitions and the two frozen no-definition scopes."""
import hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

def main():
    baseline=json.loads((ROOT/'vocabulary_quality/toolbox_nodef_20261129_round1/baseline.json').read_text(encoding='utf-8'));directory=Path(baseline['directory'])
    service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review');current,_,revision=service.current(directory)
    assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==h for n,h in baseline['original_files_sha256'].items())
    batches={};scoped=set()
    for name in ['toolbox_nodef_20261129_round1','toolbox_nodef_20261129_round2']:
        tags=json.loads((ROOT/'vocabulary_quality'/name/'baseline.json').read_text(encoding='utf-8'))['planned_tags'];scoped.update(tags)
        pending=[t for t in tags if not current[t]['definition']]
        batches[name]={'scope':len(tags),'definitions_present':len(tags)-len(pending),'pending':pending}
    paths=[*HERE.glob('nodef_definition_applied_[0-9][0-9].json'),*HERE.glob('propername_applied_[0-9][0-9].json'),*HERE.glob('peony_applied_[0-9][0-9].json')]
    expected={};manifests=[]
    for path in sorted(paths,key=lambda p:p.stat().st_mtime_ns):
        row=json.loads(path.read_text(encoding='utf-8'));assert row['state']=='applied_verified',path.name
        changes=row.get('changes',[{'tag':row.get('tag'),'entry':row.get('after',{})}])
        for change in changes:
            tag=change['tag'];meaning=change['entry'].get('definition','')
            if tag in scoped and meaning:expected[tag]=meaning
        manifests.append(path.name)
    mismatches={t:{'expected':g,'current':current[t]['definition']} for t,g in expected.items() if current[t]['definition']!=g}
    assert not mismatches,'Inspect later definitions; never overwrite them to satisfy a past manifest'
    present={t for t in scoped if current[t]['definition']}
    notes=service.read(service.review.decisions_path)
    empty_dispositions={state:[t for t in scoped if not current[t]['definition'] and notes.get(t,{}).get('state')==state] for state in ['deferred','rejected']}
    overlay=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    report={'manually_completed':len(expected),'batches':batches,'remaining_empty_in_2000':len(scoped)-len(present),'empty_dispositions':empty_dispositions,'unaccounted_definitions':sorted(present-set(expected)),'manifests':manifests,'manual_entries':len(overlay),'revision':revision,'source_files_unchanged':True,'complete':False,'limitation':'已译别名、实际短释义及不予释义的有据决定分别计账；空释义不代表所有词尚未有中文别名，也不能以已审记录冒充生图参考全部可用。尚需全库最终语义与表达审查。'}
    (HERE/'empty_definition_audit_current.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:report[k] for k in ['manually_completed','remaining_empty_in_2000','empty_dispositions','manual_entries','source_files_unchanged']},ensure_ascii=False))

if __name__=='__main__':main()
