import { collectionLabel, collectionUrl, firstPage, identityFromProfile, mediaCollections, needsMovieTitle,
  profileUrl, readCollection, readDocument, readMovieTitle } from "./douban.js";
import { makeWorkbook } from "./workbook.js";

const byId = id => document.getElementById(id);
const start = byId("start");
const pause = byId("pause");
const restart = byId("restart");
const download = byId("download");
const visit = byId("visit");
const status = byId("status");
const collection = byId("collection");
let controller;
let objectUrl;
const pageIntervalMs = 5000;
const titleIntervalMs = 1000;

function showProgress(state, kind, index, listCount) {
  const count = state.records.length;
  byId("count").textContent = collectionLabel(kind) + " · " + count + (state.total === null ? "" : " / " + state.total) + " 条";
  const progress = byId("progress");
  progress.max = listCount;
  const fraction = state.total ? Math.min(count / state.total, 1) : 0;
  progress.value = index + (state.next ? fraction : 1);
}

function waitForRequest(signal, intervalMs) {
  return new Promise((resolve, reject) => {
    signal.throwIfAborted();
    function abort() {
      clearTimeout(timer);
      reject(signal.reason);
    }
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", abort);
      resolve();
    }, intervalMs);
    signal.addEventListener("abort", abort, { once: true });
  });
}

async function resolveMovieTitles(records, signal) {
  const keyFor = row => "movie-title:" + row.douban_subject_id;
  const candidates = records.filter(row => needsMovieTitle(row.title));
  if (!candidates.length) return records;
  const titles = await chrome.storage.local.get(candidates.map(keyFor));
  const pending = candidates.filter(row => !Object.hasOwn(titles, keyFor(row)));
  for (const [index, row] of pending.entries()) {
    status.textContent = "正在补全豆瓣中文片名（" + (index + 1) + " / " + pending.length + "）…";
    await waitForRequest(signal, titleIntervalMs);
    const title = await readMovieTitle(row.douban_subject_id, row.title, signal);
    const key = keyFor(row);
    await chrome.storage.local.set({ [key]: title });
    titles[key] = title;
  }
  return records.map(row => {
    const title = titles[keyFor(row)];
    return title ? { ...row, title } : row;
  });
}

function ready(identity, records, media) {
  const now = new Date();
  objectUrl = URL.createObjectURL(makeWorkbook(identity, records, now, media));
  download.href = objectUrl;
  const timestamp = [now.getFullYear(), now.getMonth()+1, now.getDate(), now.getHours(), now.getMinutes(), now.getSeconds()]
    .map(value => String(value).padStart(2, "0")).join("");
  download.download = "douban-" + media + "-all-" + identity.id + "-" + timestamp + ".xlsx";
  byId("count").textContent = "共 " + records.length + " 条";
  download.hidden = false;
  start.hidden = true;
  restart.hidden = false;
  status.textContent = "已读完全部页面，可以下载 Excel。";
}

async function readList(identity, kind, state, signal, save, updateProgress) {
  updateProgress(state);
  const records = new Map(state.records.map(record => [record.douban_subject_id, record]));
  while (state.next) {
    visit.href = collectionUrl(state.next, identity.id, undefined, kind);
    visit.textContent = "在豆瓣打开待导出页 ↗";
    status.textContent = "「" + collectionLabel(kind) + "」" + (state.pages ? "已保存 " + state.pages + " 页，" : "") + "等待读取第 " + (state.pages + 1) + " 页…";
    await waitForRequest(signal, pageIntervalMs);
    const page = readCollection(await readDocument(state.next, signal), identity.id, state.next, kind);
    signal.throwIfAborted();
    for (const row of page.records) records.set(row.douban_subject_id, row);
    const total = page.total ?? state.total;
    if (!page.next && total !== null && total !== records.size) {
      throw new Error("已读到末页，但记录数与豆瓣显示的总数不一致。可核对列表后从第一页重新读取。");
    }
    const updated = { records: Array.from(records.values()), pages: state.pages + 1, next: page.next, total };
    await save(updated);
    state = updated;
    updateProgress(state);
  }
  return state.records;
}

async function run(fresh, signal, media) {
  const identity = identityFromProfile(await readDocument(profileUrl, signal));
  byId("account").textContent = identity.nickname + "（" + identity.id + "）";
  const kinds = mediaCollections[media];
  const prefix = media === "books" ? "book:" : "movie:";
  const keys = kinds.map(kind => kind === "watched" ? "collect:" + identity.id : prefix + kind + ":" + identity.id);
  const batchKey = "all:" + media + ":" + identity.id;
  const saved = await chrome.storage.local.get([batchKey, ...keys]);
  let newBatch = fresh || !saved[batchKey];
  const states = {};
  for (const [index, kind] of kinds.entries()) {
    const old = saved[keys[index]];
    // 旧版单状态的未完成分页可接续。已完成的旧快照在首次合并导出时重新读取。
    states[keys[index]] = !fresh && old && (saved[batchKey] || old.next) ? old :
      { records: [], pages: 0, next: firstPage(identity.id, kind), total: null };
  }

  const merged = new Map();
  for (const [index, kind] of kinds.entries()) {
    signal.throwIfAborted();
    const key = keys[index];
    const records = await readList(identity, kind, states[key], signal, async updated => {
      states[key] = updated;
      // 首次成功保存时同时替换三个状态的进度，重新读取中断后也能从同一批次恢复。
      await chrome.storage.local.set(newBatch ? { ...states, [batchKey]: true } : { [key]: updated });
      newBatch = false;
    }, state => showProgress(state, kind, index, kinds.length));
    for (const row of records) {
      const previous = merged.get(row.douban_subject_id);
      if (!previous || (row.marked_date || "") >= (previous.marked_date || "")) {
        merged.set(row.douban_subject_id, row);
      }
    }
  }
  const records = Array.from(merged.values());
  const exportRecords = media === "movies" ? await resolveMovieTitles(records, signal) : records;
  signal.throwIfAborted();
  ready(identity, exportRecords, media);
}

function clearDownload() {
  if (objectUrl) URL.revokeObjectURL(objectUrl);
  objectUrl = null;
  download.removeAttribute("href");
  download.hidden = true;
}

async function begin(fresh) {
  if (controller) return;
  controller = new AbortController();
  const signal = controller.signal;
  const media = collection.value;
  collection.disabled = true;
  clearDownload();
  start.hidden = false;
  start.disabled = true;
  restart.hidden = true;
  pause.hidden = false;
  visit.href = profileUrl;
  visit.textContent = "在豆瓣查看账号 ↗";
  byId("count").textContent = "识别账号中";
  byId("progress").removeAttribute("value");
  status.textContent = "正在确认当前浏览器登录的豆瓣账号…";
  try {
    await navigator.locks.request("export-watched-movies", { ifAvailable: true }, async lock => {
      if (!lock) throw new Error("另一个标签页正在导出，请切换到该标签页。");
      await run(fresh, signal, media);
    });
  } catch (error) {
    status.textContent = signal.aborted ? "已暂停。点击继续导出即可接续已保存的页面。" : error.message;
    if (byId("count").textContent === "识别账号中") {
      byId("account").textContent = "当前进度";
      byId("count").textContent = "等待开始";
      byId("progress").value = 0;
    } else {
      restart.hidden = false;
    }
    start.textContent = "继续导出";
  } finally {
    start.disabled = false;
    pause.hidden = true;
    controller = null;
    collection.disabled = false;
  }
}

collection.addEventListener("change", () => {
  clearDownload();
  byId("account").textContent = "当前进度";
  byId("count").textContent = "等待开始";
  byId("progress").value = 0;
  visit.href = profileUrl;
  visit.textContent = "在豆瓣查看账号 ↗";
  status.textContent = "请在此浏览器登录豆瓣，导出期间保留此标签页。";
  start.hidden = false;
  start.textContent = "开始导出";
  restart.hidden = true;
});

start.addEventListener("click", () => begin(false));
pause.addEventListener("click", () => controller?.abort());
restart.addEventListener("click", () => {
  if (confirm("重新读取所选类型的全部状态？成功读取第一页后将替换这次导出的旧进度。")) begin(true);
});
