// GET /api/status —— 抓取与构建 workflow 的最近运行状态
const { runs, requirePassword } = require("../lib/github");

module.exports = async (req, res) => {
  if (req.method !== "GET") return res.status(405).json({ error: "只支持 GET" });
  if (!requirePassword(req, res)) return;
  try {
    const [crawl, build] = await Promise.all([runs("crawl.yml", 3), runs("build.yml", 3)]);
    return res.status(200).json({ crawl, build });
  } catch (err) {
    return res.status(500).json({ error: String(err.message || err) });
  }
};
