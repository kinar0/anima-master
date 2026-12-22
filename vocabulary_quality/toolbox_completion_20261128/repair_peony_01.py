"""Correct one evidenced plant-name mistranslation while protecting all other data."""
import hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_alias_review import merge_aliases
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

def main():
    manifest=HERE/'peony_applied_01.json'
    assert not manifest.exists(), 'Inspect existing recovery record before reapplying'
    assert json.loads((HERE/'nodef_definition_applied_04.json').read_text(encoding='utf-8'))['state']=='applied_verified'
    plan=json.loads((HERE/'peony_review_01.json').read_text(encoding='utf-8'));tag=plan['tag']
    baseline=json.loads((ROOT/'vocabulary_quality/toolbox_nodef_20261129_round1/baseline.json').read_text(encoding='utf-8'));directory=Path(baseline['directory'])
    service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
    current,_,revision=service.current(directory);fields=('aliases','definition','trap','contrasts','categories','disabled')
    before={k:current[tag][k] for k in fields}
    assert before['aliases']==plan['expected_aliases'] and before['definition']==plan['expected_definition']
    entry={**before,'aliases':merge_aliases(before['aliases'],plan['additions'],plan['removals']),'definition':plan['definition']}
    old_overlay=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==h for n,h in baseline['original_files_sha256'].items())
    saved=service.library.save_many(directory,[{'tag':tag,'entry':entry}],base_revision=revision)
    record={'state':'applied_pending_cold_verification','tag':tag,'before':before,'after':entry,'history_file':saved['history_file'],'plan':plan}
    def write():manifest.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    write()
    notes=service.read(service.review.decisions_path);review_revision=service.review_snapshot(directory)['revision']
    service.review.decide({'base_revision':review_revision,'tag':tag,'state':'modified','aliases':plan['additions'],'note':notes[tag]['note']+' 后续植物学资料纠正Chinese peony为芍药；逐项删除理由见peony_review_01.json，不重跑初译。'})
    cold=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),service.root);after,_,_=cold.current(directory)
    assert all(after[tag][k]==entry[k] for k in fields)
    new_overlay=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert set(new_overlay)==set(old_overlay) and all(new_overlay[t]==v for t,v in old_overlay.items() if t!=tag)
    assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==h for n,h in baseline['original_files_sha256'].items())
    record.update(state='applied_verified',preserved_other_entries=len(old_overlay)-1,source_files_unchanged=True);write();cold.publish(directory)
    print(json.dumps({'state':record['state'],'tag':tag,'aliases':entry['aliases'],'definition':entry['definition']},ensure_ascii=False))

if __name__=='__main__':main()
