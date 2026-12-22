# Toolbox 词库续译记录（2026-11-28）

处理 1000 词：更新 742，保留 253，暂缓 5。
新增 979 个别名，删除 241 个明确错误或语言问题别名；逐项理由见 removal_review.json。
DeepSeek Flash 初译 40 次，25 词/次；999 个返回项，character_print 漏项由本地编纂。整批模型复核 0 次。
实际用量：{'input_other': 18001, 'input_cached': 4992, 'output': 23696}。原站定义读取 45 项，英文原文见 wiki-*.json。

重点取舍：v_over_eye 保留手势语义；reverse_outfit 为遮盖部位反转；people 为背景人物；two-sided_jacket 为内外异色/异纹；cropped_shoulders 为肩颈以下省略留白；upturned_eyes 为向上瞟而非翻白眼；lowleg 为低腿口；sleeves_pushed_up 为撸袖。

原始回复有重复引号和漏项两处异常，恢复记录见 response_recovery*.json，没有为成功项重新计费。

保存经现有审核服务及 revision 校验分两批应用，scope_tags 限定本轮。冷读逐项对照全部 1000 词；此前 2790 条本地维护和四份原始词库散列保持不变。

暂缓：
- oppai_loli：本轮不新增；保留现有词条，未对旧别名作语义验收。
- kodomo_doushi：本轮保留现有记录，不新增，也不宣称旧别名已验收。
- fur：原站标记为歧义标签且要求不用；不新增通用毛皮别名。
- mating_press：本轮不新增，保留现有记录待后续专门审核。
- grinding：原站标记为歧义 tag；本轮不增改，待分流到明确行为词条。

逐词查看初译差异，集中修订疑点；保留的旧别名并非全部经过单独语义验收。费用未换算，usage 为实际记录 token。

before.json 为写入前 local_overrides 完整快照；恢复时必须对照 application-1/2 仅撤回本批差异，保护后续编辑。审核断点的 before-* 与原始模型回复均已保留。

剩余候选 12798；下一词 speaker。
