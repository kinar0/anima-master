"""Evidence-bound alias additions and explicit removal reasons."""
import argparse,hashlib,json,shutil,sys,time
from pathlib import Path
BATCH=Path(__file__).resolve().parent;ROOT=BATCH.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_alias_review import merge_aliases
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary
OVERRIDES={};REMOVALS={};DEFERRED={};KEEP_REASONS={}
def choose(lines):
    for line in lines.splitlines():
        tag,aliases=line.split('|',1);OVERRIDES[tag]=aliases.split('；')
choose('''champion's_tunic_(zelda)|蓝色英杰之服（塞尔达）；林克英杰服
arm_over_head|一条手臂举到头顶上方；手臂越过头顶
pubic_tattoo_through_clothing|耻骨纹身透过衣服可见；衣料下透出阴部纹身
tsuwabuki_high_school_uniform|石蕗高中校服；石蕗高校制服
pleated_sleeves|褶裥袖；打褶的袖子
patterned_legwear|带图案的腿部服饰；花纹腿装
low-cut|低胸领口；深低领
grabbing_another's_hand|抓着对方的手；自己的手被别人抓住
print_bodysuit|印花连体紧身衣；有图案的紧身连体服
carrying_overhead|把物品托举在头顶上方；将人举到头顶上方
archaic_set_(zelda)|初始空岛古老套装（塞尔达）；古老套装（王国之泪）
frilled_garter|荷叶边袜环；褶边吊袜带
o-ring_slingshot_swimsuit|O环弹弓泳装；带O形环的弹弓泳衣
slug_girl|蛞蝓女孩；鼻涕虫娘
aqua_assault_visor|水蓝色突击面罩；水色突击护目镜
backless_pants|露臀长裤；后臀无布料的裤子
eyewear_lift|把眼镜抬起来；眼镜被向上掀起
large_ribbon|大号丝带；宽大的缎带
alternate_footwear|不同于原设定的鞋履；角色鞋子改设
grabbing_another's_leg|抓着对方的腿；自己的腿被别人抓住
tight_top|紧贴身体的上衣；紧身上装
raira_academy_school_uniform|来良学园制服；来良高中校服
unworn_kimono|未穿着的和服；脱下来放着的和服
sitting_in_window|坐在窗框上；坐在窗台中间
plum_blossom_garden_uniform_(blue_archive)|梅花园制服（蔚蓝档案）；梅花园幼儿园制服
shibahama_high_school_uniform|芝滨高中校服；芝浜高中制服
dress_aside|把连衣裙拨向一侧；连衣裙被撩到旁边
idol_heart_incom|偶像心形耳麦；心形偶像通讯耳机
hebijo_academy_school_uniform|秘立蛇女子学园制服；蛇女子学园校服
flannel|法兰绒面料；法兰绒布
sitting_on_pillow|坐在枕头上；坐着压住枕头
navel_peek|肚脐从衣物间微露；隐约露出的肚脐
celestial_being_uniform|天人组织制服（高达）；天上人制服
cape_lift|披风被掀起来；把斗篷往上撩
floral_print_sash|花卉印花饰带；花朵图案腰带''')
OVERRIDES['wrapped_up']=[]
KEEP_REASONS['wrapped_up']='原站为歧义页；不把草席卷人、包礼物、缠蛇等关系合并成裹住，保留旧记录。见wiki-0.json。'
for tag in ('holding_baton','cape_hold','laces','flower_on_chest'):
    OVERRIDES[tag]=[]
    KEEP_REASONS[tag]='精确Wiki缺少定义或仅有空页；本轮不采用混合物品/关系的新泛称，保留旧别名但不宣称旧值已全部证实。'
DEFERRED['kami_high_school_uniform']='无旧别名，原站精确Wiki为空；无法确认学校专名，不把kami生硬译作神高中。'
for tag,items in {
'tiger_stripes':{'虎缟':'日语虎纹用词，不是自然中文。'},
'fishing_line':{'钓糸':'日文混写。'},
'tsuwabuki_high_school_uniform':{'圆柏高校校服':'tsuwabuki是石蕗，不是圆柏，学校专名错误。','圆柏校服':'学校专名错译为植物圆柏。','ツワブキ高校校服':'日文混写。'},
'gerbera':{'ガーベラ':'日文。'},
'wrestler':{'レスラー':'日文。'},
'ludvico_private_girls\'_academy_school_uniform':{'ルド女校服':'日文混写。'},
'shampoo':{'シャンプー':'日文。'},
'panties_visible_through_clothes':{'透けパン':'日文。'},
'slug_girl':{'蜗牛娘':'蜗牛具有壳，与无壳蛞蝓不同。'},
'ability_card_(touhou)':{'アビリティカード':'日文。'},
'mattress':{'マットレス':'日文。'},
'hebijo_academy_school_uniform':{'蛇尾女子学院校服':'Hebijo专名为蛇女子学园，不是蛇尾。','蛇尾校服':'学校名错译为蛇尾。','蛇尾女学院制服':'学校名错译为蛇尾。'},
}.items():REMOVALS.setdefault(tag,{}).update(items)
choose('''cape_hold|提着自己的披风；拿住自己披风的下摆
uneven_bangs|长短参差不齐的刘海；剪得不齐的刘海
weapon_between_legs|位于两腿之间的武器；武器夹在双腿间
unworn_armor|未穿在身上的盔甲；脱下来放着的铠甲
integrity_knight_armor|整合骑士装甲；整合骑士铠甲（刀剑神域）
floral_print_sleeves|花朵图案袖子；花卉印花衣袖
broken_pillar|折断的柱子；断裂立柱
orange_assault_visor|橙色突击护目镜；橙色突击面罩
unworn_swim_cap|没有戴在头上的泳帽；摘下来放着的泳帽''')
KEEP_REASONS.pop('cape_hold',None)
for tag,items in {
'gold_teeth':{'金歯':'日式字形。'},
'alchemy':{'錬金术':'日式字形。'},
}.items():REMOVALS.setdefault(tag,{}).update(items)
choose('''animal_ear_earrings|兽耳上的穿孔饰品；动物耳朵上戴着耳环
blood_trail|一路延伸的血迹；血迹拖出的痕迹
chest_fur|胸前的皮毛；胸口绒毛''')
for tag in ('top_pull','hand_to_forehead','corn_cob'):
    OVERRIDES[tag]=[]
    KEEP_REASONS[tag]='精确Wiki无可用定义且无现行别名关系；新译改变动作方向/接触程度或物体范围，本轮不猜译覆盖，保留原值及其限制。'
choose('''eye_hair_ornament|眼睛造型发饰；眼球图案发饰
flower-trimmed_shorts|花朵饰边短裤；裤边装饰花朵的短裤
cleaning_brush|用于清洁的刷子；刷洗用刷具
holding_another's_thighs|抓着对方两条大腿；自己的两条大腿被别人握住
holding_jug|拿着大水壶；手提有柄水罐
alternate_sleeve_length|袖长不同于原设定；角色袖子长短改设
green_light|绿色光线；绿光照明
covering_head|把头部遮住；遮挡头部
exposed_gusset|内裤裆部衬布露出；看得到内裤裆布
maid_(fire_emblem:_three_houses)|女仆服装（火焰纹章风花雪月）；风花雪月女仆装
stapled|用订书钉固定；订书钉钉住
glowing_hands|手部发光；发出光芒的手
minegahara_high_school_uniform|峰原高中校服；峰原高校制服
order_suit_(splatoon)|秩序服装（斯普拉遁）；秩序套装（斯普拉遁）
tiktok_logo|TikTok徽标；TikTok标志
bottle_between_breasts|瓶子夹在乳房之间；双乳间夹着瓶子
hands_on_eyewear|双手碰着眼镜；两只手扶在眼镜上
bicep_strap|上臂绑带；肱二头肌位置的带子
scar_on_thigh|大腿上的疤；大腿伤疤
partially_open_shirt|部分敞开的衬衫；半解开的衬衫
on_plate|位于盘子上；盘里放着
red_assault_visor|红色突击面罩；红色突击护目镜
no_print|不带印花图案；没有印花
panty_tag|内裤上的标签；内裤商标牌
royal_guard_set_(zelda)|近卫兵套装（塞尔达）；塞尔达近卫兵装备
hornet_(hollow_knight)_(cosplay)|大黄蜂角色扮演（空洞骑士）；空洞骑士黄蜂cosplay
kisaki_(blue_archive)_(cosplay)|妃咲角色扮演（蔚蓝档案）；妃咲cosplay
grabbing_another's_shoulder|抓着对方肩膀；自己的肩膀被别人抓住
eyebrows_visible_through_hat|眉毛隔着帽子可见；眉毛透过帽子显出
animal_earrings|动物造型耳环；动物形状的耳饰
veil_lift|面纱被掀起来；把头纱往上撩
coat_lift|外套被向上掀起；把大衣往上撩
dirty_hands|手上沾着脏污；脏兮兮的手
gradient_boots|渐变色靴子；颜色渐变的靴子
elbow_blush|肘部泛红；手肘处的红晕
blood_on_dress|连衣裙上沾血；裙装上有血迹''')
for tag in ('platform','ghost_hands'):
    OVERRIDES[tag]=[]
    KEEP_REASONS[tag]='原站为歧义或分流页；不合并姿势、实体物品或不同场景泛称，保留原值，不自动迁移。见wiki-4.json。'
for tag in ('coach','shirt_hold','hand_guard','wrists_extended','head_spikes'):
    OVERRIDES[tag]=[]
    KEEP_REASONS[tag]='精确Wiki缺少定义且无active别名；新译改变物品/关系范围，保留原值，拒绝未证实的换义。'
for tag in ('hobble','whisp','ena_(species)'):
    DEFERRED[tag]='无旧别名且初译为空；精确Wiki缺少定义，不能仅凭英文字面补造具体词义。'
for tag,items in {
'aoshidan_school_uniform':{'青师団制服':'日式字形。','青师団':'日式字形。','青师団高校':'日式字形。'},
'rapeseed_blossoms':{'菜の花':'日文混写。'},
'exposed_gusset':{'暴露裆部':'原站指内裤额外缝制的裆布可见，不是身体裆部裸露。','露裆':'指裸露身体裆部，易与开裆混淆。','裆部外露':'未保留内裤衬布的物体限定。'},
'maid_(fire_emblem:_three_houses)':{'女仆装（火焰纹章：三个家族）':'作品正式中文名为风花雪月，不是三个家族。'},
'minegahara_high_school_uniform':{'岭原高中校服':'学校名是峰原高中，岭原为误写。','岭原校服':'学校名误写。'},
'peeing_together':{'连れション':'日文混写。'},
'soil':{'土壌':'日式字形。'},
'kisaki_(blue_archive)_(cosplay)':{'姬咲（碧蓝档案）cos':'角色中文名为妃咲，不是姬咲。','姬咲cos':'角色名误写。'},
'digital_camera':{'デジカメ':'日文。'},
}.items():REMOVALS.setdefault(tag,{}).update(items)
choose('''bedroll|卷起来的铺盖；便携铺盖卷
naked_gloves|全裸只戴手套；除了手套外裸体
nice_nature_(umamusume)_(cosplay)|优秀素质cosplay（赛马娘）；Nice Nature角色扮演
black_assault_visor|黑色突击护目镜；黑色突击面罩
orange_hood|橙色兜帽
red_aura|红色气场；红色能量光晕
colored_anus|不同于周围肤色的异色肛门；非自然色肛门
senriyama_school_uniform|千里山女子高校制服；千里山学园制服
gold_headdress|金色头饰；金色冠饰
single_ankle_cuff|只戴一个踝铐；单侧脚踝束缚环
implied_tail_plug|暗示尾形肛塞；疑似尾巴肛塞
black_coif|黑色包头帽；黑色紧贴头部的帽子
charisma_guard|蕾米莉亚魅力防御姿势；东方萃梦想下段防御姿势
horseshoe_print|马蹄铁图案印花；蹄铁印花纹样
menpu|从额头垂下的遮脸布；日式遮面方布
motteke!_serafuku|拿去吧水手服；Motteke Serafuku
novum_chaldea|新迦勒底；Novum Chaldea
shedding|蜕去身体外层；蜕皮或换毛
sideless_leotard|两侧无布料的紧身连体衣；露侧身连体紧身衣
statue_of_the_seven|七天神像（原神）；提瓦特七天神像
perineum_peek|会阴若隐若现；会阴隐约露出
miyamori_school_uniform|宫守女子高中校服；宫守学园制服
holding_another's_waist|扶着对方腰部；自己的腰被别人搂着
sitting_on_hand|坐在手掌上；坐在别人的手上
ribbed_swimsuit|罗纹织物泳装；罗纹泳衣
finger_under_clothes|手指伸进衣物下面；衣料下伸入手指
pencil_behind_ear|耳后别着铅笔；把铅笔夹在耳朵后
handcuff_dangle|手铐垂挂下来；悬垂的手铐
hair_tuft|一撮头发；成簇的头发
side_halo|光环位于头部侧面；侧置的光环
yellow_assault_visor|黄色突击护目镜；黄色突击面罩
necktie_lift|领带被提起来；把领带向上撩
neck_bobbles|颈部装饰球；颈饰上的成对小球''')
for tag in ('naked_costume','star_pin','detached_horns','ankle_gun','brushing','double_bowtie'):
    OVERRIDES[tag]=[]
    KEEP_REASONS[tag]='精确Wiki无定义或为空，且无active别名关系；新译改变物品或动作范围，本轮不追加猜译，保留原值。'
DEFERRED['pact_holder']='无旧别名且初译为空；无法确定所属作品或具体指代，暂不按字面硬译。'
for tag,items in {
'capsule_corp':{'カプセルコーポレーション':'日文。'},
'desire_driver':{'デザイアドライバー':'日文。'},
'straw_(stalk)':{'藁':'日语稻草用词。'},
'bikkuriman_(style)':{'ビックリマン风':'日文。'},
'charisma_guard':{'カリスマガード':'日文。'},
'motteke!_serafuku':{'もってけ！セーラーふく':'日文。'},
'novum_chaldea':{'ノウム・カルデア':'日文。'},
'dango_milk_(genshin_impact)':{'団子牛乳':'日式字形。'},
'miyamori_school_uniform':{'宫森学校制服':'该校专名为宫守，宫森为误写。','宫森校服':'学校专名误写。'},
}.items():REMOVALS.setdefault(tag,{}).update(items)
choose('''scarf_on_head|用围巾包着头；围巾裹在头上
blue_aura|蓝色气场；蓝色能量光晕
landing_net|捞鱼用抄网；捕鱼抄网
alternate_halo|不同于原设定的光环；角色光环改设
chinchilla_girl|毛丝鼠娘；栗鼠女孩
dress_over_shirt|衬衫外面套着连衣裙；连衣裙叠穿在衬衫外
parasite_dress_uniform_(darling_in_the_franxx)|驾驶员礼服制服（DARLING in the FRANXX）；Parasite礼服制服
waistband|衣物腰头；裤腰边带
hooded_jumpsuit|带帽连体服；连帽连身服
kaine_(nier)_(cosplay)|凯妮角色扮演（尼尔）；凯妮cosplay
arms_on_head|双臂搭在头上；两条手臂放在头顶
necklace_between_breasts|项链垂在乳房之间；乳间垂着的项链
sailing|驾驶帆船航行；扬帆行船
sea_serpent|幻想海蛇怪；海中巨蛇
stomach_jewel|腹部镶着宝石；肚子上的宝石
bloomers_around_one_leg|灯笼裤褪下只挂在一条腿上；只剩单腿挂着的灯笼裤
shirt_aside|衬衫被拨向一侧；把衬衫撩到旁边
arm_on_own_leg|一条手臂搭在自己的腿上
fur_hood|毛皮做的兜帽；皮草帽兜
holding_finger|握住手指；手指被握住
monster_(monster_farm)|怪物农场中的怪兽；Monster Farm怪兽
dog_on_head|头上趴着狗；小狗在头顶
dragon_radar|龙珠雷达（龙珠）；寻找龙珠的雷达
heart_ring_top|带心形环扣的上衣；心环连接上衣
humagear_headphones|Humagear耳部装置；修玛吉亚耳机（假面骑士01）
implied_penetration|暗示插入行为
man_face|角色呈现男子气的脸；刚毅男性化脸孔
planet_diving_suit_(7th)_(stellar_blade)|第七代行星空降服（剑星）；剑星伊芙初始空降服
red_prison_magic_school_uniform|红狱魔法学园制服（素晴）；红魔之里魔法学校校服
secret_stone|秘石（塞尔达王国之泪）；王国之泪秘石
wing_clan_(breath_of_fire)|翼族（Breath of Fire）；翼族（龙战士）
blackletter|哥特式拉丁字体；哥特体字母
bois_de_justice|藤井莲的断头台圣遗物；Bois de Justice
character_balloon|角色造型气球；做成角色模样的气球
matching_shanghai|上海人偶与爱丽丝造型呼应；上海人偶配合爱丽丝改装
pimp|皮条客；拉皮条者
core_drill|西蒙的核心钻头（天元突破）；核心钻头吊坠
disembodied_tongue|脱离身体的舌头；离体舌头
nemes|古埃及法老条纹头巾；奈姆斯头巾''')
for tag in ('garderobe_uniform','edging_underwear','hand_to_hand'):
    OVERRIDES[tag]=[]
    KEEP_REASONS[tag]='精确Wiki无定义且没有active别名；不按字面新增可能错误的物品/作品或动作含义，保留原值及其限制。'
for tag,items in {
'parasite_dress_uniform_(darling_in_the_franxx)':{'寄生兽制服（DARLING in the FRANXX）':'Parasite是该作驾驶员称呼，不是另一个作品寄生兽。','寄生兽制服':'把驾驶员称谓错成寄生兽作品名。'},
'kaine_(nier)_(cosplay)':{'凯恩（NieR）cosplay':'尼尔角色Kainé的中文名为凯妮，不是凯恩。','凯恩cosplay':'角色名误译。'},
'partially_buried':{'砂埋め':'日文。','砂风吕':'日语沙浴名称，范围不同于部分被埋。'},
'takemoto_izumi_(style)':{'野生の竹本泉':'日文混写。'},
'kessoku_band_logo':{'结束バンドlogo':'日文混写。'},
'sea_serpent':{'シーサーペント':'日文。'},
'magnetism':{'磁気':'日式字形。'},
'paperwork':{'事務処理':'日式字形。','文書業務':'日式字形。'},
'seal_script':{'篆書体':'日文混写。'},
}.items():REMOVALS.setdefault(tag,{}).update(items)
choose('''blacked_(phrase)|BLACKED字样；写着BLACKED的文字
eridian|Eridian（挽救计划）；挽救计划中的Eridian族
top_of_moe_2015|TOP OF MOE 2015插画赛；TOP OF MOE 2015
twilight_(e.g.o)|薄暝E.G.O；Twilight装备（月计划）
aurora_flower_(love_live!)|Aurora Flower（莲之空）；Aurora Flower服装
cheri_berry|樱子果（宝可梦）；樱子果
ciao_churu|CIAO Churu猫条；CIAO啾噜猫条
datehyogo|伊达兵库髻；立兵库发髻
emiya_family_(fate)|卫宫一家（Fate）；卫宫家族
family_guy_death_pose_(meme)|恶搞之家倒地姿势；彼得格里芬死亡姿势梗
flandre_day|芙兰朵露日；七月四日芙兰日
gaia_memory|盖亚记忆体；假面骑士W记忆体
holy_ring|神圣环（数码宝贝）；数码兽神圣环
quinzhee|挖空雪堆做的临时雪屋；雪堆掏空式庇护所
paper_cutout|纸质剪片；剪纸造型
pretty_waitress_(idolmaster)|Pretty Waitress服装（偶像大师）；偶像大师漂亮女服务员装
script|剧本；台本
tall_hat|高帽子；高筒帽
weapon_background|武器组成的背景；背景中的武器图案
you_look_lonely_(meme)|你看起来很孤独梗；银翼杀手2049全息广告场景梗
applying_gag|正在戴上口塞；把堵嘴具戴好
aqua_feathers|水蓝色羽毛；水色羽毛
blue_visor_cap|蓝色空顶遮阳帽；蓝色遮阳帽檐帽
can't_show_this_(meme)|旋风管家自主规制君；这个不能播遮挡梗
head_on_another's_stomach|头枕着对方肚子；自己的腹部被别人枕着
linea_semilunaris|腹直肌半月线；腹肌两侧的纵向曲线
shorts_lift|短裤被向上提起；把短裤往上撩
akiha_school_uniform|朱叶女子高校校服；朱叶女子高中制服
flower_facial_mark|脸上的花朵印记；花形面部标记
heartslabyul_dorm_uniform|Heartslabyul寮服；红心寮制服（扭曲仙境）
implied_netorare|暗示被戴绿帽；暗示NTR情节
see-through_bridal_gauntlets|半透明新娘护臂；透视新娘臂套
bikini_bottom_around_leg|比基尼下装褪到腿上；腿上挂着比基尼泳裤
compass_(instrument)|画圆用圆规；绘图圆规
hood_basket|用兜帽装东西；兜帽当篮子
lat_model_(mikumikudance)|Lat式MMD模型；Lat式模型
locked_slide|手枪套筒锁在后方；手枪空仓挂机
person_on_shoulder|有人在肩上；肩上托着人
pure_white_memories_(idolmaster)|Pure White Memories（偶像大师）；纯白回忆服装（偶像大师）
purple_nightgown|紫色睡裙；紫色长睡裙
retronia_(fate)|Retrōnia盾（Fate）；勇者伊丽莎白的盾牌
unworn_sarong|未穿在身上的沙笼；脱下的纱笼
vertical-striped_leotard|竖条纹连体紧身衣；竖条纹体操紧身服
weapon_on_floor|地板上放着武器；地上的武器
a_certain_high_school_gym_uniform|某高中体操服（魔法禁书目录）；上条当麻学校运动服
fishing_lure|拟饵；路亚假饵
florida_bikini|Florida酱比基尼；Florida Bikini绘画挑战泳装
kimi_to_boku_no_mirai|你和我的未来（碧蓝幻想）；碧蓝幻想角色歌偶像服
looking_at_bulge|盯着衣下裆部隆起；看向裆部鼓包
pantyshot_through_reflection|通过倒影看见内裤；反射中的内裤走光
aqua_tank_top|水蓝色无袖背心；水色坦克背心
condom_on_head|头上戴着避孕套
hand_on_another's_foot|手放在对方脚上；自己的脚上放着别人的手
male_swimwear_pull|拉扯男式泳装；男性泳裤被拉扯
moorish_idol|镰鱼；角镰鱼
segment_display|分段式显示器；分段数码显示屏
stare_down|相互瞪视；对峙中盯着对方
udder|动物的乳房；兽类乳房
unworn_cloak|没有披着的斗篷；取下来的斗篷
clover_brooch|车轴草形胸针；三叶草造型胸针
diamond_in_eye|眼睛中的菱形；瞳中钻石形图案
expedition_uniform|王冠雪原探险队制服；宝可梦剑盾探险制服
shunryuu_kokubyou_senki|瞬哄黑猫战姬；夜一雷兽战形黑猫战姬
guilty_challenge_(meme)|GUILTY绘画挑战；Guilty舞蹈开场姿势梗
bit_(gundam)|Bit遥控兵器（高达）；高达Bit浮游兵器
hug_and_suck|抱着对方腰腿进行口交
standing_leg_lock|用腿环住站立的对方；站姿腿部环锁
channel_(caststation)_(style)|CASTSTATION画风；仿CASTSTATION动画风格
futou|幞头；带双侧翅的幞头帽
shichiten_shichitou|七天七刀（魔法禁书目录）；神裂火织的七天七刀''')
DEFERRED['mighty_sailor']='原站Wiki为空且模型空译，无旧中文别名；不能确定是作品角色、服装或梗。'
for tag,items in {
'auction':{'奴隷市場':'日文奴隶市场，不等于所有拍卖活动。'},
'lotus_root':{'蓮根':'日语莲藕用词。'},
}.items():REMOVALS.setdefault(tag,{}).update(items)
choose('''top_of_moe_2018|TOP OF MOE 2018插画赛；TOP OF MOE 2018
nyan_clan_of_gensokyo_(touhou)|幻想乡喵族（东方）；东方猫系角色三人以上群像
chanel|香奈儿；CHANEL
ludvico_private_girls'_academy_school_uniform|私立鲁多维克女子学院校服
takemoto_izumi_(style)|竹本泉画风''')
