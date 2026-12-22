"""Manually authored short meanings; no automatic alias-to-definition conversion."""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
text = '''f-22_raptor|F-22猛禽隐身战斗机。
gawr_gura_(cosplay)|装扮成虚拟主播噶呜·古拉。
geometry|画面中的几何图形、几何图案元素。
grey_shrug|灰色的短款披肩式罩衫。
henohenomoheji|用「へのへのもへじ」等平假名字形拼成的涂鸦人脸。
jewelry_box|用于收纳首饰、珠宝的小盒子。
leg_holster|佩挂在腿部的枪套。
licking_leg|用舌头舔腿部，不限定腿属于自己还是别人。
long_necktie|长度较长的领带。
m3_lee/grant|M3中型坦克，包括Lee与Grant型。
may|作为月份的五月，不指名叫May的角色。
minecart|在矿井轨道上运送矿石等物料的小车。
mustard_bottle|装芥末酱的瓶子。
nautilus_(animal)|作为海洋头足类动物的鹦鹉螺。
orange_buruma|橙色的日式布鲁马体操短裤。
pepper_(spice)|作为调味料的胡椒、胡椒粉，不指辣椒。
pink_bonnet|粉色的包头式软帽，通常在下巴处系带。
reactive_armor|受到攻击后通过反应削弱来袭弹药效果的反应装甲。
scorpion_tattoo|蝎子图案的纹身。
simulated_bukkake|脸部或身体沾有外观类似精液的食物等物质，语境可知并非精液。
star!!_(idolmaster)|《偶像大师灰姑娘女孩》动画的首支片头曲Star!!。
star_of_lakshmi|两个同心正方形相差45度叠成的拉克希米八角星符号。
two_of_diamonds|扑克牌中的方块二。
viltrumite_clothes|《无敌少侠》中维特鲁姆帝国成员常穿的服装样式。
white_unitard|白色的上身与裤腿连成一体的紧身服。
anal_prolapse|直肠组织经肛门向外脱出的状态。
bandaid_on_ass|臀部贴有创可贴。
black_cross_tie|黑色的交叉式领饰、交叉领带。
blood_on_shoulder|肩膀上有血液或血迹。
bug_bite|被昆虫叮咬或留下虫咬痕迹。
censored_violence|暴力内容的画面受到遮挡、打码等审查处理。
checkered_sweater_vest|带棋盘格纹的无袖针织背心。
fire_elemental|以火焰为主要形态或属性的元素生物。
frog_on_head|青蛙位于头上。
half-timbered|墙面露出木骨架、骨架间填充其他材料的半木构建筑样式。
high_braided_ponytail|在头部较高位置扎起、发束编成辫子的马尾。
improvised_weapon|把身边物品临时用作攻击或防卫的武器。
in_pocket|人、物或身体部位处于口袋里面。
innovators_(gundam_00)|《机动战士高达00》中由利冯兹率领的人工变革者群体。
kirameki_high_school_uniform|《心跳回忆1》中Kirameki高中的学生制服。
mandalorian|《星球大战》中的曼达洛人。
mdd_threesome|一名男性与两名扶她参与的三人性行为。
naranja_academy_(emblem)|《宝可梦 朱》中代表橘子学院的校徽。
ring_(identity)_(project_moon)|Project Moon作品中与环指组织有关的人格。
sapporo_beer|札幌啤酒品牌及其啤酒产品。
serving_cart|用于运送、摆放餐食和餐具的推车。
shameimaru_aya_(cosplay)|装扮成《东方Project》的射命丸文。
urn|通常腹部较宽、用于盛放或保存物品的瓮形容器。
wash_cloth|用于清洗脸部、身体的布巾，不指擦物品的抹布。
yamaha_trb|雅马哈TRB系列贝斯；原站也用此标签涵盖外形相近的TRBX及RBX系列。
anya_(spy_x_family)_(cosplay)|装扮成《间谍过家家》的阿尼亚。
awataguchi_family_(touken_ranbu)|《刀剑乱舞》中属于粟田口派的刀剑角色群体。
blue_unitard|蓝色的上身与裤腿连成一体的紧身服。
celestial_globe|以球体表示天球及星座位置的天球仪。
dab_(dance)|低头靠向一侧弯曲手臂、另一手臂斜向伸出的Dab舞蹈动作。
ford_mustang|福特Mustang野马系列汽车。
game_boy_advance_sp|任天堂可折叠式掌上游戏机Game Boy Advance SP。
gold_cloth_(saint_seiya)|《圣斗士星矢》中黄金圣斗士所穿的黄金圣衣。
green_screen|用于抠像或合成画面的绿色幕布、背景。
griddle|用于煎烤食物的平面金属煎板。
in_jar|人或物处于罐子内部。
innertube_with_ears|带有耳朵形装饰的游泳圈。
liella!_first_generation|《Love Live! Superstar!!》Liella!最初五名成员有意组合在一起。
not_for_sale|物品标明为非卖品、不对外出售。
on_mecha|人或物位于机甲表面、身上。
peed_self|尿液弄湿自己身体或所穿衣物的情况。
purple_male_underwear|紫色的男式内裤。
snake_hood|具有蛇或蛇头造型的兜帽、头罩。
staff_riding|像骑乘坐骑一样跨坐在法杖上。
stay_gold_clan_(umamusume)|《赛马娘》中以Stay Gold现实子嗣为原型的角色集体；需聚焦当时已登场的直属子嗣成员。
torn_umbrella|伞面等部分破裂、撕破的雨伞。
venus_(planet)|太阳系行星金星。
zeknova|《高达GQuuuuuuX》的杰库诺瓦事件及与其闪光背景相似的表现，不泛指所有新人类闪光。
zoomer_slang|Z世代常用的俚语、网络说法。
adobe_photoshop|Adobe Photoshop图像编辑软件。
agemasen!_(meme)|源于《赛马娘》特别周「不给你」场景的拒绝给予梗。
areadbhar_(fire_emblem)|《火焰纹章 风花雪月》中与布雷达德纹章相关的英雄遗产长枪Areadbhar。
battlecruiser_(eve_online)|《EVE Online》中的战列巡洋舰类别。
bonito_flakes|由鲣鱼加工制成、可刨成薄片的柴鱼、木鱼花。
bowling_pin|保龄球运动中竖立供球击倒的球瓶。
cinq_association_east_uniform|Project Moon作品中五协会东部人员及相关人格穿的制服。
cum_on_tail|尾巴上沾有精液。
dip_(dance_move)|舞蹈中一方托住搭档、使其身体后仰下沉的动作。
drinking_blood|饮用血液的动作。
duck_girl|具有鸭子特征的女孩、鸭娘。
expandable_baton|可伸缩展开、收拢的警棍。
floating_castle|悬浮在空中的城堡。
florist|从事花卉销售、花艺等工作的花商、卖花人。
gotoh_hitori_(cosplay)|装扮成《孤独摇滚！》的后藤一里。
gyaru_makeup|日本辣妹风格的妆容。
jojifuku|超过目标年龄的人穿可爱女童风服装的穿搭风格，不指儿童正常穿童装。
kcco_(girls'_frontline)|《少女前线》中作为新苏联正规军独立部队的特种作战司令部KCCO。
kriegsmarine|纳粹德国时期的德国海军。
kv-2|苏联KV-2重型坦克。
licking_tip|用舌头舔阴茎头。
love_train|多人朝同一方向排成直线进行性行为的形式，不指首尾相连的圆环。
matcha_parfait|以抹茶为主要风味的芭菲甜点。
mizuki_yukikaze_(cosplay)|装扮成《对魔忍》系列的水城雪风。
peeing_in_cup|向杯子里排尿。
photographer|进行摄影、拍照的摄影师。
sanbaka_anniversary_outfit|彩虹社Sanbaka三人组三周年的官方偶像主题纪念服装。
snake_wrapped_around_neck|蛇缠绕在脖子上。
spitting_on_another|向另一个人吐口水、唾沫。
umbilical_cord|连接胎儿与胎盘的脐带。
1999|画面写有1999或涉及1999年；不因单纯创作于该年而使用。
argyle_jacket|带菱形格纹的夹克、外套。
ash_ketchum_(cosplay)|装扮成《宝可梦》的小智。
cafe_maid_(love_live!)|《Love Live! 学园偶像祭》中的咖啡厅女仆主题套装。
cheek-to-breast|一个角色的脸颊贴压在另一个角色的胸部上。
collarbone_piercing|锁骨附近皮肤的穿孔及穿戴的钉、环等饰物。
do!_do!_do!_(love_live!)|《Love Live! 莲之空》组合Mira-Cra Park!的歌曲Do! Do! Do!及相关服装。
elbow_on_thigh|肘部搁在大腿上；标签本身未限定大腿属于谁。
excessive_armpit_hair|腋毛明显浓密、过长或形成突出的毛簇。
golden_generation_(umamusume)|《赛马娘》中的黄金世代角色群体。
golden_spiral|半径随角度按黄金比例关系增长的黄金螺旋图形。
imminent_fingering|即将发生手指插入私处的动作，尚未完成插入。
kuromi_(cosplay)|装扮成三丽鸥角色库洛米。
leaf_skirt|由树叶构成或以树叶为主体的裙子。
looking_at_pussy|视线朝向女性外阴部，不限定该部位的归属。
lotus_pedestal|莲花造型的底座、台座。
multicolored_umbrella|伞面等部分具有多种颜色的雨伞。
napolitan|用番茄酱等炒制的日式拿坡里意面。
object_in_swimsuit|泳装内夹着、塞着或藏着物品。
oversized_plant|尺寸明显超出通常大小的植物。
protractor|测量、绘制角度的量角器。
pussy_juice_on_face|脸上沾有阴道分泌液。
quadcopter|由四个旋翼提供升力的飞行器。
renpu_girls_school_uniform|Renpu女子学校的学生制服。
ribbed_gloves|表面具有罗纹、凸起条纹织纹的手套。
skull_and_crossed_swords|骷髅头与两把交叉的剑组成的图案。
snowflake_choker|带雪花造型装饰的贴颈项圈、颈饰。
thors_military_academy_branch_campus_uniform|《闪之轨迹III》中托尔兹军官学院分校学生穿的蓝色制服。
trumpet_creeper|凌霄属攀援藤本及其喇叭形花朵。
trust_me_(durarara!!)|《无头骑士异闻录》以Trust Me为曲目的片尾画面及其构图仿作。
winged_headwear|带有翅膀造型、翅翼装饰的头部饰物。
anakt_arts_high_school_uniform_(fading_youth)|Zombie Stage相关平行设定Fading Youth中的Anakt艺术高中校服，区别于Alien Stage主线制服。
blood_on_axe|斧头上有血液或血迹。
bodyguard|负责贴身保护他人的保镖、护卫。
british_army|英国陆军这一军种及其相关表现。
buffering|表示加载、缓冲过程的图标表现；原站指向loading_icon。
button_up_skirt|用一列纽扣等结构开合的半身裙。
chocolate_on_clothes|衣物上沾有巧克力。
dim_sum|广式点心等小份菜点，不泛指所有甜品。
green_shrug|绿色的短款披肩式罩衫。
huge_clitoris|尺寸异常巨大的阴蒂。
hyena|鬣狗科动物。
ijimeka_(meme)|仿照《属性同好会》船堀受到夸赞时害羞笑脸画面的梗。
long_toes|脚趾明显较长的外形。
mugen_gakuen_school_uniform|《美少女战士S》中无限学园学生穿的制服。
multicolored_scrunchie|具有多种颜色的布质蓬松发圈。
non-pubic_inmon|位于耻骨上方通常位置之外的子宫纹样或类似淫纹。
petal_on_head|头部上有花瓣。
photo_shoot|为拍摄照片而进行的摄影活动、拍摄场景。
pinstripe_pantyhose|带细线条纹的连裤袜。
rectangular_cage|整体为长方体等矩形轮廓的笼子。
red_sheet|红色的床单。
republic_of_china_flag|青天白日满地红图案的中华民国国旗。
senpai_kinshi!_(love_live!)|《Love Live! School Idol Project》动画第十集角色穿的比基尼套装。
takuan|以萝卜腌制的日式泽庵渍。
aa-12|AA-12全自动霰弹枪。
brown_bandeau|棕色的无肩带抹胸式胸衣。
favonius_sword_(genshin_impact)|《原神》中的单手剑武器西风剑。
female_on_futa|女性在与扶她的性行为中占主导、负责引导或插入，不以身体上下位置为必要条件。
ganyu_(genshin_impact)_(cosplay)|装扮成《原神》的甘雨。
irregular_border|轮廓、形状不规则的画面边框。
jack-o'-lantern_head|头部呈雕刻南瓜灯造型。
jaguar|猫科动物美洲豹，又称美洲虎。
legbinder|包紧双腿、可连同双脚一起限制活动的靴形束腿器具。
matchbox|用于装火柴的小盒子。
nanyou_academy_uniform|《一骑当千》中南阳学院的学生制服。
nipple_flick|用手指轻弹、拨动乳头。
noble_academy_school_uniform|《Go! Princess光之美少女》中Noble学园的学生制服。'''
definitions = dict(line.split('|', 1) for line in text.splitlines())
rows = json.loads((HERE / 'next_definition_rows_08.json').read_text('utf-8'))
assert set(definitions) <= {r['tag'] for r in rows}
assert len(definitions) == 172
plan = {'state': 'manually_curated', 'definitions': definitions,
        'scope': '第二批无释义词原序1—200中172项，26项已补全不覆盖，2项暂不补造',
        'method': '逐项人工编写；普通词按英文构词与已审关系，专名及多义项结合已有精确Wiki和本次定向核对。不是自动复制模型别名。',
        'evidence': ['toolbox_nodef_20261129_round2/curation.py', 'toolbox_nodef_20261129_round2/wiki-0.json', 'toolbox_nodef_20261129_round2/wiki-1.json', 'toolbox_nodef_20261129_round2/wiki-2.json', 'toolbox_nodef_20261129_round2/wiki-8.json', 'toolbox_nodef_20261129_round2/wiki-9.json'],
        'pending': {'dragoon': '原站明确歧义，不能在骑兵、游戏职业、龙主题盔甲中强选一种。', 'gold_cloth': '无精确Wiki；黄金圣衣的限定形式有证据，但未据此自动判定无限定旧tag的对应。'},
        'review_notes': {'female_on_futa': '精确Wiki表明主导关系而非纯上下位置，另建别名修复计划。', 'non-pubic_inmon': '保留非耻部限定；旧泛称另行增加限定表达。', 'buffering': '说明原站指向关系，不迁移canonical。', 'mdd_threesome': '此前已凭精确Wiki完成暂缓复核，当前审核modified，沿用证据。', 'jojifuku': '服装风格语义，明确非儿童正常穿衣，不引入性化描述。'},
        'limits': '未查询图片；普通词释义为人工语义判断，未声称每条都有原站精确Wiki。写后仅验证存储，生图参考用例另测。'}
dest = HERE / 'nodef_definition_plan_08.json'
assert not dest.exists()
dest.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(len(definitions))
