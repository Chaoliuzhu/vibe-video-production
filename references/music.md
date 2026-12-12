# 配乐检索、权利回执与混音

1. 从影片结构写情绪简报。创新、希望可用明亮、轻快、少主旋律冲突的纯器乐。有复杂数据或细声旁白处可减弱或留白。按开场、转折和结尾选择音乐入点，避免让同一首热门旋律盖住整组影片。
2. 先查已有可用分轨、配乐授权和使用历史。需要换曲时按不同英文词搜索 Free Music Archive。脚本逐条回作品页核验许可，默认只收 CC0 1.0。确有渠道署名位置时可加 `--allow-credit` 检索 CC BY 4.0，保存作品、作者、许可、原链接以及剪辑说明。排除许可缺失、模糊、限制商业或二次改编的录音。需要更复杂授权时走项目原有许可核验。
3. 检索基于文本和作品标签。混音前试听纯音乐、入点以及有人声的段落。已核曲目缺乏合适音色时另找可核验曲目，或使用项目已有原创谱和录音。原始曲目在本地按哈希复用，播放器署名、权利回执和平台版权反馈随交付保留。

```sh
python3 scripts/scout_music.py search --query 'positive attitude' --query 'uplifting instrumental' \
  --mood 'positive hopeful uplifting instrumental' --out music-candidates.json
python3 scripts/scout_music.py fetch music-candidates.json TRACK_ID --out soundtrack
```

下载动作重核单曲录音页，记录作者、原媒体地址、许可页摘要哈希及下载文件哈希并做全音频解码。脚本产出曲目候选与排除原因，试听和发行端权利核验仍由制作侧完成。归档授权页面或可访问存证，保留原文件与剪点，定稿时同时检查声音、素材画面和目标平台条件。CC0 作品可保留作者名便于追溯。

使用项目现有混音入口，把原始音乐、精确秒数的配乐轨和旁白轨分别保留。FFmpeg 淡入淡出，辅以侧链压低音乐和两遍响度测量。保持人声和字幕时码，分别检查 AAC 全解码、真实峰值、声音入点及旁白下床的可懂度。配乐微调只重做音轨及需要的封装。

[Free Music Archive](https://freemusicarchive.org/) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [FFmpeg 音频滤镜](https://ffmpeg.org/ffmpeg-filters.html)
