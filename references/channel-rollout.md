# 从一个母版到多渠道

## 第一批投放顺序

| 顺序 | 渠道 | 切法与验收 |
| --- | --- | --- |
| 国内首发 | 抖音 | 竖屏 15–45 秒，先提出一个酒店场景里的问题，紧跟动作。以完播、有效评论和咨询检验。 [抖音官方上传能力](https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/video-management/douyin/create-video/upload-video) |
| 国内并行 | 视频号 | 30–60 秒讲完整一个问题，片尾留可追溯出处。和朋友圈分享配套，看转发、对话和咨询。 [视频号助手](https://channels.weixin.qq.com/platform) |
| 国内第二批 | 小红书 | 以搜索表达标题和封面，例如“早班住客怎么取早餐”。做好独立封面，正文列出能收藏的流程或注意事项。 [小红书创作服务平台](https://creator.xiaohongshu.com/) |
| 补充传播 | 公众号、今日头条、微博 | 公众号放横版正文与证据链接，今日头条用拆章解释，微博用单个结论和来源串联讨论。 [公众号平台](https://mp.weixin.qq.com/) · [头条创作平台](https://mp.toutiao.com/) · [微博创作中心](https://weibo.com/creator) |
| 海外首发 | X | 英文大字为主，中文作第二语言。用原生 MP4 和简短正文解释试验问题，把详细证据放到后续帖。普通账号官方说明为最多 140 秒、512 MB，工具默认更保守。 [X 视频帮助](https://help.x.com/en/using-x/x-videos) |
| 海外第二批 | YouTube Shorts、TikTok、Instagram Reels | YouTube Shorts 用可独立成立的研究问题。TikTok 和 Reels 接原创反转片或用视觉完成解释。把语言、封面、音频许可和账号地域各自核验。 [YouTube Shorts](https://support.google.com/youtube/answer/15424877) |

国内先做抖音是规模和分发测试的决定。QuestMobile 的 2026 年盘点所列五个独立平台中，抖音 1–10 月平均月活居首。视频号处在微信内，其流量不能直接用该榜单排名。酒店项目优先验证视频号分享和咨询承接，公众号承载长文与引用。每个渠道都用账号自身数据复盘。 [QuestMobile 原报告](https://www.questmobile.cn/research/report/2130243542051815425/) · [分平台数据转述](https://eu.36kr.com/zh/p/4102929412736774)

## Agent 生产与交付

```sh
python3 scripts/channel_pack.py vertical-master.mp4 --channel douyin --channel wechat-channels \
  --channel xiaohongshu --copy examples/channel-copy.json --out .build/channel-pack
python3 scripts/channel_pack.py english-first.mp4 --channel x \
  --copy examples/channel-copy.json --out .build/channel-pack
```

`channel_pack` 输出可直接选择的 MP4、封面帧、可用字幕和逐渠道 JSON。JSON 包含目标平台、文案、哈希、尺寸、时长及大小。预算为项目出片目标。切换横竖版先在剪辑端重新取景，字幕和图解重新排版。上传前按登录账号核验政策、音频版权、封面、内容声明和界面安全区。涉及合成内容时按适用政策和账号入口填写声明。 [生成合成内容标识办法](https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm)

Agent 消费同一个任务正本，依次记录本地包、已投稿、审核结果、可播放链接和数据观测时间。工具回执的 `READY_FOR_UPLOAD` 仅表示本地编码检查通过，封面及发布文案随资产提交。抖音开放平台提供需授权的上传 API。视频号、小红书等用官方创作者入口或已有授权的接入，按账号权限工作。把真实链接和反馈回写渠道任务单，按首屏留存、完播、转发收藏及酒店咨询分开复盘。
