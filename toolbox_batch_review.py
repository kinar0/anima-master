"""Reuse noun batch checkpoints and vocabulary decisions for Toolbox maintenance."""
from __future__ import annotations

from collections import defaultdict
import asyncio
import hashlib
import json
from pathlib import Path
import time
import unicodedata

try:
    from .noun_translation_batch import translate_with_astrbot, verify_with_astrbot, save_checkpoint
    from .toolbox_alias_review import merge_aliases
    from .vocabulary_review import VocabularyReview
    from .toolbox_overrides import validate_entry
except ImportError:
    from noun_translation_batch import translate_with_astrbot, verify_with_astrbot, save_checkpoint
    from toolbox_alias_review import merge_aliases
    from vocabulary_review import VocabularyReview
    from toolbox_overrides import validate_entry


def key(value):
    return unicodedata.normalize('NFKC', value).strip().casefold()


def translation_prompt(batch):
    return (
        '校对本地 Danbooru 通用词典的中文别名。第一目标是自然的日常中文和常用口语，第二目标是避免重复。'
        '输入仅提供英文 tag，不提供旧别名、旧释义或易混词。每个 tag 给出完整的建议中文别名集合，'
        '使用真正等价的日常说法，避免错译、生硬机翻、冷僻外语直搬及不等价的泛称。不同说法放在同一 tag 内，不重复造词条。'
        '中文使用者常用的英文缩写和专有名词可以保留，不为凑汉字而硬译。'
        '不要把日语汉字词、日式字形或生造简称当作中文口语；保留数量与构图限定，泛指对象不等于指定数量或镜头。'
        '每词最多 8 个，不凑数；只有一个好说法就给一个。颜色、衣物类型、部位、对象、动作和程度不能丢。'
        '例如 black_pantyhose 可用黑色连裤袜、黑色裤袜、黑丝裤袜，但不要用无法区分过膝袜的黑丝；'
        'dress 不用泛称裙子，headpat 可用摸头、摸摸头，不能把拍打头部当作同义词。'
        '无法仅凭英文 tag 确定词义或只有歧义泛称时 aliases 留空。'
        '不要生成画面、色情叙述或完整提示词，只编纂词典。只返回与输入完全同序、同数量的 JSON 数组，'
        '每项仅含 tag 和 aliases。tag 必须原样，别名每个 2–30 字符，不含换行或 =|。不要 Markdown。\n'
        + json.dumps([{'tag':r['tag']} for r in batch], ensure_ascii=False)
    )


def verification_prompt(batch, existing):
    return (
        '独立审核一批 Danbooru 中文词典别名。原英文 tag 的准确含义、限定和实际常用中文优先；'
        '输入只有英文 tag 与本轮新译文，不提供旧词库资料。新译文可能有错。只批准准确、自然、适合用户日常描述的等价说法。'
        '中文中常用的英文缩写和专有名词可以保留，不能仅因没有汉字而拒绝。'
        '删除颜色/部位/对象/程度丢失、上下位概念混淆、动作换义、机翻及歧义短词；'
        '数量和构图限定同样不能丢；排除日语汉字词、日式字形及生造简称。'
        '不为追求数量批准近义但不等价的词。检查同一 tag 内重复；跨词条重复由保存阶段另行检查。'
        '只能从每项 aliases 中选择，不新增不改写；不确定可全部拒绝。只返回同序同数量 JSON 数组，'
        '每项仅含 tag 和 approved_aliases，后者必须是对应 aliases 的子集。不要 Markdown。\n'
        '待审核：'
        + json.dumps([{k:r.get(k) for k in ('tag','aliases')}
                      for r in batch], ensure_ascii=False)
    )


class ToolboxBatchReview:
    def __init__(self, library, root):
        self.library, self.root = library, Path(root)
        self.translated = self.root/'translated.json'
        self.verified = self.root/'verified.json'
        self.review = VocabularyReview(self.root/'catalog.json', self.root/'decisions.json')

    @staticmethod
    def read(path):
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else []

    def current(self, directory):
        with self.library.service._lock:
            _,data,revision = self.library._snapshot(directory)
            rows = {e['tag']:self.library._row(data,e) for e in data['catalog']}
        owners = defaultdict(set)
        for tag,row in rows.items():
            for alias in row['aliases']:
                owners[key(alias)].add(tag)
        return rows, owners, revision

    def candidates(self, directory):
        rows,_,_ = self.current(directory)
        completed = self.read(self.translated)
        done = {r['tag'] for r in completed}
        with self.review._lock:
            notes, _ = self.review._notes()
        done.update(t for t, n in notes.items() if n['state'] != 'pending')
        done.update(self.previous_direct_reviews(directory))
        pending = [r for r in rows.values() if not r['modified'] and not r['disabled']
                   and r['tag'] not in done and r['definition'] and not r['deprecated']]
        pending.sort(key=lambda r:(-r['count'],r['tag']))
        return completed, pending

    def previous_direct_reviews(self, directory):
        """Reuse completed direct reviews only while their source files match."""
        fingerprints = None
        result = {}
        for path in (Path(__file__).parent/'vocabulary_quality').glob('toolbox_*/applied.json'):
            record = self.read(path)
            if (not isinstance(record, dict) or record.get('state') != 'applied'
                    or not record.get('directory')
                    or Path(record['directory']).resolve() != Path(directory).resolve()):
                continue
            expected = record.get('original_files_sha256', {})
            names = ('tags_index_v2.json','tag_gloss.json','tag_browse.json','tag_deprecated.json')
            if set(expected) != set(names):
                continue
            if fingerprints is None:
                fingerprints = {name:hashlib.sha256((Path(directory)/name).read_bytes()).hexdigest()
                                for name in names if (Path(directory)/name).exists()}
            if expected != fingerprints:
                continue
            for row in record.get('skipped', []):
                if row.get('reason') in {'already_matches','all_aliases_ambiguous'}:
                    result[row['tag']] = {'reason':row['reason'], 'record':str(path)}
        return result

    async def run(self, directory, context, provider_id, *, action='translate', limit=50, tags=None):
        if action not in {'translate','verify'} or not 1 <= limit <= 50:
            raise ValueError('请选择翻译或复核，每轮最多 50 词')
        if tags is not None and (action != 'verify' or not isinstance(tags, (list, set, tuple))
                                 or not tags or any(not isinstance(t, str) for t in tags)):
            raise ValueError('仅复核操作可指定非空英文 tag 列表')
        self.root.mkdir(parents=True, exist_ok=True)
        translation = {'calls':0,'newly_translated':0}
        if action == 'translate':
            completed,pending = await asyncio.to_thread(self.candidates,directory)
            batch = [{**r,'current_aliases':r['aliases']} for r in pending[:limit]]
            translation = await translate_with_astrbot(context,provider_id,completed+batch,self.translated,
                batch_size=25,max_batches=2,prompt_builder=translation_prompt,alias_limit=8,
                allow_latin_aliases=True,max_tokens=3000)
        if not self.translated.exists():
            save_checkpoint(self.translated,[])
        translated = self.read(self.translated)
        verified = self.read(self.verified)
        verification = {'calls':0, 'newly_verified':0, 'verified':len(verified),
                        'remaining':len(translated)-len(verified)}
        if action == 'verify':
            available = {r['tag'] for r in translated}
            if tags is not None and not set(tags) <= available:
                raise ValueError('指定 tag 尚无初译结果')
            done = {r['tag'] for r in verified}
            selected = {r['tag'] for r in translated if r['tag'] not in done
                        and (tags is None or r['tag'] in tags)}
            selected = set([r['tag'] for r in translated if r['tag'] in selected][:limit])
            verification = await verify_with_astrbot(context,provider_id,self.translated,self.verified,{},
                prompt_builder=verification_prompt,max_tokens=2500,tag_filter=selected)
        await asyncio.to_thread(self.publish,directory)
        result = {'target':'toolbox','provider_id':provider_id,'translation':translation,'verification':verification,
                  'workflow':'translate_then_local_review', 'review_queue':str(self.root/'review_queue.json')}
        (self.root/'last_run.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        return result

    def publish(self, directory):
        current,owners,_ = self.current(directory)
        with self.review._lock:
            notes, _ = self.review._notes()
        translated = self.read(self.translated)
        for row in translated:
            for alias in row['aliases']:
                owners[key(alias)].add(row['tag'])
        verified = {r['tag']:r['approved_aliases'] for r in self.read(self.verified)}
        records, queue = [], []
        for row in translated:
            tag = row['tag']; base = current.get(tag,row)
            approved = verified.get(tag)
            aliases,issues = [],[]
            if not row['aliases']:
                issues.append({'reason':'初译为空；按英文 tag 核实含义，不追查错误旧译词源'})
            for alias in row['aliases']:
                other = owners[key(alias)]-{tag}
                aliases.append({'alias':alias,'ambiguous':bool(other),'owners':sorted(other),
                                'language_note':'模型复核通过' if approved is not None and alias in approved else '待人工核对'})
                if other: issues.append({'alias':alias,'reason':'共享中文说法，核对语义后可保留：'+' / '.join(sorted(other))})
                if approved is not None and alias not in approved:
                    issues.append({'alias':alias,'reason':'DeepSeek 独立复核未通过'})
            old = base.get('aliases', [])
            proposed_keys = {key(a) for a in row['aliases']}
            if notes.get(tag, {}).get('state', 'pending') == 'pending' and not base.get('modified', False):
                queue.append({'tag':tag, 'current_aliases':old, 'proposed_aliases':row['aliases'],
                    'retained_aliases':[a for a in old if key(a) not in proposed_keys],
                    'added_aliases':[a for a in row['aliases'] if key(a) not in {key(v) for v in old}],
                    'issues':issues, 'locally_modified':False})
            records.append({'tag':tag,'definition':base.get('definition',''),'trap':base.get('trap',''),
                'contrasts':base.get('contrasts',[]),'categories':base.get('categories',[]),'aliases':aliases,
                'source_present':True,'local_coverage':'not_checked','focus':True,'issues':issues,
                'positive_examples':[],'counterexamples':[],'confirmed_context':[],
                'prior_basis':'目标：Toolbox 词库。DeepSeek 提案与复核不是最终采纳，仍需审查。'})
        catalog = {'source':{'target':'toolbox','scope':'DeepSeek 初译；本地差异审核，模型复核按需使用'},'records':records}
        self.root.mkdir(parents=True,exist_ok=True)
        with self.review._lock:
            temporary = self.root/'catalog.tmp'
            temporary.write_text(json.dumps(catalog,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            temporary.replace(self.review.catalog_path)
            save_checkpoint(self.root/'review_queue.json', sorted(queue, key=lambda r:(not bool(r['issues']), r['tag'])))

    def reviewed_changes(self, current, notes):
        removals_path = self.root/'removal_review.json'
        removals = self.read(removals_path) if removals_path.exists() else {}
        if not isinstance(removals, dict):
            raise ValueError('旧别名删除审核格式无效')
        changes = []
        for tag, note in notes.items():
            if note['state'] not in {'proposed','modified'} or tag not in current or current[tag]['modified']:
                continue
            entry = {k:current[tag][k] for k in ('aliases','definition','trap','contrasts','categories','disabled')}
            entry['aliases'] = merge_aliases(entry['aliases'], note['aliases'], removals.get(tag))
            entry = validate_entry(entry)
            if entry['aliases'] != current[tag]['aliases']:
                changes.append({'tag':tag,'entry':entry})
        return changes

    def review_snapshot(self, directory, **params):
        if not self.review.catalog_path.exists(): self.publish(directory)
        current,owners,_ = self.current(directory)
        existing = {a:next(iter(tags)) for a,tags in owners.items() if len(tags)==1}
        result = self.review.snapshot(existing=existing,**params)
        for row in result['rows']:
            row['current_aliases'] = current.get(row['tag'],{}).get('aliases',[])
            for alias in row['aliases']:
                tags = owners[key(alias['alias'])]
                alias['current_tag'] = ' / '.join(sorted(tags))
                alias['mapping_state'] = 'existing' if tags=={row['tag']} else 'conflict' if tags else 'candidate'
        result['target'] = 'toolbox'
        return result

    def snapshot(self, directory):
        current,owners,_ = self.current(directory)
        translated,verified = self.read(self.translated),self.read(self.verified)
        for row in translated:
            for alias in row['aliases']:
                owners[key(alias)].add(row['tag'])
        decisions = self.review_snapshot(directory,state='all',page_size=100)['revision']
        with self.review._lock:
            notes,_ = self.review._notes()
        ready = {r['tag'] for r in self.reviewed_changes(current, notes)}
        approved_by_tag = {r['tag']:r['approved_aliases'] for r in verified}
        rows = []
        for row in translated:
            tag = row['tag']
            aliases = current.get(tag, {}).get('aliases', [])
            in_lexicon = bool(row['aliases']) and {key(a) for a in row['aliases']} <= {key(a) for a in aliases}
            details = []
            approved = approved_by_tag.get(tag)
            for alias in row['aliases']:
                shared = owners[key(alias)] - {tag}
                state = 'existing' if key(alias) in {key(a) for a in aliases} else 'pending'
                reason = '已在 Toolbox' if state == 'existing' else '待本地审核；无需默认模型复核'
                if shared:
                    state, reason = 'conflict', '共享中文说法，需核对语义；不自动删除'
                elif approved is not None and alias not in approved:
                    state, reason = 'rejected', '模型复核有异议，仍由本地审核决定'
                details.append({'alias':alias,'state':state,'reason':reason})
            rows.append({**row, 'approved_aliases':approved, 'alias_statuses':details,
                         'ready':tag in ready, 'in_lexicon':in_lexicon,
                         'needs_manual_review':notes.get(tag,{}).get('state','pending') == 'pending'})
        done = {t['tag'] for t in translated}
        done.update(t for t, n in notes.items() if n['state'] != 'pending')
        done.update(self.previous_direct_reviews(directory))
        return {'target':'toolbox','total':len(translated)+sum(not r['modified'] and not r['disabled'] and bool(r['definition'])
                    and not r['deprecated'] and r['tag'] not in done for r in current.values()),
                'translated':len(translated),'verified':len(verified),'rows':rows,
                'importable':len(ready),'existing':sum(r['in_lexicon'] for r in rows),
                'manual_review':sum(r['needs_manual_review'] for r in rows),
                'enabled':True,'review_revision':decisions}

    def apply_reviewed(self, directory, revision, *, tags=None):
        with self.review._lock:
            self.review._read_catalog()
            notes,latest = self.review._notes()
            if revision != latest: raise ValueError('审核记录已变化，请刷新后重试')
            current,owners,base_revision = self.current(directory)
            if tags is not None and (not isinstance(tags,(set,list,tuple))
                    or any(not isinstance(t,str) or t not in current for t in tags)):
                raise ValueError('本批应用范围必须是现有英文 tag 列表')
            changes = self.reviewed_changes(current, notes)
            if tags is not None:
                changes = [r for r in changes if r['tag'] in tags]
            skipped = []
            if len(changes)>500: raise ValueError('请按最多 500 词分批应用审核结果')
            committed = self.library.save_many(directory,changes,base_revision=base_revision) if changes else {}
            report = {'target':'toolbox','imported':len(changes),'aliases':sum(len(r['entry']['aliases']) for r in changes),
                      'skipped':len(skipped),'skipped_aliases':skipped,'existing':0,'changes':changes,
                      'scope_tags':sorted(tags) if tags is not None else None,**committed}
            self.root.mkdir(parents=True,exist_ok=True)
            (self.root/f'applied-{time.time_ns()}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            return {k:report[k] for k in ('target','imported','aliases','skipped','existing')}
