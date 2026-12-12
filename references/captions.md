# 双语关键词字幕

按句级时码分开存放中英文原文及各语言的重点词。优先强调决定、数字口径、动作或笑点。纪录片用暖金和较小的字号变化。反转广告用更亮的青色和更大的重点字，但下一句也要有留白。颜色、字号和字重同时变化，让无声浏览和色觉差异有可用线索。

三层打磨从既有排版开始。沿用中英文层级和证据边界。对照 [Aegisub 的 ASS 行内样式方法](https://aegisub.org/docs/latest/ass_tags/) 和 [libass](https://github.com/libass/libass) 的分段渲染思路。用 Pillow 字形测量、透明 PNG 和 FFmpeg 逐帧合成，兼容本机无 libass 的 FFmpeg。输出纯文本 SRT 供编辑、搜索或无障碍使用。数值保留完整单词，例子如 `4.8`、`49%` 和 `1977–1994`。当前入口实际调用 Pillow 和 FFmpeg。

```sh
python3 -m pip install Pillow
python3 scripts/caption_focus.py clean.mp4 examples/focus-cues.json editorial.mp4 \
  --font '/path/to/NotoSansSC.ttf' --preset documentary
```

- 输入用干净母版及 JSON。每条至少有 `start`、`end`、`zh` 和 `en`。可加 `focus.zh` 与 `focus.en`，词必须在对应句内唯一匹配。每种语言可选两处。
- 用 `--preset punch` 上强一点的反转样式，用 `--primary-language en` 制作英文优先版。
- 竖屏底部留界面空间。长句超过三行时拆句，避免字幕占据服务动作。摘要或精剪须完整保留数字分母、地域和适用边界。
- 核首帧、中间词、末帧和换句处。产物包括 MP4、SRT、关键词及像素范围回执。字体按其授权准备，定稿前在实际设备上预览。
