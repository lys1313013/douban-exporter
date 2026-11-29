import { strToU8, zipSync } from "./vendor/fflate.js";

export const columns = ["douban_subject_id", "title", "type", "director", "url", "status", "marked_date", "rating", "remark"];
const bookColumns = ["douban_subject_id", "title", "author", "publication", "url", "status", "marked_date", "rating", "remark"];
const spreadsheet = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const packageNs = "http://schemas.openxmlformats.org/package/2006";
const mime = "application/vnd.openxmlformats-officedocument.spreadsheetml";
const xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';

function escapeText(value) {
  return String(value).replace(/[^\u0009\u000a\u000d\u0020-\ud7ff\ue000-\ufffd\u{10000}-\u{10ffff}]/gu, "")
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

function worksheet(rows, widths, dateColumn = -1) {
  const data = rows.map((row, index) => {
    const cells = row.map((value, column) => {
      if (value == null || value === "") return "";
      const ref = String.fromCharCode(65 + column) + (index + 1);
      if (index > 0 && column === dateColumn) {
        const days = Date.parse(value + "T00:00:00Z") / 86400000 + 25569;
        return '<c r="' + ref + '" s="2"><v>' + days + '</v></c>';
      }
      if (typeof value === "number") return '<c r="' + ref + '"><v>' + value + '</v></c>';
      const style = index === 0 ? ' s="1"' : "";
      return '<c r="' + ref + '"' + style + ' t="inlineStr"><is><t xml:space="preserve">' + escapeText(value) + '</t></is></c>';
    }).join("");
    return '<row r="' + (index + 1) + '">' + cells + '</row>';
  }).join("");
  const cols = widths.map((width, i) => '<col min="' + (i+1) + '" max="' + (i+1) + '" width="' + width + '" customWidth="1"/>').join("");
  const range = "A1:" + String.fromCharCode(64 + widths.length) + rows.length;
  return '<worksheet xmlns="' + spreadsheet + '"><dimension ref="' + range + '"/><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>' + cols + '</cols><sheetData>' + data + '</sheetData><autoFilter ref="' + range + '"/></worksheet>';
}

function relationships(entries) {
  return '<Relationships xmlns="' + packageNs + '/relationships">' + entries.map(([id, type, target]) =>
    '<Relationship Id="' + id + '" Type="' + rel + '/' + type + '" Target="' + target + '"/>'
  ).join("") + '</Relationships>';
}

export function makeWorkbook(identity, records, now = new Date(), media = "movies") {
  const books = media === "books";
  const sheetName = books ? "Books" : "Movies";
  const headers = books ? bookColumns : columns;
  const meta = [["key", "value"], ["format", books ? "douban-book-export" : "aio-life-movie-import"], ["version", 1], ["source", "douban"],
    ["douban_user_id", identity.id], ["douban_nickname", identity.nickname], ["exported_at", now.toISOString()], ["record_count", records.length]];
  meta.push(["collection", "all"]);
  const rows = [headers, ...records.map(record => headers.map(key => record[key]))];
  const parts = {
    "[Content_Types].xml": '<Types xmlns="' + packageNs + '/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
      [["workbook.xml", "sheet.main"], ["worksheets/sheet1.xml", "worksheet"], ["worksheets/sheet2.xml", "worksheet"], ["styles.xml", "styles"]]
        .map(([path, type]) => '<Override PartName="/xl/' + path + '" ContentType="' + mime + '.' + type + '+xml"/>').join("") + '</Types>',
    "_rels/.rels": relationships([["rId1", "officeDocument", "xl/workbook.xml"]]),
    "xl/workbook.xml": '<workbook xmlns="' + spreadsheet + '" xmlns:r="' + rel + '"><sheets><sheet name="' + sheetName + '" sheetId="1" r:id="rId1"/><sheet name="_Meta" sheetId="2" r:id="rId2"/></sheets></workbook>',
    "xl/_rels/workbook.xml.rels": relationships([["rId1", "worksheet", "worksheets/sheet1.xml"], ["rId2", "worksheet", "worksheets/sheet2.xml"], ["rId3", "styles", "styles.xml"]]),
    "xl/styles.xml": '<styleSheet xmlns="' + spreadsheet + '"><numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy-mm-dd"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="3"><xf xfId="0"/><xf xfId="0" fontId="1" applyFont="1"/><xf xfId="0" numFmtId="164" applyNumberFormat="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
    "xl/worksheets/sheet1.xml": worksheet(rows, [20, 34, books ? 28 : 16, books ? 60 : 26, 50, 18, 16, 12, 45], headers.indexOf("marked_date")),
    "xl/worksheets/sheet2.xml": worksheet(meta, [22, 42]),
  };
  const files = Object.fromEntries(Object.entries(parts).map(([name, contents]) => [name, strToU8(xml + contents)]));
  return new Blob([zipSync(files)], { type: mime + ".sheet" });
}
