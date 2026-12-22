"""Apply the user's explicit everyday-expression example via the maintenance API."""
from inventory import ROOT, BATCH, directory, service
import json
from toolbox_alias_review import merge_aliases
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

path=BATCH/'skirt_expression_review.json'
if path.exists(): raise RuntimeError('Already recorded; preserve the recovery manifest')
current,_,revision=service.current(directory)
additions={
 'skirt_lift':['提起自己的裙子','掀起自己的裙子','撩起自己的裙子','勾起裙子','撩起裙子',
   '裙子被提起','裙子被勾起','裙子被掀起','裙子被撩起','裙子被别人勾起','别人提起裙子','把裙子提起','把裙子掀起'],
 'dress_lift':['提起连衣裙','勾起连衣裙','提起自己的连衣裙','连衣裙被提起','连衣裙被掀起','连衣裙被勾起','把连衣裙撩起'],
 'clothes_lift':['衣服被掀起','衣服被撩起','把衣服掀起','掀起自己的衣服'],
}
fields=('aliases','definition','trap','contrasts','categories','disabled')
changes=[];before={}
for tag,aliases in additions.items():
    before[tag]={k:current[tag][k] for k in fields}
    entry={**before[tag],'aliases':merge_aliases(before[tag]['aliases'],aliases)}
    changes.append({'tag':tag,'entry':entry})
result=service.library.save_many(directory,changes,base_revision=revision)
cold=ToolboxLibrary(ToolboxVocabulary())
probes={text:cold.probe(directory,text) for text in (
 '提起自己的裙子','勾起裙子','裙子被提起','裙子被别人勾起','裙子被小明勾起','小明把小红的裙子勾起',
 '只是扶住裙摆，没有掀起裙子','没有提起裙子','裙子被提起，连衣裙没有被掀起')}
record={'state':'applied','source':'用户明确给出的主动/被动/自己/他人表达；wiki-0.json 为原站边界证据',
 'before':before,'changes':changes,'history_file':result['history_file'],'base_revision':revision,
 'probes':probes,'limit':'本地候选检索核验，不是完整语法解析或端到端生图验证；XXX 不作为固定别名。'}
path.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'updated_tags':list(additions),'probes':{text:[r['tag'] for r in p['diagnostics'].get('candidates',[])] for text,p in probes.items()}},ensure_ascii=False))
