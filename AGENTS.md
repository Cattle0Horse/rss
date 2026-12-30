# RSS 订阅源开发规范

本仓库通过 GitHub Actions 定时抓取无原生 RSS 的公开站点并生成纯摘要 RSS 2.0 XML。新增、修改或审查订阅源时遵守以下约束。

## 1. 请求边界与数据源优先级

- **禁止为摘要请求详情页**：只抓取列表页、索引页或 `sitemap.xml`，不对单篇文章逐一发请求补全摘要。
- **按实测结果定入口，不加冗余兜底**：动手前先探测目标站点实际返回；若单一入口已覆盖所需数据（例如站方中文页已在服务端自动回退英文），只抓单入口，不为尚未发生的远期变更提前维护双入口抓取。
- **结构化数据优先**：按稳定性从高到低依次探测，优先选用字段完整且请求最少的层级，尽量不依赖易变的 HTML/CSS 结构：
  1. 隐式原生订阅源或静态索引（`/rss.xml`、`/feed.xml`、`/atom.xml`、`/feed.json`、`<link rel="alternate">`）
  2. 公开数据接口（先核对 `robots.txt`，避开 `Disallow` 路径）
  3. SSR 水合载荷（Next.js `self.__next_f.push` / `__NEXT_DATA__`、Nuxt 等；解析 Next.js App Router RSC 时复用 `src/next_rsc.py` 处理分片拼接、Flight `T` 块引用与 `$$` 转义，先例见 `src/sources/manus.py`、`src/sources/oiloil.py`）
  4. `JSON-LD`（Schema.org `Blog` / `CollectionPage`）与 `sitemap.xml`
  5. 最小语义 HTML（优先 `<section>`、`<time datetime>`、`a[href^=...]` 等语义标签，尽量避免绑定视觉样式类名，先例见 `src/sources/daihuiyi.py`）

## 2. 内容、摘要与多语言约定

- **仅输出标题与列表层摘要**：不抓取也不输出正文全文（`content:encoded`）。
- **无摘要时省略 `<description>`**：列表层无摘要时将 `FeedItem.summary` 设为空字符串，由 `src/rss.py` 省略 `<description>` 标签，**不回填标题**；仅对加密提示、付费试读标记或外链来源域名（如 `Published on <host>`）保留简短状态说明，且说明中不重复标题。
- **多语言策略**：中英文并存的站点默认**中文优先、缺失时回退英文**，按稳定文章标识（如 `recordUid`）去重，同一文章不重复输出。
- **产物确定性**：`src/build.py --check-remote` 按字节比对已发布产物，须跳过会随请求变化的临时签名字段（如带过期参数的媒体链接），并按 `(item.pub_date, item.link)` 降序稳定排序。

## 3. 模块契约与验证

- 每个订阅源暴露统一的 `build_feed(fetcher=fetch_text) -> Feed` 入口，在 `src/sources/__init__.py` 的 `SOURCES` 注册，并同步更新 `README.md` 订阅源表。
- 离线单测须断言 `fetcher` 仅访问预期的列表/索引 URL，防止后续改动意外引入详情页抓取（先例见 `tests/test_oiloil.py`、`tests/test_daihuiyi.py`）。
- 变更完成后，除运行 `uv run python -m unittest discover -s tests -v` 外，执行 `uv run python -m src.build --source <id> --out-dir dist` 核验实时抓取结果、条目数与生成的 XML 合法性。
