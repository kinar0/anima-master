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
choose('''gawr_gura_(cosplay)|噶呜·古拉cosplay；扮成噶呜古拉
grey_shrug|灰色短罩衫；灰色短款披肩上衣
henohenomoheji|平假名拼成的涂鸦脸；へのへのもへじ脸
holding_behind_neck|把物品拿在颈后；在自己脖子后方持物
licking_leg|舔腿；腿被舔
melon_slice|切片甜瓜；甜瓜切片
no_neckwear|没戴原本的领饰；摘掉惯常的领带或领结
orange_buruma|橙色布鲁马运动短裤；橙色日式体操短裤
pink_bonnet|粉色包头软帽；粉色系带软帽
slimification|史莱姆化；变成史莱姆
star!!_(idolmaster)|Star!!（偶像大师歌曲）；偶像大师灰姑娘女孩片头曲Star!!
star_of_lakshmi|拉克希米之星；双正方形叠成的八角星
white_unitard|白色连体紧身衣；白色全身紧身连体服
black_cross_tie|黑色交叉领带；黑色交叉式领结
cat_o-ring|猫形O环；猫咪形状的连接环
dragoon|龙骑兵
fire_elemental|火元素生物；火元素精灵
gold_cloth|黄金圣衣
in_pocket|在口袋里面；放在口袋里
innovators_(gundam_00)|变革者（高达00）；Innovators（高达00）
kirameki_high_school_uniform|Kirameki高中校服（心跳回忆）；心跳回忆光辉高中校服
ring_(identity)_(project_moon)|环指人格（Project Moon）；环指辛迪加人格
shouting_with_hands|用手拢住嘴喊话；手放在嘴边大声呼喊
urn|瓮；瓮形容器
blue_unitard|蓝色连体紧身衣；蓝色全身紧身连体服
grabbing_own_pectoral|抓住自己的胸肌；用手抓自己的胸大肌
griddle|平面煎板；铁板烤盘
on_mecha|在机甲上；位于机甲身上
raptor|驰龙类恐龙；驰龙科恐龙
removing_coat|正在脱外套；把大衣脱下来
shroud_(sailing)|桅杆侧支索；帆船支桅索
snake_hood|蛇形兜帽；蛇头形头罩
unworn_headband|未佩戴的发带；摘下的头带
zeknova|杰库诺瓦现象（高达）；Zeknova现象
zoomer_slang|Z世代俚语；Z世代网络用语
agemasen!_(meme)|不给你梗（赛马娘）；才不给你呢（赛马娘梗）
areadbhar_(fire_emblem)|阿莱德巴尔（火焰纹章）；Areadbhar英雄遗产枪
cinq_association_east_uniform|五协会东部制服；Cinq协会东部制服
dropkick|双脚飞踢；腾空双脚踢击
kriegsmarine|纳粹德国海军；德国战争海军
licking_tip|舔阴茎头；舔龟头
love_train|同向排成一列的群交；直线排列式群交
mizuki_yukikaze_(cosplay)|水城雪风cosplay；扮成水城雪风
nonstandard_furigana|非标准注音假名；特殊读法的振假名
kcco_(girls'_frontline)|KCCO特种作战司令部（少女前线）；少女前线正规军KCCO
1999|1999年份元素；画面中出现1999年
cheek-to-breast|脸颊贴着别人的胸部；胸部贴在对方脸颊上
do!_do!_do!_(love_live!)|Do! Do! Do!歌曲（Love Live!）；Do! Do! Do!演出服（莲之空）
flower_underskirt|裙摆下的花朵；裙子下面饰有花朵
great_knife|大砍刀（三角头武器）；Great Knife（寂静岭）
holding_boombox|拿着便携式音响；抱着手提音响
imminent_fingering|即将指交；手指即将伸入私处
looking_at_pussy|看着阴部；盯着女性私处看
mismatched_irises|左右虹膜大小或形状不同；虹膜不对称
napolitan|日式拿坡里意面；日式番茄酱炒意面
pressing_button|按按钮；按下按钮
quadcopter|四旋翼无人机；四轴飞行器
rabbit_ear_headwear|兔耳形头饰；带兔耳朵的帽饰
renpu_girls_school_uniform|Renpu女子学校校服
thors_military_academy_branch_campus_uniform|托尔兹军官学院分校制服；闪之轨迹第三部蓝色分校校服
trumpet_creeper|凌霄花；凌霄藤
trust_me_(durarara!!)|Trust Me片尾画面（无头骑士异闻录）；无头骑士异闻录第一首ED构图
anakt_arts_high_school_uniform_(fading_youth)|Anakt艺术高中校服（Fading Youth）；Fading Youth版Anakt艺高校服
british_army|英国陆军
button_up_skirt|纽扣式半身裙；纽扣开合的裙子
green_shrug|绿色短罩衫；绿色短款披肩上衣
ijimeka_(meme)|这是霸凌吗梗（属性同好会）；船堀害羞脸梗
intangible|可穿透实体的虚体；不与实体物质相碰触
mugen_gakuen_school_uniform|无限学园校服（美少女战士）；美少女战士无限学园制服
nail_ornament|指甲上的装饰物；美甲饰件
senpai_kinshi!_(love_live!)|禁止叫前辈泳装（Love Live!）；Love Live第十集比基尼造型
takuan|泽庵腌萝卜；日式腌萝卜
female_on_futa|女性在上位与扶她性交
legbinder|束腿套；双腿拘束套
noble_academy_school_uniform|Noble学园校服（公主光之美少女）；贵族学园校服（Go!Princess光之美少女）''')
DEFERRED.update({t:'初译为空且原站无精确有效定义，暂不据字面补造含义；待核实。' for t in ['mitsuyubi','mdd_threesome','vistamp']})
KEEP_REASONS.update({
 'may':'初译为空，已有5月保留；月份义明确，不把专名May混入。',
 'anal_prolapse':'初译为空，保留既有脱肛。',
 'jojifuku':'初译为空，保留旧服装名；不额外增加与儿童性化相关的表达。',
 'golden_spiral':'已有黄金螺旋可用，空提案不引入变化。',
 'non-pubic_inmon':'无新提案，保留旧数据；没有据泛称推定身体部位的新别名。',
})
REMOVALS.update({
 'nonstandard_furigana':{'熟字訓':'原站定义为创造性非标准读音义训；熟字训是另一种读法概念，不能用作本词等价别名。'},
 'protractor':{'分度器':'旧值为日文写法，中文常用器具名为量角器；仅移除此项而保留经审核的中文说法。'},
})
choose('''nozomi_(blue_archive)_(cosplay)|望cosplay（蔚蓝档案）；扮成蔚蓝档案的望
palette_suit|Palette Suit服装
red_poncho|红色雨披式罩衣；红色庞丘
spoken_sound_effect|对话气泡里的拟声词；气泡框中的音效字
strawberry_syrup|草莓糖浆
tomato_(sword)|Tomato武士刀（古石比兽）；古石比兽的紫晶刀Tomato
breast_sucking_through_clothes|隔着衣物吸吮乳房；乳房隔着衣服被吸吮
double_gyaru_v|双手辣妹V字手势；两只手做辣妹耶姿势
eating_flower|吃花；吃花朵
hands_on_own_crotch|双手放在自己的裆部；自己裆部放着双手
holding_bamboo_steamer|拿着竹蒸笼；端着竹蒸笼
karuta_(card_game)|歌牌；歌留多
kino_makoto's_school_uniform|木野真琴的校服；木野真琴转学前制服
kissing_back|亲吻别人的背部；后背被亲吻
layered_sideboob|侧乳露出外层但仍有内衣物遮盖；隔着内层衣物的侧乳
licking_another's_lips|舔着对方的嘴唇；嘴唇被别人舔
not_present|缺席角色在角落以头像出现；合照缺席者头像
silver_bodysuit|银色连体紧身衣
half-jacket|只有左半或右半的夹克；单侧半边夹克
flare|照明弹；信号照明棒；热焰弹
haori_on_shoulders|把羽织披在肩上；肩披羽织
kinky_hair|细密紧卷的头发；紧密螺旋卷发
misplaced_genitals|性器官或乳房与其他部位置换；错位的生殖器官
modakawa_dress|Modakawa镂空露背链条连衣裙；Modakawa爆款连衣裙
mystic_eyes_of_enchantment|魅惑之魔眼（型月）；魅惑魔眼（Type-Moon）
oda_eiichirou_(style)|尾田荣一郎画风；尾田荣一郎风格
pactio|Pactio契约卡（魔法老师）；魔法老师契约卡形态
snake_head_tail|尾巴末端长着蛇头；蛇头状尾巴尖
tickling_nipples|轻挠乳头；乳头被挠痒
clamp_(circle)_(style)|CLAMP画风；CLAMP风格
diverdiva|DiverDiva组合（Love Live!）
fur-trimmed_tube_top|毛皮镶边抹胸上衣；毛皮滚边筒式上衣
furry_and_humanization|兽人形象与人类化形象同框
glass_ceiling|玻璃天花板
golem_(d.gray-man)|驱魔少年通信魔偶；Golem飞行魔偶（驱魔少年）
kinoko_no_yama|蘑菇山巧克力饼干；Kinoko no Yama零食
mutsuki_face_(azur_lane)|睦月脸表情（碧蓝航线）；碧蓝航线睦月Q版表情
no_tattoo|没有原本的纹身；去掉惯有纹身
outseal|Outseal长枪（苍翼默示录）；枣麻衣的Outseal枪
racing_colors|赛马骑师服；胜负服
sliced|被切开的；切片状态
takenoko_no_sato|竹笋之里巧克力饼干；Takenoko no Sato零食
aymr_(fire_emblem)|艾姆鲁（火焰纹章）；Aymr斧（火焰纹章）
bound_feet|双脚被绑在一起；两只脚绑在一块
frenulum_piercing|阴茎系带穿孔；阴茎系带环
grey_mittens|灰色连指手套
holding_gag|拿着口塞；手持堵嘴用具
lahti-saloranta_m/26|拉赫蒂-萨洛兰塔M/26轻机枪；M/26轻机枪
lap_pov|从角色大腿位置仰看的视角；膝枕视角
number_four_(asl)|美式手语数字四；ASL数字4手势
rathalos_(armor)|雄火龙防具；雄火龙套装
red_cross_tie|红色交叉领带；红色交叉式领结
remnant_cube_(wuthering_waves)|鸣潮残响方块；Remnant Cube角色方块（鸣潮）
sex_doll|性爱娃娃；性爱玩偶
steel_type_theme_(pokemon)|钢属性主题（宝可梦）；钢系主题设计（宝可梦）
tail_around_another's_arm|尾巴缠住别人的手臂；手臂被对方尾巴缠住
underwear_around_one_leg|内衣裤挂在一条腿上；一条腿上套着脱下的内衣裤
wet_and_messy|身上沾满湿黏物质；被黏糊物弄得湿漉漉
alternate_eyewear|不同于原设定的眼镜；角色改戴别的眼镜
cathead|只有头部的猫形生物；无身体的猫头
cherub|基路伯天使；胖娃娃小天使
holding_own_ankles|抓住自己的双脚脚踝；双手握着自己的脚踝
incoming_letter|把信递给观者；向镜头前的人递信
king_saw|King Saw巨剑（黑岩射手）；黑金锯的King Saw大剑''')
DEFERRED['carrier']='英文多义，原站无精确定义，不能据孤立tag确定为航母；暂缓空旧译，不采纳猜测。'
DEFERRED['healing_animal']='专名初译为空，精确出处尚未核对，暂缓。'
REMOVALS.update({
 'qinghua_(porcelain)':{'有田焼':'有田烧是产地陶瓷类别，非青花瓷的同义词。','肥前焼':'肥前烧是地域陶瓷类别，范围不同于青花瓷。'},
 'takenoko_no_sato':{'蘑古力':'Takenoko no Sato为竹笋形巧克力饼干，不能与蘑菇形商品名混同。'},
 'lahti-saloranta_m/26':{'RABBIT-26式機関銃':'RABBIT是对武器名称的不正确替换，不是Lahti-Saloranta M/26的有效型号或别名。'},
})
KEEP_REASONS['palette_suit']='精确Wiki只有制服索引，保留专有名Palette Suit并译出服装类别；不将palette字面译成调色板西装。'
choose('''leaning_against_vehicle|倚靠着车辆；身体靠在车上
slipping_on_banana_peel|踩香蕉皮滑倒；被香蕉皮滑倒
type_89_i-gou|八九式中型坦克；八九式伊号坦克
ai_scream!_(love_live!)|爱♡Scream歌曲（Love Live!）；Ai Scream!歌曲（Love Live!）
aqua_bodysuit|水蓝色连体紧身衣；浅水色紧身连体服
eyewear_switch|和别人交换眼镜戴；试戴在场另一人的眼镜
hare_hare_yukai|晴天好心情歌曲；凉宫春日的忧郁晴天好心情舞
heart_attack|心脏病发作
lace-trimmed_shorts|蕾丝边短裤；蕾丝花边短裤
lariat_(necklace)|套索式项链；Lariat长链项链
ribbon-trimmed_vest|丝带镶边马甲；缎带滚边背心
scene_cut|Scene风格层次发型；Scene蓬松斜刘海发型
shikairo_days_dance_(meme)|鹿色Days舞蹈梗；鹿乃子舞蹈梗
somersault|翻跟头；空翻
sprue|模型零件板框；塑料模型流道框架
yoshi_and_toad_kissing_(meme)|耀西与奇诺比奥接吻梗
z-move_trainer_pose|训练家发动Z招式的姿势；宝可梦Z招式训练家动作
bad_face|脸部比例绘制错误；面部结构画崩
deviruchi_hat|小恶魔帽（仙境传说）；Deviruchi造型帽
drop_trap|落罩式捕捉陷阱；支棍落罩陷阱
f6_(osomatsu-san)|F6组合（阿松）；阿松F6美型形态
hand_eye|手上长有眼睛；手掌上的眼睛
little_lyrical|Little Lyrical组合（公主连结）；小小甜心组合
mega_milk|Mega Milk表情梗
no_brand_girls|No brand girls歌曲（Love Live!）；Love Live插曲No brand girls
shortcake|日式奶油海绵蛋糕；奶油夹层蛋糕
string_of_pearls|一串珍珠；串起来的珍珠
ueda_masashi_(style)|植田正志画风；Ueda Masashi风格
arawi_keiichi_(style)|新井圭一画风；日常作者新井圭一风格
biscuit_(bread)|美式比司吉面包；美式松软烤饼
elephant_tail|大象尾巴；象尾
flower_pin|花形饰针；花朵别针
impossible_vest|不合物理地紧贴乳房下缘的马甲；紧贴胸部轮廓的反重力背心
imminent_punch|拳头即将击中；将要挨拳
pretzel_pose|双腿越过头顶的折叠姿势；睡眠瑜伽式折叠姿势
reverse_penetration|异物从体内穿出孔口；由内向外穿出的插入物
teeth_print|牙齿图案；牙齿印花
vertical-striped_bodysuit|竖条纹连体紧身衣
yebisu|惠比寿啤酒；Yebisu啤酒
cyber_sigilism|赛博符印风格；Cyber Sigilism图形风格
dribbling_(basketball)|篮球运球；拍运篮球
ear_fondling|抚摸耳朵；耳朵被摸
graphia_academy_school_uniform|绘世学院校服；Graphia学院制服（崩坏星穹铁道）
himedanshi|姬男子；喜欢百合作品的男性
koukei_(idolmaster)|光景歌曲（学园偶像大师）；篠泽广歌曲光景
nissan_skyline_r34|日产Skyline R34；日产天际线R34
offering_collar|把项圈递给对方；向观者递出项圈
private_misaki_high_school_uniform|私立三咲高中校服；三咲高等学校制服（魔法使之夜）
recreational_vehicle|房车；旅居车
ryouran!_victory_road_(love_live!)|缭乱Victory Road歌曲（虹咲）；缭乱Victory Road特攻服
scary_sex|伴随伤害威胁的性行为
simple_fish|简笔画鱼；简化的鱼形
single_eyebrow|只有一侧眉毛；仅画出一条眉毛
slime_hair|黏液状头发；史莱姆质地的头发
1998|1998年份元素；画面中出现1998年
animal_cutout|衣服上的动物形镂空；动物轮廓挖空服饰
antler_ribbon|鹿角上的丝带；鹿角缎带装饰
crystal_star_(sailor_moon)|水晶星变身胸针（美少女战士）；Crystal Star胸针（美少女战士）''')
OVERRIDES['remnant_cube_(wuthering_waves)']=['Remnant Cube角色方块（鸣潮）','鸣潮周年AI角色方块']
DEFERRED['structure']='孤立英文范围过泛、初译为空、原站无精确定义；暂缓，避免机械译作任意建筑结构。'
DEFERRED['incoming_headpat']='初译未明确向观者还是向画中他人的方向；精确Wiki缺失，暂缓等待有效别名或文字定义。'
REMOVALS['biscuit_(bread)']={'饼干':'原站明确为美式松软无糖快速面包，区别于cookie，饼干会误指另一类食品。'}
KEEP_REASONS['mega_milk']='按原站确认为梗名称，保留Mega Milk专名，不把它译成普通大份牛奶；不扩展来源剧情描述。'
choose('''love_wing_bell|Love wing bell歌曲（Love Live!）；Love wing bell婚纱演出造型
nakayama_tooru_(style)|中山彻画风；中山徹风格
prelati's_spellbook|普勒拉蒂的螺湮城教本；Prelati魔导书（Fate）
blue_negligee|蓝色女式轻薄睡衣；蓝色轻薄睡裙
body_control|意识清醒但身体受操控；身体不受自身意志控制
floodlights|泛光灯；泛光照明灯
green_mittens|绿色连指手套
laddered_thighhighs|抽丝的过膝长袜；过膝袜脱丝
meat_day|肉之日谐音纪念；肉日（日本日期梗）
omnic|智械（守望先锋）；守望先锋智能机器人
winged_hair_tie|带翅膀的发绳；羽翼装饰发圈
alternate_uniform|不同于原设定的制服；角色制服改设
american_flag_neckwear|美国国旗图案颈饰；星条旗领饰
anal_cross-section|肛门剖面图；肛部截面
extended_range_bass_guitar|多于四弦的贝斯；扩展音域贝斯
gangsta_hold|横着持枪；侧转枪身握枪
keikyoku_no_machi_wa_doko_e_(project_sekai)|荆棘之路将通向何方活动（世界计划）；Mizu5活动（Project Sekai）
patting_back|轻拍背部；后背被轻拍
pile_of_money|成堆的钱；一堆钞票
porcelain|瓷器
purple_turban|紫色缠头巾；紫色包头巾
sex_battle|性行为对战；性技格斗
sky_mirage|Sky Mirage变身道具（光之美少女）；广阔天空光之美少女变身棒
untying_hair|解开扎着的头发；把束起的头发放下来
white_buruma|白色布鲁马运动短裤；白色日式体操短裤
wide_mouth|横向宽阔的嘴；嘴部宽大
blind_obsession_(e.g.o)|盲目E.G.O；Blind Obsession装备（Project Moon）
broken_leg|腿骨折；骨折的腿
denki_anma|抓脚磨裆式电气按摩招式；电气按摩摔跤招式
ice_pick|碎冰锥；冰锥工具
jackal|胡狼
keikenchi_(style)|经验值画风；Keikenchi风格
looking_through_window|透过窗户看；隔着窗户张望
penis_in_unworn_legwear|阴茎伸进未穿着的腿部服饰
saigyouji_yuyuko_(cosplay)|西行寺幽幽子cosplay；扮成西行寺幽幽子
sea_cucumber|海参
shackle_piercing|卸扣形穿孔饰物；U形闭合金属穿刺饰物
shocker_(kamen_rider)|修卡组织（假面骑士）；Shocker（假面骑士）
sword_mastery_academy_school_uniform|Sword Mastery学院校服
umesato_middle_school_uniform|梅乡中学校服；梅乡中学制服（加速世界）
can_between_breasts|胸部之间夹着罐子；双乳间的罐装容器
close_game/offline_(project_sekai)|close game/OFFLINE活动（世界计划）；世界计划第66期活动close game/OFFLINE
energy_spear|能量长矛；能量构成的长枪
glove_nails|手套上的指甲形装饰；手套指尖假指甲
hand_in_pantyhose|手伸进连裤袜里面；连裤袜内有手
java_sparrow|文鸟；爪哇禾雀
monokini|莫诺基尼泳装；两侧大镂空的连体泳装
ribbon-trimmed_underwear|丝带镶边内衣裤；缎带滚边内衣
rock_cannon|岩石加农炮（黑岩射手）；Rock Cannon（黑岩射手）
shouryouuma|盂兰盆节精灵马；黄瓜茄子做的精灵马
snake_on_shoulder|蛇盘在肩上；肩膀上的蛇
sword-swallowing_fellatio|仰头吞剑式口交
wet_dream|春梦；性梦
accessory_tan|饰品留下的晒痕；配饰遮挡形成的晒痕
covering_one_nipple|遮住一侧乳头；只遮挡一个乳头
hairstyles_of_my_wonderful_wife|我老婆的发型绘画挑战；爱妻发型多图挑战
nipple_sleeves|乳头套环；套在乳头外面的饰环
on_piano|在钢琴上；位于钢琴顶上
partially_blind|单眼失明；一只眼睛看不见
pigeon_pose|瑜伽鸽子式；瑜伽鸽式姿势''')
for tag in ['bend','bending']:
    OVERRIDES[tag]=[]
    KEEP_REASONS[tag]='原站标为歧义词，可能为俯身、前倾、伸展或柔韧动作；拒绝仅凭英文统一映射成弯腰，保留空旧数据。'
    DEFERRED[tag]='原站明确歧义，需具体动作证据或独立标签，不猜定为弯腰；本轮提案暂缓。'
DEFERRED['hanging_on']='原站无精确定义，悬挂与抓住不放可能指不同主客体关系，暂缓而不将动作硬译成物体悬挂。'
DEFERRED['homeworld_gem_uniform']='未有精确Wiki，保留专名待核；不猜造中文名称。'
KEEP_REASONS['ninjutsu_research_club_(blue_archive)']='初译为空；忍术研究部和繁体旧名均保留，既有说法已明确限定社团。'
REMOVALS.update({'speed_limit_sign':{'最高速度':'原英文为限速标志物，最高速度是数值或属性，缺少标志物限定。'}})
choose('''s.m.s.|S.M.S.佣兵组织（超时空要塞）；超时空要塞战略军事服务公司
st._hilde_academy_of_magic_uniform|圣希尔德魔法学院制服；St. Hilde魔法学校校服（奈叶）
ultra_beam|奥特光线技；奥特曼光线必杀技
bloom_festival_(project_sekai)|Bloom Festival卡池（世界计划）；世界计划绽放祭限定卡
card_holster|卡牌收纳套；卡片携带套
foot_blush|脚部泛红；双脚发红
forced_title_drop|生硬说出作品标题；强行点题台词
fur-trimmed_panties|毛皮镶边内裤；带毛皮滚边的内裤
inverse_spirit_(date_a_live)|反转精灵（约会大作战）；约战反转精灵形态
kantoku_(style)|Kantoku画风；监督画师风格
keisanchuu_new_costume|22/7计算中新服装；计算中节目新衣装
kissing_foot|亲吻脚部；脚被亲吻
print_bridal_gauntlets|印花新娘露指长手套；带图案的婚纱护臂
rebecca_sugar_(style)|Rebecca Sugar画风；丽贝卡舒格风格
sword_hilt|剑柄
em_wave_change_(mega_man)|电波变换（洛克人）；流星洛克人电波融合变身
green_slingshot_swimsuit|绿色弹弓泳装；绿色弹弓式泳衣
highleg_buruma|高开口布鲁马运动短裤；高叉日式体操短裤
hoshino_ruby_dance|星野露比舞蹈梗；我推的孩子二期露比循环舞蹈
open_leotard|敞开的体操连体衣；打开前襟的芭蕾紧身衣
punched|被拳头打中；挨了一拳
top_of_moe_2017|TOP OF MOE 2017插画比赛；电击萌王2017插画竞赛
unworn_armband|未佩戴的臂章；摘下来的袖章
v_buckle|V带扣（假面骑士龙骑）；龙骑V Buckle变身腰带
white_polka_dots|白色波点；白色圆点花纹
adjusting_shorts|整理自己的短裤；把短裤调整好
full-body_blush|全身泛红；浑身发红
heart_cheeks|脸颊上的心形标记；心形腮红
lantern_(e.g.o)|提灯E.G.O；Lantern装备（Project Moon）
other_with_other|Other类别角色间的恋爱或性互动
staccato_2011|Staccato 2011手枪
unworn_butt_plug|未佩戴的肛塞；取下的肛塞
unworn_male_underwear|未穿在身上的男式内裤；脱下的男士内裤
woe_plague_be_upon_ye_(meme)|阿姆向观者扔老鼠梗；Woe plague be upon ye表情梗
buttercup_redraw_challenge_(meme)|毛毛起床乱发重绘挑战；飞天小女警毛毛截图重绘
death_flag|死亡伏笔；立死亡旗
dragon_dildo|龙形假阳具
eat_me|写着或暗示吃掉我；角色表示想被吃掉
extended_upskirt|裙底视角延伸至上腹或胸背；大范围裙底仰视
four_eyes|四只眼睛；四眼生物
grey_gem|灰色宝石；灰宝石
holding_ribbon_baton|拿着艺术体操彩带棒；手持彩带杆
implied_cheating_(relationship)|暗示感情出轨；暗示伴侣不忠
kinniku_buster|金肉爆破摔；Muscle Buster摔跤招式
layered_swimsuit|两件泳装叠穿；叠穿泳衣
llama|美洲驼；大羊驼
possessive|占有欲强；表现出占有欲
seishou_middle_school_uniform|圣祥大学附属中学校服；圣祥附中制服（奈叶）
sheaf|一捆谷物禾秆；麦捆
unusual_insertion|非食品非性玩具物体插入体内
alternate_tail|不同于原设定的尾巴；角色尾巴改设
broken_handcuffs|损坏的手铐；断掉的手铐
chase!_(love_live!)|CHASE!歌曲（Love Live!）；优木雪菜歌曲CHASE!
fen_cichlid_girls_academy_school_uniform|Fen Cichlid女子学院制服
holding_shawl|拿着披肩；手持披肩
jacket_around_neck|外套绕在脖子上；脖子上围着外套
licking_another's_finger|舔着别人的手指；手指被对方舔
mold_camelot|Mold Camelot盾牌（Fate）；玛修灵基外骨骼盾牌Mold Camelot
plain_epaulettes|无流苏无徽记的肩袢；普通布条肩袢
shikairo_days|鹿色Days歌曲；鹿乃子乃子虎视眈眈片头曲
ta_girls_school_uniform|T.A女子学校校服；火野丽的T.A女校制服
top_of_moe_2016|TOP OF MOE 2016插画比赛；电击萌王2016插画竞赛
umbrella_flower|伞上的花朵装饰；伞内侧饰有花朵
angelic_angel|Angelic Angel歌曲（Love Live!）；Love Live剧场版歌曲Angelic Angel''')
DEFERRED['wrist_extended']='手腕伸展可能指解剖学伸腕姿态，原站无精确定义；不据字面译作把手腕往前伸，暂缓。'
DEFERRED['broken_skin']='原站标明歧义，应分裂纹皮肤与撕裂皮肤；本词无旧译，暂缓新提案，不能合并两种状态。'
DEFERRED['calling_card']='原站无精确定义，可能为拜帖名片或预告函，先不限定为某一用途。'
REMOVALS.update({
 'mikumikudance':{'東方MMD':'MikuMikuDance为通用软件，东方MMD是作品子类，不能等同全部MMD。'},
 'gold_one-piece_swimsuit':{'金色水着':'泛指金色泳装，缺少英文one-piece连体限定。','金水着':'日文泛称金色泳装，未限定连体款式。'},
})
KEEP_REASONS.update({
 'wrist_extended':'原站无精确定义，待进一步核实伸腕角度，不加入前伸动作误译。',
 'heart_cheeks':'按heart修饰脸颊上的图形标记，不采纳把脸颊轮廓说成心形的提案。',
 'rebecca_sugar_(style)':'英文专名与style足以确定画风类别，保留作者英语名，不额外宣称独立Wiki已验证。',
 'staccato_2011':'保留品牌型号专名，补充手枪类别；精确Wiki正文为空，不编造规格。',
 'fen_cichlid_girls_academy_school_uniform':'保留英语学校专名并译出制服类别，不把未核实音译写成正式中文校名。',
})
choose('''urn|瓮形容器；坛瓮
blind_obsession_(e.g.o)|盲目E.G.O；Blind Obsession装备
melon_slice|瓜类切片；切开的瓜片
shishimai|日本狮子舞；日式舞狮
mdd_threesome|一名男性与两名扶她的三人性行为
healing_animal|治愈动物（光之美少女）；Healin Good光之美少女治愈动物
almond|扁桃仁；巴旦木
plum|李子；李子果实''')
for t in ['mdd_threesome','healing_animal']:
    DEFERRED.pop(t,None)
    KEEP_REASONS[t]='按本批wiki-5.json原站精确定义补足空译，采用含类别限定的中文，不泛化到普通名词。'
REMOVALS['plum']={'梅':'原站定义为plum李子，梅会指另一种梅子果实，不能不加限定混入。'}
choose('''mitsuyubi|三指礼；正坐三指触地行礼
incoming_headpat|向观者摸头；伸手摸镜头前的人头顶
furry_and_humanization|拟人形态与人类化形态同框；同一角色的类人形态和人类形态同框
imminent_punch|将要出拳打别人；即将被另一角色拳击
1999|1999年；1999年份元素
1998|1998年；1998年份元素''')
for t in ['mitsuyubi','incoming_headpat']:
    DEFERRED.pop(t,None)
    KEEP_REASONS[t]='原站active别名关系及wiki-7.json目标定义已核对，保留本地canonical，不迁移tag；按具体动作和观者方向补中文。'
KEEP_REASONS['furry_and_humanization']='active别名指向humanoid_and_humanization，其定义也包括机器人等类人形象；不限定只能是兽人，保留人类化对应同一角色的关系。'
for t in ['mdd_threesome','healing_animal']:
    KEEP_REASONS[t]='按本批wiki-6.json原站精确定义补足空译，采用含类别限定的中文，不泛化到普通名词。'
REMOVALS.pop('protractor',None)
KEEP_REASONS['protractor']='新增中文常用量角器、角度尺；旧分度器仍保留，未因看似日文而自动删除。'
