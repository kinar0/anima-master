# 安装与快速开始

第一次使用建议先用英文 tags 出一张图，确认聊天、ComfyUI 和图片回传都能工作，再接入中文提示词优化。只想在浏览器试排人物位置，可以直接打开下载后的 [取景台页面](../pages/wardrobe_studio/index.html)。只需要处理已有图片，可直接看 [Windows 批量打码](../打码功能/README.md)。

## 安装 AstrBot 插件

1. 准备 [AstrBot](https://github.com/AstrBotDevs/AstrBot)，[插件元数据](../metadata.yaml)声明最低版本为 **4.24.2**。接好一个能收发图片的聊天平台，先确认机器人能收到消息。
2. 进入当前 AstrBot 实例的 `data/plugins/` 目录，执行下面的命令。仓库默认分支为 `main`，本文介绍的是 **`codex/local-anima-custom`**。

   ```sh
   git clone --depth 1 --branch codex/local-anima-custom https://github.com/kinar0/anima-master.git astrbot_plugin_anima_master
   ```

   没装 Git 时可下载[定制分支 ZIP](https://github.com/kinar0/anima-master/archive/refs/heads/codex/local-anima-custom.zip)，解压后把含 `main.py` 的那一层改名为 `astrbot_plugin_anima_master`，放到同一目录。检查 `data/plugins/astrbot_plugin_anima_master/metadata.yaml` 能直接打开，保留隐藏目录 `.astrbot-plugin/`、`pages/` 和所有工作流 JSON。已有同名安装时先备份配置和本地数据，避免加载两份插件。
3. 在 AstrBot 插件管理中重载或重启实例，启用「Anima 绘图大师（本地定制版）」。若日志提示缺少 `requests` 或 `PIL`，在**运行 AstrBot 的 Python 环境**进入插件目录，按 [requirements.txt](../requirements.txt) 补装依赖后重载。

   ```sh
   python -m pip install -r requirements.txt
   ```

   这里的 `python` 指 AstrBot 实际使用的解释器。启动器或容器部署时请在对应实例内执行。插件页面随仓库提供，无需 Node.js 构建。

## 连接 ComfyUI

在运行绘图工作流的机器安装并启动 [ComfyUI](https://github.com/Comfy-Org/ComfyUI)。扩展节点及其 Python 依赖都装在 **ComfyUI 环境**。首次配置建议手动启动服务，在 AstrBot 插件配置里核对以下字段。

```text
comfyui_base_url = http://127.0.0.1:8188
auto_start = false
send_result_to_chat = true
```

前两项在「ComfyUI 连接」中，最后一项在发送设置中。以上是配置页字段和值的对照，后文同理。若两个程序分处不同机器或容器，请把地址换成从 AstrBot 运行环境能访问的地址。`127.0.0.1` 指向当前机器或容器自身。可从该环境访问 `http://127.0.0.1:8188/queue`（按实际地址替换），响应应包含 `queue_running` 和 `queue_pending`。跨机部署和可选的 `startup_command` 见[部署拓扑](deployment.md)。

**两条路线都要先核对模型列表。** 当前版本在提交前统一检查下表三项。请在关闭自定义工作流时先填好并保存，再选择路线 A 或 B。填加载器下拉框中的完整选项，包括可能的子目录，避免填操作系统绝对路径。下表给出仓库默认值，实际以你的安装为准。

| 插件字段 | ComfyUI 加载器 | 常用目录（相对 ComfyUI） | 默认文件名 |
| --- | --- | --- | --- |
| `unet_name` | `UNETLoader` | `models/diffusion_models/` | `anima_baseV10.safetensors` |
| `clip_name` | `CLIPLoader` | `models/text_encoders/` | `qwen_3_06b_base.safetensors` |
| `vae_name` | `VAELoader` | `models/vae/` | `qwen_image_vae.safetensors` |

## 路线 A 本地 Anima

1. 从 [Anima 模型发布页](https://huggingface.co/circlestone-labs/Anima)获取兼容的扩散模型、文本编码器和 VAE，放到上表对应目录。插件仓库没有附带权重。发布页的 `anima-base-v1.0.safetensors` 与插件默认的 `anima_baseV10.safetensors` 拼写不同。如果下载的是前者，就把 `unet_name` 填成 `anima-base-v1.0.safetensors`，无需改文件名。
2. 在 ComfyUI 安装 [ComfyUI-Easy-Use](https://github.com/yolain/ComfyUI-Easy-Use)，重启后确认能找到 `easy cleanGpuUsed`。内置工作流在 VAE 解码前后各用一次这个节点。可以对照 [API 工作流](../anima_api.json)检查连线。
3. 在插件配置页将千代预设设为「未启用」，填写上表三项，并保存以下设置。内置工作流由插件生成，无需另填 JSON 路径。

   ```text
   workflow = anima_t2i
   custom_workflow_enabled = false
   ```

4. 保存并重载插件，跳到[验证第一张图](#验证第一张图)。

## 路线 B NovelAI

NAI 通过 ComfyUI 调用远端服务。**只有 NAI 节点、三类本地模型列表为空时，当前版本会在请求发往 NAI 前停止。** NAI 图本身不加载 Anima 权重，但[提交前检查](../comfyui_startup.py)仍要求三项名称都能在[加载器列表](../agent_tools/comfyui_status.py)中找到。已有其他本地模型时可以按列表选择现有文件。仅运行这份 NAI 工作流无需 Easy-Use。

1. 在 ComfyUI 安装 [ComfyUI_RS_NAI_API_Request](https://github.com/raspie10032/ComfyUI_RS_NAI_API_Request)，按扩展说明在 ComfyUI 端完成账号认证。使用仓库示例还需 [ComfyUI-Chibi-Nodes](https://github.com/chibiace/ComfyUI-Chibi-Nodes) 提供的 `Textbox`。重启 ComfyUI，检查 `NovelAIGenerator`、`ComfyUIToNovelAIV4`、`Textbox` 和 `SaveImage`，逐角色模式另查 `CharacterPromptSelect`。
2. 先将千代预设切到「未启用」，保存、重载，核对三项模型名。然后在「ComfyUI 连接」中设置以下字段。

   ```text
   custom_workflow_enabled = true
   custom_workflow_path = nai_api.json
   custom_workflow_override_parameters = false
   ```

3. 保存并重载。路径相对 **AstrBot 插件目录**，也可以填写 AstrBot 能读取的绝对路径。[nai_api.json](../nai_api.json) 是可提交的 API 格式，[nai.json](../nai.json) 用于可视化编辑。请将密钥留在扩展的认证配置中，避免写进工作流或聊天消息。
4. 示例使用 V5 Full，默认 1024×1536、28 步，`limit_opus_free=false`。**发送生图命令前确认账号额度和费用**。插件次数限制与服务商计费分别计算。图片参考另用 [V4.5 工作流](NAI图片角色参考.md)，需要生成节点提供 `reference_image`，请按实际安装版本核对。

## 验证第一张图

在同一个聊天会话逐条发送。先看上一步的结果，再继续下一步。

| 指令 | 预期结果 | 如果失败 |
| --- | --- | --- |
| `/anm 帮助` | 返回指令表 | 检查分支、插件加载日志、平台消息和指令前缀 |
| `/anm 状态` | 能连上 ComfyUI，UNET、CLIP、VAE 均可用 | 发 `/anm 诊断`，检查地址和三项模型名。状态正常仍需核对扩展节点和账号 |
| `/anm 832x1216 无优化 1girl, solo, white dress, simple background` | 收到一张竖图，跳过写词模型 | 看 `/anm 调试状态` 和 ComfyUI 控制台。若已有成图，检查发送设置和平台日志 |
| `/anm 832x1216 一个女孩穿白裙站在花园里` | 开启优化后，模型根据中文描述写词并生成图片 | 如果上一条成功，先核对下方的对话模型与优化开关 |

**尺寸规则**　宽、高各为 512–1756，均为 4 的倍数，NAI 要求 64 的倍数。非白名单用户单次指定的尺寸总像素上限为 1024×1024。数字尺寸可直接写，`allowed_sizes` 只给「竖图」「横图」「宽屏」等快捷词提供候选。未指定时内置工作流用 `width` 和 `height`，关闭全参数覆盖的自定义工作流通常沿用 JSON 中的尺寸。

## 按需开启其他功能

| 需要的功能 | 要增加的配置或资源 |
| --- | --- |
| 中文优化、NAI 自动站位 `-r` | `prompt_optimize_enabled=true`（默认开启）。在 AstrBot 配置能按要求返回 JSON 的对话模型。`prompt_builder_provider_id` 留空使用当前会话主模型，也可填特定提供商 ID。联网补充资料另需 AstrBot 全局 Tavily key |
| NAI 手动站位 `-T`、[取景台](爱祥取景台.md) | 手动模式跳过写词模型。网页生图要求 V5 纯文生图、单张、总像素不超过 1024×1024、最多 28 步。收藏前检查服务端保存目录 |
| 图片反推 | 配置可识图的 `reverse_provider_id`，留空优先使用全局图片理解模型，再尝试会话模型 |
| [Toolbox 词库](Toolbox词库窗口与本地副本.md) | 自备 `resources/tagdb`，填写 `toolbox_vocabulary_path`。提示词检索默认 `off`，可先选 `observe` 观察命中，再选 `reference` 参与写词 |
| [发送前打码](configuration.md#按会话发送前打码) | ComfyUI 安装 Impact Pack、Impact Subpack、Essentials，核对 `GLSLShader` 和[检测模型](../打码功能/放在models-ultralytics-bbox.txt)，再到「服装词库」按会话启用 |
| [发送前漫画排字](prompting.md#漫画台词原文排字) | 开启 `comic_dialogue_enabled`，生成后在图上排字。若希望 NAI 直接画字，参阅 [NAI 原生文字](NAI原生文字生成.md) |

遇到报错可继续查[故障排查](troubleshooting.md)和[配置说明](configuration.md)。
