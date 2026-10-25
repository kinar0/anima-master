# NAI 图片角色参考（2026-10-25）

本次新增 `/anm nairef <描述>`：以聊天消息中的图片作为 NovelAI Character Reference，
按新描述生成图片，再回传到原会话。它使用 V4.5 的图片角色参考功能。

## 使用

重载插件后，引用一条包含图片的消息并发送：

```text
/anm nairef 坐在公园长椅上，看向镜头，樱花背景
```

也支持命令同条消息附图。缺图时提示补图，不回退到全局最近图片。

可组合的写法：

```text
/anm nairef 1024x1024 坐在公园长椅上
/anm nairef -r 832x1216 左边女孩站立，右边女孩坐在椅子上
/anm nairef 无优化 1girl, solo, sitting, outdoors
/anm nairef 坐在长椅上#backlighting, looking at viewer
```

`-r` 仍需开启提示词优化，不能与原样模式合用；V4.5 最多六个角色实例。
参考图作用于整个生成请求，不绑定特定文字角色槽，不能保证只影响其中一人。
目前官方 Precise Reference 仅支持 V4.5；V5 可以使用普通 `/anm -r` 的逐角色文字提示词，
但此 `nairef` 入口仍单独选择 V4.5。

## 默认参数与费用

独立工作流 [nai_reference_api.json](../nai_reference_api.json) 默认使用 V4.5 Full、
832×1216、28 步、CFG 5、`k_euler/karras`，参考强度与 Fidelity 均为 1。
可以编辑该文件调参，也可选 V4.5 Curated；普通插件参数覆盖开关不覆盖此入口的采样参数。

命令可单次指定尺寸：每边须符合插件的 512–1756 范围并为 64 的倍数，
所以可用的最大边为 1728。非白名单用户单次指定的像素总量不能超过 1024×1024。
参考图会等比例缩放、补黑边到支持的参考画布，输出尺寸不跟随参考图的原始尺寸。

此工作流设置 `limit_opus_free=false`，允许消耗 Anlas。
按官方说明，每张参考图会给每次生成增加 5 Anlas；基础生图费用取决于订阅、输出尺寸和步数。
若 Opus 的基础 V4.5 单张生图符合免费尺寸和步数条件，则一张参考图的总费用为 5 Anlas。
上传图片的文件大小（MB）不是输出分辨率；不要把参考图文件体积直接换算为费用。
已有验图重试会继续携带参考图，每次生成均可能再次收费；插件每日次数仅在初始接受请求时计一次。

## 本次接入内容

- 复用附图/引用取图、图片上传、权限、每日限额、消息去重、队列及图片回传。
- 图片作为独立输入传到 `NovelAIGenerator.reference_image`，不读取旧图提示词，也不执行视觉反推。
- 本次请求单独选择参考工作流与 V4.5 画布上下文，不改变普通 `/anm` 或 `/anm 改图` 的配置。
- 保留原文生图的提示词优化、角色/衣柜/外貌权限、raw 和 `#` 边界；`-r` 按实际 V4.5 上限处理。
- 检查配套节点是否有参考输入；旧节点、上传失败或无效连线时停止，不降级为无参考生图。
- 任务记录保存参考路径和工作流，验图重试继续使用同一张参考图。

配套 ComfyUI NAI 节点新增 `reference_image`、`reference_strength`、`reference_fidelity`。
节点自动准备参考画布，并按官网映射将 Fidelity 转成 API 的 `1 - fidelity`。
更新配套节点后需重启 ComfyUI；更新 AstrBot 插件后需重载插件，无需改普通工作流路径或开启实验性图生图。

## 验证范围

本次插件回归检查 214 项通过，配套节点此前的回归检查 57 项通过；
已核对运行中的 ComfyUI 节点接口，并验证参考图与逐角色提示词可共存于提交图。
用户于 2026-10-25 反馈聊天角色参考调用可用。
这一反馈不代表已系统评估 `-r` 多人出图的身份归属、相似度或所有参数的计费结果。

官方资料：[Precise Reference](https://docs.novelai.net/en/image/precisereference/)、
[多角色提示词](https://docs.novelai.net/en/image/multiplecharacters/)、
[订阅与免费生成条件](https://docs.novelai.net/en/subscription/)。
