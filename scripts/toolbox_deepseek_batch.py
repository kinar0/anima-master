"""Use the configured AstrBot provider and existing batch/review backend locally."""
import argparse
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT.parents[2]
sys.path[:0] = [str(ROOT),str(CORE)]
from config_defaults import flatten_config
from llm_request import generate_with_request_controls
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary


def discard_invalid_aliases(response):
    """Drop format-invalid aliases only; retain raw output and audit omissions."""
    try:rows=json.loads(response)
    except (ValueError,TypeError):return response,[]
    if not isinstance(rows,list) or any(not isinstance(r,dict) or not isinstance(r.get('aliases'),list) for r in rows):
        return response,[]
    omitted=[]
    for row in rows:
        kept=[]
        for alias in row['aliases']:
            if (isinstance(alias,str) and 2<=len(alias.strip())<=30
                    and not any(c in alias for c in '=|\n\r\t')):
                kept.append(alias)
            else:omitted.append({'tag':row.get('tag'),'alias':alias,'reason':'不符合别名长度或分隔符约束'})
        row['aliases']=kept
    return json.dumps(rows,ensure_ascii=False),omitted


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--provider',default='deepseek/deepseek-v4-flash')
    parser.add_argument('--limit',type=int,default=50)
    parser.add_argument('--rounds',type=int,default=1)
    parser.add_argument('--action',choices=['translate','verify'],default='translate')
    parser.add_argument('--tags', nargs='+', help='仅复核指定的英文 tag；配合 --action verify')
    parser.add_argument('--run',action='store_true')
    args = parser.parse_args()
    if not 1<=args.limit<=50: parser.error('limit must be 1–50')
    if not 1<=args.rounds<=10: parser.error('rounds must be 1–10')
    if args.tags and args.action != 'verify': parser.error('--tags requires --action verify')
    config = json.loads((CORE/'data/cmd_config.json').read_text(encoding='utf-8-sig'))
    plugin = flatten_config(json.loads((CORE/'data/config/astrbot_plugin_anima_master_config.json').read_text(encoding='utf-8-sig')))
    directory = Path(plugin['toolbox_vocabulary_path'])
    service = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
    completed,pending = service.candidates(directory)
    if args.action == 'verify':
        if args.tags and not set(args.tags) <= {r['tag'] for r in completed}:
            parser.error('指定 tag 尚无初译结果')
        verified = {r['tag'] for r in service.read(service.verified)}
        pending = [r for r in completed if r['tag'] not in verified
                   and (not args.tags or r['tag'] in args.tags)]
    print(json.dumps({'target':'toolbox','action':args.action,'completed':len(completed),'remaining':len(pending),
                      'next_tags':[r['tag'] for r in pending[:args.limit]]},ensure_ascii=False),flush=True)
    if not args.run: return
    row = next(r for r in config['provider'] if r['id']==args.provider and r.get('enable',True))
    source = next(r for r in config['provider_sources'] if r['id']==row['provider_source_id'])
    provider_config = deepcopy({**source,**row})
    provider_config['key'] = [os.getenv(k[2:-1] if k.startswith('${') else k[1:],'')
                              if isinstance(k,str) and k.startswith('$') else k for k in provider_config.get('key',[])]
    if not any(provider_config['key']): raise ValueError('Configured provider has no usable key')
    from astrbot.core.provider.sources.openai_source import ProviderOpenAIOfficial
    provider = ProviderOpenAIOfficial(provider_config,config.get('provider_settings',{}))
    async def lookup(provider_id):
        if provider_id!=args.provider: raise ValueError('Unexpected provider')
        return provider
    live = SimpleNamespace(provider_manager=SimpleNamespace(get_provider_by_id=lookup))
    transcripts = service.root/'transcripts'
    transcripts.mkdir(parents=True,exist_ok=True)
    class RecordingContext:
        async def llm_generate(self, **kwargs):
            started=time.perf_counter()
            reply=await generate_with_request_controls(live,**kwargs)
            transcript={'provider':args.provider,'model':provider_config.get('model'),
                        'system':kwargs.get('system_prompt'),'prompt':kwargs['prompt'],
                        'response':reply.completion_text,'elapsed_seconds':round(time.perf_counter()-started,3)}
            usage=getattr(reply,'usage',None)
            transcript['usage']={k:getattr(usage,k,0) for k in ('input_other','input_cached','output')}
            effective,omitted=discard_invalid_aliases(reply.completion_text)
            if omitted:
                transcript['omitted_aliases']=omitted
                transcript['effective_response']=effective
            (transcripts/f'{time.time_ns()}.json').write_text(json.dumps(transcript,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            print(json.dumps({'call_finished':True,'seconds':transcript['elapsed_seconds'],'usage':transcript['usage']}),flush=True)
            return SimpleNamespace(completion_text=effective,usage=usage) if omitted else reply
    try:
        for index in range(args.rounds):
            result=await service.run(directory,RecordingContext(),args.provider,limit=args.limit,
                                     action=args.action,tags=args.tags)
            (service.root/f'run-{time.time_ns()}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            print(json.dumps({'round':index+1,**result},ensure_ascii=False),flush=True)
            if not result['translation']['newly_translated'] and not result['verification']['newly_verified']:
                break
    finally:
        await provider.client.close()


if __name__=='__main__':
    asyncio.run(main())
