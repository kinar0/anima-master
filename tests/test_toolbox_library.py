import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary
from test_toolbox_vocabulary import data_dir, packet


def library(tmp_path):
    directory=data_dir(tmp_path)
    service=ToolboxVocabulary()
    return ToolboxLibrary(service),directory,service


def edit(lib,path,tag,**updates):
    detail=lib.detail(path,tag)
    row=detail['entry']
    value={k:row[k] for k in ('aliases','definition','trap','contrasts','categories','disabled')}
    value.update(updates)
    return lib.save(path,dict(tag=tag,base_revision=detail['revision'],entry=value))


def test_browse_detail_pagination_and_search_cover_full_catalog(tmp_path):
    lib,path,_=library(tmp_path)
    first=lib.list(path,page_size=2)
    last=lib.list(path,page=first['pages'],page_size=2)
    assert first['total']>2 and first['rows']!=last['rows']
    assert lib.list(path,query='人物视线')['rows'][0]['tag']=='looking_down'
    assert all('镜头' in r['categories'] for r in lib.list(path,category='镜头')['rows'])
    detail=lib.detail(path,'from_above')['entry']
    assert detail['original']['definition']==detail['definition']
    assert 'fake_character' not in {r['tag'] for r in lib.list(path)['rows']}


def test_colloquial_search_ranks_specific_and_general_tags(tmp_path):
    lib, path, _ = library(tmp_path)
    source = path / 'tags_index_v2.json'
    data = json.loads(source.read_text(encoding='utf-8'))
    data['general'].extend([
        dict(tag='clothes_pull', count=100, zh=['拉扯衣服', '拽衣服', '拉扯衣物', '拉衣服']),
        dict(tag='pulling_own_clothes', count=10, zh=['拉自己的衣服']),
        dict(tag='collar_pull', count=5, zh=['拉领口']),
        dict(tag='clothes', count=10000, zh=['衣服']),
    ])
    source.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')

    def tags(query):
        return [row['tag'] for row in lib.list(path, query=query)['rows']]

    for query in ('clothes pull', '拉着衣服', '拉着衣服和胸罩', '拉着衬衫'):
        assert tags(query)[0] == 'clothes_pull'
    assert tags('拉着自己的衣服')[:2] == ['pulling_own_clothes', 'clothes_pull']
    assert tags('拉着领口')[:2] == ['collar_pull', 'clothes_pull']
    assert tags('衣服湿透了')[0] == 'wet_clothes'
    assert 'clothes_pull' not in tags('衣服脏了')
    assert 'clothes_pull' not in tags('领口')
    assert 'clothes' not in tags('拉着衬衫')


def test_alias_edit_replaces_old_triggers_and_reindexes_shared_generation_cache(tmp_path):
    lib,path,service=library(tmp_path)
    before=(path/'tags_index_v2.json').read_bytes()
    assert packet(path,'微笑',service=service).rows
    edit(lib,path,'smile',aliases=['测试笑容'],definition='测试的笑容')
    assert 'smile' in packet(path,'测试笑容',service=service).rows
    assert 'smile' not in packet(path,'微笑',service=service).rows
    assert (path/'tags_index_v2.json').read_bytes()==before
    assert lib.detail(path,'smile')['entry']['original']['aliases']==['微笑']
    assert list((path/'maintenance_history').glob('*.json'))


def test_definition_only_edit_preserves_upstream_alias_weighting(tmp_path):
    lib,path,service=library(tmp_path)
    before=service.search(path,'俯视')
    edit(lib,path,'from_above',definition='相机向下拍摄，与人物视线不同')
    assert service.search(path,'俯视')==before


def test_warm_edits_do_not_reparse_sources_or_reindex_unrelated_entries(tmp_path, monkeypatch):
    import toolbox_vocabulary
    lib,path,service=library(tmp_path)
    lib.list(path)
    def unexpected(*args, **kwargs):
        raise AssertionError('warm maintenance must not reload the source dictionary')
    monkeypatch.setattr(toolbox_vocabulary, '_general_rows', unexpected)
    indexed=[]
    index_entry=service._index_entry
    def track(number, entry, *, add):
        indexed.append(entry['tag'])
        return index_entry(number, entry, add=add)
    monkeypatch.setattr(service, '_index_entry', track)
    result=edit(lib,path,'smile',definition='高兴时微微扬起嘴角')
    assert result['entry']['definition']=='高兴时微微扬起嘴角'
    assert result['entry']['original']['definition']=='微笑'
    assert indexed==[]
    edit(lib,path,'smile',aliases=['日常笑容'])
    assert indexed==['smile','smile']
    assert lib.list(path,query='日常笑容')['rows'][0]['tag']=='smile'
    assert 'smile' in packet(path,'日常笑容',service=service).rows
    assert 'smile' not in packet(path,'微笑',service=service).rows


def test_incremental_overlay_matches_cold_search_through_disable_restore_and_custom_removal(tmp_path):
    lib,path,service=library(tmp_path)
    lib.list(path)
    operations=[
        ('smile', {'aliases':['共同别名','共同别名加长']}),
        ('looking_down', {'aliases':['共同别名']}),
        ('from_above', {'disabled':True}),
        ('local_word', {'aliases':['本地新词'], 'definition':'本地测试词'}),
        ('smile', {'aliases':['新笑容']}),
        ('from_above', None),
        ('local_word', None),
        ('local_word', {'aliases':['再次新增'], 'definition':'重新添加的本地词'}),
    ]
    for tag,updates in operations:
        if updates is None:
            result=lib.save(path,dict(tag=tag,action='restore',base_revision=lib.list(path)['revision']))
            assert (result['entry'] is not None)==result['exists']
        elif tag=='local_word' and not any(e['tag']==tag for e in service._data['catalog']):
            lib.save(path,dict(tag=tag,base_revision=lib.list(path)['revision'],entry=updates))
        else:
            edit(lib,path,tag,**updates)
        cold=ToolboxVocabulary()
        for query in ('共同别名','共同别名加长','新笑容','微笑','俯视','本地新词','再次新增','smile'):
            assert service.search(path,query)==cold.search(path,query)
            assert packet(path,query,service=service).rows==packet(path,query,service=cold).rows
        assert lib.list(path)==ToolboxLibrary(cold).list(path)


def test_warm_snapshot_recovers_after_corrupt_overlay_and_reloads_changed_source(tmp_path):
    lib,path,service=library(tmp_path)
    edit(lib,path,'smile',aliases=['本地笑容'])
    overlay=path/'local_overrides.json'
    saved=overlay.read_bytes()
    overlay.write_text('{broken',encoding='utf-8')
    assert packet(path,'本地笑容',service=service).diagnostics['state']=='unavailable'
    overlay.write_bytes(saved)
    assert 'smile' in packet(path,'本地笑容',service=service).rows
    gloss=path/'tag_gloss.json'
    value=json.loads(gloss.read_text(encoding='utf-8'))
    value['wet_clothes']['g']='修改原始文件后的释义'
    gloss.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
    assert '修改原始文件后的释义' in packet(path,'湿衣服',service=service).rows


def test_disable_removes_generation_and_browse_but_stays_editable(tmp_path):
    lib,path,service=library(tmp_path)
    edit(lib,path,'from_above',disabled=True)
    assert 'from_above' not in {x['tag'] for x in service.search(path,'俯视')}
    assert 'from_above' not in {x['tag'] for x in service.browse(path,'镜头')}
    assert lib.list(path,state='disabled')['rows'][0]['tag']=='from_above'
    detail=lib.detail(path,'from_above')
    lib.save(path,dict(tag='from_above',base_revision=detail['revision'],action='restore'))
    assert 'from_above' in packet(path,'俯视',service=service).rows
    assert lib.list(path)['stats']['modified']==0


def test_custom_entry_roundtrip_and_restore_keeps_recovery_history(tmp_path):
    lib,path,service=library(tmp_path)
    rev=lib.list(path)['revision']
    result=lib.save(path,dict(tag='new_test_tag',base_revision=rev,entry=dict(aliases=['新测试词'],definition='新的测试词',categories=['测试/自建'])))
    assert result['exists']
    assert 'new_test_tag' in packet(path,'新测试词',service=service).rows
    assert lib.list(path,state='custom')['rows'][0]['tag']=='new_test_tag'
    result=lib.save(path,dict(tag='new_test_tag',base_revision=result['revision'],action='restore'))
    assert not result['exists']
    assert any('new_test_tag' in p.read_text(encoding='utf-8') for p in (path/'maintenance_history').glob('*.json'))


def test_stale_revision_rejected_without_overwriting_or_adding_history(tmp_path):
    lib,path,_=library(tmp_path)
    old=lib.detail(path,'smile')
    edit(lib,path,'smile',definition='更早的修改')
    raw=(path/'local_overrides.json').read_bytes()
    with pytest.raises(ValueError,match='刷新'):
        lib.save(path,dict(tag='smile',base_revision=old['revision'],entry={'definition':'迟到的修改'}))
    assert (path/'local_overrides.json').read_bytes()==raw


@pytest.mark.parametrize('tag,value',[
    ('../outside',{}),('valid_tag',{'unknown':1}),('valid_tag',{'disabled':'yes'}),
    ('valid_tag',{'definition':'x'*101}),('valid_tag',{'aliases':['bad\nline']}),
    ('valid_tag',{'contrasts':[['bad\nname','说明']]}),('valid_tag',{'categories':'错误'}),
])
def test_invalid_edits_are_not_persisted(tmp_path,tag,value):
    lib,path,_=library(tmp_path)
    with pytest.raises(ValueError):
        lib.save(path,dict(tag=tag,base_revision=lib.list(path)['revision'],entry=value))
    assert not (path/'local_overrides.json').exists()


def test_batch_is_atomic_and_preserves_unrelated_local_edits(tmp_path):
    lib,path,service=library(tmp_path)
    edit(lib,path,'smile',aliases=['人工笑容'],definition='人工维护的笑容')
    before=(path/'local_overrides.json').read_bytes()
    revision=lib.list(path)['revision']
    with pytest.raises(ValueError):
        lib.save_many(path,[{'tag':'from_above','entry':{'aliases':['上方镜头']}},
                            {'tag':'looking_down','entry':{'definition':'x'*101}}],base_revision=revision)
    assert (path/'local_overrides.json').read_bytes()==before
    result=lib.save_many(path,[{'tag':'from_above','entry':{'aliases':['上方镜头'],'definition':'从上方向下拍摄'}},
                               {'tag':'looking_down','entry':{'aliases':['向下看'],'definition':'人物视线向下'}}],base_revision=revision)
    assert Path(result['history_file']).read_bytes()==before
    assert len(result['entries'])==2
    assert lib.detail(path,'smile')['entry']['aliases']==['人工笑容']
    assert 'from_above' in packet(path,'上方镜头',service=service).rows
    raw=(path/'local_overrides.json').read_bytes()
    with pytest.raises(ValueError,match='刷新'):
        lib.save_many(path,[{'tag':'from_above','action':'restore'}],base_revision=revision)
    assert (path/'local_overrides.json').read_bytes()==raw


def test_colloquial_plan_preserves_manual_and_rechecks_deferred_originals(tmp_path):
    from scripts.toolbox_colloquial_review import prepare
    lib,path,_=library(tmp_path)
    edit(lib,path,'smile',aliases=['人工笑容'])
    batch=tmp_path/'batch'
    batch.mkdir()
    (batch/'candidates.tsv').write_text('tag\taliases\nsmile\t新笑容\nfrom_above\t同一个词\nlooking_down\t同一个词\nwet_clothes\t俯视|湿透衣服\n',encoding='utf-8')
    before=(path/'local_overrides.json').read_bytes()
    plan=prepare(lib,path,batch)
    assert all(row['tag']!='smile' for row in plan['changes'])
    # Both colliding proposals are deferred, so from_above's original 俯视
    # remains active and must not become a new wet_clothes trigger.
    wet=next(row for row in plan['changes'] if row['tag']=='wet_clothes')
    assert '湿透衣服' in wet['entry']['aliases']
    assert '俯视' not in wet['entry']['aliases']
    assert set(lib.detail(path,'wet_clothes')['entry']['aliases']) <= set(wet['entry']['aliases'])
    assert (path/'local_overrides.json').read_bytes()==before


def test_colloquial_plan_keeps_shared_old_names_and_requires_removal_reasons(tmp_path, monkeypatch):
    from scripts import toolbox_colloquial_review as maintenance
    lib,path,service=library(tmp_path)
    batch=tmp_path/'batch'
    batch.mkdir()
    (batch/'candidates.tsv').write_text(
        'tag\taliases\nfrom_above\t俯视|相机向下拍\nlooking_down\t俯视|人物向下看\n',encoding='utf-8')
    plan=maintenance.prepare(lib,path,batch)
    assert all('俯视' in row['entry']['aliases'] for row in plan['changes'])
    assert {row['tag'] for row in plan['existing_shared_aliases']}=={'from_above','looking_down'}
    assert plan['unreviewed_removals']==[]
    by_tag={r['tag']:r['entry']['aliases'] for r in plan['changes']}
    assert '从上方拍摄' in by_tag['from_above'] and '低头' in by_tag['looking_down']
    monkeypatch.setattr(maintenance,'ToolboxLibrary',lambda _:lib)
    monkeypatch.setattr('sys.argv',['review','--directory',str(path),'--batch',str(batch),'--apply'])
    (batch/'removal_review.json').write_text(json.dumps({'from_above':{'从上方拍摄':''}},ensure_ascii=False),encoding='utf-8')
    with pytest.raises(ValueError,match='逐项理由'): maintenance.main()
    assert not (path/'local_overrides.json').exists()
    assert not (batch/'pending.json').exists()
    assert not (path/'maintenance_history').exists()
    (batch/'removal_review.json').write_text(json.dumps({
        'from_above':{'从上方拍摄':'测试用逐项删除理由'}},ensure_ascii=False),encoding='utf-8')
    assert maintenance.prepare(lib,path,batch)['unreviewed_removals']==[]
    maintenance.main()
    assert '俯视' in lib.detail(path,'from_above')['entry']['aliases']
    assert '俯视' in lib.detail(path,'looking_down')['entry']['aliases']
    assert '从上方拍摄' not in lib.detail(path,'from_above')['entry']['aliases']
    assert '低头' in lib.detail(path,'looking_down')['entry']['aliases']
    assert {'from_above','looking_down'} <= {x['tag'] for x in service.search(path,'俯视')}


def test_corrupt_overlay_abstains_and_does_not_get_overwritten(tmp_path):
    lib,path,service=library(tmp_path)
    (path/'local_overrides.json').write_text('{broken',encoding='utf-8')
    assert packet(path,'微笑',service=service).diagnostics['state']=='unavailable'
    with pytest.raises(ValueError):lib.list(path)
    assert (path/'local_overrides.json').read_text()=='{broken'


def test_local_probe_respects_suppression_and_has_no_generation_calls(tmp_path):
    lib,path,_=library(tmp_path)
    assert lib.probe(path,'湿衣服')['diagnostics']['candidates']
    assert not lib.probe(path,'不要湿衣服')['diagnostics']['candidates']


def test_readable_upstream_contrast_survives_unrelated_maintenance(tmp_path):
    lib,path,service=library(tmp_path)
    edit(lib,path,'smile',contrasts=[['body blush','原始资料可能使用带空格的名称']],disabled=True)
    assert lib.detail(path,'smile')['entry']['contrasts'][0][0]=='body blush'
    assert 'smile' not in {x['tag'] for x in service.search(path,'微笑')}


def test_local_copy_is_independent_and_never_overwrites_different_data(tmp_path):
    from scripts.toolbox_copy_local import copy_local
    (tmp_path/'source').mkdir()
    source=data_dir(tmp_path/'source')
    destination=tmp_path/'plugin/data/toolbox/tagdb'
    manifest=copy_local(source,destination)
    assert 'tags_index_v2.json' in manifest['sha256']
    assert (source/'tags_index_v2.json').read_bytes()==(destination/'tags_index_v2.json').read_bytes()
    (destination/'local_overrides.json').write_text('{"version":1,"entries":{}}',encoding='utf-8')
    copy_local(source,destination)
    (source/'tags_index_v2.json').write_text('{"general":[]}',encoding='utf-8')
    with pytest.raises(ValueError,match='differs'):copy_local(source,destination)
    assert ToolboxLibrary(ToolboxVocabulary()).list(destination)['stats']['total']>0


def test_library_api_requires_login_before_reading_or_writing(tmp_path,monkeypatch):
    import main
    from main import ComfyUIAgentPlugin
    called=[]
    def denied():raise PermissionError('denied')
    handler=SimpleNamespace(_ensure_dashboard_user=denied)
    monkeypatch.setattr(main,'error_response',lambda message,status_code:(message,status_code))
    async def operation():called.append(True)
    assert asyncio.run(ComfyUIAgentPlugin._toolbox_api(handler,operation))[1]==403
    assert not called


def test_real_request_context_survives_threaded_list_endpoint(tmp_path,monkeypatch):
    import main
    from main import ComfyUIAgentPlugin
    from astrbot.api.web import PluginRequest,bind_request_context
    from starlette.requests import Request
    lib,path,_=library(tmp_path)
    handler=SimpleNamespace(_toolbox_library=lib,config={'toolbox_vocabulary_mode':'reference'},
                            _toolbox_directory=lambda:str(path),_ensure_dashboard_user=ComfyUIAgentPlugin._ensure_dashboard_user)
    handler._toolbox_api=lambda op:ComfyUIAgentPlugin._toolbox_api(handler,op)
    monkeypatch.setattr(main,'json_response',lambda value:value)
    request=Request({'type':'http','method':'GET','path':'/','headers':[],'query_string':'query=smile'.encode()})
    async def run():
        with bind_request_context(PluginRequest(request,username='tester',plugin_name='astrbot_plugin_anima_master')):
            return await ComfyUIAgentPlugin.get_toolbox_library(handler)
    assert asyncio.run(run())['rows'][0]['tag']=='smile'
