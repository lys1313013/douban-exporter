# douban-exporter

选择「影视」或「读书」即可将当前账号该类型的全部记录导出为一个 Excel。影视包含看过、在看、想看，读书包含读过、在读、想读。每条记录的状态保存在 `status` 列。观影文件兼容 AIO Life 观影导入。

## Chrome / Edge 浏览器扩展

1. 在 Chrome 打开 `chrome://extensions`（Edge 使用 `edge://extensions`），开启开发者模式，点击「加载已解压的扩展程序」，选择本项目的 `extension` 目录。
2. 在同一浏览器配置中登录豆瓣，打开扩展「豆瓣记录导出」，选择「影视」或「读书」，点击「开始导出」。导出期间保留此标签页。
3. 三个状态全部读完后，点击「下载 Excel」。更新扩展后，在扩展管理页点击「重新加载」，再打开导出页。若旧版只能导出影视，请在扩展详情中确认已允许访问 `book.douban.com`。

插件通过浏览器已有会话访问自己的账号主页和各状态列表，全程在本机运行，无需复制 Cookie。每页间隔至少五秒。遇到限制或验证码会暂停，可打开页面里的豆瓣链接手动处理，恢复正常后点击「继续导出」。关闭标签页后，用同一账号再次选择相同类型即可续传。完成的批次可再次下载，点击「从第一页重新读取」可更新该类型的全部状态。

导出的 Excel 保存在浏览器的下载位置。文件名包含当前豆瓣账号 ID，工作簿的 `_Meta` 表包含账号 ID 和昵称。

扩展按列表页显示的片名、日期、个人评分和短评导出，类型根据页面中的剧集标记判断，缺少标记时按电影处理。导演信息取自列表页可识别的介绍，可能缺失。

### 使用范围

在中国大陆，《个人信息保护法》第四十五条赋予个人向处理者请求查阅、复制本人个人信息的权利。豆瓣 App 的「设置 → 个人信息管理 → 个人信息下载」可申请个人信息副本。[个人信息保护法](https://www.samr.gov.cn/wljys/gzzd/art/2023/art_3ef1e889c1e644d4b65b5f5c7f432386.html) · [豆瓣个人信息保护政策](https://www.douban.com/about/privacy)

豆瓣的法律声明将基于其内容开发插件列入书面许可限制，并保留法律另有规定的例外。个人本地备份仍有平台条款风险。计划上架、对外提供服务或商用时，建议先取得书面授权。[豆瓣法律声明第二部分](https://www.douban.com/about/legal)

## Excel 契约

观影工作簿的第一页是 `Movies`，第二页是 `_Meta`。

`Movies` 第一行固定为以下九列，顺序不可改变：

| 列名 | 必填 | 说明 |
|---|---:|---|
| `douban_subject_id` | 是 | 豆瓣影视条目 ID，按文本保存 |
| `title` | 是 | 影视名称，最多 255 个字符 |
| `type` | 是 | `movie`（电影）或 `series`（电视/剧集） |
| `director` | 否 | 导演，最多 100 个字符 |
| `url` | 是 | 规范豆瓣条目地址 |
| `status` | 是 | 「看过」为 `completed`，「在看」为 `in_progress`，「想看」为 `not_started` |
| `marked_date` | 否 | 标记为当前观影状态的日期，Excel 日期值 |
| `rating` | 否 | 用户评分，整数 1 到 5 |
| `remark` | 否 | 用户短评，最多 1000 个字符 |

`_Meta` 使用 `key/value` 两列，包含格式、版本、来源、豆瓣账号、昵称、导出时间和记录数量。合并导出的 `collection` 为 `all`。如果同一条目出现在多个状态，按豆瓣条目 ID 保留标记日期最新的一条，同日或均无日期时保留后读取的状态。

### 读书工作簿

`Books` 表依次包含 `douban_subject_id`、`title`、`author`、`publication`、`url`、`status`、`marked_date`、`rating`、`remark`。作者优先取页面标注的作者，缺少该标注时取出版信息的第一段。`publication` 保留完整出版信息，方便核对合著者、译者和版本。标记日期、个人评分和短评缺失时留空。

「读过」「在读」「想读」分别对应 `completed`、`in_progress`、`not_started`。`_Meta` 中的 `format` 为 `douban-book-export`。三个状态均为空时也可导出带表头的 Excel。

## 开发测试

使用扩展无需安装开发依赖。运行测试时使用 Node.js 20.12 或更高版本。测试使用独立的 Chromium 配置和虚构的豆瓣账号，在本地验证影视和读书导出、断点续传及 Excel 内容。

```bash
cd tests/browser
npm ci
npx playwright-core install chromium
npm test
```
