"""Apply the explicit third audit; never overwrite later/manual changes."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import unicodedata

BATCH = Path(__file__).resolve().parent
ROOT = BATCH.parents[1]
PREVIOUS = BATCH.parent/'toolbox_retained_alias_audit_20261102_round2'
sys.path.insert(0,str(ROOT))
from toolbox_library import ToolboxLibrary
from toolbox_overrides import read_overlay, validate_entry
from toolbox_vocabulary import ToolboxVocabulary


def read(name, folder=BATCH):
    return json.loads((folder/name).read_text(encoding='utf-8'))


def write(name, value):
    (BATCH/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply',action='store_true')
    args = parser.parse_args()
    if (BATCH/'applied.json').exists() or (BATCH/'pending.json').exists():
        raise ValueError('本批已有写入/待确认记录，不覆盖历史清单')
    pending = read('pending_aliases.json',PREVIOUS)
    valid = {(r['tag'],r['alias']) for r in pending}
    decisions = {}
    def decide(tag,alias,action,reason,**extra):
        if (tag,alias) not in valid or (tag,alias) in decisions:
            raise ValueError(f'无效或重复决定: {tag}: {alias}')
        decisions[tag,alias] = dict(tag=tag,alias=alias,action=action,reason=reason,**extra)
    for line in (BATCH/'restore_reviewed.tsv').read_text(encoding='utf-8').splitlines()[1:]:
        tag,aliases = line.split('\t')
        for alias in aliases.split('|'):
            decide(tag,alias,'restore','逐词复核后保留的既有自然中文/服饰专称；不因其他 tag 同名而删除。')
    for line in (BATCH/'keep_removed_groups.tsv').read_text(encoding='utf-8').splitlines()[1:]:
        tag,aliases,reason = line.split('\t')
        for alias in aliases.split('|'):
            decide(tag,alias,'keep_removed',reason)
    for row in read('split_reviewed.json'):
        decide(row['tag'],row['alias'],'split',row['reason'],parts=row['parts'])
    for line in (BATCH/'deferred.tsv').read_text(encoding='utf-8').splitlines()[1:]:
        tag,alias,reason = line.split('\t')
        decide(tag,alias,'defer',reason)
    if set(decisions) != valid:
        raise ValueError(f'仍有未逐项处理的旧别名: {valid-set(decisions)}')
    owned = read('owned_baseline.json',PREVIOUS)
    for row in read('applied.json',PREVIOUS)['changes']:
        owned[row['tag']] = row['entry']
    fields = read('field_corrections.json')
    lib = ToolboxLibrary(ToolboxVocabulary())
    directory = ROOT/'data/toolbox/tagdb'
    with lib.service._lock:
        _,_,revision = lib._snapshot(directory)
        before,raw = read_overlay(directory)
    protected = [t for t,v in owned.items() if before.get(t) != v]
    after_plan = copy.deepcopy(before)
    removals = read('current_alias_corrections.json')
    allowed_removals = {}
    for row in removals:
        tag,alias = row['tag'],row['alias']
        if not row['reason'].strip() or not row['source'].strip():
            raise ValueError('删除现有别名需要具体依据及来源')
        if tag not in protected:
            assert before[tag] == owned[tag] and alias in before[tag]['aliases']
            after_plan[tag]['aliases'].remove(alias)
            allowed_removals.setdefault(tag,set()).add(alias)
    key = lambda a: unicodedata.normalize('NFKC',a).strip().casefold()
    added = {}
    for (tag,alias),decision in decisions.items():
        if tag in protected or decision['action'] not in ('restore','split'):
            continue
        names = [alias] if decision['action']=='restore' else decision['parts']
        entry = after_plan[tag]
        existing = {key(a) for a in entry['aliases']}
        for name in names:
            if key(name) not in existing:
                entry['aliases'].append(name)
                existing.add(key(name))
                added.setdefault(tag,[]).append(name)
    for tag,updates in fields.items():
        if set(updates) - {'definition','trap'} or tag not in owned:
            raise ValueError('只接受明确审核的释义/误读纠正')
        if tag not in protected:
            after_plan[tag].update(updates)
    changes = []
    for tag,value in after_plan.items():
        if value == before[tag]:
            continue
        assert before[tag] == owned[tag]
        preserved = [a for a in before[tag]['aliases'] if a not in allowed_removals.get(tag,set())]
        assert value['aliases'][:len(preserved)] == preserved
        assert all(value[k] == before[tag][k] for k in ('categories','contrasts','disabled'))
        if tag not in fields:
            assert all(value[k] == before[tag][k] for k in ('definition','trap'))
        validate_entry(value)
        changes.append({'tag':tag,'entry':value,'added_aliases':added.get(tag,[]),
                        'field_corrections':fields.get(tag,{})})
    sources = ('tags_index_v2.json','tag_gloss.json','tag_browse.json','tag_deprecated.json')
    hashes = {n:hashlib.sha256((directory/n).read_bytes()).hexdigest() for n in sources}
    counts = {action:sum(r['action']==action for r in decisions.values())
              for action in ('restore','split','keep_removed','defer')}
    result = dict(state='preview',directory=str(directory),base_revision=revision,
                  reviewed_old_aliases=len(valid),decisions=counts,changed_tags=len(changes),
                  added_aliases=sum(len(r['added_aliases']) for r in changes),
                  corrected_current_aliases=removals,
                  corrected_definitions=len(fields),protected_later_edits=protected,
                  changes=changes,original_files_sha256=hashes)
    write('decisions.json',list(decisions.values()))
    write('pending_aliases.json',[dict(tag=r['tag'],alias=r['alias'],reason=r['reason'])
                                for r in decisions.values() if r['action']=='defer'])
    write('preview.json',result)
    if args.apply:
        if not 0<len(changes)<=500:
            raise ValueError('需要 1–500 条明确修改')
        (BATCH/'before.json').write_bytes(raw)
        write('pending.json',result)
        committed = lib.save_many(directory,[dict(tag=r['tag'],entry=r['entry']) for r in changes],
                                  base_revision=revision)
        actual,_ = read_overlay(directory)
        assert actual == after_plan
        assert hashes == {n:hashlib.sha256((directory/n).read_bytes()).hexdigest() for n in sources}
        result.update(state='applied',revision=committed['revision'],history_file=committed['history_file'],
                      unchanged_entries=len(before)-len(changes),local_entries=len(actual))
        write('applied.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('changes','original_files_sha256')},
                     ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
