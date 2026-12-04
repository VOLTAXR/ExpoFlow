// Ego Lite 采集适配层（Node ESM，由 `ego-browser nodejs -e "await import(...)"` 执行）
//
// 关键约束（实测所得）：
//   - ego-browser nodejs 不转发额外 argv（process.argv 只有 ego.exe），
//     也不继承调用方环境变量，因此任务参数只能从脚本自身所在目录读取。
//   - 本文件由 Python 侧复制到临时运行目录，与 task.json 同目录。
//
// 任务文件 task.json 结构：
//   { space, timeoutMs, jobs: [ { id, url, extract:"links"|"text"|"table"|"meta", waitMs, intervalMs } ] }
// 输出：stdout 打印 <<<EGO_JSON>>> {...} <<<END_EGO_JSON>>>

const MARK_BEGIN = "<<<EGO_JSON>>>";
const MARK_END = "<<<END_EGO_JSON>>>";

const extractByMode = {
  text: () => {
    const pick = (sel) => {
      const el = document.querySelector(sel);
      return el ? (el.textContent || "").replace(/\s+/g, " ").trim() : null;
    };
    const body = document.body ? document.body.innerText || "" : "";
    return {
      title: document.title,
      h1: pick("h1"),
      text: body.replace(/\n{3,}/g, "\n\n").slice(0, 20000),
    };
  },
  meta: () => {
    const meta = {};
    document.querySelectorAll("meta").forEach((m) => {
      const k = m.getAttribute("name") || m.getAttribute("property");
      const v = m.getAttribute("content");
      if (k && v && Object.keys(meta).length < 40) meta[k] = String(v).slice(0, 300);
    });
    return { title: document.title, url: location.href, h1: (document.querySelector("h1") || {}).textContent || null, meta };
  },
  links: () => {
    const seen = new Set();
    const out = [];
    document.querySelectorAll("a[href]").forEach((a) => {
      const text = (a.textContent || "").replace(/\s+/g, " ").trim();
      const href = a.href;
      if (!text || text.length > 120) return;
      if (!href || !/^https?:/i.test(href)) return;
      const key = text + "|" + href;
      if (seen.has(key)) return;
      seen.add(key);
      out.push({ text: text.slice(0, 120), href });
    });
    return { title: document.title, url: location.href, links: out.slice(0, 200) };
  },
  table: () => {
    const tables = [];
    document.querySelectorAll("table").forEach((tb) => {
      if (tables.length >= 8) return;
      const rows = [];
      tb.querySelectorAll("tr").forEach((tr) => {
        if (rows.length >= 60) return;
        const cells = Array.from(tr.querySelectorAll("th,td"))
          .map((c) => (c.textContent || "").replace(/\s+/g, " ").trim());
        if (cells.length) rows.push(cells);
      });
      if (rows.length >= 2) tables.push(rows);
    });
    return {
      title: document.title,
      url: location.href,
      tables,
      text: (document.body ? document.body.innerText : "").replace(/\n{3,}/g, "\n\n").slice(0, 12000),
    };
  },
};

function emit(obj) {
  console.log(MARK_BEGIN + JSON.stringify(obj) + MARK_END);
}

async function main() {
  const fs = await import("node:fs/promises");
  const taskUrl = new URL("./task.json", import.meta.url);
  let job;
  try {
    job = JSON.parse(await fs.readFile(taskUrl, "utf8"));
  } catch (err) {
    emit({ ok: false, error: "读取 task.json 失败: " + String((err && err.message) || err), results: [] });
    return;
  }

  const spaceName = job.space || "ai-expo-collect";
  const timeoutMs = job.timeoutMs || 45000;
  const results = [];
  let task;
  try {
    task = await taskSpace(spaceName);
  } catch (err) {
    emit({ ok: false, error: "taskSpace 失败: " + String((err && err.message) || err), results: [] });
    return;
  }

  const page = task.page("p1");

  for (const r of job.jobs || []) {
    const started = Date.now();
    const entry = { id: r.id, url: r.url, ok: false, status: "pending" };
    try {
      const resp = await page.goto(r.url, { timeout: timeoutMs });
      await page.waitForTimeout(r.waitMs !== undefined ? r.waitMs : 800);
      const mode = r.extract || "text";
      const fn = extractByMode[mode] || extractByMode.text;
      const data = await page.evaluate(fn);
      entry.ok = true;
      entry.status = "ok";
      entry.httpStatus = resp && resp.status !== undefined ? resp.status : null;
      entry.finalUrl = await page.url();
      entry.data = data;
    } catch (err) {
      entry.status = "error";
      entry.error = String((err && err.message) || err).slice(0, 800);
      try { entry.finalUrl = await page.url(); } catch (_) { /* ignore */ }
    }
    entry.elapsedMs = Date.now() - started;
    results.push(entry);
    if (r.intervalMs) await page.waitForTimeout(r.intervalMs);
  }

  try { await task.finish({ keep: [] }); } catch (_) { /* ignore */ }

  emit({ ok: true, space: task.spaceId, results });
}

await main();
