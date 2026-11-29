# douban-exporter

将当前登录豆瓣账号的“看过”记录导出为 AIO Life 可导入的 Excel 文件。

这是一个本地命令行工具。豆瓣 Cookie 只用于当前进程访问豆瓣，不会写入日志、断点文件或 Excel，也不会发送给 AIO Life 服务端。

## 环境

- Python 3.9+
- macOS、Linux 或 Windows

## 安装

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Windows PowerShell 激活命令：

```powershell
.venv\Scripts\Activate.ps1
```

## 获取 Cookie

1. 在浏览器登录豆瓣。
2. 打开自己的豆瓣电影“看过”页面。
3. 打开开发者工具的 Network 面板并刷新页面。
4. 选择一个 `movie.douban.com` 请求，在 Request Headers 中复制 `Cookie` 的值。

Cookie 等同于临时登录凭证。不要发送给他人，不要提交到 Git。建议导出后退出本次豆瓣登录，使 Cookie 失效。

## 导出

```bash
python -m douban_exporter
```

只验证第一页（约 15 条）时使用：

```bash
python -m douban_exporter --pages 1
```

片名会通过豆瓣移动端结构化接口尽量补成中文，并缓存在 `.cache/douban-title-cache.json`；
缓存不包含 Cookie，重复导出时无需再次解析已经成功获取的片名。

程序会隐藏式提示粘贴 Cookie。输出文件保存在 `output/`：

```text
douban-movies-{豆瓣账号ID}-{yyyyMMddHHmmss}.xlsx
```

如果当前终端不支持隐藏输入，可以建立一个只包含 Cookie 值的临时文件：

```bash
chmod 600 cookie.txt
python -m douban_exporter --cookie-file cookie.txt
```

`cookie*.txt` 已被 `.gitignore` 排除。导出结束后应删除该文件。

## 请求策略

- 只访问当前账号个人主页和“看过”列表分页。
- 请求严格串行，相邻请求至少间隔 5 秒。
- 不访问每部影视的详情页，不下载封面。
- HTTP 403、418、429 或验证码页面会立即终止。
- 网络错误和 HTTP 5xx 最多重试两次。
- 每页完成后写入不含 Cookie 的 `.cache` 断点文件；成功生成 Excel 后自动删除断点。

这只是降低访问量并隔离 AIO Life 服务器 IP，不能保证豆瓣不会限制当前网络或账号，也不代表获得豆瓣的数据使用授权。

## Excel 契约

工作簿仅包含两个工作表：第一页是 `Movies`，第二页是 `_Meta`。

`Movies` 第一行固定为以下九列，顺序不可改变：

| 列名 | 必填 | 说明 |
|---|---:|---|
| `douban_subject_id` | 是 | 豆瓣影视条目 ID，按文本保存 |
| `title` | 是 | 影视名称，最多 255 个字符 |
| `type` | 是 | `movie`（电影）或 `series`（电视/剧集） |
| `director` | 否 | 导演，最多 100 个字符 |
| `url` | 是 | 规范豆瓣条目地址 |
| `status` | 是 | V1 固定为 `completed` |
| `marked_date` | 否 | 豆瓣标记看过日期，Excel 日期值 |
| `rating` | 否 | 用户评分，整数 1 到 5 |
| `remark` | 否 | 用户短评，最多 1000 个字符 |

`_Meta` 使用 `key/value` 两列，包含格式、版本、来源、豆瓣账号、昵称、导出时间和记录数量。Cookie 不会出现在工作簿中。

## 测试

```bash
python -m unittest discover -s tests -v
python -m compileall douban_exporter tests
```
