"""Append reviewed lost aliases only; preview first, preserve later edits."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from toolbox_library import ToolboxLibrary
from toolbox_overrides import read_overlay, validate_entry
from toolbox_vocabulary import ToolboxVocabulary

BATCH = Path(__file__).resolve().parent
COLORS = {
    'black':'黑', 'white':'白', 'red':'红', 'blue':'蓝', 'green':'绿',
    'grey':'灰', 'brown':'棕|褐|茶', 'pink':'粉|粉红', 'purple':'紫',
    'orange':'橙', 'yellow':'黄',
}
# Only these reviewed noun senses can be combined with an explicit matching
# color. No fuzzy matches, Japanese compounds, inferred properties or subtypes.
NOUNS = {
    'skirt':'裙|裙子', 'dress':'裙|裙子|连衣裙|洋装',
    'shirt':'衬衫|上衣|衬衣', 'jacket':'外套|夹克', 'coat':'外套|大衣',
    'pants':'裤|裤子', 'panties':'内裤|小内裤|胖次', 'gloves':'手套',
    'hat':'帽|帽子', 'fur':'毛|体毛|毛发', 'hoodie':'连帽衫|帽衫|卫衣|hoodie',
    'lips':'唇|嘴唇', 'nails':'甲|指甲', 'skin':'皮肤|肌肤|皮|肌|肤',
    'pupils':'瞳|瞳孔', 'eyes':'眼|眼睛|瞳|瞳孔', 'hair':'毛|发|头发',
    'sleeves':'袖|袖子', 'bow':'蝴蝶结|蝶结',
    'bowtie':'蝴蝶结领带|蝴蝶结领结|蝶形领结|领结', 'ribbon':'丝带|缎带',
    'choker':'颈圈|项圈|choker', 'collar':'项圈|颈圈', 'sclera':'眼白|巩膜',
    'leg_warmers':'腿套', 'wings':'翅|翅膀|羽翼', 'tail':'尾|尾巴',
    'cape':'斗篷|披风', 'leggings':'紧身裤|内搭裤|leggings', 'socks':'袜|袜子',
    'pantyhose':'丝袜|连裤袜|裤袜', 'thighhighs':'过膝袜|大腿袜|长筒袜',
    'rose':'玫瑰', 'flower':'花', 'vest':'马甲|背心',
    'sweater_vest':'针织马甲|毛线背心|毛线马甲|毛衣马甲|毛衣背心|针织背心',
    'sweater':'毛衣|针织衫', 'cardigan':'针织外套|针织开衫', 'bra':'胸罩|bra',
    'bodysuit':'连体衣|紧身连体衣|连体紧身衣', 'leotard':'紧身连体衣|连体紧身衣',
    'one-piece_swimsuit':'连体泳装|连体泳衣', 'mask':'面具|口罩',
    'headband':'发带', 'hairband':'发带|发箍', 'ascot':'宽领带|领巾',
    'neckerchief':'领巾', 'outline':'描边|轮廓|描线', 'border':'框|边框',
    'umbrella':'伞', 'boots':'靴|靴子', 'shoes':'鞋|鞋子', 'shorts':'短裤',
    'scarf':'围巾', 'apron':'围裙', 'belt':'腰带', 'sailor_collar':'水手领',
    'kimono':'和服', 'bikini':'比基尼', 'horns':'角|兽角',
}


def key(value):
    return unicodedata.normalize('NFKC', value).strip().casefold()


def color_names(tag):
    color, _, noun = tag.partition('_')
    if color not in COLORS or noun not in NOUNS:
        return set()
    return {c+connector+n for c in COLORS[color].split('|')
            for connector in ('', '色') for n in NOUNS[noun].split('|')}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if args.apply and ((BATCH/'applied.json').exists() or (BATCH/'progress.json').exists()):
        raise ValueError('Already applied; retain the original recovery record')
    losses = json.loads((BATCH/'losses.json').read_text(encoding='utf-8'))
    lost = {r['tag']:r for r in losses}
    owned = json.loads((BATCH/'owned_baseline.json').read_text(encoding='utf-8'))
    reviewed = {}
    for line in (BATCH/'restore_reviewed.tsv').read_text(encoding='utf-8').splitlines()[1:]:
        tag, text = line.split('\t')
        if tag in reviewed:
            raise ValueError(f'Duplicate review: {tag}')
        aliases = text.split('|')
        if tag not in lost or not set(aliases) <= set(lost[tag]['removed']):
            raise ValueError(f'Review must refer to actually lost aliases: {tag}: {set(aliases)-set(lost.get(tag,{}).get("removed",[]))}')
        reviewed[tag] = aliases
    rejected = {}
    for line in (BATCH/'keep_removed_reviewed.tsv').read_text(encoding='utf-8').splitlines()[1:]:
        tag, alias, reason = line.split('\t')
        if alias not in lost.get(tag,{}).get('removed',[]):
            raise ValueError(f'Rejection must refer to a lost alias: {tag}: {alias}')
        if alias in reviewed.get(tag,[]) or alias in color_names(tag):
            raise ValueError(f'Conflicting review decisions: {tag}: {alias}')
        rejected[tag,alias] = reason
    lib = ToolboxLibrary(ToolboxVocabulary())
    directory = ROOT/'data/toolbox/tagdb'
    with lib.service._lock:
        _, data, revision = lib._snapshot(directory)
        before, raw = read_overlay(directory)
    protected = [tag for tag,value in owned.items() if before.get(tag) != value]
    changes, ledger, pending = [], [], []
    for row in losses:
        tag = row['tag']
        if tag in protected:
            continue
        entry = copy.deepcopy(before[tag])
        existing = {key(a) for a in entry['aliases']}
        manual = set(reviewed.get(tag, []))
        templates = color_names(tag)
        restored = []
        for alias in row['removed']:
            if alias in manual or alias in templates:
                if key(alias) not in existing:
                    entry['aliases'].append(alias)
                    existing.add(key(alias))
                    restored.append(alias)
                    ledger.append({'tag':tag, 'alias':alias, 'decision':'restore',
                                   'basis':'individual_review' if alias in manual else 'exact_reviewed_color_noun',
                                   'definition':entry['definition']})
                else:
                    ledger.append({'tag':tag, 'alias':alias, 'decision':'already_equivalent'})
            elif (tag,alias) in rejected:
                ledger.append({'tag':tag, 'alias':alias, 'decision':'keep_removed',
                               'reason':rejected[tag,alias]})
            else:
                pending.append({'tag':tag, 'alias':alias})
        if restored:
            # Never remove/reorder a current synonym or change metadata.
            assert entry['aliases'][:len(before[tag]['aliases'])] == before[tag]['aliases']
            validate_entry(entry)
            changes.append({'tag':tag, 'entry':entry, 'restored':restored})
    source_names = ('tags_index_v2.json','tag_gloss.json','tag_browse.json','tag_deprecated.json')
    hashes = {name:hashlib.sha256((directory/name).read_bytes()).hexdigest() for name in source_names}
    result = {'state':'preview','directory':str(directory), 'base_revision':revision,
              'changed_tags':len(changes), 'restored_aliases':sum(len(r['restored']) for r in changes),
              'protected_later_edits':protected, 'pending_aliases':len(pending),
              'reviewed_removals':len(rejected),
              'changes':changes, 'original_files_sha256':hashes}
    (BATCH/'preview.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (BATCH/'decisions.json').write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (BATCH/'pending_aliases.json').write_text(json.dumps(pending,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if args.apply:
        (BATCH/'before.json').write_bytes(raw)
        histories = []
        for start in range(0,len(changes),500):
            chunk = changes[start:start+500]
            # Recheck ownership and revision for every bounded atomic write.
            _,_,current_revision = lib._snapshot(directory)
            current,_ = read_overlay(directory)
            if current_revision != revision:
                raise ValueError('词库在恢复期间变化，停止写入')
            assert all(current[r['tag']] == owned[r['tag']] for r in chunk)
            committed = lib.save_many(directory,[{'tag':r['tag'],'entry':r['entry']} for r in chunk],base_revision=revision)
            revision = committed['revision']
            histories.append(committed['history_file'])
            (BATCH/'progress.json').write_text(json.dumps({'applied_tags':min(start+500,len(changes)),
                'history_files':histories},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        after,_ = read_overlay(directory)
        touched = {r['tag'] for r in changes}
        assert all(after[tag]==value for tag,value in before.items() if tag not in touched)
        assert all(after[r['tag']]==r['entry'] for r in changes)
        assert hashes=={name:hashlib.sha256((directory/name).read_bytes()).hexdigest() for name in source_names}
        # Validate actual readback, including restored shared Chinese aliases.
        for tag, aliases in [('thighhighs',['过膝袜','长筒袜']),('panties',['胖次']),
                             ('hoodie',['连帽衫']),('sleeves_rolled_up',['卷袖','挽袖']),
                             ('rolling_sleeves_up',['卷袖','正在卷袖子'])]:
            assert set(aliases) <= set(lib.detail(directory,tag)['entry']['aliases'])
        result.update(state='applied', revision=revision, history_files=histories,
                      unchanged_entries=len(before)-len(touched))
        (BATCH/'applied.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('changes','original_files_sha256')},ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
