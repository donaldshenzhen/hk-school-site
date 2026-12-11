#!/usr/bin/env node
// Vercel 构建步骤：把已生成的静态文件拷到 public/，站点本身不在这里跑 Python。
const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const out = path.join(root, "public");

fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });

const required = ["index.html"];
for (const file of required) {
  const src = path.join(root, file);
  if (!fs.existsSync(src)) {
    console.error(`缺少 ${file}，请先在本地运行 python3 build.py`);
    process.exit(1);
  }
  fs.copyFileSync(src, path.join(out, file));
}

// 管理员页面：目录名本身就是隐藏路径
const adminDir = path.join(root, "site", "admin-a7f3k9");
if (fs.existsSync(adminDir)) {
  fs.cpSync(adminDir, path.join(out, "admin-a7f3k9"), { recursive: true });
}

console.log("静态产物已准备：public/");
