# 故障排查

## 提示词格式原样保留（2026-12-11）

画师、画风和质量配置在保存、追加、示例图、普通拼接及 NAI `-r` 中作为文本块使用。删除自动反斜杠、标点裁剪/逗号重排、`artist:` → `@`、下划线换空格、空白压缩、标签拼写纠正和自动去重；`::,` 即使不符合完整数值权重模式也保留。重复项、不同权重的同名项、括号、反斜杠、内部空格和换行不由格式层修改。聊天保存不再强制补尾逗号，追加只在两个文本块之间缺少分隔符时加分隔符。NAI `-r` 由最终组装器加入一次配置画师，删除后面的模糊匹配替换/再次恢复步骤。

raw 与手工 `#` 尾缀保留其提示词格式；`Nltags` 不再改写姓名、补齐缺席姓名或按已写字段自动去重。内部仍可用规范化键作身份/服装匹配，但不会把匹配键写回用户串。角色外貌、衣柜优先级、用户删改、人数和 NAI 全局/实例归属校验继续执行；发生实际语义删除时仅处理对应片段。两阶段 LLM 任务书不改，工作流转换节点仍承担后端原有的权重转换。

旧文件中已经丢失的 `::`、空白或权重不能自动恢复，应以原始串重新保存。更新后重载插件用于新请求。本地回归核对保存、追加、最终组装、实例解析和转换前工作流输入，不提交收费生图。


> **2026-10-30 辅助校验补充：** 构图分析/位置理由缺失、实例原文引用跨多个画格标题，以及外貌参考 canonical 拼写覆盖差异都只记录诊断，不再触发重写或停止。七字段与 `-r` 的外貌覆盖同样处理。文字归属已有效而位置说明仅漏自己的 token 时，按明确 id 补齐并记录；含别人的 token、无效文字编号/归属、实际跨格文字绑定错误、非法 JSON/坐标仍按原一次修复处理。模型仍须完成原有画面设计和自审，辅助字段弃权不等于免除写作职责。

> **2026-10-30 模式分流更正：** 只有显式 `-r` 使用逐实例 JSON。普通请求即使含对白、牌子文字或 `Text:`，也继续输出七字段，通过自然语言描述说话人/位置并在整体提示词末尾保留原文。逐角色/逐画格的 `text_regions` 绑定仅用于 `-r`；下文较早的“文字自动切到逐实例写作者”属于历史行为。见 [NAI 原生文字生成](NAI原生文字生成.md)。

> **2026-10-29 当前 NAI `-r` 契约：** 身份审核按“身份 + 出现用途 + 原文上下文”记录，同一人可同时本人出场、出现在照片/海报/图案中，或作为他人的参考来源。身份审核、缺席诊断及本地档案绑定不再触发重写或停止提交；无法唯一关联时保留 writer 内容，弃用该实例不确定的档案/修改权限，不猜身份或恢复默认衣柜。JSON、坐标及实际文字归属仍执行原有一次修复；已可靠绑定的外貌与衣柜规则保持。下文较早日期的“身份审核/anchor 失败停止”描述属于历史行为，以[本次修复契约](NAI身份审核修复-2026-10-29.md)为准。

## `/anm nairef` 没有使用引用图片（2026-10-25）

需要重载插件以注册新命令；引用含图消息后发送 `/anm nairef <描述>`，也支持同条消息附图。
缺图时直接提示，不回退到全局最近图片。该入口使用独立的 `nai_reference_api.json`，无需切换普通工作流或开启图生图。
若提示节点尚不支持角色参考，检查 ComfyUI 的 `NovelAIGenerator` 是否已有 `reference_image`、
`reference_strength`、`reference_fidelity`，更新配套节点并重启 ComfyUI；旧节点在上传/生图前会被拦截。
若工作流无效，检查模型为 V4.5 Full/Curated、允许付费，并将 `reference_image` 接到单个 `LoadImage`。
任务记录的 `nai_reference` 保存本次输入及工作流，helper 的上传文件名必须替换参考分支的图片名。
此入口不反推旧提示词；验证范围包括命令、模型/画布选择、上传连线、并发隔离及重试携图，未自动发起收费出图。
2026-10-25 用户反馈实际调用可用；功能与验证边界见 [NAI 图片角色参考](NAI图片角色参考.md)。

## 单独角色能学习，双人请求却缺少该角色档案（2026-10-24）

先核对 LLM1 的 `semantic_plan_raw` 是否已列出该角色，再看 `nai_anchor_roles[].candidates` 和 `confirmed_character_bindings`。中文实体存在不代表已转成可查的英文 tag。真实回归中，旧候选任务书诱导补上作品后缀，得到不存在的 `gotoh_hitori_(bocchi_the_rock!)`；旧字符校验又不接受 `!`，唯一候选因此变为空数组，尚未进入帖子学习。修复前对照中单人三次均取得有效候选，双人三次有两次出现此失败；修正后单人、双人各五次通过真实模型与词典验证，并在独立无该角色档案的副本中分别完成真实采样建档。历史 20:22 的补查原始回复没有留存，不能断言该次必然就是同一回包；历史参数透传方式的四次复测均成功，详见 `diagnostics/hitori-learning-2026-10-24/`。

现在作品与 canonical 分开，不强加后缀，合法标点保留；仍须精确验证，不靠去后缀、模糊命中或角色特判建档。摘要 `semantic_character_candidate_attempts` 可区分 `invalid_json / invalid_object / ungrounded_source_name / wrong_target / invalid_candidates / empty_candidates / provider_error / candidates_ready`。后者仅表示候选解析成功，身份是否成立仍看后续绑定；开启 debug 才保存补查原始回复和任务书。来源/其他人物不能充当当前目标，明确版本不能被基础角色覆盖。重载插件后用于新请求，不自动重发历史任务，不覆盖运行中的人工档案。

## DeepSeek 输出 token 远多于输入，关闭思考或输出上限未生效（2026-10-24）

当前安装的 AstrBot 4.29.1 OpenAI 适配器接收调用 kwargs，却未将 `thinking`、
`reasoning_effort` 和 `max_tokens` 合入请求体。插件任务摘要的 `deep_thinking=false`
只代表本地意图，不能证明远端已关闭思考。DeepSeek 当前默认开启思考，推理计入输出；
没有传入预算也不等于沿用插件设置的上限。控制台比较还应将命中缓存与未命中缓存的输入相加。

插件现由 `llm_request.py` 在统一 LLM 入口为每次 OpenAI 兼容请求建立独立的 provider
配置副本，通过主机实际会序列化的 `custom_extra_body` 传递该阶段开关与预算。
调用级参数优先，明确关闭思考时同时移除继承的 effort，避免 provider 默认值重新启用思考。
共享 provider 配置和其他并发请求不改；非 OpenAI adapter 沿用原 SDK 调用。
仅改调用时的 `extra_body` 不能修复当前主机，因为它也会丢弃这一 kwargs。

修复保留 LLM1、普通/NAI LLM2 及修复各自的预算，关键词开启深度思考仍有效；
提示词内容、两阶段、角色/衣柜/外貌权限、raw/# 和提交/下载/交付边界保持。
预算现在真正生效，若出现 `finish_reason=length`，需按具体阶段与模型原始回复诊断，
不能为掩盖截断而重新去掉上限。`debug_llm_usage_enabled` 可记录阶段、尝试及真实 usage，
无需开启推理正文日志；reasoning 是 output 的子集，不重复相加。

须重载插件后用于新请求。离线真实主机/SDK 请求体回归包含思考开关、各阶段预算、
NAI 两次调用、并发隔离及取消，不调用收费模型或生图；历史账单占比未验证。
证据与修复记录见 [token 审计](../diagnostics/deepseek-token-audit-2026-10-24/README.md)。

## 交换外貌的双方被要求从角色名单移除（2026-10-22）

21:27:58 的“爱音祥子交换发色发型和瞳色”中，LLM1 初稿正确列出了两人和各自三个 `replace` 修改，但宿主随后将双方都判成 `occurs only inside another person's appearance reference`。旧检查把完整 `source_text` 当作来源专属范围；双方引用同一句交换原文时，名字都被覆盖。该检查还用于内部解析，即使修复失败也可能丢掉可见角色。

现保留已有原文支持、有效维度与操作的外貌修改接收者，即使此人同时被另一人引用；没有自身有效修改且仅作来源的人仍过滤。不按姓名或交换关键词恢复人物，不从来源恢复整套衣柜。核对 `semantic_plan_validation_errors`、`semantic_plan_attempt_count`、解析后的角色名单与 writer 原始/最终输出，正常交换不应因此额外修复。回归覆盖原日志、其他姓名/维度、三方传递、宽范围引用、无效证据及普通/NAI `-r` 两条提示词路径；使用日志回放与本地替身输出，未调用真实模型或提交图片。更新后须重载插件才用于新请求。

## AstrBot 4.29.1 更新后反推或验图拿不到模型（2026-10-22）

2026-12-10：插件新增“自然语言优化 → 图片反推模型”（`reverse_provider_id`），默认留空保持原有自动选择；可填写已配置且支持识图的 provider ID，供反推与参考图理解使用，不改变验图模型选择。此项不受自然语言优化开关控制，加载新代码后重新打开配置页可见。未设置全局图片理解模型时，自动选择会跟随当前会话，不能以“聊天可用”证明识图调用正常。

`/anm 反推` 现在分别提示未能取得图片、未找到模型、模型返回空内容或调用异常。后两者显示实际 provider ID，异常显示类型；日志记录 provider 与异常类型，不把原始异常请求体写到聊天。若未取到图，检查同条附图/引用及平台图片下载；空回复检查输出预算和服务状态；调用异常检查对应模型的识图能力、认证和连接。反推仍是独立视觉调用，不进入两阶段生图、衣柜权限或 ComfyUI 提交。本次没有留存历史失败调用的异常正文，不能据当前全局模型字段为空断言历史失败根因；本地回归不代表真实平台/模型已验收。更新后须重载插件再复现。

新版默认聊天模型由 `agent_runner.config.model.provider_id` 及会话偏好解析，运行配置可能已没有旧的 `provider_settings.default_provider_id`。旧插件在未指定视觉模型时只读取这个旧字段，因此图片反推、参考图理解和生成后验图可能得到空 provider，即使当前会话已有模型。

现在反推与参考图理解优先使用 `default_image_caption_provider_id`，未指定则通过 AstrBot 的 `get_current_chat_provider_id(umo)` 获取当前会话模型；SDK 不可用或无法取得模型时才兼容旧默认字段。验图仍优先遵循插件的 `verify_provider_id`，旧多人入口另优先 `multi_verify_provider_id`，其后复用上述选择。选中的模型仍必须支持识图；修复模型选择不代表文本模型获得视觉能力。未找到模型、视觉调用失败和验图降级沿用原有行为，不改变 LLM 任务书、角色/衣柜权限或提交、下载和发送步骤。更新代码后须重载插件。

更新检查还同步了旧页面测试：4.29.1 使用 `process_plugin_page_html` 与 URL 路径中的页面票据，CSS、脚本及 Toolbox 返回链接通过相对 URL 继承票据，bridge 单独携带查询票据。页面代码无需为此改写。配置分组清单补全现有 Toolbox、每日总额度与 LLM 诊断开关；schema 和高级示例的第一阶段默认 system 与当前内置原文同步，不修改运行中的自定义提示词。检查记录见 `diagnostics/astrbot-4.29.1-audit-2026-10-22/README.md`。

## 画师串的 NAI `::` 被转义或闭合符丢失（2026-10-21）

2026-12-11：按用户要求删除全部提示词自动添加反斜杠逻辑，画师组保存、普通拼接、NAI `-r` 画师恢复与共用格式层都不再转义冒号和括号。重载插件后对新处理生效；已保存串中的反斜杠不自动删除，需要用原串重新保存。

旧格式保护只识别逗号分片中完整的 `权重::内容::`。跨逗号权重被拆成多个标签，后片的闭合 `::` 被标点清理删除，前片则进入普通冒号转义；带 `<artist>/<style>` 外壳的首尾项也无法通过整项匹配。现先识别完整数值权重范围，再仅在范围外拆分与去重，保留负权重、嵌套和相邻权重及包裹文字。追加画师组也按范围去重，避免把范围内外的相同词合并、改变权重归属。

比较已保存的 `artist_presets`、实际选择的会话画师组/`-sN`、最终 `final_prompt` / `nai_global_prompt` 和工作流文本输入；正常的 `1.2::artist:alpha, artist:beta::` 应完整保留。模型原始回复没有画师串可以是正常行为，因为画师由宿主加入。代码修复需重载插件；已经在保存阶段损坏的串须用原始文本重新保存，程序不猜缺失的闭合位置或删除用户已有转义。本地回归覆盖创建/追加、普通拼接、`-r` 到 NAI 工作流构造，不调用模型或提交收费生图。

## 非白名单的 `1024*1536中文描述` 请求没有被拒绝（2026-10-20）

2026-10-19 的 17:40:55、17:42:00、17:43:14 三条请求把 `1024*1536` 直接接在中文角色描述前。旧解析器要求数字尺寸后有空白或特定标点，导致尺寸未识别；任务记录的 `requested_size.explicit=false`，入口没有触发 1MP 拒绝。三条记录的 `actual_size` 均为默认 `832×1216`，因此“请求通过”不等于实际生成了 1024×1536。

现开头数字尺寸后可直接接中文，普通及旧多人入口、`-r`/`-sN` 前缀共用同一解析器；非白名单超限请求在扣次数、提示词模型与 ComfyUI 调用之前拒绝。合法小图及白名单的大图继续按指定尺寸处理。更长数字、文件名和正文中的尺寸文字不当作开头尺寸参数。回归包含真实命令处理器到权限入口的拒绝检查，不调用模型或收费生图。未指定尺寸沿用配置默认值的原有契约保持；更新后须重载插件才用于新请求。

## 借衣后服装被删、面具复活或供衣者变成第二人（2026-10-20）

**本次用户指出的核心问题是来源 tag 缺失。** 上一轮先修了组件与人数问题，未覆盖来源 canonical tag，本身不足以修好该问题。旧代码一旦存在 `outfit_source` 就将 `include_source_anchor` 置为 false，最终既不保留原始来源 tag，普通借衣又不满足 `_(cosplay)` 的显式条件，于是只留下零散组件。现按已确认、已绑定的穿着者保留原始来源 tag，包括修改后的服装；普通看实际 Details、NAI 看实际实例 prompt，而不是仅检查检索摘要或衣物组件。来源不加入可见 roster/人数，未知/未绑定来源仍不补。

当天 15:12–15:21 的八条 Mortis/Oblivionis 记录中存在多种不同失败：15:14:28 的 planner 把 Mortis 另列为人物，普通 writer 的身份修复继而强制两人；多条 `foot focus` 记录在最终阶段删掉了上衣/帽子等；15:17:34 明确“没有面具”未进入修改权限，writer 改成把面具挂在脖子上；15:21:21 将裙子局部剪裁误作全身 `keep_only lower_body.skirt`，黑丝袜和上衣从有效档案及最终文本被移除。15:20:44 的 NAI 请求则没有出图，是 writer 初稿和修复稿均未返回供衣者的必要 donor 审核，不能算作错误成图。

核对 `semantic_plan_raw`、`semantic_character_outfits` 的 effective/removed、writer 原始回复与最终文本。`modify` 保留局部修改及其余衣物，局部保留不能授予全身 keep-only；真实全身 keep-only 仍可删其他衣物。focus 单独不裁切，明确局部特写仍裁剪。配饰缺席兜底与 donor-only 名字过滤按穿着者绑定；独立出场的供衣者仍可见。多人中本人已选 `green_brooch` 不能因另一人的通用 `brooch` 被 prose 过滤误删，明确删除仍优先。修复不覆盖运行衣柜或恢复历史组件；这八次之间 Mortis 的存档组件本身也发生了变化，不能用当前存档反推每次实际证据。

原记录摘录、职责对照和回归结果见 `diagnostics/borrowed-outfit-2026-10-20/README.md`。真实模型回归只构造提示词，不提交 ComfyUI/NAI 图片；通过不代表裙片、鞋袜或肢体像素已验收。重载插件后新请求才会加载修复。

## Toolbox 本地检索没有参考或参考不准确

2026-11-01：词库维护保存原先会重读整库并重建索引，现仅更新有变化的本地词条；首次读取或原始数据文件变更仍需完整建库。保存响应带回详情，页面支持 Ctrl+S；须重载插件并刷新页面后使用新代码。口语校对批次及性能/恢复记录见 [Toolbox 本地维护](Toolbox词库窗口与本地副本.md#保存性能与口语校对2026-11-01)。明确的“‘某词’这三个字”等文字提及现在连同引号整体抑制；“穿‘某件衣物’这件衣服”“‘微笑’这个表情”等实际视觉选择仍可命中，不把所有引号内容都排除。

2026-10-22 的“执事爱音公主抱若叶睦”对应保存时间 11:36:14 的任务 `1fb51b8e244d44eba3bf52709e12f60f`，其后 11:36:59、11:38:15 的改写也有相同漏检。三条均为 `reference / ready`、36893 条词库、零候选，并非未启用。旧自动入口用整段角色/动作描述做模糊查询，长句稀释了词面重合度；独立搜索“公主抱”成功不代表整句会召回。LLM2 仍自行表达了动作，但不同请求用了 `princess_carry / bridal_carry`，不能据此证明词库参考已送达。

现自动参考先从原文提取完整本地别名，再按已有预算提供参考；同义别名仅供候选，未出现的较长近义概念不因模糊相似自动混入这次精确命中。最长重叠优先，在否定/引述过滤之前决定词界；其他位置的正向出现可独立命中。已识别角色/服装来源/作品名称内部不拆出普通词，`禁止使用……` 也进入共用否定过滤。普通和 NAI 写作者仍是原两阶段，不强补 tag、不改提示词职责。源码修复需重载插件后用于新请求；本地词库与任务书接入回归不等于真实模型或成图验收。证据见 `diagnostics/toolbox-embedded-alias-2026-10-22/report.json`。

先检查 `toolbox_vocabulary_mode`、本机 `toolbox_vocabulary_path` 和名词翻译总开关。`observe` 有候选但不改变模型输入是预期行为；`off` 不读取文件。摘要 `toolbox_vocabulary.state=unavailable` 表示数据缺失/损坏或加载失败，不影响原流程；文件版本改变后可重新读取。`weak_without_literal` 表示弱字面候选没有明确词面依据而弃权；`clipped_searches` 表示评分候选达到上限。这些都不触发模型重试或补 tag。

只核对同一请求实际给 LLM2 的词汇区，不能把相似度、合法 canonical 或目录存在当作语义正确证明。否定、文字提及、短词和陌生改写可能无候选；原文仍完整传递。检查 `rows_chars` 与 `added_chars_upper_bound`，后者预留说明开销，不是精确 token。首次加载有成本，后续使用文件版本缓存。不要通过恢复全量名词导入或删除既有提示词职责来处理。首版默认关闭，未做新的真实模型/图片验收。

## 借外貌后条件膨胀或核心特征消失（2026-10-19）

对照 `semantic_plan_raw`、`appearance_reference_evidence`、`prompt_llm_initial_content / prompt_llm_retry_content` 与 `final_prompt`，不要仅按 tag 数量判断。先区分来源错误（发型被误作借衣或来源本人出场）、证据缺失（只给姓名让模型猜）、后置误删（发型 tail 被当身体尾巴、发饰被旧衣柜过滤）、画外默认衣柜和自由装饰/跨字段复述。质量前缀、画师与 `#` 尾缀是独立宿主通道，不能都算作模型添加。

外貌来源现在按接收者和维度提供唯一已核实事实；未知/歧义保留原句。已知可见事实漏写时复用一次写作修复，普通记录 `structured_initial_validation_errors / structured_retry_validation_errors`，NAI 另记 `nai_appearance_initial_validation_errors / nai_appearance_retry_validation_errors`，仍错则停止。仅引用来源不能选其衣柜或把名字强制升级为可见人物。发型词和真正尾巴分别处理，发饰权限与显式删除均按穿着者/实例绑定。大头照默认参考在写作前裁去领带、袖子和隐式整套制服身份，保留移除/禁止记录，最终继续同权过滤。

普通及自定义模板的运行时边界明确限制无请求装饰，并要求 Nltags 只补充关系/空间含义；这属于模型写作要求，不是任意自然语言的语义去重器。模型仍可能复述已表达事实或产生未识别的装饰，不应靠整句粗删破坏多人关系。审计和回归范围见 [修复记录](../diagnostics/appearance-reference-fix/README.md)；没有重新生成对照图片，不能把文本回归视为像素质量保证。

> **严正警告：不要把随意精简 LLM 提示词当作排障办法，用户本人提出“简化”也不等于授权删功能。** 先定位原始回复、后处理和最终生成文本中的失效环节，再按 [提示词维护要求](prompting.md#严正警告不要随便精简或简化给-llm-的提示词) 修改；不能用一次成功或合法 JSON 代替语义验收。

## `-r` 提交前失败：结构修复、无档案身份与未命名画格（2026-10-19）

当天截至 19:25 留存的 84 条显式 `-r` 请求中，10 条未进入 ComfyUI 提交：5 条 JSON/必填结构错误、4 条身份审核错误、2 条文字画格错误，其中一条身份与文字同时失败。逐条记录见 `diagnostics/2026-10-19-r-failures/README.md`。结构错误包括对象中途多右花括号、缺坐标、`layout` 被写成 `projection`、`relations` 被写成中文；不能只从错误名称推断为 token 截断或坐标越界。

现在 JSON、必填字段和坐标错误与身份/文字共用原有一次 LLM2 修复预算，分别记录 `nai_structure_initial_validation_errors / nai_structure_retry_validation_errors`。修复稿仍错则停止，不由主机猜坐标、改字段或修补 JSON，不追加第二次修复。方向配对降级仍不占预算。初稿连结构都无法解析时，修复稿作为首次可用布局仍须检查 donor 语义，不能因处于修复阶段而跳过来源出场边界。失败摘要设置 `llm_failed=true`，避免任务被误记为 `llm_ok=true`。

身份审核名单同时接纳可靠 character anchor 查询绑定，不再要求先有外貌/衣柜档案。绑定必须已确认，候选拼写、普通分类服装和歧义别名不能取得身份权限。额外未知身份审核只记入 `nai_dropped_identity_reviews`，原因 `unconfirmed_identity_review`，不提供缺人的解释、服装或外貌权限；缺失已确认人物、已知来源升级出场、矛盾 visibility 和必要引用仍严格校验。排查时同时比较 `confirmed_character_bindings` 与 `nai_identity_mentions`，不要把“未建档”误解为“引用造假”。

文字的非空 `text_regions[].panel` 仍须存在于该文字的原文上下文。用户未命名画格而 writer 自行分镜时，使用 `panel=""`，用实际实例 prompt、placement 和独立的 `character_index` 表达设计的格子；不得把自起的“第一格/第二格”当成原文证据。用户已有明确画格时，原文、实例、跨格及文字归属检查保持。初稿违反规则仍在同一次修复中处理，失败停止。

本地回归验证结构修复和不能放行的反例；真实模型测试位于 `tests/live/test_nai_submission_recovery_live.py`，默认跳过，需明确授权外部模型调用后启用。更新后需重载 AstrBot 插件才会用于新请求，历史失败任务不会自动重发。

## 六格漫画在身份审核阶段停止（2026-10-18）

02:29:57 的任务 `bb4dcb8ae658457097bc91b908b962be` 在 ComfyUI 提交前返回 `nai_identity_plan_invalid`。初稿把两个身份在不同格子的出场合成两个框；修复稿已拆为 7 个实例（祥子 4 次、爱音 3 次，最后一格两人），但 `identity_review` 仍按格重复，旧主机因身份重复和部分简称引用不匹配而拒绝。它不是 ComfyUI 连线、余额或日志开关问题。

身份审核现按 canonical 身份合并同一 visibility 的有效证据；简称必须是本地无歧义别名。相互矛盾的分类、缺人解释和 source-only 身份出场的必要证据继续严格检查。真实模型复测另返回了正确的 7 个框，却将多余 visible 审核中的非连续原文缩写成新句；这种已独立确认并返回的目标身份不依赖多余审核取得权限，无效可选行写入 `nai_dropped_identity_reviews`，不再阻断有效布局。它不能放行新的身份或衣柜修改。

反向检查也保留：一个实例的有效 `source_text` 同时引用多个原文明示的“第一格：”“左上小格子：”或 `Panel A:` 局部标题时，`nai_character_cross_panel_instance` 要求在原有一次修复内拆框，不由主机复制人物或分配坐标。全页共享服装要求仍可作为独立片段；无标签/模糊分格由 writer 解释。任务书明确无台词漫画也逐格建实例，不将 LLM1/本地资料的唯一身份数当作实例上限。无需恢复七段草稿或新增正常第三次调用。

原失败、首次真实复测的失败、后续复测和职责对照保存在 `diagnostics/nai-comic-identity-review/`；回归见 `tests/test_nai_comic_identity_review.py`。只验证提示词和未提交工作流时，不能声称漫画成图的分格、发型和遮挡已验收。更新后需重载 AstrBot 插件。

复测还发现模型会把“六格”误计为全局 `6girls`，即便已正确返回 7 个实例。通过其余权限后，主机只根据已接受的实例和各框明确的独立性别 tag 对齐全局人数，未知时写 `Npeople`；不碰 `6koma` 等格数，不凭中文角色名猜性别。检查 `nai_population_correction`，而不是用格子数或唯一身份数判断人数。

## 互动重复 tag、通用套组发饰与焦点取景（2026-10-17）

用户所指 12:35 附近的摸虎牙任务，对应记录 `749424e078d742adaf97a775e4bf4361`，任务时间 12:36:12。原图内嵌工作流与任务最终实例一致：普通 `hand_in_mouth` 同时出现在双方，爱音有 `hair_ribbon / facing_away / clenched_teeth`，全局俯视；词库已命中 `fang`，该图实际提交的也是 `fang`，未发现 `fangs`。未开启 debug 的旧任务没有保存第二阶段原始回复，不能从最终提示反推出模型当时的思考原因。

用户已同意清理“羽丘高一冬季校服”通用套组的个人发饰；删除 `black_ribbon / hair_ribbon / hair_bow / yellow_bow`，原角色档案未修改。另修复多套组缓存未生成独立组件行而触发重采样的问题，避免人工修订被新采样悄悄带回；不同 canonical 与同 canonical 不同季节均有回归。

先看 `nai_dropped_interaction_tags` 的不确定方向降级，再看新增 `nai_dropped_redundant_action_tags` 的有效同名普通动作去重。后者只作精确匹配（含空格/下划线/连字符及普通加权等价），不猜动作近义词或身体所有者。单人、无关第三人、不确定方向回退仍保留普通 tag。若模型换用了意义接近的另一普通身体状态，仍须在 raw/final 中核对，不能把精确去重当成语义审查。

取景指引要求先找关键特征和接触点，再选择近景、斜视或过肩，允许主动方背面或部分出框。最终逐实例裁掉继承的画外衣物；`upper_body, close-up` 以明确的半身范围处理，不能把普通“近景”误判为只有头部而删掉衬衫、外套。裁剪诊断为 `nai_composition_omitted_tags`，明确用户补丁保持原保护。词汇规则优先同义概念的 canonical 拼写，表情须允许所要求的接触，例如口内触碰与咬紧牙关冲突。

原始记录、数据修改前后、实际任务书、模型原始回复、最终实例与未提交工作流见 `diagnostics/nai-contact-review/`。程序和数据需重新加载后用于运行服务；提示词管线回归不等于成图手、牙、遮挡已验收。

## 普通衣物被删、同名实例串色或省略“的”的借衣漏识别（2026-10-15）

先比较 `semantic_plan_raw`、`nai_character_plan_prompt` 的逐 anchor 衣物证据、writer 原始 `nai_character_plan_raw` 和最终 `nai_characters`。英文衣物原本存在而最终消失，不能归因于模型只写中文。普通服装的已接受 clothing 关系须保留到实例权限；通用组件与旧档案/另一套衣服重名不代表穿错。指定套组身份、真正删除的衣物与禁止槽位仍应清除，未绑定实例不因此获得普通服装豁免。

同一身份多次出场时，各实例的换色恢复只读取自己的已绑定衣物短语，不能再次扫描所有同名分句；借衣恢复也不能覆盖另一个实例的已接受服装。检查 `coat/jacket` 等同槽位写法：指定黑色外套时，同颜色的 writer 标签应保留，不能只接受宿主补出的某一个名词。改色的最终有效 tag 不能同时在 removed 集合中；重复来源的同一修改也要满足这一点。

若 `clothing_source=null` 而衣物原文为 `C衣服`，仅在这条衣物关系已绑定穿着者、完整短语可对应唯一已确认本地来源及唯一档案时恢复。陌生或歧义别名、场景顺带提及继续不猜。真实测试记录同时检查原始和最终双语层，并保留失败记录；通过不代表已经验证图片或模型所有左右/肢体关系。

## 词汇候选与释义审核读取报 Internal server error（2026-10-14）

本次复现定位到审核读取接口使用了 `request.args`，但当前 AstrBot 插件 Web API 的查询参数入口是 `request.query`。这会在读取候选文件前抛出 `AttributeError: 'PluginRequest' object has no attribute 'args'`，页面收到 500；与现有词库的翻译来源和词条质量无关。

接口已改用 `request.query`，并使用 AstrBot 的真实 `PluginRequest` / 请求上下文验证默认读取、搜索、分页、状态筛选、参数错误、登录权限及随插件分发的审核目录。旧测试仅模拟 `args`，不能证明真实 Web 请求可用。更新后需先加载新插件代码，再在面板点击“刷新资料”；只刷新页面不能更新仍在运行的旧接口。本次没有自动重载、改运行配置或应用候选。

## 词库页面等待 / 审核决定没有参与生图

首屏只读完整词库与轻量任务状态，完整翻译进度和候选审核分别按需展开。若仍等待，区分 bridge 就绪、wardrobe 请求、批量进度、传输与渲染耗时，不用条目数推断根因。进度已加入文件/映射版本缓存并移出请求主循环，但首次计算仍有成本；报告中的本地耗时不是 WebUI 端到端测量。

“采纳为待验收”“保存修改为待验收”只写审查记录，不改 `danbooru_term_mappings`；相近查找只找维护候选。revision 冲突时刷新后重试，草稿保留。本地证据缺失不等于 NAI 不支持。看不到新面板/接口时先确认插件已加载新代码并刷新页面，不让旧页面的未保存词库覆盖新值。本轮未自动重载。

名词不命中可检查明确否定、文字提及/非视觉范围以及最长别名重叠。完整的“没穿内裤”“不对称发型”等现有词义仍可用，独立正向出现仍提供参考；复杂否定或隐喻可能超出当前保守规则，不增加整段失败原句补洞。

## 名词翻译已导入，却显示在“冲突或跳过”

旧页面把“已复核但没有可新增别名”的条目合并展示，因此正常导入的重复映射、真实冲突和模型拒绝会混在一起。更新并重载插件、刷新页面后，选择“需人工复核”即可查看未解决的问题；“已在词库（全部别名）”单独显示已完成条目。部分成功的标签会逐个显示别名状态，不会因其中一个可导入而隐藏另一个的冲突。统计卡中的人工复核按标签计数，可导入和已在词库按别名计数。在上方词库修订保存后点击“刷新进度”重新分类，无需重译或删除断点。

## 一条聊天消息重复生成多张图

先比较任务记录的 `time`、`original_prompt`、`task_id` 与 `outputs`。若同一秒出现多条独立任务、每条各有一张输出，而验图摘要没有重试，重复发生在命令分发或平台消息投递阶段，不是 ComfyUI 在一次提交中返回了多张图。生成入口现在使用平台 ID、会话、发送者和平台消息 ID 做十分钟内的幂等检查：同一消息重复到达时只占用一次每日配额并启动一次生图；同样文字作为新消息发送仍可再次生成。没有可靠消息 ID 的事件沿用原处理。日志中的 `duplicate generation message ignored` 表示拦截了重复分发。验图重试与旧 `/anm 多人` 候选生成仍在同一已接纳请求内部执行，不受入口检查影响。

## 漫画台词没有出现在交付图中

先检查 `comic_dialogue_enabled` 是否开启。该开关识别 `漫画对话：`、`漫画台词：`、`内心OS：`、`旁白：` 等显式标记及其后续 `角色：台词`，也识别 `角色说：“台词”` 或 `角色：“台词”` 等带说话人的引号。仅在剧情中写“表白”“无对话”或没有说话人的引号不会触发。任务记录的 `comic_dialogue.line_count` 表示已抽取的台词条数；发送成功后的 `delivery.outputs` 指向排字版 PNG。原图保留在 ComfyUI 输出目录。短台词优先排在生成画面内的气泡，空间不足时放在图片上方的对白区。

若显式标记存在却无可恢复台词，任务在提交 ComfyUI 前返回 `comic_dialogue_parse_failed`；若生成后缺中文字体、图片不合要求或排字失败，返回 `comic_dialogue_render_failed`，不发送无字原图。开关关闭时依旧按普通七字段提示词流程，模型可能把对白概括为表情或气泡。

## NAI 文字丢失、被翻译或尾部混入 tags

2026-11-03 的 21:47:58 任务 `68fc125429bb4589abcf22c60cb9d8e4` 出现同一句台词在祥子框里四次：writer 的人物正文抄一次，`placement` 又抄一次并附带 token，宿主恢复 token 后再追加 `Text:`。原有越界清理只处理错误主人，不处理正确主人内部的重复；提示词又要求正文与位置句都引用 token，因而不是单纯的 NAI 随机复读。现在 `-r` 的 token 只要求出现在 `placement`，宿主在视觉权限完成后将所有已知引用和整段精确引号原文变为不含原文的指代，实际原文只在所选尾段写一次；多段保留局部顺序编号，同字多个出现编号仍各有一份。普通七字段与 raw/手工尾缀不改变。重载插件后对新请求生效。

核对 `nai_character_plan_initial_raw`、`nai_text_regions[].placement` 与最终 `nai_characters[].prompt`，不能只看尾段是否正确。`nai_text_literal_channel=scoped_tail_only` 表示已使用原文单通道；最终视觉段应保留说话动作和具体气泡位置，台词原文在所属尾段中按 occurrence 出现。日志回放、职责对照与测试范围见 `diagnostics/nai-single-payload-2026-11-03/`。该修复没有 OCR 或 NAI 出图验收，不能保证图像模型不自行重复文字。

使用明确的 `写着“原文”` / `角色：“台词”`，漫画写清每格和文字位置；也可在最后给出原生 `Text:`。检查 `nai_text_rendering.texts` 原文清单及 `nai_text_regions` 的 occurrence id、panel、character_index、placement，再看每个实际 `nai_characters[].prompt` 与 `nai_global_prompt`：对白只能进入所属格的实例尾段，旁白等无主文字进入带画格/位置说明的 base 尾段，不能只检查 base 是否有全部台词。各尾段后不能再加 tags，转换前后应逐字一致。同名多格和相同台词按出现编号分别核对；`nai_text_plan_failed` 表示绑定结构修复一次后仍错误，不回退全局混排。模型返回的 source_text 不重写文字来源，宿主始终保存编号对应的原始上下文与位置。扩展更新后重启 ComfyUI，插件更新后重载插件。普通衣服引号、否定及参考图文字不会直接取得原生输出权限；冒号标签的引号由 writer 分辨文字或画面条件。raw 只处理显式尾段。

`nai_text_requires_v5_for_non_english` 表示 V4/V4.5 收到了非 ASCII 原文；`nai_text_too_long` 表示超过 V4/V4.5 118、V5 Curated 374 或 V5 Full 750 字符（含空白/换行）；`nai_text_empty` 表示空尾段。均不靠删字继续。若开启 `comic_dialogue_enabled`，自动漫画对白仍走原有发送前排字，不自动再画一份。负向独立的 text/语言文字 tags 会在带文字尾段的 NAI 提交中移除，其他负向保留。

最终原文正确但图片错字属于生成结果问题；当前没有 OCR 验字或自动生图重试。真实模型提示词测试也不能证明字形和气泡位置正确。详见 [NAI 原生文字生成](NAI原生文字生成.md)。

## 多项互动的 source/target 被统一到同一人（2026-11-28）

先对照 `nai_character_plan_initial_raw` / 修复稿、原文和最终 `nai_characters[].interaction_tags`，逐项动作核对。若 raw 已把 A 所有动作写为 target、B 全为 source，但原文的两项施受关系相反，这是 writer 的逐动作语义错误；配对完整不会进入 `nai_dropped_interaction_tags`。宿主本身按动作分组，没有人物级统一方向规则。现补充按每项动作独立判断、同人跨动作换向及同次复核，含坐腿/手部接触、喂食/拥抱与同向反例；保留原有一次结构/文字修复及非阻断方向降级。详见 [逐动作方向规则](prompting.md#nai--r-的方向按动作独立分配2026-11-28)。须重载插件；测试通过不保证模型每次语义或图片肢体正确。

## NAI 自定义工作流

互动方向诊断的 `nai_interaction_initial_validation_errors` / `nai_interaction_retry_validation_errors` 保留历史键名，现只表示对应模型回复中发现并降级的方向标签问题；非空不等于本次失败。`nai_dropped_interaction_tags` 保存最终采用回复中移除的方向项。文字绑定分别记录在 `nai_text_initial_validation_errors` / `nai_text_retry_validation_errors`，仍可触发一次修复和失败停止。只按精确动作名确认配对，因此官方 `source#pointing at another` / `target#pointing` 这类不同名写法会降级为已有自然语言关系，不猜测或强改动作。更新后须重载插件。

`-r` 的提交前规划失败现在显示“提示词构建失败”，按任务 payload 中的
`llm_error` 区分 JSON/结构、实例列表、坐标及必要字段错误；历史版本还可能因互动方向配对失败而停止。
未知原因提示查看任务记录，不再统一建议“重试或缩短为最多五个角色实例”。
只有明确识别为 `model_refused_generation` 的回复才显示“模型拒绝了生成”；
配对校验失败本身不能证明模型拒绝。此次只修改错误展示，不改变提示词、
校验、修复次数或停止提交的行为。更新后需重载 AstrBot 插件。

若 `-r` 的小数位置到 NAI 后被改成十分位，比较任务摘要 `nai_characters[].x/y`、提交图的 `CharacterPromptSelect.inputs.characterN_x/y` 和 NAI payload 的 `char_captions[].centers`。AstrBot 原本就透传浮点数；旧 NAI 节点的 `round(..., 1)` 才会把 `0.3427` 改成 `0.3`。配套节点已取消后端取整，UI 步长为 `0.001`，更新后需重启 ComfyUI 并刷新节点界面；提示词任务书则需重载 AstrBot 插件。归一化范围仍为 0–1。V4/V4.5 本身的 5×5 位置限制不会由此消失。

坐标没变但接触仍不对时，检查 writer 原始 `composition_analysis`、`position_reason` 和实际全局/实例文本：同一人物的每项动作是否在同一镜头、尺度、朝向和间距下同时可行，接触点是否属于正确身体部位，分格坐标是否使用整幅画布。不能仅凭方向配对或“臂展可达”的理由宣称图像已验证。真实提示词回归记录见 `diagnostics/nai-spatial-review/`，目前不含 NAI 出图验收。

若 `-r` 突然主要输出中文关键词，先比较 `nai_character_plan_raw` 与 `nai_characters[].prompt`，不要把宿主补回的几个发色/瞳色 tags 当作 writer 已输出英文细节。2026-10-15 16:08 的三实例记录中，原始 JSON 已只有英文身份、性别和方向项，衣服、表情及姿态几乎全是中文；不是英文细节 tags 在后处理阶段被统一删除。当前专用 system、JSON 字段说明与同次复核明确要求“英文视觉 tags + 完整中文句子”并存，中文语言要求只作用于 prose。检查原始与最终两端的英文衣物、表情、动作/姿态、整图镜头，以及中文关系句；同名不同衣服的实例分别验收，不按名字合并。此修正不让宿主翻译中文或强补缺失名词 tags，不增加模型阶段。

若本地已有多名角色档案，但 `confirmed_character_bindings` 只有一名，先对照 `semantic_plan_raw`，可能是第一阶段返回合法但不完整的名单。NAI `-r` 当前仍向写作者提供遗漏档案的条件参考；检查 `nai_character_plan_prompt` 的 `Additional locally confirmed identities`、`nai_local_profile_references` 和 `nai_bound_local_profile_references`。参考不是强制出场名单，服装来源仍独立处理；明确衣服尚未绑定时，不应看到该参考的 default reference。已清空的 `fixed_characters` 不再提供旧辅助拼写，但当前词库别名和档案仍可正常匹配。
全局人数统计所有可见实例，角色框使用 `girl / boy / other`；独立的数字性别计数会归一化。画师/质量由主机补全，任务书不要求模型生成。中文请求的 NAI 写作指令要求实际角色 `prompt` 保留中文动作和关系句；只有 `source_text`、分析、位置理由有中文不算满足。canonical tags 仍使用英文。宿主不自行翻译或把整条中文原文复制给所有角色；这项语言与关系写作要求需要检查模型原始输出，不能仅凭任务书或离线替身测试断言真实模型一定遵守。

2026-10-15 13:15 附近的最近任务中，初稿用了无效的 `actor#hand_in_mouth`，方向配对修复后接受了 `source#hand_in_mouth`；但实际角色提示仍全为英文 tags，全局仍有 `haneoka_school_uniform`。前者源于“may retain Chinese”的可选表述，后者是直接写作入口没有把已分类服装证据传给解析器，专名服装漏过通用词形规则。本次改为明确中文 prose 要求，并在初稿与修复稿解析时都传入同一服装/外貌分类证据。身体接触还须在实际 prompt 中说明肢体和部位的所属角色；方向配对通过不代表普通 tag 的归属已正确。该修复保持两阶段流程，不按具体角色、校服或动作 tag 写特例。

若模型原始 `prompt` 已有“粉色长发灰眼女孩”，最终却成为“粉色女孩”，是旧 NAI 外貌过滤先删除锁定维度、再补英文 stable tags。更新后，已确认与档案一致的中英文片段保留，矛盾或未能确认的受控片段才过滤；未写特征不补，用户修改和 omit 仍优先。对比 raw 与 final，不能把所有中文缺失都归因于 writer。全局还应有实际发送的关系中文，而不只是 `composition_analysis` 有说明。

普通 `hand in mouth` 放在伸手者框，会被读作伸手者自己的嘴里有手。方向前缀只表达主动/承受，不许可普通身体状态跟着复制；应把该普通状态留在嘴的所有者框，伸手者保留明确中文与方向标签。对“自己的手在自己嘴里”的单人状态，以及双方自身都成立的普通动作，不能套用统一删除。语义判断仍由同次写作完成，主机配对检查不能证明全部身体归属正确。

`-r` 模式保留第一次意图规划，专用第二次 LLM 直接返回全局提示词与各角色实例的
独立提示词、坐标和位置理由。V5 最多 22 个实例，V4/V4.5 最多 6 个；布局输出
上限按模型角色上限扩展，最高 7200 tokens。若摘要显示
`nai_character_plan_failed`，检查 `llm_error`：`nai_character_plan_invalid_json`
通常表示返回的 JSON 不完整或格式不合法；复杂多人请求可缩短逐人描述，
再检查模型的可见输出。失败时停止提交，不回退到普通七字段写作或未规划的整体提示词。
旧版本可能报 `nai_character_plan_missing_noun_tags: <tag>`：例如 2026-10-13 09:58 的回复已有完整构图分析、三个角色框和有效坐标，却仅因缺少 `heart` 拒绝提交。这条硬规则及其整份布局重试已移除。更新并重载插件后，词库仅辅助布局模型表达；缺少独立 tag 只记入 `nai_missing_noun_tags`，不会阻断生图或强行猜测归属。该诊断统计精确独立 tag，不代表自然语言没有表达同一含义。角色框中实际写入的合法 `source#tag / target#tag / mutual#tag` 也计入精确覆盖；非法 JSON、角色框或坐标仍属于规划失败。
`nai_dropped_interaction_tags` 非空表示布局模型给某个角色的
`interaction_tags` 写了空动作、多个 `#`、逗号串、非英文 tag，或把方向标签写进了普通角色描述而未放进 `interaction_tags` 数组；2026-10-16 起也包含因配对不确定而降级移除的动作组。
应让模型只为明确互动的角色各写一项 `source#tag`、`target#tag` 或
`mutual#tag`；无明确方向时使用空列表。布局模型根据完整原文判断互动，
不再由固定动作词组门控。主机还核对同动作 source/target 是否在不同实例配对、mutual 是否至少两人；2026-10-16 起，配对不完整只移除有争议动作组的方向标签，保留普通动作、中文关系与其他有效配对，不再触发整份重写或 `nai_character_plan_invalid_interaction_pairs` 停止。旧记录中的该错误仍可用于排查旧版本。若结构配对正确但互动对象或方向不对，
需检查 `nai_character_plan_raw` 与原文；`nai_dropped_interaction_tags` 不会记录这种语义错误。普通动作 tag 的身体状态仍须属于当前角色；不能用统一删除普通动作的方式代替归属判断。2026-10-17 起，已由有效方向表达的同名普通动作按精确去重规则删除，其余正确归属的不同状态继续保留。任务书要求先写清中文关系、再按主体分配 tag，并用名字/位置指代其他人物，避免在本角色框重复别人的外貌、体型或衣服。

若一名角色的性别、衣服、动作、表情、外貌或视线影响了其他角色，检查任务摘要中的
`nai_global_prompt` 和 `nai_dropped_global_character_tags`。视线 tag 应只出现在
对应的 `nai_characters[].prompt`；其他明确角色实例条件也应进入该角色框。解析器会从全局提示词删除可明确识别的误放项，并把原始项
列入 `nai_dropped_global_character_tags`。若删除列表非空但目标角色框里也没有该
条件，说明布局模型没有完成重新分配，应对照调试日志中的位置规划任务书和原始回复。
不要用该列表判断所有重复词都必须删除：官方 base prompt 本来就负责场景，
`bed`、`table`、`classroom` 等共享环境物件可以保留；角色框再用
`lying on bed`、`sitting on table` 表达局部关系。

若 `-r` 的全局提示词没有画师串，先确认插件已重载到包含画师恢复逻辑的版本，
再比较开启 `debug_prompt_enabled` 后的 `nai_character_plan_raw` 与
`nai_global_prompt`。当前代码会按启用的画师组或本次 `-sN` 选择补回画师项，
并将同名畸形副本替换为配置值。配置中的 `(yd_(orange_maru):1.1)` 应在
最终提示词中保持原样；若只有布局模型原始返回缺画师，而最终提示词保留它，
则属正常恢复。

- `custom_workflow_requires_api_export`：读取了可视化编辑格式。当前 NAI 接入
  应填写 `nai_api.json`；`nai.json` 留作 ComfyUI 编辑参考。
- `nai_prompt_link_not_supported`：NAI 正负文本经过了尚未支持的节点、缺少
  文本输入或存在循环。当前支持直接字符串、Textbox 和 ComfyUIToNovelAIV4。
- `custom_workflow_prompt_nodes_ambiguous`：正负提示词共用同一个可写输入，
  需在 ComfyUI 中分开后重新导出。
- `nai_size_requires_multiple_of_64`：明确尺寸不满足 NAI 的 64 倍数要求。
- `nai_sampling_parameters_out_of_range`：开启覆盖后，步数不在 1–50 或 CFG
  不在 0–30。可关闭参数覆盖，使用 NAI 工作流本身的设置。

账户认证、额度不足和远端生成失败需结合 ComfyUI 的 NAI 扩展日志检查。
AstrBot 的 ComfyUI 地址仍填写 ComfyUI 服务，不填写 NovelAI 网站地址。

## 会话打码

当前 `autofilter2.json` 将 `GrowMask` 的遮罩扩张值设为 `15`；若打码边缘
范围与旧版本不同，先检查工作流文件是否为当前版本。打码失败时插件不会
把未打码原图发回聊天，具体节点错误应从 ComfyUI 执行记录排查。

若提示 `UltralyticsDetectorProvider` 找不到 `bbox/censor_detect_v1.0_s.pt`，
到 [模型发布目录](https://huggingface.co/deepghs/anime_censor_detection/tree/main/censor_detect_v1.0_s)
下载 `model.pt`，改名为 `censor_detect_v1.0_s.pt`，并确认它位于
`ComfyUI/models/ultralytics/bbox/`，而不是插件目录下。

## `/anm` 没反应

若 `/anm term_preview`、`term_translate`、`term_verify` 或 `term_import` 意外开始生图，说明高优先级命令硬路由仍运行旧代码：它把未知 `/anm` 后缀当作生图描述。更新并重载包含这些硬路由的插件后，预览和导入预览只返回数量，翻译与审核命令只调用 AstrBot provider；缺少参数时应回复用法，不应调用模型或 ComfyUI。

先确认 AstrBot 是否收到消息。

如果 AstrBot 日志没有新消息，通常是聊天平台适配器、NapCat 或 OneBot 连接问题。

如果 AstrBot 收到消息但插件没有响应，请检查：

- 插件是否启用。
- 用户是否被权限配置拦截。
- 指令是否写成 `/anm`、`/anima` 或 `/comfyui`。

## ComfyUI 离线

**2026-11-06：ComfyUI 开着，生图却提示未运行或无法连接。** 当天四次失败记录的
`connection_issue` 均为 `api_read_timeout`，具体是 `/system_stats` 的
`ReadTimeout`（`read timeout=10`）；现场进程、端口与 `/queue`、`/system_stats`
探测正常。`/system_stats` 会查询 GPU 与内存，但这些证据不能证明历史超时一定卡在
GPU 查询，也不能把读取超时等同于进程未运行。

生图就绪检查现与手动诊断分开：CLI `status --quick` 只请求 `/queue`，并验证
`queue_running`、`queue_pending` 都是列表；`status --readiness` 在此基础上定向请求
`/object_info/UNETLoader`、`/object_info/CLIPLoader`、`/object_info/VAELoader`，
只检查原有三个必需模型，不获取全量节点清单，避免无关扩展拖慢模型检查。两者均不查询
GPU 统计或额外做 DNS 诊断。没有近期完整验证缓存时，生图使用 `--readiness`；有有效
缓存时配合 `--quick` 检查存活，保留原有 300 秒缓存、读取超时重试与缓存恢复规则，
不修改配置默认值。本次现场全量 `/object_info` 曾等待 60 秒超时，而三个定向接口均在
约 0.06–0.13 秒成功；这是另外的现场现象，历史四次失败仍以 `/system_stats` 记录为准。

失败类型现在分别记录，避免把所有检查失败都显示成离线：

| 任务错误 | 含义与处理 |
| --- | --- |
| `comfyui_busy` | API 读取超时，且重试或有效缓存未能恢复；即使开启 `auto_start` 也不重复启动进程。 |
| `comfyui_configuration_invalid` | API 可达，但完整模型检查发现所需模型不可用。 |
| `comfyui_check_failed` | 辅助检测程序失败或无法识别的检查错误，先查看具体诊断。 |
| `comfyui_offline` | 真实连接失败；仅这一类按原有权限和配置进入自动启动流程。 |

排查时读取任务的 `comfyui_status`：除 `connection_issue`、`connection_hint`、
`error` 外，失败记录还保留 `stderr`、`returncode`、`capabilities_checked`、
`health_endpoint`、`system_stats_error` 与 `unet_available`、`clip_available`、
`vae_available`，据此区分辅助程序退出、API 超时和模型配置问题。
手动 `/anm 状态` 保留全量节点与 GPU 诊断；统计查询异常只记录 `system_stats_error`，不否定已经
成功的 API 与模型检查。CLI 也已延迟导入图片及生成依赖，状态检查不依赖 Pillow 加载。
本次修改须重载插件后生效；未完整验收收费生图，也不保证消除全部 API 停顿。

若本机 `http://127.0.0.1:8188/system_stats` 正常，但最近任务的
`comfyui_status.error` 为 `empty_tool_output`，需要检查辅助子进程的 stderr。
2026-10-15 的实例是在请求 API 前导入工作流时报
`ModuleNotFoundError: No module named 'nai_text'`，被就绪检查归为离线。
原因是 CLI 入口在导入工作流依赖后才加入插件根目录；现已将路径初始化移至所有
本地 helper 导入之前。该修复随下一次辅助子进程启动生效，无需修改连接地址或
重启 ComfyUI。回归从插件目录外启动真实 CLI，清除继承的 `PYTHONPATH`，覆盖
帮助入口、快速存活检查及完整模型检查；真实本机状态检查不提交生图。

确认：

- ComfyUI 正在运行。
- `comfyui_base_url` 是 AstrBot 能访问到的地址。
- 跨机器部署时防火墙没有阻断端口。

可以在聊天中发送：

```text
/anm 状态
```

## 图片没有发回聊天

确认：

- `send_result_to_chat = true`
- ComfyUI 生成了图片。
- 平台适配器允许发送图片。

如果日志显示生成成功但发送失败，优先检查 OneBot / 平台适配器。

查看画师组出现 `NetworkError` 属于合并转发阶段：不等于画师组数量超过平台上限。OneBot 会把图以 Base64 放入单次请求，图片体积、节点数或适配器连接超时都值得排查。插件对聊天预览缩图，并在失败时记录 `nodes`、`image_base64_bytes` 和可用的网络错误原因；如仍失败，请对照同一时间的 OneBot 日志，或在 WebUI 的「画师组管理」逐张查看。

## 参考图拿不到

请直接带图发送，或引用一条包含图片的消息后再使用 `/anm`。

如果提示“检测到了图片消息，但没有成功下载/保存参考图”，说明插件看到了图片消息，但平台没有返回可用图片数据。可以稍后重试，或改用引用图片消息。

## 法术解析读不到提示词

只有部分图片会保留生成信息。

如果图片经过 QQ、微信、网页或截图工具转码，生成信息可能已经丢失。PNG 原图更容易被解析。

## 联网搜索没有生效

联网搜索需要 AstrBot 全局 Tavily key。

搜索失败会自动降级，不会中断生图。

## 返回了生成方案却提示“模型拒绝了生成”（2026-11-11）

23:00:45 的任务 `aeb774a3a2d64d7cbfa88975265beb76` 已收到 NAI `-r` JSON，包含两个角色实例、坐标和文字绑定。旧拒绝检测在结构解析前扫描整个回包，将 `source_text` 内角色台词的“对不起……不能……”判成模型拒绝，导致提前停止。

现将普通七字段与 NAI/旧多人生成 JSON 内的分析、描述、原文引用和台词视为数据，仅对结构外的助手回复检查拒绝。截断或损坏的生成结构仍进入原有校验与修复流程；独立的中英文拒绝回复和 JSON 错误回复继续停止。空回复降级重试也执行同一拒绝检查。真正拒绝时同时记录 `llm_failed=true` 和 `llm_error=model_refused_generation`，任务摘要据此生成 `llm_ok=false`。

查看同一任务的 `nai_character_plan_initial_raw`、`model_refusal_head` 与结构/文字校验结果，区分拒绝措辞属于模型自身还是画面内容。更新后须重载插件才会用于新请求。离线回放验证拒绝判定及正常提示词管线，未提交新的 ComfyUI/NAI 图片。

## 生图提示“LLM 返回为空”/“empty_llm_response”

提示词构建 LLM 返回空内容时，插件**不会**再把你的中文原文直接丢给 ComfyUI，
而是先做一次“关闭深度思考”的降级重试；若仍为空，则中止本次生成并返回
`empty_llm_response`。这是为了防止中文原文被当作 Danbooru 标签导致生图失败。

常见成因：

- **深度思考占满 token 预算**：开启深度思考时，思考模型可能把全部
  `prompt_builder_max_tokens`（默认 1000）消耗在思考链上，没有留下可见输出。
  插件现在会自动关闭深度思考重试一次。
- **思考链卡在 `Count` 决策上**：实测日志里思考模型会反复核算
  `Count` 与 `Characters` 是否一致（例如“如果我们写 Characters: ... 就重复了”），
  在输出阶段前耗尽 token 而被截断。为此内置模板把 `Count` 改成“一步查表”
  决策（`Count` 人数直接等于 `Characters` 项数，扶她计入女生人数），并禁止
  反复核算；系统提示词同步强化了这一规则。
- **回复内容不在 `completion_text` 字段**：部分提供商会把可见回答放在
  `reasoning_content`、`content`、`messages` 等字段。插件已兼容这些常见字段。
- **上游服务波动**：LLM 服务超时、限流或异常返回空串。可稍后重试。

处理建议：

- 适当调大 `prompt_builder_max_tokens`（如 1500-2000），给深度思考留出输出余量。
- 检查所选模型是否支持深度思考；不支持时建议关闭
  `prompt_builder_deep_thinking_enabled`。
- 即使 LLM 输出的 `Count` 与 `Characters` 不一致，单人结构化路径也会用
  角色清单的长度做确定性兜底，把错误人数 tag 替换为 `Npeople` 后继续，
  不会再把错误的 `2girls, futanari` 折叠成缺少人数锚点的 `futa with female`。
- 混合性别 Count 按各性别数量相加核对；`1girl, 1boy` 对两人 roster 是合法值，
  不会仅因任一单项不是 `2` 而被误修复。
- 若问题持续，把日志中 `prompt builder LLM returned empty content` 附近的内容
  提供给作者排查。

## 生图提示 `invalid_structured_prompt`

这表示 LLM2 的七字段外壳或人数锚点不完整，不是 ComfyUI 工作流的
`node_errors`。当前硬校验检查七个命名字段是否齐全、同名字段有无冲突值，以及 `Count`
是否包含有效人数 tag；完全相同的重复字段会折叠成一份。七个字段是 `Count`、`Characters`、`Copyright`、
`Identity`、`Details`、`Tags` 和 `Nltags`。
Identity/Details 不会再因为角色名没有位于分句开头而令整份回复失败：照片分镜
中的唯一角色名可用于归属，无角色名的后续分号句继承上一明确角色，仍无法归属
的文字会保留到 Nltags。
`Characters` 留空也不等于 `no humans`：当画面只有匿名、裁切或被景深遮蔽的
人物时，只要 `Count` 有有效人数锚点，七字段回复仍然合法；其可见特征可以写在
`Tags` 和 `Nltags`。只有真正没有人物时才使用 `no humans`。

结构确实不完整时会带着具体错误和第一次回复重试一次。开启
`debug_prompt_enabled` 后检查：

- `prompt_llm_initial_content`：第一次 LLM2 回复；
- `structured_initial_validation_errors`：初次结构错误；
- `prompt_llm_retry_content`：格式重试回复；
- `structured_retry_validation_errors`：重试结构错误；
- `prompt_llm_accepted_attempt`：最终采用 `initial` 还是 `retry`。

这样查看 final prompt 时，不会再把被拒绝的初稿误认为它的直接输入。

## 明确指定新服装，却混入角色默认衣柜

例如“爱音和祥子都穿婚纱”最终仍出现 `haneoka school uniform`，不要只检查第二次 LLM 的输出。当前流程应先由第一次 LLM 为每名角色建立服装计划，再由 `WardrobeAuthority` 把未选中的角色缓存衣柜标为陈旧，并在所有后续通道中移除。

先区分 default 是否本来就该被读取：

- “爱音穿连体式泳装，祥子穿分体式泳装”：两人都应为 `creative_fallback/resolved`，默认衣柜都应进入 stale，不能出现在角色有效服装中。
- “爱音穿常服，祥子站在旁边”：爱音使用明确 casual；祥子没有基础服装，应为 `default_reference/unspecified`，默认衣柜可作为祥子的软参考。
- “爱音的裙子变蓝色”：应为 `default_reference/unspecified` 并带换色 patch；default 是修改基线，不是必须原样恢复的套装。
- “爱音穿羽丘夏季校服但没穿短裙”：应使用命名套组及删除 patch，不应再读取爱音 default。

若构图属于头部/脸部、上半身、cowboy shot、肚脐、下半身、腿/大腿/臀部、足部、手部或头部出框，`composition_omitted_tags` 应列出该视域下被省略的档案 tag；“上半身肖像”“只拍到腰部以上”等表达也应在 LLM2 前产生省略项。具体省略 tag 不应再出现在 LLM2 的 `Per-character clothing evidence` 中；最终 `Details` 若仍出现 `green pleated skirt` 一类带修饰词的画外服装，说明后置 prose 权限过滤失效。若原文只是“下半身没穿”等服装修改，则不应产生构图省略项；出现时说明 framing 误判。

开启 `debug_prompt_enabled` 后检查最近任务摘要：

1. `semantic_character_outfits` 应同时包含两名角色的婚纱计划；“双方、两人、都、both、all”等共享范围必须展开到每个目标角色。
2. `explicit_wardrobe_evidence` 应为 `true`，`wardrobe_source` 不应是 `configured_default`。
3. `wardrobe_authority.selected_tags` 应包含本次婚纱标签；`stale_cached_tags` 应包含未选中的校服缓存。
4. 已有逐角色计划时，`outfit_summary_source` 应为 `suppressed_by_character_authority`。
5. 给第二次 LLM 的任务书、七段输出、`required_profile_tags`、`required_core_tags` 和最终 prompt 都不应再出现陈旧校服。

本地 Danbooru 查询不可用时，第一次 LLM 仍应运行；只会跳过本地证据匹配/验证。LLM1 本身不应输出候选 tag。如果更新代码后摘要仍只有 `danbooru_semantic_status=profile_cache`、且 `semantic_character_outfits=[]`，优先确认插件是否已经重载到新版本。

注意两个显式绕过入口：raw / 无优化模式不经过服装权限流程；`#` 后的手工尾缀会原样插回，也不会被 `WardrobeAuthority` 清理。若冲突 tag 来自这两处，需由用户自行删除。

对于“角色 A cosplay 角色 B”，检查 `wardrobe_resolution_states`、`semantic_character_outfits` 和 `source_grounding_tags`。LLM1 正常时会在 A 的 `clothing_source` 中原样返回 B；即使 LLM1 给了错误 wardrobe 意图，主机也会对明确的“A cosplay B / A 穿 B 的衣服”逐角色修复为 `outfit_source`。普通文字请求不得出现旧换装块的“最终主体必须是固定角色”；只有参考图/搜索换装仍可进入旧路线。若句式本身无法确定穿着者，才保留 `explicit_but_unresolved`，且不得恢复目标默认衣柜。

新 LLM1 原始结果应是 `characters[].name / aliases / clothing / clothing_source / clothing_changes / appearance_changes`，不应再看到 `wardrobe.kind` 指令。`name` 应是原文中的角色实体短语；`aliases` 只列与它明确构成同一 `A（B）` 对的别名。宿主最多保留 22 名可见角色；原文明示“6 个角色 / 六人 / 4girls and 2boys”等人数而回复只有 4 项时，`semantic_plan_validation_errors` 应出现 `characters must contain exactly 6 visible characters; got 4`，随后 `semantic_plan_attempt_count=2`。若原始回复已有 6 项而解析后的 anchors/plans 只有 4 项，说明仍在运行带历史 `characters[:4]` 截断的旧代码，应重载插件。修复失败时仍保留初稿中可解析的部分。旧日志里的 `wardrobe.kind/source/anchor_id` 是兼容格式，不应据此修改当前提示词。

`clothing_changes` 的标准槽位是 `upper_body.primary / lower_body.skirt / one_piece.dress / outerwear / headwear / face_accessory.mask / handwear / legwear / footwear / lower_body.all / misc`。例如真实返回中的 `operation=removed, slots=[mask]` 与 `slots=[boots]` 会分别归一为 `remove face_accessory.mask` 和 `remove footwear`；未知但非空的槽位归入 `misc`。若操作、颜色或 `source_text` 仍无法校验，`semantic_plan_validation_errors` 必须出现具体错误并触发一次修复，不能只在最终计划中悄悄消失。检查给 LLM2 的 `Per-character clothing evidence` 是否保留 `Changes:` 和原始用户证据。

若最终出现一整段 `character wears <档案全部组件>`，或 `global_outfit_reinforcement_tags` 非空，说明仍运行着旧的自动注入代码。当前结构化路径必须让 `global_outfit_reinforcement_tags=[]`，并且 `controlled_character_outfit_detail` 只过滤 LLM2 的原始 Details，不再拼接 `effective_tags`。`effective_tags` 留在摘要中仅用于证明 LLM2 看到了什么证据、以及本地应过滤哪些冲突，不等于最终必须输出。

新协议不再要求 LLM1 输出 lookup role 或候选 tag；它只保留 source 原文，由主机匹配命名衣柜。若调试日志仍出现带 `lookups` 的旧兼容响应，role 写反只在“唯一 lookup 且所有引用 wardrobe kind 一致”时安全归一化。命中衣柜后应看到 `complete_named_profile=true` 和完整 `effective_tags`。最终 `Nltags` 出现中文也不是 LLM2 的正常结果：resolver 的 `missing_descriptions` 只能进入 LLM2 上下文与摘要，不能由主机直接拼接到最终文本。

真实模型回归位于 `tests/live/test_deepseek_prompt_e2e.py`。普通 `pytest` 会明确跳过，避免无意产生模型费用；在 AstrBot 当前 provider 和密钥可用时，用 `ANIMA_RUN_LIVE_LLM_E2E=1` 运行。它不伪造 LLM1/LLM2 输出，直接经插件 `PromptPipeline` 调用当前 DeepSeek provider，并验收最终 `final_prompt`。该组属于“真实模型提示词管线 e2e”，仍不提交 ComfyUI 生图，不能冒充包含工作流执行和图片下载的全系统 e2e。

若同一个触发别名反复生成角色视觉档案，对照由 `semantic_plan_raw` 的 `name` / `clothing_source` 转换出的内部 target/source anchors 与已有档案的 `sourceTags`。最长边界别名命中后，实际语义查询应使用已有 `sourceTags`，新鲜档案的当前请求组件也应直接来自保存的 `tags`；日志出现 `refusing duplicate outfit profile alias` 表示本地查询仍返回了冲突来源，但写入已被拒绝。旧版本已经形成的冲突条目不会被自动删除，以免误删人工维护档案，应在服装词库页面确认正确 canonical source 后手工合并或删除。

若“角色穿演出服/夏装/冬装”只得到泛化服装描述，检查 `requested_outfit_mode` 和 `semantic_character_outfits`。前者应分别是 `stage_profile / summer_profile / winter_profile`，后者应保持同一 wardrobe kind、`resolution_state=resolved`，并在 `effective_tags` 中出现该角色相应 qualifier 档案的组件。`danbooru_semantic_source_outfit_profiles` 中的 qualifier 也应一致。只有日志显示档案命中、但逐角色计划仍是 `creative_fallback`，说明运行的仍是旧版变体绑定流程；保存代码后重载插件再复现。“站在舞台上”和“演出结束后”不应产生 `stage_profile`。

## 衣柜命中但角色名变成拼音

2026-09-13 18:56 的“粥祥”记录命中本地档案，但 LLM2 的权威 roster 只有爱音与基础祥子，同时把粥祥列为 unresolved；最终 `zhouxiang` 保留在角色及叙述中，正确完整 tag 仅被额外追加。当前在本地证据合并后将精确确认的 owner 绑定回可见 anchor，摘要 `confirmed_character_bindings` 应包含“粥祥 → togawa_sakiko_(master_of_melodia)”。LLM2 收到同一映射，输出后校正唯一可确定的改名并核对缺失身份；无法唯一对应则重试，重试仍不满足时停止生成。检查 `structured_initial_validation_errors`、`structured_retry_validation_errors` 和 `character_resolution_statuses`；已修正角色应为 `semantic_confirmed`。这是按本地 owner 配置执行，不把任意服装 source 当作角色，也没有硬编码“粥祥”的拼音。

## Identity 出现错误发色、瞳色或来源角色外貌

### NAI `-r` 写出了短发，最终却变成长发

先对照同一实例的 `semantic_plan_raw`、`nai_character_plan_raw` 和 `nai_characters[].prompt`。前两项需要开启提示词调试。若第二阶段写出了新值，但第一阶段没有为该人记录对应的 `appearance_changes`，外貌过滤会把新值当作与档案冲突的猜测，随后补回已表达维度的档案标签。空数组符合 JSON 结构，单凭结构通过不能证明外貌已提取完整。

任务摘要的 `nai_appearance_profile_corrections` 在档案过滤实际删除片段时记录角色名、从 0 开始的实例下标、绑定的 anchor、已开放的维度、删除片段和这一步补入的标签。按实例下标核对写作者输出，不能把人物出场顺序当成 anchor 编号。明确不可见的特征另查 `appearance_omissions`。

第一阶段初稿和修复稿都要求逐人检查姓名前的连续修饰语。重载后对新请求生效，不会改写已保存的档案。若规划仍漏项，后处理仍按已有权限执行。

### 背面或裁切人物被补回画外外貌

当前模型任务书要求仅写本图可见的外貌；普通 Identity 和 NAI `-r` 不再用整份档案补齐未写出的维度，旧多人的空 anchors 也不触发整串固定外貌恢复。先比较模型原始输出与最终结果：原始输出没有眼睛、最终却有时应查补回通道及运行版本；原始输出本来就写了不可见眼睛时是模型判断问题。背向但回头、侧脸或镜面露眼不应一刀切删除。低 CFG 开启时另看 priority tags 及其角色可见性上下文。raw/`#`、人为画师或质量配置中的词仍按原契约处理。完整改动与验证边界见 [NAI 角色转换与外貌可见性](新增计划-NAI角色转换与外貌可见性.md)。

### 明确“不画眼睛”却仍出现 `grey eyes`

先看 `semantic_plan_raw` 的对应角色 `appearance_changes` 和摘要 `appearance_omissions`。角色视觉档案中的 `grey_eyes` 是正常基线；用户明确要求眼睛不可见时，必须得到该角色的 `eye_color/omit`，而不是把“无眼睛”当成新的瞳色。旧 planner 对同一原文输出 `eye_color/replace` 或错误的 `face_accessory.mask` 时，主机会从可定位的明确缺席证据归一为 `omit`；错误维度还会触发一次修复请求。

`llm_prompt` 中被省略角色的稳定外貌列表不应再含其瞳色，最终结构化 `Identity`、`Details`、`Nltags` 也不得补回。NAI `-r` 还要检查 `nai_characters[].prompt`，因为专用第二阶段直接写每个可见实例的提示词；同画面未省略眼睛的其他角色仍可保留自己的瞳色。`#` 手工尾缀和原样模式属于直通，不执行上述权限。

例如爱音视觉档案是 `grey_eyes`，用户只要求 Teto 风格的粉色双钻头发型，但最终 Identity 出现 `yellow eyes`。这不是服装 tag 冲突，应分别检查三层证据：

1. `danbooru_semantic_character_appearance_profiles` 或 `semantic_character_outfits[].appearance_tags` 是否仍是目标角色自己的稳定外貌，而不是 cosplay 来源角色的外貌。
2. 给第二次 LLM 的完整提示中，`Character-scoped stable appearance authority` 是否按穿着者列出档案；命中的固定角色辅助提示是否已经被最新档案重建，不再携带陈旧瞳色。
3. 最终 `structured_identity_blocks` 是否只保留用户明确修改的外貌维度，并恢复未提及维度的档案值；同时检查 `structured_detail_blocks`、共享 `Tags` 和最终 prompt，确认它们没有重新带入同一未开放维度的竞争特征。

当前外貌裁决单位是“角色 × 维度”，不是整份 Identity。只改发型不会解锁瞳色，只改 A 的瞳色不会影响 B。检查 LLM1 对每条修改给出的 `operation`：`replace` 应排除该维度旧值，`additive` 应保留兼容旧值并加入新值；主机不再靠固定中文关键词决定两者。用户没有提瞳色时，LLM 写出的黄眼、蓝眼等冲突描述必须被删除。writer 已正确表达的稳定外貌应保留自然语言，主机只纠正已表达维度的冲突，不补齐模型未表达的维度，也不应在最终提示词末尾再次盲目拼入整份档案。

若 LLM2 输出 `blonde and blue hair`、`yellow and green eyes` 这类并列描述，还要确认拆分后的孤立颜色词没有残留。程序会让孤立颜色继承右侧 `hair` / `eyes` 维度后再应用同一权限，不能把 `blonde` 或 `yellow` 当作不受约束的普通特征。

若括号英文翻译被误识别成额外角色，同时检查 `semantic_plan_raw.characters[].name` 与 `aliases`。角色实体和别名必须在原文中精确构成 `name（alias）` 或 `alias（name）`；仅仅出现在同一句、作为 `name` 的子串或位于另一项特征旁边均不得升级。匿名描述如“有着巨乳（huge breasts）的粉发美少女”应得到 `name=粉发美少女, aliases=[]`。新角色仍不需要本地预先确认，只要这个语义绑定与原文相邻关系都成立，就会继续进入 resolver 与学习流程。

## 女性角色被错误写成扶她

NAI `-r` 同样检查 `sexual_trait_authority` 与原始用户输入。只有正向明确要求才追加 NAI 扶她写作规则；参考图反推或引用补充中的 `futanari` 不得开启权限。扶她人数在全局，特征只在所属角色框；普通色气模式仍由配置/触发词决定，不能据此给同伴新增性征。未经要求的中文“扶她”等断言也会被过滤。
色气指引与普通七字段仍共用一份完整文本，NAI 末尾服装权限改用等价的精简英文说明。若 `sensual_mode=true` 但专用任务书仍只有旧英文一句，先确认插件重载；若为 false，检查 `sensual_mode_enabled` 与自定义 `sensual_mode_markers`。最后的服装权限块应出现在色气指引之后，防止表现力要求恢复被删除服装。

先检查 `semantic_plan_raw` 与角色视觉档案。如果两者只有正常发色、瞳色、胸部尺寸等信息，而 `prompt_llm_initial_content` 首次出现 `futanari / futa with female / penis / erection`，错误来自第二阶段模型，不是角色档案。当前默认任务书不会在普通请求中展示扶她示例；只有用户原文正向明确写出扶她时才动态加入计数规则。

结构化路径还会记录 `sexual_trait_authority`。其中 `futa_allowed=false` 时，LLM2 自行添加的扶她 Count、Identity、Details、Tags 和 Nltags 会被移除；`male_genitals_allowed=false` 时同样移除未经正向要求的男性生殖器内容。自慰、色情场景、体位、服装、贫乳或巨乳都不能单独开启这些权限，“不是扶她”“不要出现扶她”属于明确否定。用户在 `#` 后手工添加的原样 tags 不受此门控。

旧版本内置模板若已保存到配置，插件重载时会通过模板指纹迁移到当前默认模板。真正由用户改写过、且不匹配历史内置指纹的自定义模板不会自动覆盖；这类模板若仍常驻列举扶她和阴茎示例，应手工清空“主提示词模板”以恢复内置规则。


## 角色服装学习混入多人图，或只有 3 个聚类样本

检查档案 `evidence` 中的 `sample_mode / total_posts / selected_posts / focused_posts`。旧版 `casual_filtered` 允许缺少人物归属的整图 tags 参与统计，`single_character` 也可能只是最小角色标签组合，不能据旧模式名证明是单人图。页面中的“聚类样本”表示参与最终服装统计的帖子数，不表示不同服装套数，也不是视觉模型看过的图片数。

新采样会排除多人证据、分页补样并对重叠帖子去重。聚类少于 6 个样本时返回 `casual_evidence_insufficient` 等状态，不自动建档。日志 `outfit learning` 会列出 fetched、accepted、focused、rejected、queries 和 errors；网络失败与确实缺少帖子应结合 errors 区分。成功档案也保存样本标识和查询记录。完整边界见 [学习样本的归属与支持度](角色视觉档案与服装优先级.md#学习样本的归属与支持度)。

已有服装组件和带 `appearance_manual_override` 的外貌不会被自动刷新覆盖；新采样成功也不代表页面中的旧组件已经被替换。应先核对并修订旧档案，不能只通过重载插件期待错误外貌自动消失。


角色 Wiki 的“casual outfit”说明与帖子 `casual` 标签不是同一数据源。页面有常服说明和示例，不代表示例帖子带 `casual` 标签。当前自动学习仅统计帖子，尚未接入可稳定访问的 Wiki 资料渠道；HTTP 403 / Cloudflare 验证失败不能作为“角色没有常服资料”的结论。Wiki 获取能力未解决前，不应声称已完成基于该页面的自动学习。

通过词库页面成功保存（包括删除档案）会清理内存中的服装采样缓存，避免立即重试仍复用旧的成功结果或十分钟失败结果。角色标签查询缓存保留。只清空档案中的 tags 仍属于编辑现有档案，不等于删除该条档案并重建。


## 本地有 S:P 标签，但角色没有自动建档

2026-09-09 的三次记录中，前两次括号英文是 `S:P little night`，第三次已改为正确的 `S:P little knight`，但角色仍出现在 `danbooru_semantic_missing`。本地词典实际包含 `s:p_little_knight`；失败发生在采样之前：括号角色别名的旧字符规则不允许 `:`，因此即使 LLM1 正确返回 aliases，也会被主机丢弃。已有 I:P 档案可通过缓存角色匹配继续使用，不能据此判断新角色入口正常。

当前括号角色别名与普通候选使用一致的标点范围，保留 `:`、`!` 和作品消歧括号。别名候选直接绑定到原角色的 `target_1` 等 ID，服装计划继续引用同一个角色，不再另建一个英文角色项而留下未解析的中文项。明确括号配对与本地验证仍然必需；`little night` 这类拼写错误不会被硬编码成正确角色。

resolver 内部继续保存 canonical tag `s:p_little_knight`。2026-12-11 起删除最终格式层的自动反斜杠转义：最终输出 `s:p_little_knight`，作品消歧括号直接保留为 `(series)`；完整权重表达式（例如 `(watercolor:2)`）、已有反斜杠和 `#` 手工尾缀保持。未转义名称是当前预期行为，不再是未加载修复的标志。

验证时应同时看到 `anchor_tags` 中原角色 ID 对应 `s:p_little_knight`，以及后续服装采样调用。修复后的只读实测由 Safebooru 回退取得 46 条帖子，其中 27 条通过筛选；这证明本次可以进入采样，不等于这些统计组件已经经过逐图视觉或 Wiki 校验。接口可用性仍可能变化。


## Master of Melodia 没有学到，反而使用校服

2026-09-12 的三份任务记录分别出现：括号造型被拆成普通别名、完整来源被基础角色缓存覆盖、简称来源未解析。完整来源应保持 `togawa_sakiko_(master_of_melodia)`，不能变成 `togawa_sakiko`。修复后该 tag 在在线回退中确认为普通分类，作为独立服装来源采样；不会作为角色或作品 tag 注入。只读实测取得 56 个聚类样本，未改写运行中的衣橱。

重载插件后用“丰川祥子穿着togawa sakiko (master of melodia)的衣服，站立”复现。查看 `danbooru_semantic_outfit_sources` 是否是完整来源，以及 `semantic_character_outfits` 的组件是否来自新造型。旧的错误档案不会自动删除，手工服装组件仍受保护。页面现在支持自由服装名称、所属角色和学习来源；详细字段与限制见 [自由命名衣橱](角色与服装配置工作流.md#自由命名衣橱与完整造型标签2026-09-12)。

## 背景与通用名词参考（2026-10-13）

普通优化与 NAI `-r` 不再根据地点词或 marker 强制补白底、删除场景。默认任务书要求无背景需求时仅简单白底，隐含环境需求交给模型判断。看 `llm_prompt` / `nai_character_plan_prompt` 中的原文以及原始回复；`background_mode` 只反映诊断标记，不能用它证明模型正确理解背景需求。没有 marker 不触发重写。自定义普通模板仍收到更新后的背景策略，但模板自身相反指令应由用户修订。

`danbooru_explicit_term_tags` 保留旧摘要键名，仅代表名词命中参考，不是硬约束。`danbooru_term_fallback_tags` 恒为空；`nai_missing_noun_tags` 只是精确 tag 覆盖诊断。错误匹配后模型未采用、正确匹配后模型遗漏，都不会再被宿主补入。角色身份、衣柜和外貌维度权限仍分别运行。Toolbox 词库导入与恢复见 configuration 的“Toolbox 现成词库”。


NAI 同身份多格若报 `nai_character_plan_missing_instance_source` 或 `nai_character_plan_missing_instance_anchor`，表示无法把已知修改/不同衣柜安全绑定到某个格子；不会按名字或数组顺序猜归属。检查 `nai_character_plan_raw` 的 `source_text` 和 `anchor_id`：必要原文片段必须真实存在，共享与局部条件可用片段数组。必要片段虚构报 `nai_character_plan_ungrounded_instance_source`，错误本地 anchor 报 `nai_character_plan_invalid_instance_anchor`；当前此类具体结构错误停止提交，不退回旧 writer。身份唯一、重复实例没有待区分的修改，或没有匹配的本地计划时，无效可选引用只从角色数据移除并记入 `nai_dropped_instance_sources`，不触发重试或停止。2026-10-13 22:18 的三人请求中，模型将并列主语和共享动作拼成不连续的“蛇妖若叶睦的挑逗”，旧版因未区分必要与可选证据而误拒绝整个布局；当前此类辅助改写不会授予新权限或阻断请求。`nai_character_plan_visible_outfit_source` 表示模型把仅用于服装参考的已确认来源升级为可见人物；原文同时要求该来源人物出现时允许成为角色框。

## 已知别名偶尔缺人或角色框直接使用中文名

先对照 `danbooru_semantic_character_appearance_profiles` 与 `confirmed_character_bindings`；命中档案不等于已被第一阶段列为可见角色。NAI `-r` 继续检查 `nai_identity_mentions`、`nai_anchor_roles`、`nai_local_profile_references`、`nai_bound_local_profile_references` 与 `nai_identity_review`。来源身份也可以独立出场，但不能仅凭缓存命中加入画面。未出场的已知名字须有带上下文的原文引用和 donor/quoted/offscreen 分类；遗漏会触发一次身份修复，修复失败则停止。错误及次数保存在 `nai_identity_initial_validation_errors / nai_identity_retry_validation_errors / nai_character_plan_attempt_count`，文字修复与身份修复共用一次重试。

已返回的唯一精确别名会先绑定 canonical 再过滤外貌。基础名与带后缀的变体同时出现时，外貌查询优先精确匹配；真正的别名冲突仍不会猜。若需要分析模型当时为何做了某个语义判断，仍应启用 debug 保存原始两阶段回复；新增摘要只记录身份分类与证据，不代替完整原始输出。中性复现与反例见 `tests/test_nai_identity_review.py`。
