"""Record actual local retrieval for sentences and nearby grammatical contrasts."""
import argparse
import json
from pathlib import Path
import sys

BATCH = Path(__file__).resolve().parent
ROOT = BATCH.parents[1]
sys.path.insert(0, str(ROOT))
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

assert (BATCH / 'applied.json').exists(), 'Probe only the saved batch'
parser = argparse.ArgumentParser()
parser.add_argument('--output', default='expression_probes.json')
args = parser.parse_args()
output = BATCH / args.output
assert output.resolve().parent == BATCH.resolve() and not output.exists(), 'Preserve prior probe evidence'
baseline = json.loads((BATCH / 'baseline.json').read_text(encoding='utf-8'))
library = ToolboxLibrary(ToolboxVocabulary())
directory = Path(baseline['directory'])
cases = [
    ('holding_behind_neck', '她把物品拿在颈后。', '词内关系'),
    ('holding_behind_neck', '她双手抱着后颈。', '近邻反例：手抱颈而非持物'),
    ('kissing_back', '她正亲吻别人的背部。', '主动'),
    ('kissing_back', '她的后背被亲吻。', '被动'),
    ('kissing_back', '她回吻了对方。', '近邻反例：回吻'),
    ('licking_another\'s_lips', '她的嘴唇被别人舔。', '被动与人物归属'),
    ('tail_around_another\'s_arm', '他的手臂被对方尾巴缠住。', '被动与人物归属'),
    ('tail_around_another\'s_arm', '尾巴缠在自己的手臂上。', '近邻反例：自己与别人'),
    ('bound_feet', '她双脚被绑在一起。', '状态'),
    ('bound_feet', '她穿着传统缠足鞋。', '近邻反例：历史缠足'),
    ('eyewear_switch', '她和别人交换眼镜戴。', '互动'),
    ('eyewear_switch', '她和小明互换眼镜戴着。', '具体人物和不同语序'),
    ('incoming_headpat', '她向观者摸头。', '观者方向'),
    ('incoming_headpat', '她被观者摸头。', '近邻反例：方向相反'),
    ('grabbing_own_pectoral', '他抓住自己的胸肌。', '自己'),
    ('grabbing_own_pectoral', '他抓住别人的胸肌。', '近邻反例：他人'),
    ('single_eyebrow', '她只有一侧眉毛。', '数量'),
    ('single_eyebrow', '他长着一条连心眉。', '近邻反例：连眉'),
    ('removing_coat', '她正在脱外套。', '动作'),
    ('removing_coat', '脱下的外套挂在椅子上。', '近邻反例：未穿着物品'),
    ('alternate_tail', '角色的尾巴和原设定不同。', '自然改述'),
    ('alternate_tail', '角色尾巴改设。', '已收录表达'),
    ('kissing_back', '不要亲吻别人的背部。', '否定句边界'),
]
results = []
for tag, sentence, kind in cases:
    probe = library.probe(directory, sentence)
    candidates = [r['tag'] for r in probe['diagnostics'].get('candidates', [])]
    results.append({'target': tag, 'sentence': sentence, 'kind': kind,
                    'target_retrieved': tag in candidates, 'candidates': candidates})
record = {'cases': results, 'limitation': '仅记录本地候选召回，不把反例出现候选直接定为生图链路出错；无端到端生成，也不承诺任意人物、改述或否定句解析。没有为了探针改词库或解析器。'}
output.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
for row in results:
    print(json.dumps({k: v for k, v in row.items() if k != 'candidates'}, ensure_ascii=False))
