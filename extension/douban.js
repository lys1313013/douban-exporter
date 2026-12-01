export const profileUrl = "https://www.douban.com/mine/";
const profilePath = /^\/people\/([A-Za-z0-9._-]{1,128})\/?$/;
const movieOrigin = "https://movie.douban.com";
const bookOrigin = "https://book.douban.com";
const hanScript = /\p{Script=Han}/u;
const collections = {
  watched: { origin: movieOrigin, path: "collect", label: "看过", status: "completed" },
  watching: { origin: movieOrigin, path: "do", label: "在看", status: "in_progress" },
  "to-watch": { origin: movieOrigin, path: "wish", label: "想看", status: "not_started" },
  read: { origin: bookOrigin, path: "collect", label: "读过", status: "completed" },
  reading: { origin: bookOrigin, path: "do", label: "在读", status: "in_progress" },
  wish: { origin: bookOrigin, path: "wish", label: "想读", status: "not_started" },
};

export const mediaCollections = {
  movies: ["watched", "watching", "to-watch"],
  books: ["read", "reading", "wish"],
};

export function collectionLabel(kind) {
  return collections[kind].label;
}

function text(node) {
  return (node?.textContent || "").replace(/\s+/g, " ").trim();
}

export function needsMovieTitle(title) {
  return !hanScript.test(title) || /[\p{Script=Hangul}\p{Script=Hiragana}\p{Script=Katakana}]/u.test(title);
}

export async function readMovieTitle(id, original, signal) {
  const url = new URL("/j/subject_abstract", movieOrigin);
  url.searchParams.set("subject_id", id);
  const retryMessage = "暂时无法查询豆瓣片名。请稍后点击继续导出。";
  const requestSignal = AbortSignal.any([signal, AbortSignal.timeout(10000)]);
  let response;
  try {
    response = await fetch(url, {
      credentials: "omit", cache: "no-store", referrerPolicy: "no-referrer", redirect: "error", signal: requestSignal,
    });
  } catch {
    signal.throwIfAborted();
    throw new Error(retryMessage);
  }
  if ([403, 418, 429].includes(response.status)) {
    throw new Error("豆瓣限制了片名查询（HTTP " + response.status + "）。请稍后点击继续导出。");
  }
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(retryMessage);
  const data = await response.json().catch(() => null);
  signal.throwIfAborted();
  if (data?.r === "error") return null;
  const summary = data?.subject?.title;
  if (typeof summary !== "string" || !summary.trim()) throw new Error(retryMessage);

  const clean = value => value.replace(/[\u200e\u200f]/g, "").replace(/\s+/g, " ").trim();
  const title = clean(summary).replace(/\s+\(\d{4}\)$/, "");
  const originalIndex = title.toLowerCase().lastIndexOf(" " + clean(original).toLowerCase());
  const localized = originalIndex > 0 ? title.slice(0, originalIndex).replace(/[\s/·-]+$/, "") : title;
  return needsMovieTitle(localized) ? null : localized.slice(0, 255);
}

export function isBookCollection(kind) {
  return collections[kind].origin === bookOrigin;
}

export function firstPage(id, kind = "watched") {
  const { origin, path } = collections[kind];
  const query = isBookCollection(kind) ? "start=0&sort=time&mode=grid" : "start=0&sort=time&rating=all&filter=all&mode=grid";
  return origin + "/people/" + id + "/" + path + "?" + query;
}

export function collectionUrl(raw, id, base, kind = "watched") {
  const { origin, path, label } = collections[kind];
  const url = new URL(raw, base || origin);
  const offsets = url.searchParams.getAll("start");
  if (url.origin !== origin || url.username || url.password ||
      url.pathname.replace(/\/$/, "") !== "/people/" + id + "/" + path ||
      offsets.length > 1 || !/^\d+$/.test(offsets[0] ?? "0")) {
    throw new Error("分页地址与当前账号的「" + label + "」列表不一致。");
  }
  return url.href;
}

export function offset(url) {
  return Number(new URL(url).searchParams.get("start") || 0);
}

export async function readDocument(url, signal) {
  let response;
  try {
    response = await fetch(url, {
      credentials: "include", cache: "no-store", referrerPolicy: "no-referrer",
      signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
    });
  } catch (error) {
    signal.throwIfAborted();
    throw new Error("无法访问豆瓣。请打开豆瓣检查登录、验证和网络状态，再继续。");
  }
  if ([403, 418, 429].includes(response.status)) {
    throw new Error("豆瓣限制了访问（HTTP " + response.status + "）。请在豆瓣页面查看提示，恢复后再继续。");
  }
  if (!response.ok) throw new Error("豆瓣返回 HTTP " + response.status + "，请稍后再试。");
  // template 内容保持惰性，网页中的脚本、图片和表单均不会挂载到扩展页面。
  const template = document.createElement("template");
  template.innerHTML = await response.text();
  const doc = template.content;
  const prompt = text(doc.querySelector("h1, h2, title"));
  if (doc.querySelector("form[action*='captcha' i], input[name*='captcha' i]") ||
      (!doc.querySelector(".grid-view .item, .list-view .item, .subject-item, #db-usr-profile") &&
       /异常请求|请输入验证码|安全验证|captcha/i.test(prompt + " " + text(doc)))) {
    throw new Error("豆瓣要求验证。请在豆瓣页面完成验证，再回来继续。");
  }
  return { doc, url: response.url };
}

function profileId(url) {
  if (!url) return null;
  const link = new URL(url, profileUrl);
  return link.origin === "https://www.douban.com" && link.pathname.match(profilePath)?.[1] || null;
}

function menuAccount(doc) {
  const links = doc.querySelectorAll(".nav-user-account a[href*='/people/']");
  for (const link of links) {
    const id = profileId(link.getAttribute("href"));
    if (id) return id;
  }
  return null;
}

export function identityFromProfile({ doc, url }) {
  const final = new URL(url);
  const menu = menuAccount(doc);
  const id = profileId(url) || (final.href === profileUrl && menu);
  if (!id || (menu && menu !== id)) {
    throw new Error("未能识别当前账号。请在此浏览器登录豆瓣，然后再试。");
  }
  const heading = doc.querySelector("#db-usr-profile h1, .info h1")?.cloneNode(true);
  heading?.querySelectorAll("a, small, .pl").forEach(node => node.remove());
  const name = (text(heading) || text(doc.querySelector("title")))
    .replace(/\s*(?:- 豆瓣|的个人主页|\(\s*编辑\s*\)|（\s*编辑\s*）)\s*$/g, "").trim();
  return { id, nickname: name || id };
}

function readMovie(item, status, seriesList) {
  const link = item.querySelector(".title a[href*='/subject/']") || item.querySelector("a[href*='/subject/']");
  const match = link && new URL(link.getAttribute("href"), movieOrigin).pathname.match(/^\/subject\/(\d+)\/?$/);
  const titles = [item.querySelector("img[alt]")?.getAttribute("alt")?.trim(),
    text(link?.querySelector("em")), text(link)]
    .filter(Boolean).map(value => value.split(/\s+\/\s+/)[0].trim());
  const title = titles.find(value => !needsMovieTitle(value)) || titles[0];
  if (!match || !title) throw new Error("部分条目缺少编号或片名，已暂停以免遗漏记录。");
  const id = match[1];
  const intro = text(item.querySelector(".intro"));
  const first = intro.split("/")[0].trim();
  const director = /^(?:主演[：:]|\d{4}\b)/.test(first) ? "" : first.replace(/^导演\s*[：:]\s*/, "");
  return {
    douban_subject_id: id, title: title.slice(0, 255),
    type: seriesList || /\bTV\b|电视剧|剧集|迷你剧|\d+\s*集|第[一二三四五六七八九十\d]+季/i.test(intro + " " + title) ? "series" : "movie",
    director: director.slice(0, 100), url: movieOrigin + "/subject/" + id + "/", status,
    ...markDetails(item),
  };
}

function readBook(item, status) {
  const link = item.querySelector("h2 a[href], .title a[href]");
  const url = link && new URL(link.getAttribute("href"), bookOrigin);
  const id = url?.origin === bookOrigin && url.pathname.match(/^\/subject\/(\d+)\/?$/)?.[1];
  const titleAttribute = link?.getAttribute("title")?.trim();
  const visibleTitle = text(link);
  const title = titleAttribute && (hanScript.test(titleAttribute) || !hanScript.test(visibleTitle))
    ? titleAttribute : visibleTitle;
  if (!id || !title) throw new Error("部分图书缺少编号或书名，已暂停以免遗漏记录。");
  const publication = text(item.querySelector(".pub, .intro"));
  return {
    douban_subject_id: id, title: title.slice(0, 255),
    author: text(item.querySelector(".author")) || publication.split("/")[0].trim(),
    publication, url: bookOrigin + "/subject/" + id + "/", status,
    ...markDetails(item),
  };
}

function markDetails(item) {
  const rating = item.querySelector(".rating1-t, .rating2-t, .rating3-t, .rating4-t, .rating5-t");
  const date = text(item.querySelector(".date")).match(/\b\d{4}-\d{2}-\d{2}\b/)?.[0];
  return {
    marked_date: validDate(date) ? date : null,
    rating: rating ? Number(rating.className.match(/\brating([1-5])-t\b/)[1]) : null,
    remark: text(item.querySelector(".comment")).slice(0, 1000),
  };
}

function validDate(value) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(value + "T00:00:00Z");
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

export function readCollection({ doc, url }, id, expectedUrl, kind = "watched") {
  collectionUrl(url, id, undefined, kind);
  if (offset(url) !== offset(expectedUrl)) throw new Error("豆瓣返回的页码与进度不符，已暂停。");
  const menu = menuAccount(doc);
  if ((menu && menu !== id) || (!doc.querySelector(".nav-user-account") &&
      doc.querySelector("#db-global-nav a[href*='accounts.douban.com'][href*='login']"))) {
    throw new Error("登录状态已变化。请确认当前豆瓣账号后再继续。");
  }
  const { label, status } = collections[kind];
  const books = isBookCollection(kind);
  const heading = text(doc.querySelector("#content h1, h1"));
  const seriesList = kind === "watching" && heading.includes("在看的电视剧");
  const items = doc.querySelectorAll(books ? ".subject-item, .grid-view .item, .list-view .item" : ".grid-view .item, .list-view .item");
  const records = Array.from(items, item => books ? readBook(item, status) : readMovie(item, status, seriesList));
  let totalMatch = text(doc.querySelector(".subject-num")).match(/\/\s*([\d,]+)/);
  if (!totalMatch) {
    const subject = books ? "书" : "(?:电影|电视剧|影视|剧集)";
    totalMatch = heading.match(new RegExp(label + "的" + subject + "\\s*[（(]\\s*([\\d,]+)\\s*[本册部]?\\s*[)）]"));
  }
  const total = totalMatch ? Number(totalMatch[1].replaceAll(",", "")) : null;
  const href = doc.querySelector(".paginator .next a[href], span.next a[href]")?.getAttribute("href");
  const next = href ? collectionUrl(href, id, url, kind) : null;
  if (next && offset(next) <= offset(url)) throw new Error("豆瓣返回了重复分页，已暂停。");
  const main = doc.querySelector("#content") || doc;
  if (!records.length) {
    const content = text(main);
    const empty = new RegExp("(?:没有|暂无)(?:任何)?\\s*" + label).test(content) ||
      (kind === "watched" && /(?:^|\D)0\s*部/.test(content));
    if (next || (total !== null && total !== 0) || (total !== 0 && !empty)) {
      throw new Error("无法识别「" + label + "」列表，请在豆瓣检查页面后再继续。");
    }
  }
  return { records, next, total };
}
