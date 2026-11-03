"""Apply a reviewed, local glossary batch without replacing manual edits.

No provider, credentials, noun-mapping config, or image-generation requests.
The shared maintenance service supplies validation, revision checks and history.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from toolbox_library import ToolboxLibrary
from toolbox_overrides import read_overlay
from toolbox_vocabulary import ToolboxVocabulary
from toolbox_alias_review import merge_aliases

BATCH = ROOT / 'vocabulary_quality/toolbox_colloquial_20261101'


def alias_key(value):
    return unicodedata.normalize('NFKC', value).strip().casefold()


def rollback(library, directory, manifest):
    if manifest.get('directory') and Path(directory).resolve() != Path(manifest['directory']).resolve():
        raise ValueError('恢复清单与词库目录不一致')
    with library.service._lock:
        path, _, revision = library._snapshot(directory)
        edits, _ = read_overlay(path)
        changes = [{'tag':tag, 'action':'restore'} for tag,entry in manifest['applied_entries'].items()
                   if edits.get(tag) == entry]
    preserved = [tag for tag in manifest['applied_entries'] if edits.get(tag) != manifest['applied_entries'][tag]]
    result = library.save_many(directory, changes, base_revision=revision) if changes else {'revision':revision}
    return {'state':'rolled_back', 'restored':len(changes), 'preserved_later_edits':preserved,
            'revision':result['revision'], 'history_file':result.get('history_file')}


def prepare(library, directory, batch=BATCH):
    with library.service._lock:
        path, data, revision = library._snapshot(directory)
        manual, _ = read_overlay(path)
        catalog = {e['tag']: library._row(data, e) for e in data['catalog']}
    candidates = {}
    for line in (batch/'candidates.tsv').read_text(encoding='utf-8').splitlines()[1:]:
        if not line.strip():
            continue
        tag, text = line.split('\t')
        if tag in candidates:
            raise ValueError(f'duplicate canonical: {tag}')
        candidates[tag] = text.split('|')
    skipped, proposed = [], {}
    removal_file = batch/'removal_review.json'
    removal_review = json.loads(removal_file.read_text(encoding='utf-8')) if removal_file.exists() else {}
    if not isinstance(removal_review, dict):
        raise ValueError('旧别名删除审核格式无效')
    for tag, aliases in candidates.items():
        if tag in manual:
            skipped.append({'tag': tag, 'reason': 'existing_local_edit'})
        elif tag not in catalog:
            skipped.append({'tag': tag, 'reason': 'not_in_general_catalog'})
        else:
            unique = {}
            for alias in aliases:
                unique.setdefault(alias_key(alias), alias)
            proposed[tag] = merge_aliases(catalog[tag]['aliases'], list(unique.values()), removal_review.get(tag))
    conflicts, existing_shared_aliases = [], []
    # If a whole proposal is deferred, its original aliases remain in force.
    # Recheck those originals rather than accidentally introducing a collision
    # against a row omitted from the final batch.
    active = dict(proposed)
    while True:
        owners = defaultdict(set)
        for tag, row in catalog.items():
            for alias in active.get(tag, row['aliases']):
                owners[alias_key(alias)].add(tag)
        revised = {}
        for tag, aliases in active.items():
            accepted = []
            for alias in aliases:
                other = owners[alias_key(alias)] - {tag}
                if other and alias_key(alias) in {alias_key(a) for a in catalog[tag]['aliases']}:
                    # A shared old name is evidence for semantic review, not
                    # evidence that an existing synonym should be deleted.
                    accepted.append(alias)
                    item = {'tag':tag, 'alias':alias, 'other_tags':sorted(other)}
                    if item not in existing_shared_aliases:
                        existing_shared_aliases.append(item)
                elif other:
                    item = {'tag':tag, 'alias':alias, 'other_tags':sorted(other)}
                    if item not in conflicts:
                        conflicts.append(item)
                else:
                    accepted.append(alias)
            if accepted:
                revised[tag] = accepted
        if revised == active:
            break
        active = revised
    changes, review = [], []
    for tag, aliases in proposed.items():
        accepted = active.get(tag, [])
        if not accepted:
            skipped.append({'tag':tag, 'reason':'all_aliases_ambiguous'})
            continue
        row = catalog[tag]
        if set(accepted) == set(row['aliases']):
            skipped.append({'tag':tag, 'reason':'already_matches'})
            continue
        entry = {k:row[k] for k in ('aliases','definition','trap','contrasts','categories','disabled')}
        entry['aliases'] = accepted
        changes.append({'tag':tag, 'entry':entry})
        review.append({'tag':tag, 'before':row['aliases'], 'after':accepted,
                       'definition':row['definition'], 'categories':row['categories']})
    unreviewed_removals = []
    for row in review:
        after_keys = {alias_key(a) for a in row['after']}
        for alias in row['before']:
            if alias_key(alias) not in after_keys:
                reason = removal_review.get(row['tag'], {}).get(alias)
                if not isinstance(reason, str) or not reason.strip():
                    unreviewed_removals.append({'tag':row['tag'], 'alias':alias})
    return {'base_revision':revision, 'changes':changes, 'review':review,
            'skipped':skipped, 'conflicts':conflicts,
            'existing_shared_aliases':existing_shared_aliases,
            'unreviewed_removals':unreviewed_removals,
            'existing_local_edits':manual, 'catalog_total':len(catalog)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--directory', type=Path, default=ROOT/'data/toolbox/tagdb')
    parser.add_argument('--batch', type=Path, default=BATCH)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--rollback', action='store_true')
    args = parser.parse_args()
    batch = args.batch.resolve()
    if args.apply and args.rollback:
        parser.error('choose --apply or --rollback')
    lib = ToolboxLibrary(ToolboxVocabulary())
    if args.rollback:
        manifest = json.loads((batch/'applied.json').read_text(encoding='utf-8'))
        result = rollback(lib, args.directory, manifest)
        (batch/'rollback.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    plan = prepare(lib, args.directory,batch)
    result = {'state':'preview', 'directory':str(args.directory.resolve()), 'base_revision':plan['base_revision'],
              'catalog_total':plan['catalog_total'], 'changes':plan['review'],
              'skipped':plan['skipped'], 'conflicts':plan['conflicts'],
              'existing_shared_aliases':plan['existing_shared_aliases'],
              'unreviewed_removals':plan['unreviewed_removals'],
              'manual_edits_preserved':len(plan['existing_local_edits'])}
    name = 'preview'
    if args.apply:
        if (batch/'applied.json').exists():
            raise ValueError('This batch already has an apply record; do not overwrite its recovery manifest')
        if not plan['changes']:
            raise ValueError('No reviewed changes to apply')
        if plan['unreviewed_removals']:
            raise ValueError('旧别名删除尚未逐项审核：在 removal_review.json 中按 tag、原别名填写具体删除理由')
        # Persist the intended change list before the atomic maintenance write.
        (batch/'pending.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        originals = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in args.directory.glob('*.json')
                     if p.name in ('tags_index_v2.json','tag_gloss.json','tag_browse.json','tag_deprecated.json')}
        committed = lib.save_many(args.directory, plan['changes'], base_revision=plan['base_revision'])
        after, raw = read_overlay(args.directory)
        assert all(after[tag] == value for tag,value in plan['existing_local_edits'].items())
        assert all(hashlib.sha256((args.directory/name).read_bytes()).hexdigest()==digest for name,digest in originals.items())
        result.update(state='applied', revision=committed['revision'], history_file=committed['history_file'],
                      overlay_sha256=hashlib.sha256(raw).hexdigest(),
                      original_files_sha256=originals,
                      applied_entries={row['tag']:row['entry'] for row in plan['changes']})
        name = 'applied'
    (batch/f'{name}.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    table = ['# Toolbox 日常口语校对', '',
             f"状态：{result['state']}；本批 {len(plan['review'])} 个词；保留已有 {result['manual_edits_preserved']} 条本地维护。", '',
             '仅修改 Toolbox 本地中文别名。短释义、辨析、分类、其他语言及原始文件保留。提案中保留的旧共有别名不因同名自动删除；新增跨词歧义先暂缓。删除旧别名需逐项记录具体理由。', '',
             '| tag | 原别名 | 校对后 | 原词库短释义 |', '| --- | --- | --- | --- |']
    esc = lambda text: text.replace('|', '\\|').replace('\n', ' ')
    for row in plan['review']:
        table.append(f"| `{row['tag']}` | {esc('、'.join(row['before']))} | {esc('、'.join(row['after']))} | {esc(row['definition'])} |")
    table.extend(['', '## 重复或歧义而暂缓的别名', ''])
    table.extend(f"- `{x['tag']}` 的“{x['alias']}”：也对应 {', '.join(x['other_tags'])}。" for x in plan['conflicts'])
    (batch/'review.md').write_text('\n'.join(table)+'\n', encoding='utf-8')
    print(json.dumps({'state':result['state'], 'changed_tags':len(plan['review']),
                      'aliases':sum(len(r['after']) for r in plan['review']),
                      'new_aliases':sum(len(set(r['after'])-set(r['before'])) for r in plan['review']),
                      'removed_aliases':sum(len(set(r['before'])-set(r['after'])) for r in plan['review']),
                      'conflicts':len(plan['conflicts']), 'skipped':plan['skipped'],
                      'manual_edits_preserved':result['manual_edits_preserved']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
