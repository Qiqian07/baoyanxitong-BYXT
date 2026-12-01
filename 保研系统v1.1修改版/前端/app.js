/* ============================================================
   保研评估系统 · 前端公共层
   所有页面都先引入这个文件，它负责：
   1. 读取登录态（token + 用户信息）
   2. 角色守卫（学生只能看学生页，以此类推）
   3. 统一请求封装（自动带 X-Token、8 秒超时、401 回登录页）
   4. 顶栏用户信息填充、退出登录
   5. 常用格式化工具
   ============================================================ */

var API_BASE = "http://127.0.0.1:5000";
var TOKEN_KEY = "baoyan_token";
var USER_KEY = "baoyan_user";
var REQUEST_TIMEOUT = 8000;

/* ---------- 本地存储（浏览器禁用时不致命） ---------- */
function storeGet(key) {
  try { return window.localStorage.getItem(key); } catch (e) { return null; }
}
function storeSet(key, value) {
  try { window.localStorage.setItem(key, value); return true; } catch (e) { return false; }
}
function storeClear() {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
    window.localStorage.removeItem(USER_KEY);
  } catch (e) { /* 忽略 */ }
}

var TOKEN = storeGet(TOKEN_KEY);
var ME = null;
try { ME = JSON.parse(storeGet(USER_KEY) || "null"); } catch (e) { ME = null; }

/* ---------- 角色首页 ---------- */
function homeOf(role) {
  if (role === "STUDENT") return "student-scores.html";
  if (role === "COUNSELOR") return "counselor-review.html";
  if (role === "ADMIN") return "admin-rules.html";
  return "login.html";
}

/* ---------- 角色守卫：页面顶部调用 ---------- */
function requireRole(roles) {
  if (!TOKEN || !ME) {
    window.location.replace("login.html");
    return false;
  }
  if (roles && roles.length && roles.indexOf(ME.role) < 0) {
    // 角色不对，送回它自己的首页，避免看到无权页面
    window.location.replace(homeOf(ME.role));
    return false;
  }
  return true;
}

/* ---------- 请求封装 ---------- */
async function api(path, options) {
  options = options || {};
  var headers = { "X-Token": TOKEN || "" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  var controller = new AbortController();
  var timer = setTimeout(function () { controller.abort(); }, REQUEST_TIMEOUT);

  var response;
  try {
    response = await fetch(API_BASE + path, {
      method: options.method || "GET",
      headers: headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: controller.signal
    });
  } catch (err) {
    throw new Error(err && err.name === "AbortError" ? "TIMEOUT" : "NETWORK");
  } finally {
    clearTimeout(timer);
  }

  var payload;
  try {
    payload = await response.json();
  } catch (err) {
    throw new Error("BAD_RESPONSE");
  }

  // 登录接口自己返回 401 表示密码错，不能当成登录态过期去跳转
  if (payload && payload.code === 401 && !options.skipAuthRedirect) {
    storeClear();
    window.location.replace("login.html");
    throw new Error("UNAUTHORIZED");
  }
  return payload;
}

/* ---------- 错误提示：统一用 alert 条 ---------- */
function showError(err, targetId) {
  var box = document.getElementById(targetId || "pageAlert");
  var text = "操作失败，请稍后重试";
  if (err && err.message === "NETWORK") {
    text = "无法连接后端服务，请确认已运行 run.bat（" + API_BASE + "）";
  } else if (err && err.message === "TIMEOUT") {
    text = "请求超时，后端没有响应，请稍后重试";
  } else if (err && err.message === "BAD_RESPONSE") {
    text = "接口返回格式异常，请查看后端控制台";
  } else if (err && err.message) {
    text = err.message;
  }
  if (!box) {
    // 页面没有预留提示条时，插到页面顶部，保证错误可见而不是静默失败
    box = document.createElement("div");
    box.id = targetId || "pageAlert";
    document.body.insertBefore(box, document.body.firstChild);
  }
  box.textContent = text;
  box.className = "mb-4 rounded-card border border-fdu-red/30 bg-fdu-red-50 px-4 py-2.5 text-[12px] text-fdu-red";
}

/* ---------- 顶栏用户信息 ---------- */
function fillUser() {
  if (!ME) return;
  var name = ME.real_name || ME.username || "";
  var sub = ME.role === "STUDENT"
    ? (ME.class_name || ME.student_no || "")
    : (ME.role_label || "");
  var avatar = name.slice(0, 1);

  var nameEl = document.getElementById("navName");
  if (nameEl) nameEl.textContent = name;

  var subEl = document.getElementById("navSub");
  if (subEl) subEl.textContent = sub;

  var avatarEl = document.getElementById("navAvatar");
  if (avatarEl) avatarEl.textContent = avatar;

  var roleEl = document.getElementById("navRole");
  if (roleEl) roleEl.textContent = ME.role_label || "";
}

/* ---------- 退出登录 ---------- */
function bindLogout(id) {
  var el = document.getElementById(id || "logoutBtn");
  if (!el) return;
  el.addEventListener("click", function (event) {
    event.preventDefault();
    // 先通知后端作废 token，失败也照样清本地
    api("/api/auth/logout", { method: "POST" })
      .catch(function () {})
      .then(function () {
        storeClear();
        window.location.replace("login.html");
      });
  });
}

/* ---------- 格式化工具 ---------- */
function num(value, digits) {
  if (value === null || value === undefined || value === "") return "--";
  var n = Number(value);
  if (isNaN(n)) return "--";
  return n.toFixed(digits === undefined ? 2 : digits);
}
function esc(text) {
  return String(text === null || text === undefined ? "" : text)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
// "2026-11-25 18:00" → Date
function parseTime(text) {
  if (!text) return null;
  var d = new Date(String(text).replace(" ", "T"));
  return isNaN(d.getTime()) ? null : d;
}
// 剩余时间 → "2 天 03:15:22"
function humanLeft(ms) {
  if (ms <= 0) return "已结束";
  var total = Math.floor(ms / 1000);
  var d = Math.floor(total / 86400);
  var h = Math.floor((total % 86400) / 3600);
  var m = Math.floor((total % 3600) / 60);
  var s = total % 60;
  function pad(n) { return String(n).padStart(2, "0"); }
  return (d > 0 ? d + " 天 " : "") + pad(h) + ":" + pad(m) + ":" + pad(s);
}

/* ---------- 页面初始化小工具 ---------- */
// 把 "加载中" 占位换成空态文案
function emptyRow(colspan, text) {
  return '<tr><td colspan="' + colspan + '" class="py-8 text-center text-[12px] text-muted">' +
    esc(text || "暂无数据") + "</td></tr>";
}
