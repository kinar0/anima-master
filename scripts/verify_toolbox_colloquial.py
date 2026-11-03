"""Exercise the reviewed batch on a full isolated copy, including restoration."""
from collections import defaultdict
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.toolbox_colloquial_review import BATCH, alias_key, prepare, rollback
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary


def run():
    source = ROOT/'data/toolbox/tagdb'
    scratch = ROOT/'.task-tmp'
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='toolbox-colloquial-', dir=scratch) as temp:
        directory = Path(temp)
        for name in ('tags_index_v2.json','tag_gloss.json','tag_browse.json','tag_deprecated.json','local_overrides.json'):
            shutil.copyfile(source/name, directory/name)
        service = ToolboxVocabulary()
        library = ToolboxLibrary(service)
        plan = prepare(library, directory)
        assert plan['changes']
        library.save_many(directory, plan['changes'], base_revision=plan['base_revision'])
        data = service._load(directory)
        owners = defaultdict(set)
        for entry in data['catalog']:
            row = library._row(data,entry)
            for alias in row['aliases']:
                owners[alias_key(alias)].add(row['tag'])
        checked = 0
        for change in plan['changes']:
            tag = change['tag']
            for alias in change['entry']['aliases']:
                assert owners[alias_key(alias)] == {tag}, (tag, alias, owners[alias_key(alias)])
                if len(alias) < 2:
                    continue
                matched = {t for _,_,_,tags in service._literal_matches(data,alias) for t in tags}
                assert tag in matched, (tag,alias,matched)
                checked += 1
        # Synthetic end-to-end reference cases; not a real image evaluation.
        examples = [
            ('少女摸摸头','headpat',[]), ('两人手牵手','holding_hands',['handshake']),
            ('人物十指相扣','interlocked_fingers',['handshake']), ('少女抱抱同伴','hug',['carry_me']),
            ('女孩头发乱蓬蓬','messy_hair',[]), ('少女高扎马尾','high_ponytail',['horse_tail']),
            ('少女扎着马尾','ponytail',['horse_tail']), ('少女站着微笑','smile',['light_smile']),
            ('人物穿着连体泳装','one-piece_swimsuit',[]), ('少女穿着牛仔半身裙','denim_skirt',[]),
            ('人物穿着针织开衫','cardigan',[]), ('少女戴着露指手套','fingerless_gloves',[]),
            ('人物身穿短款连衣裙','short_dress',['miniskirt']), ('人物穿着半身裙','skirt',['dress']),
            ('女孩光脚站着','barefoot',[]), ('女孩穿着袜子但没穿鞋','no_shoes',['barefoot']),
            ('少女坐着','sitting',[]), ('女孩趴着','on_stomach',[]),
            ('少女侧躺','on_side',[]), ('少女回头看','looking_back',[]),
            ('少女歪着头','head_tilt',[]), ('少女拿着杯子','holding_cup',[]),
            ('人物撑伞','holding_umbrella',[]), ('房间里有床铺','bed',['floor']),
            ('房间里有沙发','couch',['bench']), ('天空正在下雪','snowing',['snow']),
            ('地上的雪','snow',['snowing']), ('画面背景是星空','starry_sky',['space']),
        ]
        results, failures = [], []
        for text, expected, forbidden in examples:
            packet = service._prepare(str(directory),'reference',text,(),(),2400)
            found = {row['tag'] for row in packet.diagnostics['candidates']}
            results.append({'text':text,'expected':expected,'forbidden':forbidden,'found':sorted(found)})
            if expected not in found or found.intersection(forbidden):
                failures.append(results[-1])
        negatives = [('不要摸摸头','headpat'), ('不要手牵手','holding_hands'),
                     ('不要连体泳装','one-piece_swimsuit'), ('不要牛仔半身裙','denim_skirt'),
                     ('人物说：“摸摸头”','headpat'), ('摸摸头这个词','headpat'),
                     ('“摸摸头”这三个字','headpat'),
                     ('不要高扎马尾','high_ponytail')]
        for text, forbidden in negatives:
            found = {r['tag'] for r in service._prepare(str(directory),'reference',text,(),(),2400).diagnostics['candidates']}
            results.append({'text':text,'forbidden':[forbidden],'found':sorted(found)})
            if forbidden in found:
                failures.append(results[-1])
        assert all(data['overrides'][t]==v for t,v in plan['existing_local_edits'].items())
        # A subsequent human edit survives batch rollback.
        changed = plan['changes'][0]
        later = {**changed['entry'], 'aliases':['后续人工修订词']}
        library.save(directory, {'tag':changed['tag'], 'base_revision':library.list(directory)['revision'], 'entry':later})
        restored = rollback(library,directory,{'applied_entries':{r['tag']:r['entry'] for r in plan['changes']}})
        assert restored['restored']==len(plan['changes'])-1
        assert restored['preserved_later_edits']==[changed['tag']]
        final = service._load(directory)['overrides']
        assert final[changed['tag']]==later
        assert all(final[t]==v for t,v in plan['existing_local_edits'].items())
        result = {'state':'failed' if failures else 'passed','changed_tags':len(plan['changes']),'alias_checks':checked,
                  'requests':results,'manual_edits_preserved':len(plan['existing_local_edits']),
                  'failures':failures,
                  'rollback_preserves_later_edit':True,'scope':'isolated local reference checks; no model/image calls'}
        (BATCH/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({k:v for k,v in result.items() if k!='requests'},ensure_ascii=False,indent=2))
        assert not failures


if __name__ == '__main__':
    run()
