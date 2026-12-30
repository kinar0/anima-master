# P站批量打码

这是一个独立的 Windows 桌面工具，可把图片或文件夹拖进窗口批量检测、手动修正并另存 PNG。它与[聊天发送前打码](../docs/configuration.md#按会话发送前打码)分开运行。只用 AstrBot 生图时可以跳过整个目录。

## 首次安装

1. 准备 Windows、PowerShell 和带 WPF、64 位 C# 编译器的 .NET Framework。构建脚本使用 `%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe`。仓库提供源码，需自行编译 `Mosaic.exe`。
2. 准备本地 ComfyUI 整合包，根目录下需有 `python\python.exe` 与 `models\ultralytics\`。该 Python 环境需可导入 Pillow、NumPy、OpenCV 和 Ultralytics，并能运行对应的 PyTorch 模型。工具不会启动 ComfyUI 服务。
3. 按需准备可信的本地权重。快速框选使用 [bbox 模型下载与改名说明](放在models-ultralytics-bbox.txt)中的 `models/ultralytics/bbox/censor_detect_v1.0_s.pt`。贴合轮廓使用 `models/ultralytics/segm/nsfw-anime-medium-x1280.pt`。仓库不含这两个文件。
4. 在本目录打开 PowerShell，将示例路径改成自己的整合包根目录后执行以下命令。

```powershell
$env:PIXIV_COMFY_HOME = 'D:\ComfyUI-aki'
& "$env:PIXIV_COMFY_HOME\python\python.exe" -c "import PIL, numpy, cv2, ultralytics, torch"
& "$env:PIXIV_COMFY_HOME\python\python.exe" .\check_mosaic.py
.\build.ps1
.\Mosaic.exe
```

`check_mosaic.py` 用合成图片检查遮罩和文件保护。还需用自己的样图确认模型能加载、输出目录可写。上述环境变量只在当前 PowerShell 会话及其子进程生效。要从资源管理器双击启动，请在 Windows 用户环境变量中保存同名路径，再从新会话启动。未设置时程序会尝试维护者电脑上的默认路径。

## 日常操作

建议以普通用户身份运行，可自行给 `Mosaic.exe` 创建快捷方式。若以管理员身份启动后无法拖入文件，请使用「添加图片」或「添加文件夹」。

支持静态 PNG、JPG、JPEG、WebP 和 BMP。首次加载模型需要几秒，保持窗口打开可复用模型。无需启动 Photoshop、AstrBot 或 ComfyUI 服务。

- 松开即排队。文件夹包含子目录，自动跳过成品目录、目录链接和本次队列里已有的路径。停止排队会让当前一张处理完。清空队列保留磁盘中的成品。
- 每张命中的图片优先在原图旁的 **P站打码** 子目录另存 PNG。同名加序号，保留原图。按 EXIF 方向旋转，转换成 8 位 RGB 或 RGBA，不复制提示词、EXIF、ICC 等元数据。建议使用 sRGB 原图。
- 若首次导出时无法在原图旁创建目录或写入文件，会依次尝试程序旁的 **P站打码** 文件夹和 %LOCALAPPDATA%\PixivMosaic\P站打码，队列标为「已另存」。选中成品后，窗口底部显示实际目录，点「打开成品目录」可直接定位该文件。若选中项没有成品，按钮会定位最近的成品。
- 创建临时文件被拒时立即切换目录。单次后台请求等待回复超过 90 秒会结束本工具的检测进程，标记该请求失败，下一张自动启动新进程。超时后请先核对成品目录，再选中失败项点「重新检测」。确认退出窗口时，程序会给检测进程短暂的退出时间，超时则结束它。
- 保存修正、重新检测和撤回都使用本次成品的实际位置。若文件被外部改动或锁定，操作会报错并保留原有版本。请检查后再投稿。
- **待复核** 表示没有命中，未生成文件。选中时展示原图。处理失败也不会把原图复制到成品目录。请逐张核对，模型可能漏掉一部分目标或误判，工具不保证平台审核结果。
- 左键拖出矩形补码，右键点击虚线框内部移除该区域，点「还原」放弃本次修改。虚线仅供操作，不写入成品。操作时底图仍显示上次结果。队列结束后点「保存修正」，从原图重新合成并更新本次成品。删光误判框后可点「撤回成品」，确认后成品改成 .bak 备份。
- 新拖入的图片使用当时的参数。已处理的图片点「保存修正」只调整颗粒、外扩和选框，点「重新检测」会按当前模式和阈值重新计算，替换手工框。若重检没有检出目标，已有成品保留。
- 关闭窗口会把设置保存到程序旁的 `.runtime\settings.json`。启动时会检查设置、模型缓存和临时文件的写入权限。若程序目录不可写，依次尝试 %LOCALAPPDATA%、%TEMP%、%TMP% 下的 PixivMosaic 文件夹。首次使用会尝试读取旧版个人设置，临时目录中的设置可能被系统清理。

## 参数和模型

快速框选复用插件 autofilter2.json 指定的 censor_detect_v1.0_s.pt、检测阈值和 GrowMask 默认值。直接在本机 ComfyUI 的 Python 中运行 Ultralytics，按类别名只接受 penis 和 pussy。贴合轮廓使用 segm/nsfw-anime-medium-x1280.pt，只接受 penis 和 vagina，适合减少矩形框对周围区域的遮挡。两者都在合并前进行类别过滤。没有有效分割遮罩的命中回退为矩形。

当前默认阈值 0.20，漏检可降低或换模式，误判多可提高。外扩默认 15 像素，对合并的遮罩执行一次圆角外扩，不叠加原图节点的额外膨胀与羽化。若覆盖太多可选择贴合轮廓并调低外扩。颗粒按整图长边的 1.2% 向上取整，最小 4 像素，覆盖区域内用不透明度 100% 的像素化结果代替高斯模糊。自动选框和外扩有可能覆盖相邻内容。原聊天工作流和会话设置保持不变。

## 文件位置

保留 `Mosaic.exe`、`mosaic.py` 和上一级 [autofilter2.json](../autofilter2.json) 的相对位置。可移动快捷方式。程序在本地处理图片，不调用生图接口。
