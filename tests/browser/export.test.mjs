import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { chromium } from "playwright-core";
import readXlsxFile from "read-excel-file/node";

const root = fileURLToPath(new URL("../../", import.meta.url));
const extension = path.join(root, "extension");
const profile = await readFile(path.join(root, "tests/fixtures/profile.html"), "utf8");
const collection = await readFile(path.join(root, "tests/fixtures/collection_page.html"), "utf8");
const bookPage = await readFile(path.join(root, "tests/fixtures/book_collection_page.html"), "utf8");
const origin = "https://www.douban.com";
const collect = "https://movie.douban.com/people/tester/collect";
const firstPage = `
  <div class="grid-view"><div class="item">
    <p class="title"><a href="/subject/00123/">=原样保存</a></p>
    <p class="comment">A &amp; B</p>
  </div></div>
  <span class="subject-num">1-1 / 3</span>
  <span class="next"><a href="?start=1">后页</a></span>`;

async function readExport(filename, sheetName) {
  const sheets = await readXlsxFile(filename);
  assert.deepEqual(sheets.map(sheet => sheet.sheet), [sheetName, "_Meta"]);
  const [columns, ...rows] = sheets[0].data;
  const meta = Object.fromEntries(sheets[1].data.slice(1));
  assert.equal(meta.collection, "all");
  assert.equal(meta.douban_user_id, "tester");
  assert.equal(meta.record_count, rows.length);
  const records = rows.map(row => Object.fromEntries(columns.map((column, i) => [column, row[i]])));
  return { columns, records, meta };
}

test("插件逐页保存进度，中断后跨标签页继续导出并下载", async () => {
  const dir = await mkdtemp(path.join(tmpdir(), "douban-browser-test-"));
  const context = await chromium.launchPersistentContext(path.join(dir, "profile"), {
    channel: "chromium", headless: true,
    args: ["--disable-extensions-except=" + extension, "--load-extension=" + extension],
  });
  try {
    const worker = context.serviceWorkers()[0] || await context.waitForEvent("serviceworker");
    const exportPage = new URL("export.html", worker.url()).href;
    let loggedIn = false;
    let blocked = true;
    const offsets = [];
    const titleRequests = [];
    await context.route(/^https?:/, async route => {
      const url = new URL(route.request().url());
      const html = body => route.fulfill({ contentType: "text/html;charset=utf-8", body });
      if (url.href === origin + "/mine/") {
        if (!loggedIn) return html("<h1>登录豆瓣</h1>");
        return html(profile.replace("<body>", '<body><div class="nav-user-account"><a href="/people/tester/">个人主页</a></div>'));
      }
      if (url.origin + url.pathname === collect) {
        const offset = url.searchParams.get("start");
        offsets.push(offset);
        if (offset === "0") return html(firstPage);
        if (blocked) return html("<title>安全验证</title><h1>请输入验证码</h1>");
        return html(collection.replace("1-2 / 20", "2-3 / 3").replace(/<span class="next">.*?<\/span>/s, ""));
      }
      if (url.hostname === "movie.douban.com" && url.pathname === "/j/subject_abstract") {
        const id = url.searchParams.get("subject_id");
        if (id === "27010768" && !titleRequests.includes(id)) {
          titleRequests.push(id);
          return route.fulfill({ status: 429 });
        }
        titleRequests.push(id);
        const title = {
          1292052: "肖申克的救赎 The Shawshank Redemption\u200e (1994)",
          27010768: "寄生虫 기생충\u200e (2019)",
          30252495: "1917\u200e (2019)",
        }[id];
        return route.fulfill({ json: title ? { r: 0, subject: { title } } : { r: "error" } });
      }
      if (url.origin === "https://movie.douban.com" && ["/people/tester/do", "/people/tester/wish"].includes(url.pathname)) {
        if (url.pathname.endsWith("/do")) {
          return html(`<h1>在看的电视剧(1)</h1><div class="grid-view"><div class="item">
            <img alt="Test Series"><p class="title"><a href="/subject/123/"><em>测试条目</em> / Test Series</a></p>
          </div></div>`);
        }
        return html(`<h1>想看的影视(2)</h1><div class="list-view">
          <div class="item"><p class="title"><a href="/subject/27010768/"><em>기생충</em></a></p></div>
          <div class="item"><p class="title"><a href="/subject/30252495/">1917</a></p></div>
        </div>`);
      }
      return route.abort();
    });
    const page = await context.newPage();
    await page.goto(exportPage);
    assert.deepEqual(await page.locator("#collection option").allTextContents(), ["影视", "读书"]);
    await page.locator("#start").click();
    await page.getByText(/未能识别当前账号/).waitFor();
    loggedIn = true;
    await page.locator("#start").click();
    await page.getByText(/豆瓣要求验证/).waitFor();
    assert.deepEqual(offsets, ["0", "1"]);
    await page.close();

    const resumed = await context.newPage();
    await resumed.goto(exportPage);
    blocked = false;
    await resumed.locator("#start").click();
    await resumed.getByText(/豆瓣限制了片名查询/).waitFor();
    assert.deepEqual(titleRequests, ["1292052", "27010768"]);
    await resumed.reload();
    await resumed.locator("#start").click();
    await resumed.getByText(/已读完全部页面/).waitFor();
    assert.deepEqual(offsets, ["0", "1", "1"]);
    assert.deepEqual(titleRequests, ["1292052", "27010768", "27010768", "30252495"]);
    const downloaded = resumed.waitForEvent("download");
    await resumed.locator("#download").click();
    const file = await downloaded;
    assert.match(file.suggestedFilename(), /^douban-movies-all-tester-\d{14}\.xlsx$/);
    const filename = path.join(dir, "data.xlsx");
    await file.saveAs(filename);
    const { columns, records, meta } = await readExport(filename, "Movies");
    assert.equal(meta.format, "aio-life-movie-import");
    assert.deepEqual(columns, ["douban_subject_id", "title", "type", "director", "url", "status", "marked_date", "rating", "remark"]);
    assert.equal(records[0].douban_subject_id, "00123");
    assert.equal(records[0].title, "=原样保存");
    assert.equal(records[0].remark, "A & B");
    assert.deepEqual(records.slice(1).map(row => row.title), ["肖申克的救赎", "测试剧集", "测试条目", "寄生虫", "1917"]);
    assert.deepEqual(records[1].marked_date, new Date("2025-08-12T00:00:00Z"));
    assert.equal(records[1].rating, 5);
    assert.deepEqual(records.slice(2).map(row => row.type), ["series", "series", "movie", "movie"]);
    assert.deepEqual(records.map(row => row.status), ["completed", "completed", "completed", "in_progress", "not_started", "not_started"]);
    const checks = await resumed.evaluate(async () => {
      const { readCollection } = await import("./douban.js");
      const check = html => {
        const template = document.createElement("template");
        template.innerHTML = html;
        const url = "https://movie.douban.com/people/tester/collect";
        try { return readCollection({ doc: template.content, url }, "tester", url); }
        catch (error) { return error.message; }
      };
      return [check("<h1>还没有看过电影</h1>").records.length, check("<p>隐私设置</p>"),
        check('<span class="next"><a href="https://example.com/">下一页</a></span>'),
        check('<span class="next"><a href="?start=0">下一页</a></span>')];
    });
    assert.equal(checks[0], 0);
    assert.match(checks[1], /无法识别/);
    assert.match(checks[2], /分页地址/);
    assert.match(checks[3], /重复分页/);

  } finally {
    await context.close();
    await rm(dir, { force: true, recursive: true });
  }
});

test("读书合并三个状态，中断后接续并导出一个文件", async () => {
  const dir = await mkdtemp(path.join(tmpdir(), "douban-books-test-"));
  const context = await chromium.launchPersistentContext(path.join(dir, "profile"), {
    channel: "chromium", headless: true,
    args: ["--disable-extensions-except=" + extension, "--load-extension=" + extension],
  });
  try {
    const worker = context.serviceWorkers()[0] || await context.waitForEvent("serviceworker");
    const page = await context.newPage();
    const requests = [];
    await context.route(/^https?:/, async route => {
      const url = new URL(route.request().url());
      const html = body => route.fulfill({ contentType: "text/html;charset=utf-8", body });
      if (url.href === origin + "/mine/") {
        return html(profile.replace("<body>", '<body><div class="nav-user-account"><a href="/people/tester/">个人主页</a></div>'));
      }
      if (url.hostname !== "book.douban.com") return route.abort();
      requests.push([url.pathname, url.searchParams.get("start")]);
      if (url.pathname === "/people/tester/do") {
        return html('<h1>在读的书(1)</h1><li class="subject-item"><h2><a href="/subject/789/">在读条目</a></h2></li>');
      }
      if (url.pathname === "/people/tester/wish") {
        return html('<h1>想读的书(2)</h1><li class="subject-item"><h2><a href="/subject/899/">想读条目</a></h2></li>' +
          '<li class="subject-item"><h2><a href="/subject/00123/">较早的记录</a></h2><span class="date">2024-01-01</span></li>');
      }
      if (url.pathname !== "/people/tester/collect") return route.abort();
      if (url.searchParams.get("start") === "0") return html(bookPage);
      return html('<li class="subject-item"><h2><a href="/subject/456/">第二本书</a></h2></li>');
    });
    await page.goto(new URL("export.html", worker.url()).href);
    await page.locator("#collection").selectOption("books");
    await page.locator("#start").click();
    await page.getByText(/「在读」等待读取第 1 页/).waitFor();
    await page.locator("#pause").click();
    await page.getByText(/已暂停/).waitFor();
    assert.ok(await page.locator("#download").isHidden());
    await page.reload();
    await page.locator("#collection").selectOption("books");
    await page.locator("#start").click();
    await page.getByText(/已读完全部页面/).waitFor();
    assert.deepEqual(requests, [["/people/tester/collect", "0"], ["/people/tester/collect", "1"],
      ["/people/tester/do", "0"], ["/people/tester/wish", "0"]]);
    const downloaded = page.waitForEvent("download");
    await page.locator("#download").click();
    const file = await downloaded;
    assert.match(file.suggestedFilename(), /^douban-books-all-tester-\d{14}\.xlsx$/);
    const target = path.join(dir, "books.xlsx");
    await file.saveAs(target);
    const { columns, records, meta } = await readExport(target, "Books");
    assert.equal(meta.format, "douban-book-export");
    assert.deepEqual(columns, ["douban_subject_id", "title", "author", "publication", "url", "status", "marked_date", "rating", "remark"]);
    assert.deepEqual(records[0], {
      douban_subject_id: "00123", title: "=阅读札记", author: "测试作者",
      publication: "测试作者 / 测试译者 / 示例出版社 / 2024-03",
      url: "https://book.douban.com/subject/00123/", status: "completed",
      marked_date: new Date("2025-08-12T00:00:00Z"), rating: 4, remark: "章节 A & B",
    });
    assert.equal(records[1].rating, null);
    assert.deepEqual(records.map(row => row.status), ["completed", "completed", "in_progress", "not_started"]);
    await page.locator("#collection").selectOption("movies");
    assert.ok(await page.locator("#download").isHidden());
    const statuses = await page.evaluate(async (html) => {
      const { firstPage, readCollection } = await import("./douban.js");
      const template = document.createElement("template");
      template.innerHTML = html;
      return ["reading", "wish"].map(kind => {
        const url = firstPage("tester", kind);
        const result = readCollection({ url, doc: template.content }, "tester", url, kind);
        return [new URL(result.next).pathname, result.records[0].status];
      });
    }, bookPage);
    assert.deepEqual(statuses, [["/people/tester/do", "in_progress"], ["/people/tester/wish", "not_started"]]);
  } finally {
    await context.close();
    await rm(dir, { force: true, recursive: true });
  }
});
