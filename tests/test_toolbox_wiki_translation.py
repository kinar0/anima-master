import asyncio
from copy import deepcopy
from types import SimpleNamespace

import pytest
from openai.types import CompletionUsage
from openai.types.chat import ChatCompletionMessage

from toolbox_wiki_translation import research


def client_for(final='[{"tag":"mob_cap","aliases":["荷叶边圆帽"]}]', arguments='{}', tool_name='lookup_danbooru_definitions'):
    messages=[ChatCompletionMessage(role='assistant',content=None,tool_calls=[{
        'id':'lookup-1','type':'function','function':{'name':tool_name,'arguments':arguments}}]),
        ChatCompletionMessage(role='assistant',content=final)]
    calls=[]
    async def create(**kwargs):
        calls.append(deepcopy(kwargs))
        return SimpleNamespace(usage=CompletionUsage(prompt_tokens=100,completion_tokens=20,total_tokens=120),
                               choices=[SimpleNamespace(message=messages[len(calls)-1])])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))),calls


def test_model_requests_official_lookup_then_translates_without_local_context():
    client,calls=client_for()
    looked=[]
    def lookup(tag):
        looked.append(tag)
        return {'tag':tag,'url':'https://danbooru.donmai.us/wiki_pages/mob_cap','body':'A round cloth hat with a ruffled brim.'}
    result=asyncio.run(research(client,'configured-flash',['mob_cap'],lookup=lookup))
    assert looked==['mob_cap'] and len(calls)==2
    assert calls[0]['tool_choice']['function']['name']=='lookup_danbooru_definitions'
    assert calls[1]['tool_choice']=='none'
    assert calls[1]['messages'][-1]['role']=='tool'
    assert 'ruffled brim' in calls[1]['messages'][-1]['content']
    assert calls[0]['messages'][-1]['content'].endswith('[{"tag": "mob_cap"}]')
    assert result['usage']['input_other']==200 and result['applied'] is False


def test_unexpected_tool_arguments_never_execute_lookup():
    client,_=client_for(arguments='{"url":"https://example.com"}')
    def lookup(_):raise AssertionError('Unexpected tool input must not run')
    with pytest.raises(ValueError,match='未按约定'):
        asyncio.run(research(client,'configured-flash',['mob_cap'],lookup=lookup))


def test_lookup_failure_cannot_be_disguised_as_verified_translation():
    client,_=client_for()
    with pytest.raises(ValueError,match='查询失败后仍给出译文'):
        asyncio.run(research(client,'configured-flash',['mob_cap'],lookup=lambda t:{'tag':t,'error':'unavailable'}))
    client,_=client_for(final='[{"tag":"mob_cap","aliases":[]}]')
    result=asyncio.run(research(client,'configured-flash',['mob_cap'],lookup=lambda t:{'tag':t,'error':'unavailable'}))
    assert not result['proposals'][0]['aliases'] and result['sources'][0]['error']=='unavailable'
