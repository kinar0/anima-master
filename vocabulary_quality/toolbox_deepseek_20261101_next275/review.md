# 续批 275 词校对记录

本轮将 DeepSeek 断点从 50 词推进到 325 词。初译实际请求仍只有英文 `tag`，复核只有 `tag` 和本轮新译文，全部请求已解析校验字段。未向模型附加旧中文资料。

逐词审查后，275 词中 89 项修改提案、165 项采纳提案、19 项保留现值、2 项暂缓。第一轮实际写入 243 个词条、480 个别名，55 个冲突别名跳过（含此前两条待处理项）。本批原本错占其他词条别名的覆盖消除后，又补齐了 4 个已审查词条的 5 个别名；只允许补充本批刚写入且仍与保存值一致的词条，或已经审查、尚无本地覆盖的词条。

本轮最终新增本地覆盖 **245 个词条，合计 485 个别名**，其中包含补齐上批被旧重复阻挡的词条。覆盖数从 370 到 615；此前 370 条逐项保持。这里的 485 是本轮新增覆盖中最终保存的全部别名数，并非全部都是词库从未出现过的新词。重复或暂缓项不能算作已修正。原配置及 3 份名词翻译断点前后 SHA-256 一致，见 `applied.json` 和 `reconciled.json`。

用户纠正了我把 `VTuber` 当作错误外语译名的判断。它是应保留的常用名称。已从原始回复恢复 `VTuber`，仅重新复核这一词条，最终实际保存为“虚拟主播、虚拟YouTuber、VTuber”。`Cosplay`、`Furry` 等也允许保留。Toolbox 批量校验已允许常用英文名称，默认名词翻译旧规则未改；英文是否常用和等义仍需审查，不能只因没有汉字而删掉。

最初格式恢复丢弃了短于本轮格式约定的单字项，并误丢弃 VTuber；原始回复始终保留。误删恢复记录见 `latin_alias_restored.json`，复核后的实际值见覆盖文件。自然名称为单字的“水、床、痣”本轮保留原值，不为了现有二字审核入口硬造词；“剑”没有采用更宽的刀剑或更窄的长剑，暂缓。

模型原始输出及复核仍可能存在词义问题，以下核对了 Danbooru 的官方 Wiki（使用官方 Safebooru 入口，主站抓取不可用），查阅资料不发送给 DeepSeek：

| 条目 | 核对依据与本轮处理 |
|---|---|
| wrist_cuffs | [官方定义](https://safebooru.donmai.us/wiki_pages/wrist_cuffs)区分独立袖口与手铐，移除镣铐译法。 |
| two_side_up / one_side_up | [双侧](https://safebooru.donmai.us/wiki_pages/two_side_up)、[单侧](https://safebooru.donmai.us/wiki_pages/one_side_up)均保留散下的头发，采用半扎表达。 |
| collar | [官方定义](https://safebooru.donmai.us/wiki_pages/collar)指独立颈部饰带，不等于衬衫领子。 |
| headband / hairband | [头带](https://safebooru.donmai.us/wiki_pages/headband)与[发箍](https://safebooru.donmai.us/wiki_pages/hairband)佩戴位置不同，分别处理。 |
| shirt / pants | [上衣](https://safebooru.donmai.us/wiki_pages/shirt)不限衬衫；[裤装](https://safebooru.donmai.us/wiki_pages/pants)保留长裤限定，未采用短裤。 |
| hand_up / arm_up | [抬手](https://safebooru.donmai.us/wiki_pages/hand_up)与[高举手臂](https://safebooru.donmai.us/wiki_pages/arm_up)区分高度限定。 |
| covered_navel | [官方定义](https://safebooru.donmai.us/wiki_pages/covered_navel)指隔着衣物仍可见的肚脐轮廓，非一般遮住肚脐。 |
| blush_stickers | [官方定义](https://safebooru.donmai.us/wiki_pages/blush_stickers)描述图形化的圆块腮红，不要求真实贴纸。 |
| nude / completely_nude | [裸体](https://safebooru.donmai.us/wiki_pages/nude)与[完全裸体](https://safebooru.donmai.us/wiki_pages/completely_nude)保留衣物范围区别。 |
| bodysuit | [官方定义](https://safebooru.donmai.us/wiki_pages/bodysuit)区分大部分身体覆盖的紧身连体衣与其他连体衣；跨词冲突导致本批暂未写入。 |
| frown | [官方定义](https://safebooru.donmai.us/wiki_pages/frown)与眉头皱起另列标签，本批暂缓。 |

本轮相关测试先后通过 31 项与 25 项（有交集，不能相加宣称不同用例总数）。覆盖英文名称解析、重复冲突、旧名词默认行为、审核与写入隔离、断点续跑及请求控制。实际保存值验证 VTuber、Cosplay 保留，wrist_cuffs 没有镣铐译法。Git 空白检查通过；未做真实登录 WebUI 或成图验收。完整词库尚未全部审完。

模型用量包含格式失败但从原始输出恢复的一次初译、续跑以及 VTuber 单条复核，共 23 次调用，响应时间合计 60.947 秒。输入未缓存 13570 tokens、缓存 1408 tokens，输出 12730 tokens；未按非实时价格估算费用。所有原始请求、回复和实际保留值均可在本目录查阅。
