# 剧本的证据复用与缺口检索

第一次编剧先问观众要了解哪个经营决策。逐段记下论点、场景、证据角色以及可能推翻判断的现象。可采用现场记录、直接行业研究、跨行业机制、历史对照或研究反例。一线事件有授权时优先查实际过程与结果。需要设例时，同步在旁白、字幕与图解标明假设或情景演绎。

## 编剧的三层拿来主义

1. **复用能追溯的原始材料。** 以原研究或同一底层数据集做身份，合并工作论文、期刊定稿、机构新闻稿和媒体转引。每张卡录入问题、样本、地区、观测时期、方法、指标、发现、边界和原链接。
2. **重排本集的证据角色。** 上一集用通用数字开场，这一集可以从一笔客诉、一次交班或一项现场对照开始。读本系列及同受众的引用账本，查数据有没有又承担同一个任务。引用适配度优先。确需用同一研究作对照或重新解释另一项结果，记录为什么，沿用原研究边界。横屏、手机精剪和音频版源于同一章节时共用一次引用记录。
3. **补关键缺口。** 证据与指标、场景、日期或方法不符时，按缺口检索相应来源。Crossref 适合 DOI 发现，行业官方调查、企业运行回执和反证需按原始来源检查。将合格来源补进库，保留更正及后续研究。还缺数据时写成可测试的假设，给出观测方法。

## 实跑

三个输入都是 JSON 数组。只在需要联网补缺口时加 `--discover`。送往 Crossref 的 `query` 使用公开搜索词。

```sh
python3 scripts/plan_evidence.py --bank evidence.json --history history.json \
  --slate slate.json --discover --out evidence-plan.json
```

- `evidence.json` 每条设 `study_id`、可选 `aliases`、`published`、`scope`、`design`、`topics`、`outcome`、`finding`、`boundary`、`reference`。量化结论在 `finding` 写清分母和比较基准。观测期限会影响适用性时填 `period_end`。同一研究的多个发现允许共用 ID。
- `history.json` 每次事实引用用 `audience`、`work`、`unit`、`study_id`。先用已制作正本建账，再在确认采用后写回。渠道再剪使用同一 `unit`，必要时只给真实新增的一段分配新 `unit`。
- `slate.json` 每个编剧简报用 `audience`、`work`、`unit`、`scope`、`slots`。每个证据位有 `topic`、`question`。要求可选 `scopes`、`designs`、`outcomes`、`min_period_end`。可用 `reuse_reason` 记录有意识的重用，`query` 给出待检索问题。默认同受众已有两次引用或同作品已有其他章节引用会提醒并交还给编辑，`max_prior_uses` 可按节目调整。
- 分配器按编辑提供的字段匹配。人工逐项核对结果，检查反例、冲突证据和外推。搜索结果仅为候选元数据，确认原文和样本后入库。先跑离线排稿也能看到候选不足和被排除原因。

接口及字段来源见 [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)。
