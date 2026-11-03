# NAI `-r` 台词重复修复（2026-11-03）

报告任务：`68fc125429bb4589abcf22c60cb9d8e4`，21:47:58，原文 `-r 祥子把爱音按在床上，祥子说着“来接吻吧～”`。

## 失效路径

命令入口 → generation task（拆手工尾缀、保存本次原文）→ PromptPipeline 提取独立文字 occurrence → LLM1 角色/服装意图 → 本地身份、衣柜与外貌权限 → `-r` LLM2 全局/实例及 `text_regions` → 归属校验与视觉权限过滤 → `finish_regions` 追加位置句和 `Text:` → NAI 工作流独立转换节点 → ComfyUI 提交/history/下载 → 聊天交付。

这次 LLM2 人物正文抄了一份台词，placement 又写了一份引号原文并附一个相同 id 的 token。旧宿主还原全部引用后追加原生尾段，使同一次 occurrence 在正确的祥子框中有四份原文。原有 `remove_misplaced_references` 只处理错误人物/全局中的越界副本；不能解决正确 owner 内的重复。任务书也同时要求正文和 placement 引用 token，合法输出本身就可能多次还原。

## 本次契约变化与职责对照

| 职责 | 修复后位置/行为 |
| --- | --- |
| LLM1 角色、服装、来源与外貌修改 | 不改变第一阶段输入、协议或调用次数 |
| LLM2 可见实例、英文 tags 与中文完整句子 | 保留原完整任务书；正文继续描述说话、表情、关系和布局 |
| 文字原文与 occurrence | 原始用户请求仍提供不可变 id、原文、字符位置和上下文；同字不同 id 不去重 |
| 说话人/接受方、画格、表面、气泡、位置、颜色及样式 | 仍由原 `text_regions` 和完整 placement 表达，全部位置句仍进入生成文本 |
| 原文的输出通道（本次明确变更） | 不再要求正文抄 token；placement 用自己的 token 绑定。宿主将正文/位置句内已知 token、整段精确引号原文转成不含原文的指代，原文只在所属尾段写一次 |
| 同作用域多段 | 按尾段出现顺序标第1/第2段文字；base 与各实例独立编号 |
| 衣柜/外貌、可见性、动作所有者与方向配对 | 不改变现有权限、后处理顺序及降级边界 |
| 结构/文字修复 | 继续共用原有一次修复；修复继承完整任务书和同一 system |
| 视觉词反例 | 不裸替换 `red hair` 中的 `red`，不匹配更长引文子串；明确 ignore 的候选仍恢复视觉内容，不追加文字尾段，即使与有效文字同字 |
| 普通七字段、raw、关闭优化、手工 `#` | 保留原有行为；本次单通道只作用于显式 `-r` 优化 |
| ComfyUI/转换/交付 | 无变更；最终转换前输入核对过，未提交图片 |

`nai_text.before.py` 保存本次修改前的工作区文件（含此前未提交的提示词中文化），不是 Git HEAD；未回滚用户已有更改。`reported.before.json` 保存该任务的实际写作任务书、原始回复及最终人物框，`reported.replay.json` 保存当前完整 PromptPipeline 回放结果和实际工作流文字输入。

## 已执行验证

- 真实失败回复通过完整 PromptPipeline 回放，两次模型调用由原日志回复回放，未调用外部模型；同一台词在祥子框内从 **4 份变为 1 份**。base、爱音框不含该台词，工作流转换前的人物输入与最终框一致。
- `tests/test_nai_text.py`、`tests/test_nai_text_single_payload.py`、`tests/test_nai_workflow.py`：**149 passed**。覆盖人物/base 多段、局部顺序、同字同/不同 owner、特殊字符/换行/Text:、ignore、短视觉词和更长引文、原样/手工尾缀及普通七字段。
- 独立新增回归先在旧实现取得 **10 failed / 3 passed**；补齐 ignore 边界后新实现独立回归 **15 passed**。
- 另含 `tests/test_prompt_direct_writer.py` 的较宽检查为 **201 passed / 2 failed**；两个失败是已有英文任务书字面断言未同步此前中文化。使用本次修改前的 nai_text 与恢复本次新增行之前的 prompt_pipeline 在内存回放，两项仍失败：`test_partial_planner_keeps_all_local_profiles_without_fixed_character_hints`（`stable appearance`）、`test_unplanned_visible_wearer_keeps_new_garment_without_default_restore`（`explicit clothing unresolved`）。本次没有修改这些既有测试或扩大修改范围。

以上 pytest 均使用实例 venv Python 3.12、core PYTHONPATH、`-p no:cacheprovider` 和各自任务临时目录。

用户另明确授权两组真实 provider 文本回归：**2 passed（170.33 秒）**，每组都是 LLM1 + LLM2 两次调用，均初稿直接成功，没有修复重试。原始回复/任务书/最终字符串保存于 `live/single_payload_reported_sakiko.json` 与 `live/single_payload_same_text_comic.json`。旧 live fixture 第一次仅跳过两例，未调用模型；独立测试在内存中兼容 AstrBot 4.29.1 的当前默认 provider 字段，不修改运行配置。

- 原始祥子请求：正文使用英文细节 tags 和完整中文动作描述，保留双手按肩、俯身、说话、视线等；白色气泡位于左上空白处，尾部指向祥子嘴部。实际原文只在祥子 `Text:` 中一次，base 和爱音框均无副本。
- 两格爱音重复说“好。”并带两处旁白：返回两个独立爱音实例，各保留当前格子的站立/坐椅、服装、外貌与中英文表达；两个不同 occurrence 各有一份相同台词尾段。旁白归 base，分别保留左上A格右上角与右下B格左下角，局部编号与尾段顺序一致。模型原始输出也遵守 token 只在 placement 引用的新增规则，实际生成字符串没有台词/旁白原文的视觉段副本。

## 验证边界

没有提交 ComfyUI/NAI 生图、OCR 或图片验收。保证的是已知 token/整段精确引号副本不重复灌入 `-r` 提示词，不对任意未标记的自然语言做子串删除或语义改写；图像模型仍可能自行漏字、错字或重复。插件需重载后用于新请求。
