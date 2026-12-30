# Personal RSS Feeds

通过 GitHub Actions 定时抓取没有原生 RSS 的公开网站，为每个网站生成独立的 RSS 2.0 XML 文件并发布到 GitHub Pages。

## 现有订阅源

| 源 ID | 站点 | 订阅文件 |
| --- | --- | --- |
| `daihuiyi` | [Blog — Elise Dai](https://daihuiyi.com/blog) | `<Pages URL>/daihuiyi.xml` |
| `oiloil` | [Oil Book](https://book.oiloil.org/) | `<Pages URL>/oiloil.xml` |
| `antaripasaha` | [Antaripa Saha](https://antaripasaha.com/blogs) | `<Pages URL>/antaripasaha.xml` |
| `manus` | [博客 - Manus](https://manus.im/zh-cn/blog) | `<Pages URL>/manus.xml` |

启用 GitHub Pages 后，默认地址格式为 `https://<owner>.github.io/<repo>/daihuiyi.xml`（访问根路径可查看 `index.html` 汇总页）。

## 本地运行

```bash
uv sync
uv run -m unittest discover -s tests -v
uv run -m src.build --out-dir dist --base-url https://cattle0horse.github.io/rss
```

产物输出到 `dist/`（已被 `.gitignore` 忽略，不提交到 `main` 分支）。

## 新增一个源

1. 在 `src/sources/` 下新建模块（如 `example.py`），实现返回 `Feed` 的 `build_feed()` 函数。
2. 在 `src/sources/__init__.py` 的 `SOURCES` 字典中注册该源。
3. 在 `tests/` 下补充对应离线 HTML fixture 测试并运行 `uv run python -m unittest discover -s tests -v`。

## 首次部署到 GitHub Pages

1. 将本仓库推送到 GitHub（`main` 分支）。
2. 进入仓库 **Settings → Pages → Build and deployment → Source**，选择 **GitHub Actions**。
3. 触发一次工作流（`push` 到 `main` 或在 **Actions** 页面手动执行 `workflow_dispatch`）。
4. 工作流默认每天运行一次（UTC `01:23`，即北京时间 `09:23`，避开整点高峰）；如需自定义域名，可在仓库 **Variables** 中设置 `RSS_BASE_URL`。

> **提示**：由于生成的 XML 不提交回 `main` 分支，若仓库连续 60 天没有任何新提交，GitHub 会自动暂停 `schedule` 定时任务；届时在 Actions 页面手动重新启用即可。
