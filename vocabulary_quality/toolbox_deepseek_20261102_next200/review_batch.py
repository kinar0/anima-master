"""Concrete, reviewed decisions for this batch; preview before applying."""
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

# Reuse initial proposals except where the English meaning or official scope
# requires a change. These are reviewed proposals, not a second full translation.
OVERRIDES = {
 '1other':['一名性别不明角色','一名无性别角色'],
 'mob_cap':['荷叶边圆帽','褶边布帽','女仆软帽'],
 'bara':['Bara风格','男同漫画风格'],
 'trap':['伪娘','男娘'],
 'bridal_gauntlets':['挂指手套','指环式手套','新娘指环手套'],
 'adapted_costume':['改编服装','改编版服装','改造版服装'],
 'disembodied_linked_eye':['连线离体眼','连着线的体外眼球'],
 'notice_lines':['注意线','察觉线','注目线'],
 'cleft_of_venus':['阴裂','大阴唇间缝隙'],
 'tokin_hat':['天狗小帽','山伏帽','头襟帽'],
 'puffy_nipples':['鼓胀乳头','肿胀乳头'],
 'spread_pussy':['掰开阴部','掰开阴唇'],
 'card_(medium)':['卡牌画面','卡牌插画'],
 'rigging':['舰装','舰娘装备'],
 'zoom_layer':['背景放大图层','局部放大图层'],
 'borrowed_character':['借用角色','绘制他人原创角色'],
 'contemporary':['现代风格改绘','现代装扮'],
 'two-tone_dress':['双色连衣裙'],
 'symbol_in_eye':['眼中有符号','眼睛里有符号'],
 'huge_ass':['巨臀','超大臀部','超大屁股'],
 'skirt_hold':[],
 'android':['人形机器人','仿生人','仿生机器人'],
 'bespectacled':['平时不戴眼镜的角色戴眼镜','非原设眼镜'],
 'grabbing_from_behind':['从背后抓住','从后面抓住'],
 'snake':['蛇类'],
 'pokemon_focus':['以宝可梦为主','宝可梦主体'],
 'size_difference':['体型差','体格差异'],
 'cross-laced_clothes':['交叉系带服装','交叉绑带服装'],
 'creature':['幻想小生物','虚构小生物'],
 "hand_on_another's_face":['手放在对方脸上','手碰对方的脸'],
 'gagged':['被堵住嘴','嘴被封住'],
 'midriff_peek':['腰腹微露','腹部微露'],
 'spoken_question_mark':['气泡中的问号','对白问号'],
 'other_focus':['以性别不明角色为主','以无性别角色为主'],
 'butt_crack':['露出臀沟','露屁沟'],
 'bishounen':['美少年','美男子'],
 'o_o':['白色圆圈眼','空白圆眼'],
 'confetti':['彩纸屑','五彩纸屑'],
 'cum_on_hair':['头发上的精液','精液沾发'],
 'petite':['娇小','娇小身材'],
 'oekaki':['网页涂鸦板绘画','涂鸦板绘画'],
 'dakimakura_(medium)':['抱枕图','抱枕封面图'],
 'split-color_hair':['左右分色头发','左右双色头发'],
 'pen':['墨水笔','钢笔','圆珠笔'],
 'bloomers':['南瓜裤','灯笼裤'],
 'suspender_skirt':['背带裙','背带半身裙','JSK'],
 'alternate_hair_length':['发长变化','不同于原设的发长'],
 'wrist_scrunchie':['手腕发圈','戴在手腕上的发圈'],
 'duel_monster':['游戏王决斗怪兽','游戏王卡牌怪兽'],
 'top-down_bottom-up':['头低臀高姿势','俯首抬臀姿势','趴伏撅臀姿势'],
 'checkered_clothes':['棋盘格衣服','棋盘格花纹衣服'],
 'tress_ribbon':['发束丝带','单束头发丝带'],
 'w':['W手势','三指W手势'],
 'half_gloves':['半截手套','不遮手腕的短手套'],
 'mask_on_head':['面具戴在头顶','面具推到头上'],
 'bikini_under_clothes':['衣服下的比基尼','内搭比基尼'],
 'ahegao':['阿黑颜','高潮脸'],
 'bandeau':['抹胸','窄条抹胸'],
 'underbust':['托胸服饰','胸下托胸服饰'],
 'joints':['人工关节','人造关节','人偶关节'],
 'mecha_pilot_suit':['机甲驾驶员服','机甲驾驶服'],
 'partially_visible_vulva':['部分外阴可见','外阴部分露出'],
 'hanging_breasts':['悬垂乳房','前倾悬垂乳房'],
 'center_opening':['胸前大开口','衣服中央大开口'],
 'electricity':['电流','放电'],
 'multiple_others':['多个性别不明角色','多个无性别角色'],
 'lactation':['泌乳','分泌乳汁'],
 'tube_top':['抹胸上衣','筒式抹胸上衣'],
 'blue_gem':['蓝色宝石'],
 'on_head':['头顶有活物','头上有活物'],
 'curtained_hair':['帘式刘海','拱起垂落的刘海'],
 'animification':['动漫风格化','动漫化','二次元化'],
 'forehead_jewel':['额头宝石','眉心宝石'],
 'japanese_armor':['日本铠甲','日式盔甲'],
 'limited_palette':['有限配色','少量配色'],
 'pool':['游泳池','泳池'],
 'curled_horns':['卷角','卷曲的角'],
 'pov_crotch':['第一人称裆部入镜','自己的裆部入镜'],
 'hand_on_headwear':['手扶帽子','单手扶帽','手放在帽子上'],
}

# Exact reviewed omissions only. Unlisted old aliases remain, including shared
# colloquial names and established specialist names such as JSK.
REMOVALS = {}
def remove(tag, aliases, reason):
    REMOVALS.setdefault(tag,{}).update({a:reason for a in aliases.split('|')})

remove('1other','性别不明|性别不详','没有一名角色的数量限定；不能用一般性别描述代替人数标签')
remove('1other','中性角色|中性','中性外表不等于性别不明/无性别，且丢失一名的数量限定')
remove('mob_cap','圆帽','泛指圆形帽，未区分褶边软布帽这一帽型')
remove('mob_cap','女仆帽','女仆头饰有多种结构，不都属于 mob cap；改用女仆软帽等明确帽型')
remove('bara','大叔向|男同向|大叔','泛指年龄或受众，不等于原站强调男性阳刚特征的 Bara 艺术类型')
remove('trap','萝太|伪伪郎|秀吉','年龄类别、生造词或特定角色名不能作为女性外表男性角色的通用等价名')
remove('bridal_gauntlets','新娘手套|婚礼手套','原站明确不是任意婚礼手套，须有绕单指固定的指环/挂指结构')
remove('disembodied_linked_eye','线眼','易指线条状眼睛，不能明确表达连着线的离体眼球')
remove('notice_lines','注意到','这是一般动作，不等于用于表示注意的画面符号线')
remove('cleft_of_venus','裂缝','丢失身体部位；任意裂缝不等于大阴唇间的细缝')
remove('tokin_hat','头巾|小帽','普通头巾或任意小帽不等于山伏/天狗的特定小盒状帽')
remove('puffy_nipples','巨乳首','尺寸巨大不等于乳头及乳晕鼓胀的形态')
remove('rigging','舣装','字形错误，中文对应的舰娘装备可用舰装，不回填船舶索具的另一英文词义')
remove('palm_tree','椰子','椰子是果实，不能单独等同树木')
remove('android','机器人|女性机器人','普通机器人不限仿人外表，女性外观也不能代替人形仿生机器人的限定')
remove('android','安卓人','将 Android 系统名称硬搬为人物类别，不是自然的仿生人说法')
remove('bespectacled','戴眼镜|眼镜属性|东方眼镜娘','原站要求平时不戴眼镜的角色改戴眼镜，泛眼镜属性丢失原设差异，且不限定东方作品')
remove('grabbing_from_behind','背后抓胸|从后方揉胸|背后揉胸','原站只限定从背后抓住，不限定抓胸；这些旧名额外指定身体部位')
remove('snake','蛇奸','加入原英文没有的性行为含义，普通蛇不包含此动作')
remove('creature','小生物','普通真实小生物也适用此中文，丢失原站虚构小生物的范围')
remove('blindfold','眼睛遮挡','一般遮眼也可由头发等造成，不等同蒙眼布/眼罩这一物件')
remove('midriff_peek','露肚|腹部露出','原站强调局部微露，普通露腹丢失 peek 的范围')
remove('shota','萝卜|翔太|裸足男子','机甲圈称、人物名字或赤脚属性，均不是年龄外观类别的等价名')
remove('o_o','丸目|圆目','单纯圆眼不一定是白色空心圆圈的符号眼形')
remove('confetti','纸屑','任意碎纸不等于庆典使用的彩色纸屑')
remove('cum_on_hair','发射','中文通常指发出/发射，未说明头发上的精液，易触发无关概念')
remove('split-color_hair','阴阳头','还可能指剃掉一半头发的发型，不能明确表达左右双色发色')
remove('pen','钢笔/圆珠笔','拆为可独立检索的钢笔和圆珠笔，不把拼接字段当一条别名')
remove('suspender_skirt','跳伞裙','把 jumperskirt 的 jumper 错解为跳伞，不是该服装名')
remove('chibi_inset','赤壁小人','把 chibi 错译为地名赤壁，应表达Q版插入小图')
remove('duel_monster','游戯王OCG','只指游戏/卡牌系列，未说明怪兽对象')
remove('duel_monster','机械族','任意机械种族不等于游戏王怪兽类别，缺少作品范围')
remove('wand','杖','泛指手杖、拐杖等，不能代替魔法施法工具')
remove('long_legs','美腿|美脚','美观不等于长度长，不能把审美评价当腿长特征')
remove('long_legs','脚长|足长|长足','脚部长度或一般词语不能等同腿部修长')
remove('joints','关节','原站限人造关节，普通人体关节不属于该词义')
remove('center_opening','绝对领域开胸|深V开胸|半开紧身衣|中心打开','原站强调衣物中央的大面积开口；深V领是原站反例，另外几项加入或丢失了结构限定')
remove('partially_visible_vulva','外阴外露|大阴唇外露|大阴唇','丢失部分可见的限定；一般身体部位或完全裸露不等于该衣物遮挡下的局部可见状态')
remove('multiple_others','多个其他','丢失性别不明/无性别角色范围，不能理解为一般其他对象')
remove('lactation','哺乳/泌乳','拆去混合字段；喂养动作与乳汁分泌不同，泌乳单独保留')
remove('lactation','喷乳','额外限定喷射状态，原站泌乳不要求喷射')
remove('cow_print','牛柄水着|牛柄衣装','加入泳装/服装对象；奶牛花纹本身不限于这些衣物')
remove('tube_top','管顶','逐词硬译 tube + top，不是中文上衣名称')
remove('blue_gem','青玉','青色玉石未必是蓝色宝石，材质与颜色范围都不一致')

# Specific Japanese spellings in the old Chinese field, with Chinese equivalents
# retained. This is an explicit list, not a character-language auto filter.
for tag,text in {
 'adapted_costume':'衣装アレンジ', 'cleft_of_venus':'すじ', 'tokin_hat':'ときん',
 'spread_pussy':'くぱぁ', 'naughty_face':'ニヤニヤ', 'two-sided_fabric':'里地',
 'vibrator':'バイブ', 'android':'人造人间|合成人间', 'camera':'カメラ',
 'potted_plant':'植木|観叶植物', 'hime_cut':'姬カット', 'selfie':'自画撮り',
 'gag':'猿辔', 'valentine':'バレンタイン', 'crotch_seam':'センターシーム',
 'adjusting_eyewear':'メガネクイッ', 'licking_lips':'舌舐め', 'kneepits':'膝里',
 'midriff_peek':'腹チラ', 'butt_crack':'半ケツ', 'shota':'ショタ',
 'pixel_art':'ドット絵', 'confetti':'纸吹雪', 'cum_on_hair':'髪射',
 'oekaki':'お絵描き', 'dakimakura_(medium)':'抱き枕', 'pen':'ペン',
 'bloomers':'ドロワーズ', 'covering_breasts':'手ブラ', 'alternate_hair_length':'长髪化',
 'bookshelf':'本棚', 'blanket':'毛布', 'wristwatch':'腕时计', 'claw_pose':'ガオー手势',
 'gyaru':'ギャル', 'balloon':'风船', 'joints':'関节', 'clock':'时计',
 'electricity':'电気|电撃', 'panties_around_one_leg':'片足内裤', 'lactation':'搾乳',
 'bush':'低木|薮', 'cow_print':'牛柄', 'candle':'蝋烛', 'japanese_armor':'铠兜',
 'feather_hair_ornament':'羽根饰', 'halloween_costume':'仮装', 'aircraft':'航空机',
 'company_name':'会社名'
}.items():
    remove(tag,text,'旧字段中的日语写法/日式直搬；保留对应准确中文，不作为本轮中文口语别名回填')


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
        if tag=='skirt_hold':
            decisions.append({'tag':tag,'state':'deferred','aliases':[],
                              'note':'原站现标记为歧义词，建议使用 holding_own_skirt / holding_own_dress；本批不擅自迁移 canonical'})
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
