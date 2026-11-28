# 逐动作方向分配修复

用户报告：A 坐在 B 腿上，B 揉 A 臀部，却把 A 的两个动作都标为 target、B 都标为 source。预期 A 是 sitting_on_lap 的 source、hand_on_ass 的 target，B 相反。

定位：命令与 generation_task 拆分 raw/# 后，优化路径经 PromptPipeline、LLM1 意图规划、本地身份/衣柜/外貌证据，显式 -r 使用专用 LLM2。build_nai_character_plan_prompt 原本要求主动/接受与同次自审，但没有明确防止将整场主导角色沿用于所有动作。parse_nai_character_plan 逐实例保留 interaction_tags；_nai_interaction_issues_by_action 已按动作分组。配对齐全但方向错误不会被结构校验发现。后续逐实例过滤与 custom_t2i_workflow 保留这些字符串，经转换节点送到 CharacterPromptSelect，随后 ComfyUI 提交/history/下载/交付。没有历史原始回包可证明用户那次的具体模型推理，不能把推断当成日志证据。

基线：已读六份必需流程文档，核对 450717b 的方向规则与当前工作树差异。当前 nai_character_mode.py 已有未提交 GAZE_POLICY 接入，本次保留；其他既有工作树修改也不回退。

| 职责 | 本次改动 |
| --- | --- |
| 完整请求、身份/人数/实例、证据与用户修改权限 | 保持 |
| 双语实际字符串、可见性、作用域、空间和身体所有权 | 保持 |
| 每项动作 source/target | 在原互动规则追加独立判断、跨动作换向、同向与 mutual 反例 |
| 同次写作自审 | 逐项对照原文、实际描述、interaction_tags；配对齐全仍检查方向；只修错项 |
| system 与原一次结构/文字修复 | system 增补短规则，修复继承完整任务书；不增调用/字段 |
| 主机配对降级、普通同名动作去重、工作流与交付 | 保持；不引入动作或姓名特判 |
| raw/关闭优化、手工 #、普通七字段与旧多人 | 保持 |

新增 tests/test_nai_action_directions.py：10 项通过，包含报告动作及反向、其他动作、同向反例、mutual 与 directed 并存、无关第三人，以及初稿/结构修复的实际 system/user 传递。核对模型替身原始 JSON、最终实例与工作流转换前字符串。替身不能证明真实模型语义遵循。

相关三文件首轮 167 passed / 5 failed，其中新增测试两项因“两个参与者”措辞触发精确人数约束（另含旁观者）而失败；改为点名双方后新增 10 项全部通过。其余三项是现存问题：test_partial_planner_keeps_all_local_profiles_without_fixed_character_hints、test_unplanned_visible_wearer_keeps_new_garment_without_default_restore 期待旧英文上下文；在测试进程内移除本次所有提示词增补后，两项仍失败。test_nai_generation_payload_submits_adapted_graph_and_reports_actual_settings 因实例 Pillow `_imaging` DLL 加载失败，未改其环境或断言。

真实模型回归文件 tests/live/test_nai_action_directions_live.py 提供四个有限案例，记录实际 LLM1/LLM2 调用与原始/最终输出；本次 opt-in 执行在导入 AstrBot provider 前因同一 Pillow DLL 问题停止，未调用远端模型，未取得真实模型响应，也未提交 ComfyUI/NAI 图片。没有模型或像素级验收结论。默认不启用 live。

所有 pytest 均使用实例 venv Python 3.12.13、core PYTHONPATH、-p no:cacheprovider。首次执行遇原生 WMI 查询崩溃，后续仅在测试进程内使 platform._wmi_query 抛 OSError，使用标准库回退，不修改产品或运行环境。live 的 TEMP/TMP 为此目录下新建的独立 temp GUID 目录。

最终相关回归：169 passed、1 skipped（默认关闭 live）、3 deselected（上述已定位的现存失败）。改动文件 git diff --check 通过。没有以绕过这三项来宣称全套测试通过。

生效需重载插件。建议以同一输入逐动作比较 raw、最终实例与图片，并覆盖另一个角色/动作组合及同向反例；不可仅凭配对通过宣称修复了所有语义错误。
