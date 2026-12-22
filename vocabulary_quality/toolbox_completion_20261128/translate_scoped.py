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

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT.parents[2]
sys.path[:0] = [str(ROOT),str(CORE)]
from config_defaults import flatten_config
from llm_request import generate_with_request_controls
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary
import noun_translation_batch as checkpoint_backend

_original_checkpoint_writer = checkpoint_backend.save_checkpoint


def save_checkpoint_with_local_retry(path, rows):
    """Retry only a Windows sharing failure; never repeat a successful model call."""
    for attempt in range(12):
        try:
            return _original_checkpoint_writer(path, rows)
        except PermissionError:
            if attempt == 11:
                raise
            time.sleep(.1 * (attempt + 1))


# This process-local maintenance adapter leaves the runtime source, taskbook,
# provider requests, parser and atomic checkpoint implementation unchanged.
checkpoint_backend.save_checkpoint = save_checkpoint_with_local_retry


class ScopedToolboxBatchReview(ToolboxBatchReview):
    """Maintenance-only candidate scope; all requests use the original backend."""
    def __init__(self,library,root,scope_path):
        super().__init__(library,root)
        self.scope_path=scope_path.resolve()
        if not self.scope_path.is_relative_to((ROOT/'vocabulary_quality').resolve()):
            raise ValueError('作用域文件必须位于本仓库vocabulary_quality内')
        self.scope=json.loads(self.scope_path.read_text(encoding='utf-8'))
        self.frozen=json.loads(self.scope_path.with_name('current.json').read_text(encoding='utf-8'))
        tags=self.scope['planned_tags']
        if self.scope.get('scope_reason')!='no_definition' or not 1<=len(tags)<=1000 or len(tags)!=len(set(tags)):
            raise ValueError('只接受1至1000个已冻结的无释义词')
        original=json.loads((ROOT/'vocabulary_quality/toolbox_completion_20261128/scope_existing_tags.json').read_text(encoding='utf-8'))
        if not set(tags)<=set(original['tags']):raise ValueError('不能超出本次已有36893词范围')
        if set(self.frozen)!=set(tags):raise ValueError('冻结词条字段与作用域不同')
        if self.scope['original_files_sha256']!=original['original_files_sha256']:
            raise ValueError('必须核对本次四份原始词库的完整散列')

    def candidates(self,directory):
        import hashlib
        directory=Path(directory)
        if directory.resolve()!=Path(self.scope['directory']).resolve():raise ValueError('词库路径与冻结范围不同')
        for name,digest in self.scope['original_files_sha256'].items():
            if hashlib.sha256((directory/name).read_bytes()).hexdigest()!=digest:raise ValueError('原库已变，先对账')
        rows,_,_=self.current(directory)
        completed=self.read(self.translated)
        done={r['tag'] for r in completed}
        notes=self.read(self.review.decisions_path)
        prior=self.previous_direct_reviews(directory)
        pending=[]
        for tag in self.scope['planned_tags']:
            if tag in done:continue
            row=rows[tag]
            if row['modified'] or row['disabled'] or row['deprecated'] or row['definition']:
                raise ValueError('保护后续维护或非无释义词: '+tag)
            if notes.get(tag,{}).get('state','pending')!='pending' or tag in prior:
                raise ValueError('保护已有审查: '+tag)
            if any(row[k]!=self.frozen[tag][k] for k in ('aliases','definition','trap','contrasts','categories','disabled')):
                raise ValueError('冻结字段已变: '+tag)
            pending.append(row)
        return completed,pending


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
    parser.add_argument('--scope-baseline',type=Path,required=True,help='已冻结的无释义词范围；不更改模型任务书')
    args = parser.parse_args()
    if args.action != 'translate': parser.error('无释义作用域入口只执行初译')
    if not 1<=args.limit<=50: parser.error('limit must be 1–50')
    if not 1<=args.rounds<=10: parser.error('rounds must be 1–10')
    if args.tags and args.action != 'verify': parser.error('--tags requires --action verify')
    config = json.loads((CORE/'data/cmd_config.json').read_text(encoding='utf-8-sig'))
    plugin = flatten_config(json.loads((CORE/'data/config/astrbot_plugin_anima_master_config.json').read_text(encoding='utf-8-sig')))
    directory = Path(plugin['toolbox_vocabulary_path'])
    service = ScopedToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review',args.scope_baseline)
    if args.run and service.scope.get('preview_only'):parser.error('预览样本不能执行付费初译；先准备正式批次快照')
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
