"""Let the configured DeepSeek model research selected English tags itself."""
import argparse
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT.parents[2]
sys.path[:0] = [str(ROOT),str(CORE)]
from toolbox_wiki_translation import research


async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--provider',default='deepseek/deepseek-v4-flash')
    parser.add_argument('--tags',nargs='+',required=True)
    parser.add_argument('--run',action='store_true')
    args=parser.parse_args()
    if not 1<=len(args.tags)<=5 or len(set(args.tags))!=len(args.tags):
        parser.error('每次指定 1–5 个不同英文 tag')
    print(json.dumps({'target':'toolbox','tags':args.tags,'model_calls_max':2,
                      'lookup':'official_danbooru_wiki','run':args.run},ensure_ascii=False),flush=True)
    if not args.run:return
    config=json.loads((CORE/'data/cmd_config.json').read_text(encoding='utf-8-sig'))
    row=next(r for r in config['provider'] if r['id']==args.provider and r.get('enable',True))
    source=next(r for r in config['provider_sources'] if r['id']==row['provider_source_id'])
    provider_config=deepcopy({**source,**row})
    provider_config['key']=[os.getenv(k[2:-1] if k.startswith('${') else k[1:],'')
        if isinstance(k,str) and k.startswith('$') else k for k in provider_config.get('key',[])]
    if not any(provider_config['key']):raise ValueError('Configured provider has no usable key')
    from astrbot.core.provider.sources.openai_source import ProviderOpenAIOfficial
    provider=ProviderOpenAIOfficial(provider_config,config.get('provider_settings',{}))
    try:
        result=await research(provider.client.with_options(max_retries=0,timeout=45),provider_config['model'],args.tags)
        result['provider']=args.provider
        folder=ROOT/'data/toolbox/review/research'
        folder.mkdir(exist_ok=True,parents=True)
        path=folder/f'{time.time_ns()}.json'
        path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({k:result[k] for k in ('proposals','model_calls','elapsed_seconds','usage','applied')},ensure_ascii=False),flush=True)
        print(json.dumps({'record':str(path)},ensure_ascii=False))
    finally:
        await provider.client.close()


if __name__=='__main__':asyncio.run(main())
