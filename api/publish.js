// POST /api/publish —— 把复核勾选的结果写入 data/admissions.json，并触发重建
const { readJson, writeJson, dispatch, requirePassword } = require("../lib/github");

const DEFAULT_SUMMARY =
  "校方网页已列出插班资讯，细则、名额与考核方式以校方公布为准，递交前建议先致电校务处确认。";

module.exports = async (req, res) => {
  if (req.method !== "POST") return res.status(405).json({ error: "只支持 POST" });
  if (!requirePassword(req, res)) return;

  const entries = Array.isArray(req.body) ? req.body : (req.body && req.body.entries) || [];
  if (!entries.length) return res.status(400).json({ error: "没有勾选任何学校" });

  try {
    const { json: doc } = await readJson("data/admissions.json");
    if (!doc || !Array.isArray(doc.items)) return res.status(500).json({ error: "读不到 admissions.json" });

    const seen = new Set(doc.items.map((i) => `${i.match}|${i.deadline || ""}`));
    let added = 0;
    const skipped = [];
    for (const e of entries) {
      const name = String(e.school || "").trim();
      const deadline = String(e.deadline || "").trim();
      if (!name) continue;
      const key = `${name}|${deadline}`;
      if (seen.has(key)) {
        skipped.push(`${name}：站内已有同一条`);
        continue;
      }
      doc.items.push({
        match: name,
        level: e.level || "",
        kind: "插班",
        grades: String(e.grades || "").trim(),
        deadline,
        apply: String(e.apply || "").trim(),
        summary: String(e.summary || "").trim() || DEFAULT_SUMMARY,
        exam: String(e.exam || "").trim(),
        link: String(e.link || "").trim(),
        verified: false,
      });
      seen.add(key);
      added += 1;
    }

    if (!added) return res.status(200).json({ added: 0, skipped, total: doc.items.length });

    doc.updated = new Date().toISOString().slice(0, 10);
    await writeJson("data/admissions.json", doc, `publish: 新增 ${added} 条插班信息`);
    await dispatch("build.yml");
    return res.status(200).json({ added, skipped, total: doc.items.length });
  } catch (err) {
    return res.status(500).json({ error: String(err.message || err) });
  }
};

module.exports.config = { api: { bodyParser: { sizeLimit: "1mb" } } };
