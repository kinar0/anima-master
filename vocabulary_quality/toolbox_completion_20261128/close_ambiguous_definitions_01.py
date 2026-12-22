"""Close two definition proposals that primary wikis explicitly disambiguate."""
import hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

def main():
    path=HERE/'ambiguous_definitions_closed_01.json';assert not path.exists(),'Inspect existing note recovery record'
    tags=['finger_touching','huffing'];evidence={}
    for p in (ROOT/'vocabulary_quality/toolbox_nodef_20261129_round1').glob('wiki-*.json'):
        for r in json.loads(p.read_text(encoding='utf-8')):
            if r['tag'] in tags and r.get('body','').lower().startswith(('ambiguos tag','ambiguous tag')):evidence[r['tag']]={'file':p.name,**r}
    assert set(evidence)==set(tags)
    base=json.loads((ROOT/'vocabulary_quality/toolbox_nodef_20261129_round1/baseline.json').read_text(encoding='utf-8'));directory=Path(base['directory'])
    service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review');current,_,_=service.current(directory)
    assert all(not current[t]['definition'] for t in tags)
    old_notes=service.read(service.review.decisions_path);overlay_hash=hashlib.sha256((directory/'local_overrides.json').read_bytes()).hexdigest()
    record={'state':'notes_pending','evidence':evidence,'before_notes':{t:old_notes[t] for t in tags},'glossary_unchanged':False}
    def write():path.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    write();revision=service.review_snapshot(directory)['revision']
    for t in tags:
        note=old_notes[t]['note']+' 后续空短释义提案结案：原站精确Wiki明确为歧义词，拒绝强加单一释义；既有别名及空释义保持，不迁移、合并或禁用canonical。保留旧值不代表所有旧别名已证明正确。'
        result=service.review.decide({'base_revision':revision,'tag':t,'state':'rejected','aliases':[],'note':note});revision=result['revision']
    service.publish(directory)
    assert hashlib.sha256((directory/'local_overrides.json').read_bytes()).hexdigest()==overlay_hash
    assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==h for n,h in base['original_files_sha256'].items())
    after=service.read(service.review.decisions_path);assert all(after[t]['state']=='rejected' for t in tags)
    record.update(state='closed_verified',after_notes={t:after[t] for t in tags},glossary_unchanged=True,source_files_unchanged=True,limitation='结案的是不应强加单一释义的提案；没有将旧别名认证为全部正确，也没有改变标签引用路径。');write()
    print(json.dumps({'state':record['state'],'closed':tags,'glossary_unchanged':True},ensure_ascii=False))

if __name__=='__main__':main()
