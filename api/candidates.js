// GET /api/candidates —— 返回抓取结果（需口令）
const { readJson, requirePassword } = require("../lib/github");

module.exports = async (req, res) => {
  if (req.method !== "GET") return res.status(405).json({ error: "只支持 GET" });
  if (!requirePassword(req, res)) return;
  try {
    const { json } = await readJson("data/crawl/candidates.json");
    if (!json) return res.status(404).json({ error: "还没有抓取结果，先点一次「抓取最新信息」" });
    const items = (Array.isArray(json) ? json : []).filter(
      (r) => r["状态"] === "强命中" || r["状态"] === "PDF待看"
    );
    return res.status(200).json({ items });
  } catch (err) {
    return res.status(500).json({ error: String(err.message || err) });
  }
};
