# Hermes Web Research

为 [Hermes Agent](https://github.com/nousresearch/hermes-agent) 设计的网络搜索技能包。**零 API key、零付费、零注册**——5 个完全免费的搜索引擎 + URL 内容抓取，开箱即用。

> 大多数 AI agent 搜索方案依赖 Google Custom Search API 或 SerpAPI，需要绑卡付费。这个项目全部走公开网页抓取，不需要任何密钥。

## 工具

| 引擎 | MCP 工具名 | 擅长 | 费用 |
|------|-----------|------|------|
| 搜狗网页 | `sogou_web_search` | 中文新闻一手源 | 免费 |
| 搜狗微信 | `sogou_wechat_search` | 微信公众号文章 | 免费 |
| Startpage | `startpage_search` | 英文搜索（代理 Google 结果） | 免费 |
| DuckDuckGo | `duckduckgo_search` | 英文搜索 | 免费 |
| Bing | `bing_search` | 英文备用 | 免费 |
| — | `fetch_content` | 抓取任意 URL 全文 | 免费 |

## 安装

```bash
git clone https://github.com/YOUR_USER/hermes-free-web-research.git ~/.hermes/skills/research/web-research
chmod +x ~/.hermes/skills/research/web-research/hermes-search-mcp.py
```

在 `~/.hermes/config.yaml` 的 `mcp_servers` 段添加：

```yaml
hermes-search:
  command: python3
  args:
  - ~/.hermes/skills/research/web-research/hermes-search-mcp.py
  timeout: 30
```

然后 `hermes gateway restart`。工具以 `mcp_hermes_search_*` 前缀出现。

## 测试

```bash
python3 -m unittest test_search_mcp -v
```

32 个测试覆盖 MCP 协议、全部搜索引擎（mock）和实网冒烟。

## 搜索策略

| 场景 | 路径 |
|------|------|
| 中文资料 | 搜狗网页 → 搜狗微信 |
| 英文资料 | Startpage（首选） → DDG → Bing（备用） |

## 目录

```
hermes-free-web-research/
├── SKILL.md                  # 技能主体：搜索工作流、提取模板、常见坑位
├── hermes-search-mcp.py      # MCP Server（JSON-RPC over stdio）
├── install.sh                # 一键安装
├── test_search_mcp.py        # 单元测试
├── .gitignore
└── README.md
```

## 设计思路

不做「最好的搜索」，做「最可靠的搜索」。零依赖、零付费、零注册——在受限网络里仍然能拿到结果的搜索引擎组合。MCP Server 内建多层降级：代理 → DoH → 报错并建议替代引擎。

---

Free web research skill for [Hermes Agent](https://github.com/nousresearch/hermes-agent). Zero dependencies, zero API keys, zero registration — 5 free search engines + URL fetcher, works out of the box.

## License

MIT
