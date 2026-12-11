# 真实素材检索、选镜与截取

把业务分镜写作 `场景 / 人物角色 / 可见动作 / 景别和空间关系 / 入出点长度 / 允许的替代层级`。例如，酒店前台 / 两位同事 / 一位展示客户需求而另一位确认 / 过肩中远景 / 4 秒 / 可另用有明确字幕的场景建立镜头。查询可逐级从「完整动作」扩到「环境和对象」，记录每一级实际命中。场景建立、动作示意和同动作证据各有用途。

**召回顺序。** 优先重用项目已有的授权媒体。如果不同渠道的许可范围不明，保留受限状态。Pexels 使用官方授权入口或有权限的 API。Mixkit 逐条核实是 Free 还是 Restricted。Commons 可以用 MediaWiki Action API 的 `generator=search` 加 `filetype:video`，配合 `imageinfo` 取作者、许可、源地址和哈希。不同版权约束的结果分别记录。平台名称不能代替单条授权。已有 Grok ID 也需能够对应到实际成片的源帧。

**关键帧和动作。** PySceneDetect 给出候选镜头边界。FFmpeg 同时抽取固定间隔和镜头中段，多看连续的画面。具备 macOS Vision 时用本机标签辅助候选初筛。标签是帧级线索，人员关系、连续动作、场所身份、标识、第三方肖像与时间因果由导演 Agent 看连续帧或播放判定。按动作吻合、竖屏构图、可用连续长度与来源证据给出入选或拒绝理由。高检索排序或高图像置信度只决定先看谁。未出现的动作明确写未观察，选相同对象也不可当作该动作已发生。

**可复跑入口。** 以下命令从技能目录运行。Python 3.10+、FFmpeg/ffprobe 是基础，预览需要 `scenedetect==0.7.3` 和 OpenCV。可用 `python3 -m pip install 'scenedetect[opencv]==0.7.3'` 装在项目虚拟环境。macOS 可选 `pyobjc-framework-Vision`。本机成片验证版本为 FFmpeg 9.0.2、PySceneDetect 0.7.3、PyObjC Vision 12.2.2。

```bash
python3 scripts/scout.py search --query 'hotel reception' --query 'reception desk' --out candidates.json
python3 scripts/scout.py preview candidates.json 126512927 --out scouting/126512927
python3 scripts/scout.py tag-frames scouting/126512927/preview.json --out visual-tags.json
python3 scripts/scout.py cut scouting/126512927/preview.json --start 19.8 --end 23.8 --portrait --x 0.55 --match '可见接待柜台，人物带教未观察到' --out extracted.mp4
```

预览验证实际下载字节与 Commons 文件哈希。剪出时记录源页面、修订、许可、入出点、实际动作、本地哈希及全解码。9:16 裁切后再查人物、物件与品牌是否还在安全区域。署名、修改说明、相同方式共享等要求按所选许可落实，发布前另核查第三方权利。保留拒用原因，便于相同题材复用。任何上传与公开发布按用户的具体授权执行。

新导演稿的关键分镜至少跑一轮按动作的实时查询。用公开搜索发现 Mixkit 的单条官方素材页并核对授权后，可以用 `scripts/scout.py mixkit-preview <素材页面链接> --out <预览目录>` 沿该页的下载选项取素材并抽帧。程序核查单条 Stock Video Free License、归属与 MP4 文件，记录页面和原视频哈希。与 Commons 一起用 `tag-frames` 取实帧标签。最终回执写明是本轮新找到并剪入、项目库复用，还是重新制作；可用新画面应回写源 IN/OUT，避免只列检索结果。没有合适真人动作的段落按导演稿做明确标注的流程动画。

跨平台接续以现有任务或项目为入口。接收方要能按同一镜头 ID 取回来源页面、文件哈希、裁切入点和证据描述。局部实测回执即可声明局部能力，跨端消费需实跑。候选资料沿用现有知识入口，公开平台与内部知识权限分别核验。

[MediaWiki Imageinfo](https://www.mediawiki.org/wiki/API:Imageinfo) · [Commons 复用说明](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) · [PySceneDetect 0.7.3](https://github.com/Breakthrough/PySceneDetect/releases/tag/v0.7.3) · [Apple Vision](https://developer.apple.com/documentation/vision/vnclassifyimagerequest) · [Pexels License](https://www.pexels.com/license/) · [Mixkit License](https://mixkit.co/license/)

### Pexels 备选来源
在官方条目核实内容、创作者与许可后，用 `scripts/scout.py pexels-preview <条目URL> --author <创作者> --title <镜头说明> --out <目录>` 导入。这个入口会检查官方下载地址、完整解码、限制单素材体积，并沿用原有场景代理和抽帧。条目页、许可、作者、哈希和匹配时码共同写入分镜回执。
