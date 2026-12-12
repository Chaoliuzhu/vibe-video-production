# Vibe Video Production | 行业视频制作

Agent 技能包，用于把授权实拍、中文旁白、双语字幕和证据做成行业专题、纪录片及手机精剪。包含素材检索与取样、实测语音时码对齐、合片、体积控制及出片验证脚本。

An Agent Skill for industry documentaries and mobile edits. Turn licensed footage, timed narration and bilingual captions into chaptered films and size-bounded phone cuts. The finishing tools run locally with Python and FFmpeg.

新版发布含三段实际渲染样片。 [样片、源素材出处与验收](examples/release-demos.md)

## 五分钟试跑 · Quick start

从仓库根目录运行。需安装 Python 3.10+、带有 libx264 的 FFmpeg 和 ffprobe。

```sh
python3 examples/demo.py --out .build/demo
```

试跑生成一条带中文章名的 MP4、一条限体积手机 MP4、双语 SRT 和解码回执。示例使用测试画面及合成音，字幕以 SRT 提供。它演示合片和交付验证。实际专题片可在进入合片前按项目版式烧录字幕。

## 用在 Agent 里 · Agent setup

安装 `vibe-video-production` 技能目录，或把发布 ZIP 导入支持 Agent Skills 的客户端。在对话里附上素材和剧本，再发一句：

> 用 vibe-video-production 制作酒店专题。先核实素材许可和旁白，再交付横屏母版、手机精剪、双语字幕与逐镜回执。

## 制作流程 · Workflow

| 步骤 | 入口 | 产物 |
|---|---|---|
| 编剧证据 | [证据分配](references/evidence.md) | 研究与引用去重、证据边界、缺口检索 |
| 背景音乐 | [配乐检索](references/music.md) | 可重新核验的曲目与许可，用于已有混音流程 |
| 找片 | `scripts/scout.py search`、`mixkit-preview` 或 `pexels-preview` | 素材出处、授权、关键帧与可用时码 |
| 锁定全片镜头 | `scripts/plan_shots.py` | 跨章节素材分配，按来源和感知哈希查重 |
| 对齐旁白 | `scripts/align_narration.py` | 从语音服务 SRT 回对独立读稿与字幕稿 |
| 关键词字幕 | `scripts/caption_focus.py` | 双语重点词、可编辑 SRT、像素安全区 |
| 多渠道打包 | `scripts/channel_pack.py` | 抖音、视频号、X 等本地媒体与投放清单 |
| 长片与短版 | `scripts/finish_timeline.py` | H.264/AAC MP4、具名章节、双语 SRT 和播放验收 |
| 复核与复用 | [合辑与渠道](references/assembly.md) · [研究纪录片与场记](references/field-documentary.md) | 素材、旁白、证据、章界与渠道规格的核验方法 |

素材抽帧的可选依赖为 PySceneDetect 和 OpenCV，Apple Vision 标签依赖 macOS 的 PyObjC。找片联网访问素材站，查明许可后再按条目使用。配音可用自备的授权 WAV 或 AAC。演播厅设计、动画和烧录留在该项目的渲染工程中，`scripts/produce.sh` 可调用兼容的项目级入口。

## 跨行业复用 · Industry adaptation

酒店前台、生产线或门店都用同样的镜头分配、读稿、字幕和合片接口。更换行业时，提供自己的动作词表、角色、来源资产及证据字段。全片镜头分配依赖 `requirements-planning.txt`。 [镜头分配与正音](references/sequence-planning.md)

## 授权 · License

源代码和文档使用 [MIT](LICENSE)。素材站、声音、字体、动画工具及公开研究各有独立条款。本仓库示例只生成合成测试素材。

如果这套流程帮你少返工，欢迎给仓库点个 Star。问题反馈里附上画幅、目标体积、失败阶段和可公开的最小样本，就能更快复现。
