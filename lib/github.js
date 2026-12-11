// GitHub API 小工具：读文件、写文件、触发 workflow。仅用 Node 内置 fetch。
const TOKEN = process.env.GH_TOKEN;
const REPO = process.env.GH_REPO || "donaldshenzhen/hk-school-site";
const BRANCH = process.env.GH_BRANCH || "main";
const API = "https://api.github.com";

async function gh(path, options = {}) {
  if (!TOKEN || !REPO) throw new Error("缺少 GH_TOKEN 或 GH_REPO 环境变量");
  const res = await fetch(`${API}/repos/${REPO}${path}`, {
    ...options,
    headers: {
      Authorization: `Bearer ${TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "hk-school-admin",
      ...(options.headers || {}),
    },
  });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { raw: text };
  }
  if (!res.ok) {
    throw new Error(`GitHub ${res.status}: ${data && data.message ? data.message : "请求失败"}`);
  }
  return data;
}

async function readJson(pathInRepo) {
  try {
    const data = await gh(`/contents/${pathInRepo}?ref=${BRANCH}`);
    const content = Buffer.from(data.content, "base64").toString("utf-8");
    return { json: JSON.parse(content), sha: data.sha };
  } catch (err) {
    if (String(err.message).includes("404")) return { json: null, sha: null };
    throw err;
  }
}

async function writeJson(pathInRepo, value, message) {
  const current = await readJson(pathInRepo);
  const body = {
    message,
    branch: BRANCH,
    content: Buffer.from(JSON.stringify(value, null, 2) + "\n", "utf-8").toString("base64"),
  };
  if (current.sha) body.sha = current.sha;
  return gh(`/contents/${pathInRepo}`, {
    method: "PUT",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });
}

async function dispatch(workflowFile) {
  return gh(`/actions/workflows/${workflowFile}/dispatches`, {
    method: "POST",
    body: JSON.stringify({ ref: BRANCH }),
    headers: { "Content-Type": "application/json" },
  });
}

async function runs(workflowFile, limit = 5) {
  const data = await gh(`/actions/workflows/${workflowFile}/runs?per_page=${limit}&branch=${BRANCH}`);
  return (data.workflow_runs || []).map((r) => ({
    id: r.id,
    status: r.status,
    conclusion: r.conclusion,
    created_at: r.created_at,
    updated_at: r.updated_at,
    url: r.html_url,
  }));
}

function requirePassword(req, res) {
  const expected = process.env.ADMIN_PASSWORD;
  if (!expected) {
    res.status(500).json({ error: "服务端未设置 ADMIN_PASSWORD" });
    return false;
  }
  const given = req.headers["x-admin-pass"] || "";
  if (given !== expected) {
    res.status(401).json({ error: "口令不正确" });
    return false;
  }
  return true;
}

module.exports = { readJson, writeJson, dispatch, runs, requirePassword };
