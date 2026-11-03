"""Verify the applied batch, clarify four definitions, and retain compact evidence."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

BATCH=Path(__file__).resolve().parent
ROOT=BATCH.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary


def write(name,value):
    (BATCH/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def main():
    baseline=json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))
    applied=json.loads((BATCH/'applied.json').read_text(encoding='utf-8'))
    decisions=json.loads((BATCH/'decisions.json').read_text(encoding='utf-8'))
    planned=set(baseline['planned_tags']); directory=Path(baseline['directory'])
    initial=[]; research=[]
    for path in (ROOT/'data/toolbox/review/transcripts').glob('*.json'):
        row=json.loads(path.read_text(encoding='utf-8'))
        try:tags={r['tag'] for r in json.loads(row['prompt'].split('\n',1)[1])}
        except (KeyError,ValueError,TypeError):continue
        if tags and tags<=planned:
            (BATCH/'transcripts').mkdir(exist_ok=True)
            shutil.copyfile(path,BATCH/'transcripts'/path.name); initial.append(row)
    for path in (ROOT/'data/toolbox/review/research').glob('*.json'):
        row=json.loads(path.read_text(encoding='utf-8'))
        if set(row['input_tags']) & planned:
            (BATCH/'research').mkdir(exist_ok=True)
            shutil.copyfile(path,BATCH/'research'/path.name); research.append(row)
    assert len(initial)==8 and len(research)==5
    model_usage={'initial_calls':len(initial),'research_calls':sum(r['model_calls'] for r in research),
                 'wiki_lookup_attempts':sum(len(r['sources']) for r in research),
                 'wiki_definitions_found':sum('body' in s for r in research for s in r['sources']),
                 'usage':{k:sum(r['usage'].get(k,0) for r in initial+research) for k in ('input_other','input_cached','output')},
                 'initial_response_seconds':round(sum(r['elapsed_seconds'] for r in initial),3),
                 'research_elapsed_seconds':round(sum(r['elapsed_seconds'] for r in research),3),
                 'note':'仅为模型响应/联网核对耗时，不含助手审查与保存；一次 gangBang 大小写输入未找到定义，原始记录保留，正确 gangbang 已另行核实。'}
    write('model_usage.json',model_usage)

    service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
    current,_,revision=service.current(directory)
    alias_changes=json.loads((BATCH/'application_record.json').read_text(encoding='utf-8'))['changes']
    expected={r['tag']:r['entry'] for r in alias_changes}
    values={
      'white_wrist_cuffs':{'definition':'白色的独立袖口式腕饰，外观类似衬衫袖口；不指手铐等束缚具。'},
      'gangbang':{'definition':'总人数至少四人的一对多性行为，不限定轮流或同时，也不单独确定是否强迫。',
                  'trap':'轮奸是圈内常见译法但带强迫含义；不能仅因原英文标签存在而补造强迫情节。'},
      'precum':{'definition':'性兴奋时阴茎流出的透明润滑液，常称射精前液。'},
      'interspecies':{'definition':'人类与类人异种或不同类人异种之间的性或恋爱配对；普通动物不适用，仅有兽耳等基本人类外形的角色不作异种计。'},
    }
    overlay=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    if not (BATCH/'metadata_application.json').exists():
        changes=[]
        for tag,fields in values.items():
            assert overlay[tag]==expected[tag],f'Preserve later edit: {tag}'
            entry={**overlay[tag],**fields}
            changes.append({'tag':tag,'entry':entry})
        write('metadata_review.json',{'changes':changes,'before':{t:overlay[t] for t in values},
             'basis':'本批 research/ 中的原站英文定义：wrist_cuffs/white_wrist_cuffs、gangbang、precum、interspecies。未使用模型译文作为定义事实。'})
        for attempt in range(5):
            try:
                committed=service.library.save_many(directory,changes,base_revision=revision)
                break
            except PermissionError:
                if attempt==4:raise
                time.sleep(.15*(attempt+1))
        write('metadata_application.json',committed)

    cold=ToolboxLibrary(ToolboxVocabulary())
    for row in decisions:
        if row['state']=='deferred':continue
        entry=cold.detail(directory,row['tag'])['entry']
        assert entry['aliases']==row['after']
    for tag,fields in values.items():
        entry=cold.detail(directory,tag)['entry']
        assert all(entry[k]==v for k,v in fields.items())
    checks={'白色装饰袖口':'white_wrist_cuffs','盘腿而坐':'indian_style',
            '背部后弯':'arched_back','犄角上的饰品':'horn_ornament',
            '多人轮交':'gangbang','斯普拉遁鱿鱼族':'inkling'}
    for query,tag in checks.items():assert any(r['tag']==tag for r in cold.service.search(directory,query))
    assert '白色手铐' not in cold.detail(directory,'white_wrist_cuffs')['entry']['aliases']
    assert 'Pocky' in cold.detail(directory,'pocky')['entry']['aliases']
    assert 'Patreon logo' in cold.detail(directory,'patreon_logo')['entry']['aliases']
    before=json.loads((BATCH/'before.json').read_text(encoding='utf-8'))['entries']
    after=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(after[tag]==entry for tag,entry in before.items())
    assert set(after)-set(before)==set(expected)
    assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==digest for n,digest in baseline['original_files_sha256'].items())
    status={'state':'applied_with_one_deferred','reviewed':200,'applied':applied['result']['imported'],
            'keep_current':applied['keep_current'],'deferred':['presenting'],
            'new_aliases':applied['new_aliases'],'removed_aliases':applied['removed_aliases'],
            'metadata_clarified':list(values),'manual_total':len(after),'preserved_prior_manual':len(before),
            'source_files_unchanged':True,'cold_lookup_checks':checks,'model_calls':18}
    write('status.json',status)
    service.publish(directory)
    esc=lambda s:s.replace('|','\\|').replace('\n',' ')
    lines=['# Toolbox 第二批 200 词审查','',
      f"已更新 {status['applied']} 条、保留 {status['keep_current']} 条，presenting 因原站标为歧义词暂缓迁移。新增 {status['new_aliases']} 个别名表达，移除 {status['removed_aliases']} 项有具体理由的旧译、日式写法或拼接字段。",'',
      '保留已确认的旧中文、Pocky、Patreon logo 等专名/名称。共有中文不按全局唯一性删除；没有把原站查阅或模型一致当作自动入库资格。',
      '原站核实后纠正：indian_style 为盘腿坐、white_wrist_cuffs 为独立袖口式腕饰、horn_ornament 为戴在角上的装饰、arched_back 为向后反弓；gangbang 不等同一般多组群交，也不由英文标签自动推断强迫。',
      '同步澄清 4 条定义/误读：腕饰与手铐、一对多场景、透明射精前液、不同类人异种的配对范围。说明依据及实际保存历史见 metadata_review.json、metadata_application.json。',
      f"旧有 {len(before)} 条维护及四份原始词库均保持，现有 {len(after)} 条本地维护；没有夹带其他旧批待写记录。冷读取全部本批别名、定义及示例检索通过。",'',
      '初译 8 次调用，疑点联网 10 次调用；25 次 Wiki 查询中成功取得 24 份定义，含基础词 wrist_cuffs、frown。一次 gangBang 大小写输入失败已记录，正确小写已另行核实。未经验证的结果不计为通过。精确用量及范围见 model_usage.json、research/。','',
      '| tag | 状态 | 原别名 | 审核后 |','| --- | --- | --- | --- |']
    for row in decisions:lines.append('| '+row['tag']+' | '+row['state']+' | '+esc('、'.join(row.get('before',[])))+' | '+esc('、'.join(row.get('after',[])) or row['note'])+' |')
    (BATCH/'review.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(status,ensure_ascii=False))


if __name__=='__main__':main()
