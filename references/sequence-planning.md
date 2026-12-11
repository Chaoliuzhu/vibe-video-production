# 全片镜头分配与正音

## 先锁镜头再渲染

用一张选镜表规划同一成片中的所有章节。镜头单位是连续视觉动作，可以承载多个连续字幕句。读到新章时延续同一素材登记。把客观来源、文件哈希、镜头时码、活动或场景、许可和匹配理由写清楚。竖屏精剪独立提交短版选镜表。

`scripts/plan_shots.py` 接受 JSON 中的 `assets` 与 `shots`。素材用别名做键，填写 `sourceId`、`sha256`、`license`、`frames`。`frames` 是代表性抽帧路径，通常用首、中、末各一帧。已核实为同次视觉动作的不同上传件可共用 `sceneId`。镜头写独立 `id` 和 `candidates`，后者是素材别名及匹配分。先排除时长不足、许可不明或动作不匹配的候选。配好项目依赖后执行：

```bash
python3 scripts/plan_shots.py edit-candidates.json locked-shots.json
```

使用 ImageHash 算抽帧感知哈希、SciPy 计算全片分配。同源、同文件或样本高度相似的候选共用一个名额。连续镜头可跨两条旁白但保持素材时码连续；缺镜头时补找符合动作的实拍或在合理位置延长连续镜头。出片前人工复核候选近似组合、构图和真实服务动作，保留全部逐镜来源。[ImageHash](https://github.com/JohannesBuchner/imagehash) · [SciPy 线性分配](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html) · [PySceneDetect](https://www.scenedetect.com/)

跨行业复用时，由项目定义具体经营动作、场景标签、角色和证据要求。编辑清单支持酒店前台、制造现场、零售门店或任何自定义素材标签。

## 旁白用读法，字幕用出版写法

在新语音生成前预审行业多音字、年份、缩写和数值。对照的读稿和显示稿各用每行一条，保留同样的行序。现成引擎若支持 SSML，先试读官方 `phoneme`、词典或 `say-as`。Edge 朗读入口使用能稳定读出的词组，例如把业内「同行」念为「同业者」，把 `2025 年` 念为「二零二五年」。字幕可以写回「酒店同行」「2025 年」。

```bash
python3 scripts/align_narration.py --script spoken.txt --display-script display.txt --service-cues measured.srt --output aligned.json
```

按实际声音时间码验证读稿，输出独立的 `spokenZh` 与烧录字幕正文 `zh`。实际复核听感、字幕、英文翻译、证据数值和日期。改了旁白的章节重新混音并合片，以新声轨回对首尾的时间。[Edge TTS 兼容性](https://github.com/rany2/edge-tts#custom-ssml) · [Microsoft Speech 发音控制](https://learn.microsoft.com/zh-cn/azure/ai-services/speech-service/speech-synthesis-markup-pronunciation)
