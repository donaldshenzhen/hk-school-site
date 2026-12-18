// POST /api/refresh —— 触发 GitHub Actions 抓取最新插班信息
const { dispatch, requirePassword } = require("../lib/github");

module.exports = async (req, res) => {
  if (req.method !== "POST") return res.status(405).json({ error: "只支持 POST" });
  if (!requirePassword(req, res)) return;
  try {
    await dispatch("crawl.yml");
    return res.status(200).json({ ok: true,
      message: "已触发抓取，约 3–5 分钟后自动上线的公告可在站上看到；其余进候选池等你勾选" });
  } catch (err) {
    return res.status(500).json({ error: String(err.message || err) });
  }
};
