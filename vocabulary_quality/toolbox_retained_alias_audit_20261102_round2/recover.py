"""Continue the old-alias audit using the prior ownership/atomic-write checks."""
import json
from pathlib import Path
import re
import runpy
import unicodedata

BATCH = Path(__file__).resolve().parent
PREVIOUS = BATCH.parent/'toolbox_retained_alias_audit_20261102'


def prepare_review():
    if (BATCH/'applied.json').exists() or (BATCH/'progress.json').exists():
        raise ValueError('本批已有写入记录，保留原审查及恢复清单，不重复执行')
    owned = json.loads((PREVIOUS/'owned_baseline.json').read_text(encoding='utf-8'))
    applied = json.loads((PREVIOUS/'applied.json').read_text(encoding='utf-8'))
    for row in applied['changes']:
        owned[row['tag']] = row['entry']
    pending = json.loads((PREVIOUS/'pending_aliases.json').read_text(encoding='utf-8'))
    grouped = {}
    for row in pending:
        grouped.setdefault(row['tag'],[]).append(row['alias'])
    restored = {}
    for line in (BATCH/'restore_reviewed.tsv').read_text(encoding='utf-8').splitlines()[1:]:
        tag, aliases = line.split('\t')
        if tag in restored:
            raise ValueError(f'duplicate review: {tag}')
        restored[tag] = set(aliases.split('|'))
        if not restored[tag] <= set(grouped.get(tag,[])):
            raise ValueError(f'not a previously lost alias: {tag}')
    rejected = {}
    for line in (BATCH/'keep_removed_groups.tsv').read_text(encoding='utf-8').splitlines()[1:]:
        tag, aliases, reason = line.split('\t')
        for alias in aliases.split('|'):
            if alias not in grouped.get(tag,[]) or alias in restored.get(tag,set()):
                raise ValueError(f'invalid or conflicting review: {tag}: {alias}')
            if (tag,alias) in rejected:
                raise ValueError(f'duplicate rejection: {tag}: {alias}')
            rejected[tag,alias] = reason
    for row in pending:
        tag, alias = row['tag'],row['alias']
        if alias in restored.get(tag,set()) or (tag,alias) in rejected:
            continue
        reason = None
        if tag.endswith('_hair') and re.search(r'眼|目|瞳|乳|褐色',alias):
            reason = '组合了眼色、胸部或肤色等额外特征，不能作为仅描述发色的等价别名。'
        elif tag.endswith('_eyes') and re.search(r'髪|发|乳',alias):
            reason = '组合了发色或胸部等额外特征，不能作为仅描述眼色的等价别名。'
        elif tag in ('large_breasts','huge_breasts') and re.search(r'着衣|化|眼镜|眼|髪|发',alias):
            reason = '额外指定服装、发色、眼色、配饰或相对原设的变化，不能等同于胸部大小本身。'
        elif re.search(r'[\u3040-\u30ff]',alias):
            reason = '旧中文别名栏中的日文假名写法；现有中文译法保留，本轮不把日语另当中文同义词回填。'
        elif re.search(r'[髪絵黒縁獣亜齢児対帯悪涙観図窓辺読戦闘楽気縦様満両収円鉱挿竜剣姉霊転仮]',alias):
            reason = '日语字形或混用日语词形，现有标准中文表达保留；不重复回填这种语言/字形变体。'
        elif tag in ('socks','gloves','elbow_gloves','white_gloves') and re.search(r'靴下|手袋',alias):
            reason = '日语服装词义直接搬入中文；靴下在中文称袜子，日语手袋在这里称手套，中文手袋通常另指包。'
        elif unicodedata.normalize('NFKC',alias).strip().casefold() == tag.casefold():
            reason = '与英文 canonical 完全重复，英文 tag 已独立参与检索，不再重复放入中文别名栏；这不是错译判定。'
        elif '/' in alias and all(part.strip() in owned[tag]['aliases'] for part in alias.split('/')):
            reason = '多个同义词被斜杠拼成一个别名字段；各部分已经分别保留，不重复添加拼接字段。'
        elif tag.endswith('_lips') and ('口红' in alias or '唇彩' in alias):
            reason = '嘴唇颜色与口红/唇彩物件不同，嘴唇也可天生为此颜色；现有颜色嘴唇的译法保留。'
        elif tag.endswith('_lips') and alias.startswith('口') and len(alias) == 2:
            reason = '残缺的逐字拼接，不能自然表达嘴唇颜色；现有颜色唇的口语名称保留。'
        if reason:
            rejected[tag,alias] = reason
    (BATCH/'owned_baseline.json').write_text(json.dumps(owned,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    losses = [{'tag':tag,'removed':aliases,'current':owned[tag]['aliases']} for tag,aliases in grouped.items()]
    (BATCH/'losses.json').write_text(json.dumps(losses,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines = ['tag\talias\treason']+[f'{tag}\t{alias}\t{reason}' for (tag,alias),reason in rejected.items()]
    (BATCH/'keep_removed_reviewed.tsv').write_text('\n'.join(lines)+'\n',encoding='utf-8')


if __name__ == '__main__':
    prepare_review()
    # Reuse the previously inspected recovery service. No new color/noun
    # templates are accepted here: every restored expression is explicit.
    previous = runpy.run_path(str(PREVIOUS/'recover.py'))
    previous['main'].__globals__.update(BATCH=BATCH,COLORS={},NOUNS={})
    previous['main']()
