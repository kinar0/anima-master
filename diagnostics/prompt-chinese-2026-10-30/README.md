# 提示词中文化对照

基线提交：`66c6085`。本目录是离线任务书组装与固定回复回放，无真实 provider 调用或生图。

- `before.json`：基线实际 system/user 与固定回复回放的最终文本。
- `after.json`：中文化后同一批输入的实际 system/user 与固定回复回放的最终文本。
- `comparison.json`：四条路径的最终成文、实例、调用次数和参数对照。
- `effective-config-check.json`：本机只读配置分类，不保存配置正文或密钥。
- `taskbooks-zh.md`：可直接阅读的中文任务书，包含 LLM1、普通/NAI LLM2 及修复调用。

范围、完整职责对照、23 项定向检查结果与未验证范围见[中文化说明](../../docs/LLM提示词中文化-2026-10-30.md)。固定回复回放不证明真实模型语义等价。

`capture_prompts.py` 保存固定替身回复及组装方法，可对指定源码目录重新捕获；它没有网络或图片提交调用。`structure-comparison.json` 的 LLM1 两处差异仅为错误说明的 index/kind 插值显示顺序，非校验逻辑变化。
