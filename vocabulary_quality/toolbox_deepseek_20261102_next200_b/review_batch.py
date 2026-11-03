"""Reviewed differences for the second 200-tag batch; existing save path reused."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

BATCH = Path(__file__).resolve().parent
ROOT = BATCH.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_alias_review import merge_aliases
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

OVERRIDES = {
 'arrow_(projectile)':['箭矢','弓箭的箭'],
 'glass':['玻璃'],
 'black_tank_top':['黑色背心','黑背心'],
 'toned_male':['精壮男性','肌肉匀称的男性'],
 'arched_back':['后仰弓背','背部后弯'],
 'hands_on_own_face':['双手贴脸','双手捧着自己的脸'],
 'after_vaginal':['阴道性交后','阴道插入后'],
 'multicolored_jacket':['多色夹克','拼色夹克'],
 'gangbang':['多人轮交','多人对一性交'],
 'orgasm':['高潮','性高潮'],
 'bun_cover':['发髻罩','包住发髻的头饰'],
 'white_tank_top':['白色背心','白背心'],
 'inkling':['印克令','斯普拉遁鱿鱼族'],
 'vambraces':['前臂护甲','护臂甲'],
 'holding_animal':['抱着动物','手里托着动物'],
 'harness':['束带','身体绑带装具'],
 'arm_strap':['手臂绑带','臂带'],
 'partially_unbuttoned':['部分解开纽扣','部分扣子没扣','半解扣'],
 'collared_jacket':['有领夹克','带领子的夹克'],
 'invisible_chair':['凭空坐姿','坐着但没画椅子','坐空气'],
 'multicolored_skin':['多色皮肤','多种颜色的皮肤'],
 'diamond_(shape)':['菱形','方片'],
 'holding_own_dress':['提着自己的连衣裙'],
 'presenting_own_body':['展示自己的身体'],
 'squiggle':['不满线团','烦躁涂鸦符号'],
 'lamp':['台灯','落地灯'],
 'light_frown':['微微皱眉','轻微皱眉'],
 'wide_shot':['远景镜头','远景'],
 'frog_hair_ornament':['青蛙发饰'],
 'futa_with_female':['扶她与女性'],
 'pulling_own_clothes':['拉扯自己的衣服','拉自己的衣服'],
 'nipple_slip':['乳头走光'],
 'precum':['射精前液','前液'],
 'white_wrist_cuffs':['白色装饰袖口','白色袖口腕饰'],
 'belly':['微凸的小肚子','微微隆起的腹部'],
 'undercut':['侧剃发型'],
 'thighlet':['大腿金属环','金属腿环'],
 'shade':['阴影下','遮阴处'],
 'hand_to_own_mouth':['手放在自己嘴边','手靠近自己嘴边'],
 'triangular_headpiece':['三角头巾','幽灵三角头巾'],
 'femdom':['女性支配','女方主导'],
 'unbuttoned':['解开纽扣','扣子没扣'],
 'evil_smile':['坏笑','邪恶的笑容','阴笑'],
 'leg_lift':['抬腿','抬起一条腿'],
 'disembodied_hand':['脱离身体的手','凭空出现的手'],
 'interspecies':['异种配对','跨物种配对','异种恋'],
 'sundress':['夏日连衣裙','夏季连衣裙'],
 'reference_sheet':['角色设定图','设定图'],
 'open_fly':['裤子拉链敞开','裤裆拉链打开','裤子拉链没拉'],
 'wedding_ring':['结婚戒指','婚戒'],
 'wet_shirt':['湿衬衫','湿透的衬衫'],
 'incest':['乱伦','近亲乱伦'],
 'key':['钥匙'],
 'stuffed_rabbit':['兔子玩偶','兔子毛绒玩具'],
 'taut_clothes':['紧绷起皱的衣物','绷紧起褶的衣服'],
 'round_teeth':['圆弧形牙齿','整排半圆形上牙'],
 'animal_costume':['动物全身装','全身动物服装'],
 'skin-covered_horns':['皮肤包裹的角','肤色犄角'],
 'frilled_thigh_strap':['褶边大腿绑带','荷叶边大腿带'],
 '5boys':['五名男性角色','5个男性角色'],
 'unworn_eyewear':['没戴上的眼镜','未佩戴的眼镜'],
 'bound_arms':['双臂被绑','双臂绑在一起'],
 'bow_hairband':['蝴蝶结头箍','蝴蝶结发箍'],
 'indian_style':['盘腿坐','盘腿而坐'],
 'animal_ear_piercing':['兽耳穿孔','兽耳耳洞'],
 'cone_hair_bun':['锥形发髻','锥形丸子头'],
 'imminent_penetration':['即将插入'],
 'presenting':[],
 'hands_on_own_chest':['双手放在自己胸前','双手按着自己的胸口'],
 'field':['田野','农田'],
 'mismatched_legwear':['左右不同的腿袜','左右不一样的袜子'],
 'horn_ornament':['角上的装饰','犄角上的饰品'],
}

REMOVALS = {}
def remove(tag,aliases,reason):
    REMOVALS.setdefault(tag,{}).update({a:reason for a in aliases.split('|')})

remove('arched_back','腰前屈','原站明确为向后反弓，前屈是相反方向')
remove('arched_back','伸腰|伸懒腰','一般伸展不一定向后反弓，缺少这个姿势的方向条件')
remove('witch','魔法少女','魔法少女和魔女/女巫是不同的角色类别，不能直接等同')
remove('after_vaginal','事后','只说事后没有阴道插入的限定，不等于该特定事后状态')
remove('gangbang','轮番','仅表示依次轮流的普通副词，没有性行为和多人对一的含义')
remove('gangbang','和轮奸','拼接式旧写法，不是自然中文术语；保留已有圈内说法，补充中性的一对多说法')
remove('orgasm','连続绝顶|强制绝顶','额外添加连续次数或强迫条件，原标签本身不包含这些条件')
remove('school_desk','学校机|机(学校)|生徒用机','把日语的机/生徒词形照搬为中文；中文对象是课桌，不是机器')
remove('scar_on_cheek','脸部疤痕','整个脸部范围包括额头等，丢失脸颊部位限定')
remove('invisible_chair','透明椅|透明椅子','透明材质的椅子仍是画出来的实体家具，不等于没有画支撑物的坐姿')
remove('diamond_(shape)','菱形/方块','去掉拼接字段；菱形、方块等单独别名已经保留')
remove('mechanical_arms','义肢拘束','加入拘束动作，机械手臂对象本身不包含此动作')
remove('assault_rifle','冲锋枪','冲锋枪与突击步枪不是同一武器类别')
remove('silhouette','投影','物体投在表面的影子不等于人物/物体本身只有轮廓的剪影')
remove('lamp','台灯/落地灯','拆去拼接字段；台灯和落地灯已分别保留')
remove('shibari','紧缚労働|野外紧缚','一个混入劳动含义，一个额外限定野外；都不是绳缚艺术本身的等价名')
remove('shibari','束缚','不一定使用绳索或日式绳结结构，是比 shibari 更宽的约束类别')
remove('fairy','费丽','仅为生硬音译，易作人物名字；保留妖精、精灵和小仙子等已有准确中文')
remove('bangle','孟加拉手环','把 bangle 与地区词混淆，原词没有孟加拉地区限定')
remove('nurse','东方白衣天使','额外加入东方作品范围，不是护士的通用等价名')
remove('hand_to_own_mouth','捂嘴笑|手遮口','原站明确手靠近嘴但不遮嘴；旧说法反而遮住嘴，还可能添加笑的表情')
remove('highleg_bikini','高叉泳衣','高叉泳衣还可为连体泳衣，丢失比基尼这一服装类型')
remove('reference_sheet','资料','普通资料不是角色设定图，缺少图像类型和角色信息')
remove('open_fly','解开链扣','不限定裤裆位置，也不是自然的 open fly 中文说法')
remove('wedding_ring','左手薬指','仅是手指部位，并不表示该手指上有戒指')
remove('tatami','草席','普通薄草席不等于榻榻米这种铺地垫材')
remove('pocky','巧克力棒','普通巧克力棒不等于百奇品牌涂层饼干棒，且百奇不限巧克力口味')
remove('wet_shirt','透湿衬衫','透湿通常指面料透湿性能，不是湿透或浸湿的状态')
remove('key','键','原站指开锁器具，键盘键位等不是钥匙')
remove('mother_and_daughter','母子|亲子','没有母亲与女儿双方均为女性的亲属关系限定')
remove('mother_and_daughter','母子相奸','既混淆女儿与儿子，又擅自加入性行为，普通母女关系不包含这些条件')
remove('mother_and_daughter','母娘','把日语母女词形照搬为中文，中文娘不表示女儿；母女等正确名保留')
remove('taut_clothes','衣物褶皱','原站限定绷紧导致的褶皱，不是任意宽松或自然垂落衣褶')
remove('dagger','刺刀','枪上装配的刺刀不等于匕首这一武器类别')
remove('scared','恐怖','恐怖/吓人的外观不等于主体感到害怕，混淆造成恐惧和处于恐惧')
remove('interspecies','人外×少女','人外范围过宽且额外限定少女；原站限定不同类人种族的性或恋爱配对')
remove('interspecies','人外×人间','照搬日语人间表示人类的写法，在中文中不自然且有换义')

for tag,aliases in {
 'inkling':'インクリング', 'bikini_armor':'ビキニアーマー', 'eyeball':'目玉',
 'military_vehicle':'军用车両|军用车輌', 'invisible_chair':'空気椅子',
 'nipple_tweak':'乳首责め', 'magic':'呪文', 'assault_rifle':'突撃铳',
 'gothic_lolita':'ゴスロリ', 'bald':'剃髪', 'wedding_ring':'婚约指轮|结婚指轮',
 'tatami':'畳', 'standing_sex':'対面立位', 'incest':'姉妹百合|姉弟相奸|父娘相奸',
 'battle':'戦闘|戦争', 'imminent_penetration':'挿入直前', 'field':'畑',
}.items():
    remove(tag,aliases,'旧中文字段中的日式写法或日语直搬；对应准确中文/专名保留，不仅因未出现在新提案中而删除')

remove('imminent_penetration','事前','普通事前不等于立刻将要插入的状态，缺少动作和临近时间限定')

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--apply',action='store_true'); args=parser.parse_args()
    baseline=json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))
    directory=Path(baseline['directory'])
    assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==v for n,v in baseline['original_files_sha256'].items())
    service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
    current,_,_=service.current(directory)
    proposals=json.loads((BATCH/'translated.json').read_text(encoding='utf-8'))
    assert len(proposals)==200 and {r['tag'] for r in proposals}==set(baseline['planned_tags'])
    decisions=[]
    for row in proposals:
        tag=row['tag']; old=current[tag]['aliases']; aliases=OVERRIDES.get(tag,row['aliases'])
        removals=REMOVALS.get(tag,{})
        if tag=='presenting':
            decisions.append({'tag':tag,'state':'deferred','aliases':[],
                              'note':'原站现标记为歧义词，需区分展示自己身体、他人身体或移除衣物等；本批不自动迁移 canonical'})
            continue
        merged=merge_aliases(old,aliases,removals)
        state='keep_current' if merged==old else 'modified'
        note='按英文含义核对本轮差异；保留准确旧别名，共有中文不按全局唯一性删除。'
        if tag in OVERRIDES:note+=' 已对模型提案修订或补足；不采纳泛化、换义或额外条件。'
        decisions.append({'tag':tag,'state':state,'aliases':aliases,'note':note,
                          'before':old,'after':merged,'removals':removals,
                          'initial_aliases':row['aliases']})
    (BATCH/'decisions.json').write_text(json.dumps(decisions,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (BATCH/'removal_review.json').write_text(json.dumps(REMOVALS,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    changes=[r for r in decisions if r['state']=='modified']
    summary={'target':'toolbox','reviewed':len(decisions),'planned_changes':len(changes),
             'keep_current':sum(r['state']=='keep_current' for r in decisions),
             'deferred':[r['tag'] for r in decisions if r['state']=='deferred'],
             'new_aliases':sum(len(set(r['after'])-set(r['before'])) for r in changes),
             'removed_aliases':sum(len(set(r['before'])-set(r['after'])) for r in changes),
             'models_called_by_this_script':0,'applied':False}
    if args.apply:
        if (BATCH/'applied.json').exists():raise ValueError('Already applied; preserve the first recovery record')
        deletion_file=service.root/'removal_review.json'
        saved=json.loads(deletion_file.read_text(encoding='utf-8')) if deletion_file.exists() else {}
        for tag,removals in REMOVALS.items():saved.setdefault(tag,{}).update(removals)
        deletion_file.write_text(json.dumps(saved,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        revision=service.review_snapshot(directory)['revision']
        existing_notes=service.read(service.review.decisions_path)
        for row in decisions:
            note={k:row[k] for k in ('state','aliases','note')}
            if existing_notes.get(row['tag'])==note:continue
            for attempt in range(8):
                try:
                    result=service.review.decide({'base_revision':revision,'tag':row['tag'],**note})
                    revision=result['revision']
                    break
                except PermissionError:
                    if attempt==7:raise
                    time.sleep(.1*(attempt+1))
        plan=service.reviewed_changes(current,service.read(service.review.decisions_path))
        plan=[r for r in plan if r['tag'] in baseline['planned_tags']]
        assert {r['tag'] for r in plan}=={r['tag'] for r in changes}
        (BATCH/'pending.json').write_text(json.dumps({'changes':plan,'summary':summary},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        result=service.apply_reviewed(directory,revision,tags=baseline['planned_tags'])
        after,_,_=service.current(directory)
        for row in changes:assert after[row['tag']]['aliases']==row['after']
        expected={r['tag'] for r in changes}
        before_entries=json.loads((BATCH/'before.json').read_text(encoding='utf-8'))['entries']
        actual=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
        assert all(actual[t]==entry for t,entry in before_entries.items())
        assert set(actual)-set(before_entries)==expected
        for row in changes:
            assert all(after[row['tag']][k]==current[row['tag']][k] for k in ('definition','trap','contrasts','categories','disabled'))
        assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==v for n,v in baseline['original_files_sha256'].items())
        summary.update(applied=True,result=result,manual_after=len(actual),unaffected_manual_preserved=len(before_entries),source_files_unchanged=True)
        applied=max(service.root.glob('applied-*.json'),key=lambda p:p.stat().st_mtime_ns)
        shutil.copyfile(applied,BATCH/'application_record.json')
        (BATCH/'applied.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        service.publish(directory)
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
