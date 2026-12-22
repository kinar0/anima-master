"""Authenticated page backend sharing the exact generation vocabulary snapshot."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import time
import uuid

try:
    from .toolbox_overrides import MAX_OVERLAY_BYTES, MAX_OVERLAY_ENTRIES, OVERLAY_FILE, TAG, read_overlay, validate_entry
    from .toolbox_vocabulary import _FIELDS, has_cjk, normalize
except ImportError:
    from toolbox_overrides import MAX_OVERLAY_BYTES, MAX_OVERLAY_ENTRIES, OVERLAY_FILE, TAG, read_overlay, validate_entry
    from toolbox_vocabulary import _FIELDS, has_cjk, normalize


# Broadening a garment or a garment part can surface a useful general tag.
# Keep the original wording as the primary query for more specific tags.
_GARMENT = re.compile(
    r'衬衫|衬衣|t恤|上衣|外套|夹克|毛衣|卫衣|大衣|风衣|裙子|裤子|短裤|连衣裙|'
    r'胸罩|文胸|领口|衣领|袖口|衣袖|袖子|下摆|衣角|衣襟'
)


def _ordered_phrase(short, long):
    """Allow a few intervening characters and surrounding sentence text."""
    if len(short) < 3 or len(long) < len(short):
        return False
    for start, char in enumerate(long):
        if char != short[0]:
            continue
        position = start
        end = start + len(short) + 5
        for char in short[1:]:
            position = long.find(char, position + 1, end)
            if position < 0:
                break
        else:
            return True
    return False


def _search_rank(query, names, gloss, query_chars, query_pairs):
    if query in names:
        return (5, 1.0)
    shortest = min((len(name) for name in names if query in name), default=0)
    if shortest:
        return (4, len(query) / shortest)

    best = (3, len(query) / len(gloss)) if query in gloss else (0, 0.0)
    if not query_chars or len(query) < 3:
        return best

    for name in names:
        if len(name) < 3:
            continue
        name_chars = set(name)
        shared = len(query_chars & name_chars)
        if shared < 3 or not has_cjk(name):
            continue
        coverage = shared / max(len(query_chars), len(name_chars))
        if _ordered_phrase(name, query) or _ordered_phrase(query, name):
            best = max(best, (2, 1 + coverage))
        elif coverage >= 0.6 and shared == min(len(query_chars), len(name_chars)):
            if any(pair in name for pair in query_pairs):
                best = max(best, (2, coverage))

    if best[0] < 2 and gloss:
        hits = sum(pair in gloss for pair in query_pairs)
        if hits >= 2 and hits * 2 >= len(query_pairs):
            best = (1, hits / len(query_pairs))
    return best


class ToolboxLibrary:
    def __init__(self, service):
        self.service = service

    def _snapshot(self, directory):
        if not str(directory).strip():
            raise ValueError("尚未配置 Toolbox 本地数据目录")
        path = Path(directory).expanduser()
        data = self.service._load(path)
        _, raw = read_overlay(path)
        revision = hashlib.sha256(repr(self.service._signature).encode()+raw).hexdigest()
        return path, data, revision

    @staticmethod
    def _row(data, entry, *, original=False):
        tag = entry['tag']
        gloss = data['base_gloss' if original else 'gloss'].get(tag, {})
        categories = data['base_categories' if original else 'categories'].get(tag, [])
        aliases = list(dict.fromkeys(s for k in ('zhFull','zhShort','zhNick','zh') for s in entry[k]))
        return {'tag':tag, 'count':entry['count'], 'aliases':aliases,
                'definition':gloss.get('g',''), 'trap':gloss.get('trap',''),
                'contrasts':[list(x) for x in gloss.get('vs',())], 'categories':categories,
                'disabled':False if original else tag in data['disabled'],
                'modified':False if original else tag in data['overrides'],
                'custom':tag not in data['base'], 'deprecated':data['deprecated'].get(tag,'')}

    def list(self, directory, *, query='', category='', state='all', page=1, page_size=30):
        if state not in {'all','modified','disabled','custom'}:
            raise ValueError("筛选状态无效")
        raw_query = str(query).strip()[:160]
        query = normalize(raw_query)
        query_chars = set(query) if has_cjk(query) else set()
        query_pairs = {
            pair for pair in re.findall(r'(?=([\u4e00-\u9fff]{2}))', query)
            if all(char not in '的着了和' for char in pair)
        }
        broader_queries = set()
        if _GARMENT.sub('', query):
            broader_queries = {
                query[:match.start()] + '衣服' + query[match.end():]
                for match in _GARMENT.finditer(query)
            }
        broader = [(word, set(word)) for word in broader_queries]
        category = str(category)[:100]
        page_size = min(100,max(1,int(page_size)))
        with self.service._lock:
            path,data,revision = self._snapshot(directory)
            categories = Counter()
            rows = []
            for e in data['catalog']:
                tag=e['tag']; cats=data['categories'].get(tag,[])
                categories.update(cats)
                if category and category not in cats:continue
                if state == 'modified' and tag not in data['overrides']:continue
                if state == 'disabled' and tag not in data['disabled']:continue
                if state == 'custom' and tag in data['base']:continue
                if raw_query and not query:
                    continue
                rank = (0, 0.0)
                if query:
                    if tag == raw_query.lower():
                        rows.append(((6, 1.0), e))
                        continue
                    names = {normalize(tag)}
                    names.update(normalize(name) for field in _FIELDS for name in e[field])
                    gloss = normalize(data['gloss'].get(tag, {}).get('g', ''))
                    rank = _search_rank(query, names, gloss, query_chars, query_pairs)
                    if rank[0] < 2:
                        for word, chars in broader:
                            broad_rank = _search_rank(word, names, '', chars, ())
                            if broad_rank[0] >= 2:
                                rank = max(rank, (2, broad_rank[0] / 10 + broad_rank[1] / 100))
                    if not rank[0]:
                        continue
                rows.append((rank, e))
            rows.sort(key=lambda row: (-row[0][0], -row[0][1], -row[1]['count'], row[1]['tag']))
            pages=max(1,(len(rows)+page_size-1)//page_size)
            page=min(pages,max(1,int(page)))
            return {'revision':revision,'total':len(rows),'page':page,'pages':pages,'page_size':page_size,
                    'rows':[self._row(data,e) for _, e in rows[(page-1)*page_size:page*page_size]],
                    'categories':[{'name':c,'count':n} for c,n in sorted(categories.items())],
                    'stats':{'total':len(data['catalog']),'modified':len(data['overrides']),
                             'disabled':len(data['disabled'])},'directory':str(path),
                    'scope':'general'}

    def detail(self,directory,tag):
        with self.service._lock:
            _,data,revision=self._snapshot(directory)
            entry=next((e for e in data['catalog'] if e['tag']==tag),None)
            if entry is None:raise ValueError("词条不存在")
            row=self._row(data,entry)
            row['original']=self._row(data,data['base'][tag],original=True) if tag in data['base'] else None
            return {'revision':revision,'entry':row}

    def save(self,directory,payload):
        if not isinstance(payload,dict):raise ValueError("请求格式无效")
        result=self.save_many(directory,[payload],base_revision=payload.get('base_revision'))
        return {**result,'tag':payload['tag'],'exists':result['entries'][0] is not None,
                'entry':result['entries'][0],
                'message':'已恢复原始值' if payload.get('action')=='restore' else '已保存，下次词汇检索生效'}

    def save_many(self,directory,changes,*,base_revision):
        """Validate a local maintenance batch before one revision-checked write."""
        if not isinstance(changes,list) or not 1<=len(changes)<=500:
            raise ValueError("一次维护需要 1–500 个词条")
        normalized=[]
        seen=set()
        for payload in changes:
            if not isinstance(payload,dict):raise ValueError("请求格式无效")
            tag,action=self._validate_change(payload)
            if tag in seen:raise ValueError("同一批不能重复维护同一个 tag")
            seen.add(tag)
            normalized.append((tag,action,validate_entry(payload.get('entry')) if action=='save' else None))
        with self.service._lock:
            path,data,revision=self._snapshot(directory)
            if base_revision!=revision:
                raise ValueError("词库已变化，请刷新后重试；未保存的内容仍保留")
            edits,raw=read_overlay(path)
            for tag,action,edit in normalized:
                if action=='restore':edits.pop(tag,None)
                else:
                    if tag not in data['base'] and (not edit['definition'] or not edit['aliases']):
                        raise ValueError("新词条需要中文别名和释义")
                    edits[tag]=edit
            if len(edits)>MAX_OVERLAY_ENTRIES:raise ValueError("本地维护词条已达上限")
            encoded=(json.dumps({'version':1,'entries':edits},ensure_ascii=False,indent=2)+'\n').encode()
            if len(encoded)>MAX_OVERLAY_BYTES:raise ValueError("本地维护记录过大")
            history=path/'maintenance_history'; history.mkdir(exist_ok=True)
            history_file=history/(str(time.time_ns())+'-'+hashlib.sha256(raw).hexdigest()[:12]+'.json')
            history_file.write_bytes(raw)
            temporary=path/('.overrides-'+uuid.uuid4().hex+'.tmp')
            try:
                with temporary.open('xb') as f:f.write(encoded)
                os.replace(temporary,path/OVERLAY_FILE)
            finally:
                temporary.unlink(missing_ok=True)
            # The shared service applies only the changed overlay postings.
            _,new_data,new_revision=self._snapshot(directory)
            catalog={e['tag']:e for e in new_data['catalog']}
            rows=[]
            for tag,_,_ in normalized:
                entry=catalog.get(tag)
                row=self._row(new_data,entry) if entry is not None else None
                if row is not None:
                    row['original']=self._row(new_data,new_data['base'][tag],original=True) if tag in new_data['base'] else None
                rows.append(row)
            return {'revision':new_revision,'entries':rows,'history_file':str(history_file)}

    @staticmethod
    def _validate_change(payload):
        tag=payload.get('tag','')
        if not isinstance(tag,str) or len(tag)>160 or not TAG.fullmatch(tag):
            raise ValueError("请填写有效的英文 canonical tag")
        action=payload.get('action','save')
        if action not in {'save','restore'}:raise ValueError("操作无效")
        return tag,action

    def probe(self,directory,text):
        if not isinstance(text,str) or not 1<=len(text.strip())<=160:
            raise ValueError("请填写 1–160 字符的试查内容")
        with self.service._lock:
            self._snapshot(directory)
            result=self.service._prepare(str(directory),'observe',text,(),(),1200)
            return {'diagnostics':result.diagnostics,'note':'仅本地候选，不含原有名词映射，不调用模型或生图'}
