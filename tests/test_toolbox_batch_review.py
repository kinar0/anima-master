import asyncio
import json

import pytest

from noun_translation_batch import save_checkpoint, parse_translation
from toolbox_batch_review import ToolboxBatchReview, translation_prompt, verification_prompt
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary
from test_toolbox_vocabulary import data_dir


def service(tmp_path):
    source=tmp_path/'source'; source.mkdir()
    directory=data_dir(source)
    return ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),tmp_path/'review'),directory


def seed(batch,directory):
    _,pending=batch.candidates(directory)
    rows=[{**r,'current_aliases':r['aliases'],'aliases':['测试笑容'] if r['tag']=='smile' else []} for r in pending]
    save_checkpoint(batch.translated,rows)
    save_checkpoint(batch.verified,[{'tag':r['tag'],'approved_aliases':r['aliases']} for r in rows])
    batch.publish(directory)
    return rows


def test_target_profile_allows_natural_aliases_without_changing_legacy_limit():
    tags=[{'tag':'headpat'}]
    reply=json.dumps([{'tag':'headpat','aliases':['摸头','摸摸头','轻抚头顶']}],ensure_ascii=False)
    with pytest.raises(ValueError):parse_translation(reply,tags)
    assert len(parse_translation(reply,tags,alias_limit=8)[0]['aliases'])==3
    prompt=translation_prompt([{'tag':'headpat','definition':'抚摸头部','current_aliases':['头顶爱抚']}])
    assert '头顶爱抚' not in prompt and '抚摸头部' not in prompt
    assert '最多 8 个' in prompt and '摸摸头' in prompt
    review=verification_prompt([{'tag':'headpat','aliases':['摸摸头']}],{'摸摸头':'headpat','不相关词':'other'})
    assert '摸摸头' in review and '不相关词' not in review


def test_toolbox_keeps_conventional_latin_names_and_checks_duplicates():
    from noun_translation_batch import build_import_plan
    rows=[{'tag':'virtual_youtuber','aliases':['虚拟主播','VTuber']}]
    parsed=parse_translation(json.dumps(rows,ensure_ascii=False),[{'tag':'virtual_youtuber'}],
                             alias_limit=8,allow_latin_aliases=True)
    verified=[{'tag':'virtual_youtuber','approved_aliases':['虚拟主播','VTuber']}]
    assert parsed==rows
    plan=build_import_plan(rows,verified,{},allow_latin_aliases=True)
    assert plan['additions']['vtuber']=='virtual_youtuber'
    assert 'vtuber' in build_import_plan(rows,verified,{'vtuber':'other'},allow_latin_aliases=True)['skipped']
    from scripts.toolbox_deepseek_batch import discard_invalid_aliases
    cleaned,omitted=discard_invalid_aliases(json.dumps(rows,ensure_ascii=False))
    assert json.loads(cleaned)==rows and not omitted


def test_model_approval_alone_never_applies_and_manual_decision_writes_only_toolbox(tmp_path):
    batch,directory=service(tmp_path)
    seed(batch,directory)
    assert not (directory/'local_overrides.json').exists()
    snapshot=batch.snapshot(directory)
    assert snapshot['target']=='toolbox' and snapshot['importable']==0
    assert batch.apply_reviewed(directory,snapshot['review_revision'])['imported']==0
    rev=batch.review_snapshot(directory)['revision']
    decision=batch.review.decide({'base_revision':rev,'tag':'smile','state':'proposed','aliases':['测试笑容'],'note':'人工校对'})
    result=batch.apply_reviewed(directory,decision['revision'])
    assert result['target']=='toolbox' and result['imported']==1
    assert batch.library.detail(directory,'smile')['entry']['aliases']==['微笑','测试笑容']
    assert not list(tmp_path.glob('noun_translation*.json'))
    assert batch.apply_reviewed(directory,decision['revision'])['imported']==0


def test_reviewed_shared_names_are_kept_and_stale_review_is_rejected(tmp_path):
    batch,directory=service(tmp_path)
    seed(batch,directory)
    rev=batch.review_snapshot(directory)['revision']
    saved=batch.review.decide({'base_revision':rev,'tag':'from_above','state':'modified','aliases':['俯视','相机向下拍'],'note':'与人物视线共用中文，英文概念保持独立'})
    result=batch.apply_reviewed(directory,saved['revision'])
    assert result['skipped']==0
    assert {'俯视','从上方拍摄','相机向下拍'} <= set(batch.library.detail(directory,'from_above')['entry']['aliases'])
    assert '俯视' in batch.library.detail(directory,'looking_down')['entry']['aliases']
    # An unreviewed or stale decision cannot authorize writes.
    with pytest.raises(ValueError,match='刷新'):
        batch.apply_reviewed(directory,rev)
    before=(directory/'local_overrides.json').read_bytes()
    batch.apply_reviewed(directory,saved['revision'])
    assert (directory/'local_overrides.json').read_bytes()==before


def test_batch_resumes_and_reuses_existing_parsers_and_checkpoints(tmp_path):
    batch,directory=service(tmp_path)
    class Context:
        calls=[]
        async def llm_generate(self,**kwargs):
            self.calls.append(kwargs)
            prompt=kwargs['prompt']
            if '待审核：' in prompt:
                inputs=json.loads(prompt.split('待审核：',1)[1])
                return json.dumps([{'tag':r['tag'],'approved_aliases':r['aliases']} for r in inputs],ensure_ascii=False)
            inputs=json.loads(prompt.split('\n',1)[1])
            return json.dumps([{'tag':r['tag'],'aliases':['测试词'+str(i)]} for i,r in enumerate(inputs)],ensure_ascii=False)
    context=Context()
    first=asyncio.run(batch.run(directory,context,'test',limit=2))
    assert first['translation']['newly_translated']==2 and first['verification']['calls']==0
    assert not batch.verified.exists()
    completed={r['tag'] for r in batch.read(batch.translated)}
    asyncio.run(batch.run(directory,context,'test',limit=2))
    assert len(batch.read(batch.translated))==4
    assert completed.issubset({r['tag'] for r in batch.read(batch.translated)})
    assert len(context.calls)==2
    chosen=sorted(completed)[:1]
    checked=asyncio.run(batch.run(directory,context,'test',action='verify',tags=chosen,limit=1))
    assert checked['verification']['newly_verified']==1
    assert [r['tag'] for r in batch.read(batch.verified)]==chosen
    assert len(context.calls)==3
    repeated=asyncio.run(batch.run(directory,context,'test',action='verify',tags=chosen))
    assert repeated['verification']['calls']==0 and len(context.calls)==3
    with pytest.raises(ValueError,match='尚无初译'):
        asyncio.run(batch.run(directory,context,'test',action='verify',tags=['not_translated']))
    assert len(context.calls)==3
    assert not (directory/'local_overrides.json').exists()
    queue=batch.read(batch.root/'review_queue.json')
    assert {r['tag'] for r in queue}=={r['tag'] for r in batch.read(batch.translated)}
    assert all(r['thinking']=={'type':'disabled'} for r in context.calls)


def test_shared_old_alias_is_not_a_write_or_semantic_failure(tmp_path):
    batch,directory=service(tmp_path)
    seed(batch,directory)
    rev=batch.review_snapshot(directory)['revision']
    batch.review.decide({'base_revision':rev,'tag':'from_above','state':'modified','aliases':['俯视']})
    # An unchanged proposal keeps the other old alias; no redundant write.
    assert batch.snapshot(directory)['importable']==0


def test_explicit_reasoned_removal_and_later_edit_protection(tmp_path):
    batch,directory=service(tmp_path)
    seed(batch,directory)
    rev=batch.review_snapshot(directory)['revision']
    saved=batch.review.decide({'base_revision':rev,'tag':'smile','state':'modified','aliases':['测试笑容']})
    removal=batch.root/'removal_review.json'
    removal.write_text(json.dumps({'smile':{'微笑':''}},ensure_ascii=False),encoding='utf-8')
    with pytest.raises(ValueError,match='逐项理由'):
        batch.apply_reviewed(directory,saved['revision'])
    assert not (directory/'local_overrides.json').exists()
    removal.write_text(json.dumps({'smile':{'微笑':'仅测试显式删除机制，非语义结论'}},ensure_ascii=False),encoding='utf-8')
    assert batch.snapshot(directory)['importable']==1
    batch.apply_reviewed(directory,saved['revision'])
    assert batch.library.detail(directory,'smile')['entry']['aliases']==['测试笑容']
    detail=batch.library.detail(directory,'smile')
    batch.library.save_many(directory,[{'tag':'smile','entry':{'aliases':['后续人工笑容']}}],base_revision=detail['revision'])
    batch.apply_reviewed(directory,saved['revision'])
    assert batch.library.detail(directory,'smile')['entry']['aliases']==['后续人工笑容']


def test_alias_merge_keeps_old_synonyms_and_conventional_names():
    from toolbox_alias_review import merge_aliases
    assert merge_aliases(['卷起袖子','卷袖','挽袖'],['挽起袖子','卷袖'])==['卷起袖子','卷袖','挽袖','挽起袖子']
    assert merge_aliases(['VTuber'],['ｖｔｕｂｅｒ','虚拟主播'])==['VTuber','虚拟主播']
    with pytest.raises(ValueError,match='同时采纳和删除'):
        merge_aliases(['卷袖'],['卷袖'],{'卷袖':'测试'})


def test_previous_direct_reviews_are_reused_only_for_matching_source(tmp_path, monkeypatch):
    import hashlib
    import toolbox_batch_review as module
    batch,directory=service(tmp_path)
    (directory/'tag_deprecated.json').write_text('{}',encoding='utf-8')
    history=tmp_path/'vocabulary_quality/toolbox_direct_test'
    history.mkdir(parents=True)
    monkeypatch.setattr(module,'__file__',str(tmp_path/'toolbox_batch_review.py'))
    names=('tags_index_v2.json','tag_gloss.json','tag_browse.json','tag_deprecated.json')
    record={'state':'applied','directory':str(directory),
            'original_files_sha256':{n:hashlib.sha256((directory/n).read_bytes()).hexdigest() for n in names},
            'skipped':[{'tag':'smile','reason':'already_matches'},
                       {'tag':'from_above','reason':'all_aliases_ambiguous'}]}
    (history/'applied.json').write_text(json.dumps(record),encoding='utf-8')
    assert {'smile','from_above'} <= batch.previous_direct_reviews(directory).keys()
    assert not {'smile','from_above'} & {r['tag'] for r in batch.candidates(directory)[1]}
    gloss=directory/'tag_gloss.json'
    gloss.write_bytes(gloss.read_bytes()+b'\n')
    assert not batch.previous_direct_reviews(directory)
    assert 'smile' in {r['tag'] for r in batch.candidates(directory)[1]}


def test_scoped_apply_does_not_write_unrelated_old_approved_decisions(tmp_path):
    batch,directory=service(tmp_path)
    seed(batch,directory)
    rev=batch.review_snapshot(directory)['revision']
    first=batch.review.decide({'base_revision':rev,'tag':'from_above','state':'modified','aliases':['相机朝下']})
    second=batch.review.decide({'base_revision':first['revision'],'tag':'smile','state':'modified','aliases':['测试笑容']})
    result=batch.apply_reviewed(directory,second['revision'],tags=['smile'])
    assert result['imported']==1
    assert not batch.library.detail(directory,'from_above')['entry']['modified']
    assert '测试笑容' in batch.library.detail(directory,'smile')['entry']['aliases']
    assert batch.apply_reviewed(directory,second['revision'],tags=['from_above'])['imported']==1
