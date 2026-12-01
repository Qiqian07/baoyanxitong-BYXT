/* ============================================================
 * 保研评估系统 V1.1 · 前端对接脚本
 *
 * 用法：
 *   1. 把本文件放到静态页面同目录，命名为 api.js
 *   2. 在 HTML 的 </body> 前加：
 *        <script src="api.js"></script>
 *   3. 页面里直接调用 BaoyanAPI.xxx()，或参考文件末尾的页面示例
 *
 * 说明：
 *   · 纯原生 fetch，不需要 jQuery / axios
 *   · 后端已开 CORS，file:// 直接打开 HTML 也能调用
 *   · token 存在 localStorage，刷新页面不用重新登录
 * ============================================================ */

const BaoyanAPI = (function () {
  // 后端地址：部署到服务器后改成真实域名
  const BASE_URL = "http://127.0.0.1:5000";

  // 登录令牌，登录成功后写入
  let token = localStorage.getItem("baoyan_token") || "";

  /* ------------------------------------------------------------
   * 一、底层请求
   * ---------------------------------------------------------- */
  async function request(path, options = {}) {
    const { method = "GET", body = null, isForm = false } = options;

    const headers = {};
    if (token) headers["X-Token"] = token;

    let payload = null;
    if (body !== null) {
      if (isForm) {
        payload = body; // FormData 时浏览器自己设置 Content-Type
      } else {
        headers["Content-Type"] = "application/json";
        payload = JSON.stringify(body);
      }
    }

    let response;
    try {
      response = await fetch(BASE_URL + path, { method, headers, body: payload });
    } catch (error) {
      // 网络层错误：后端没启动、端口不对、被浏览器拦截
      throw new Error("无法连接后端，请确认 python app.py 已启动（" + BASE_URL + "）");
    }

    // 附件下载 / CSV 导出返回的不是 JSON
    const contentType = response.headers.get("Content-Type") || "";
    if (!contentType.includes("application/json")) {
      if (!response.ok) throw new Error("请求失败：" + response.status);
      return response;
    }

    const result = await response.json();
    if (result.code !== 0) {
      throw new Error(result.message || "请求失败");
    }
    return result.data;
  }

  function setToken(value) {
    token = value || "";
    if (token) localStorage.setItem("baoyan_token", token);
    else localStorage.removeItem("baoyan_token");
  }

  /* ------------------------------------------------------------
   * 二、接口方法（和 docs/API.md 一一对应）
   * ---------------------------------------------------------- */
  const api = {
    // ---- 基础 ----
    health: () => request("/api/health"),
    getTerm: () => request("/api/terms/current"),
    getEnums: () => request("/api/meta/enums"),
    getBonusRules: () => request("/api/meta/bonus-rules"),

    // ---- 登录 ----
    async login(username, password) {
      const data = await request("/api/auth/login", {
        method: "POST",
        body: { username, password },
      });
      setToken(data.token);
      localStorage.setItem("baoyan_user", JSON.stringify(data.user));
      return data.user;
    },
    me: () => request("/api/auth/me"),
    async logout() {
      try { await request("/api/auth/logout", { method: "POST" }); } catch (e) { /* 忽略 */ }
      setToken("");
      localStorage.removeItem("baoyan_user");
    },
    currentUser() {
      try { return JSON.parse(localStorage.getItem("baoyan_user") || "null"); }
      catch (e) { return null; }
    },

    // ---- 学生 ----
    listStudents: (params = {}) => request("/api/students?" + toQuery(params)),
    getStudent: (studentNo) => request("/api/students/" + studentNo),
    getScores: (studentNo) => request("/api/students/" + studentNo + "/scores"),
    getOverview: (studentNo) => request("/api/students/" + studentNo + "/overview"),

    // ---- 材料 ----
    listMaterials: (params = {}) => request("/api/materials?" + toQuery(params)),
    getMaterial: (id) => request("/api/materials/" + id),
    createMaterial: (data) => request("/api/materials", { method: "POST", body: data }),
    updateMaterial: (id, data) => request("/api/materials/" + id, { method: "PUT", body: data }),
    deleteMaterial: (id) => request("/api/materials/" + id, { method: "DELETE" }),
    submitMaterial: (id) => request("/api/materials/" + id + "/submit", { method: "POST" }),
    withdrawMaterial: (id) => request("/api/materials/" + id + "/withdraw", { method: "POST" }),
    confirmDuplicate: (id) => request("/api/materials/" + id + "/confirm-duplicate", { method: "POST" }),
    uploadFile(id, file) {
      const form = new FormData();
      form.append("file", file);
      return request("/api/materials/" + id + "/files", { method: "POST", body: form, isForm: true });
    },

    // ---- 审核 ----
    getTodos: (params = {}) => request("/api/review/todos?" + toQuery(params)),
    getReviewSummary: () => request("/api/review/summary"),
    approveMaterial: (id, data = {}) => request("/api/review/materials/" + id + "/approve", { method: "POST", body: data }),
    rejectMaterial: (id, reason) => request("/api/review/materials/" + id + "/reject", { method: "POST", body: { reason } }),
    editMaterialByReviewer: (id, data) => request("/api/review/materials/" + id + "/edit", { method: "POST", body: data }),

    // ---- 榜单 ----
    getRanking: (params = {}) => request("/api/ranking?" + toQuery(params)),
    exportRankingUrl: (class_name) => BASE_URL + "/api/ranking/export.csv?" + toQuery({ class_name }),

    // ---- 更正 ----
    createCorrection: (data) => request("/api/corrections", { method: "POST", body: data }),
    listCorrections: (params = {}) => request("/api/corrections?" + toQuery(params)),
    approveCorrection: (id, data = {}) => request("/api/corrections/" + id + "/approve", { method: "POST", body: data }),
    rejectCorrection: (id, reply) => request("/api/corrections/" + id + "/reject", { method: "POST", body: { reply } }),

    // ---- 通知 ----
    listNotifications: (studentNo, unreadOnly = false) =>
      request("/api/notifications?" + toQuery({ student_no: studentNo, unread_only: unreadOnly ? 1 : "" })),
    readNotification: (id) => request("/api/notifications/" + id + "/read", { method: "POST" }),
    readAllNotifications: (studentNo) =>
      request("/api/notifications/read-all", { method: "POST", body: { student_no: studentNo } }),

    // ---- 导入 ----
    checkImport: (rows) => request("/api/imports/materials/check", { method: "POST", body: { rows } }),
    importMaterials: (rows, options = {}) =>
      request("/api/imports/materials", { method: "POST", body: { rows, ...options } }),

    // ---- 管理员 ----
    updateTerm: (data) => request("/api/admin/term", { method: "PUT", body: data }),
    freezeNow: (freezeAt) => request("/api/admin/freeze", { method: "POST", body: freezeAt ? { freeze_at: freezeAt } : {} }),
    publishRanking: () => request("/api/admin/publish", { method: "POST" }),
    getDashboard: () => request("/api/admin/dashboard"),
    getSnapshots: () => request("/api/admin/snapshots"),
    getSnapshot: (id) => request("/api/admin/snapshots/" + id),
    getClasses: () => request("/api/admin/classes"),
    transferClass: (className, newCounselor) =>
      request("/api/admin/classes/transfer", { method: "POST", body: { class_name: className, new_counselor: newCounselor } }),
    updateRule: (data) => request("/api/admin/rule", { method: "PUT", body: data }),
    getRuleHistory: () => request("/api/admin/rule/history"),
    getLogs: (params = {}) => request("/api/admin/logs?" + toQuery(params)),
    updateBonusRule: (id, data) => request("/api/admin/bonus-rules/" + id, { method: "PUT", body: data }),

    // 工具
    BASE_URL,
    request,
    setToken,
  };

  return api;

  /* ------------------------------------------------------------
   * 三、内部小工具
   * ---------------------------------------------------------- */
  function toQuery(params) {
    const parts = [];
    Object.keys(params).forEach((key) => {
      const value = params[key];
      if (value === undefined || value === null || value === "") return;
      parts.push(encodeURIComponent(key) + "=" + encodeURIComponent(value));
    });
    return parts.join("&");
  }
})();


/* ============================================================
 * 四、页面示例
 *
 * 下面的代码是「按页面拆开」的，你只需要把对应那段复制到
 * 对应 HTML 的 </body> 前（或单独的 js 文件里），
 * 再给表格 / 表单加上注释里写的 id 即可。
 * ============================================================ */

/* ------------------------------------------------------------
 * 示例 1：登录页（index.html）
 * 需要的元素：
 *   <input id="account">  <input id="password">  <button id="login-btn">
 * ---------------------------------------------------------- */
function bindLoginPage() {
  const button = document.getElementById("login-btn");
  if (!button) return;

  button.addEventListener("click", async (event) => {
    event.preventDefault();
    const account = document.getElementById("account").value.trim();
    const password = document.getElementById("password").value;

    if (!account || !password) {
      showMessage("请输入账号和密码", "error");
      return;
    }

    try {
      const user = await BaoyanAPI.login(account, password);
      showMessage("登录成功，欢迎 " + user.real_name, "success");
      // 按角色跳转，路径改成你自己的页面文件名
      if (user.role === "STUDENT") location.href = "student-scores.html";
      else if (user.role === "COUNSELOR") location.href = "counselor-review.html";
      else location.href = "admin-rules.html";
    } catch (error) {
      showMessage(error.message, "error");
    }
  });
}

/* ------------------------------------------------------------
 * 示例 2：学生成绩页（student-scores.html）
 * 需要的元素：
 *   <tbody id="score-tbody">        成绩构成三行
 *   <div id="rank-card">            名次 / 综合分 / 保研线
 *   <div id="countdown">            距截止时间
 * ---------------------------------------------------------- */
async function loadStudentScores(studentNo) {
  const tbody = document.getElementById("score-tbody");
  if (!tbody) return;

  try {
    const [scores, overview, detail] = await Promise.all([
      BaoyanAPI.getScores(studentNo),
      BaoyanAPI.getOverview(studentNo),
      BaoyanAPI.getStudent(studentNo),
    ]);

    // 1) 成绩构成表
    tbody.innerHTML = scores.modules.map((row) => `
      <tr>
        <td>${row.module}</td>
        <td>${row.weight}%</td>
        <td>${row.score}</td>
        <td>${row.weighted}</td>
        <td class="text-muted">${row.source}</td>
      </tr>
    `).join("");

    // 2) 名次卡片
    const card = document.getElementById("rank-card");
    if (card) {
      card.innerHTML = `
        <span class="text-muted">综合成绩</span>
        <strong>${detail.total}</strong>
        <span class="text-muted">第 ${detail.rank} / ${detail.rank_total} 名</span>
        <span class="text-muted">保研线 ${detail.quota_line ?? "--"}</span>
        <span class="text-muted">${detail.gap_to_line != null && detail.gap_to_line > 0
          ? "差 " + detail.gap_to_line + " 分" : "已过线"}</span>
      `;
    }

    // 3) 倒计时（简单展示，不自动跳秒）
    renderCountdown(overview.term.freeze_countdown, "距材料冻结");
  } catch (error) {
    showMessage(error.message, "error");
  }
}

/* ------------------------------------------------------------
 * 示例 3：新增材料页（student-add-material.html）
 * 需要的元素（id 和原型一致）：
 *   <input id="achievement-name"> <select id="achievement-level">
 *   <select id="award-level">     <input id="award-date" type="date">
 *   <input id="team-rank">        <input id="material-file" type="file">
 *   <button id="material-submit">
 * ---------------------------------------------------------- */
function bindMaterialForm(studentNo) {
  const button = document.getElementById("material-submit");
  if (!button) return;

  button.addEventListener("click", async (event) => {
    event.preventDefault();

    const title = document.getElementById("achievement-name").value.trim();
    const level = document.getElementById("achievement-level").value;
    const award = document.getElementById("award-level").value;
    const awardDate = document.getElementById("award-date").value;
    const teamRank = Number(document.getElementById("team-rank").value || 1);
    const fileInput = document.getElementById("material-file");

    if (!title || !level) {
      showMessage("请填写材料名称并选择级别", "error");
      return;
    }

    try {
      // 第 1 步：建草稿
      const material = await BaoyanAPI.createMaterial({
        student_no: studentNo,
        type: "COMPETITION",       // 页面切换类型时改这里
        title: title,
        level: level,
        award: award,
        award_date: awardDate,
        team_rank: teamRank,
      });

      // 第 2 步：有文件就先上传
      if (fileInput && fileInput.files.length > 0) {
        await BaoyanAPI.uploadFile(material.id, fileInput.files[0]);
      }

      // 第 3 步：提交审核
      await BaoyanAPI.submitMaterial(material.id);
      showMessage("已提交，等待辅导员审核", "success");
      location.reload();
    } catch (error) {
      // 疑似重复时，后端会返回 409，这里询问是否确认
      if (error.message.indexOf("疑似重复") >= 0 && confirm(error.message + "\n\n确认要重复提交吗？")) {
        try {
          const list = await BaoyanAPI.listMaterials({ student_no: studentNo, status: "DRAFT" });
          const latest = list.list[0];
          await BaoyanAPI.confirmDuplicate(latest.id);
          await BaoyanAPI.submitMaterial(latest.id);
          showMessage("已确认重复并提交", "success");
        } catch (inner) {
          showMessage(inner.message, "error");
        }
      } else {
        showMessage(error.message, "error");
      }
    }
  });
}

/* ------------------------------------------------------------
 * 示例 4：榜单页（student-ranking.html）
 * 需要的元素：
 *   <tbody id="ranking-tbody">
 *   <span id="quota-line">  <span id="my-rank">
 * ---------------------------------------------------------- */
async function loadRanking(studentNo) {
  const tbody = document.getElementById("ranking-tbody");
  if (!tbody) return;

  try {
    const data = await BaoyanAPI.getRanking({ student_no: studentNo, page_size: 50 });

    tbody.innerHTML = data.list.map((row) => `
      <tr class="${row.is_me ? "is-me" : ""}">
        <td>${row.rank}</td>
        <td>${escapeHtml(row.name)}</td>
        <td>${escapeHtml(row.class_name)}</td>
        <td>${row.gpa_score}</td>
        <td>${row.comp_score}</td>
        <td>${row.paper_score}</td>
        <td><strong>${row.total}</strong></td>
        <td>${row.above_line ? "过线" : "未过线"}</td>
      </tr>
    `).join("");

    const lineBox = document.getElementById("quota-line");
    if (lineBox) lineBox.textContent = "保研线 " + (data.quota_line ?? "--");

    const mineBox = document.getElementById("my-rank");
    if (mineBox && data.mine) {
      mineBox.textContent = `第 ${data.mine.rank} 名 / 共 ${data.mine.total_students} 人，` +
        (data.mine.above_line ? "已过线" : `差 ${data.mine.gap} 分`);
    }
  } catch (error) {
    showMessage(error.message, "error");
  }
}

/* ------------------------------------------------------------
 * 示例 5：辅导员审核页（counselor-review.html）
 * 需要的元素：
 *   <div id="review-list">   每行渲染一个待审核卡片
 * ---------------------------------------------------------- */
async function loadReviewTodos(className) {
  const container = document.getElementById("review-list");
  if (!container) return;

  try {
    const data = await BaoyanAPI.getTodos({ class_name: className || "", status: "SUBMITTED" });

    if (data.list.length === 0) {
      container.innerHTML = `<p class="text-muted">暂无待审核材料</p>`;
      return;
    }

    container.innerHTML = data.list.map((item) => `
      <div class="review-card" data-id="${item.id}">
        <div>
          <strong>${escapeHtml(item.student_name)}</strong>
          <span class="text-muted">${escapeHtml(item.class_name)}</span>
          ${item.review_timeout ? `<span class="tag tag-red">审核超时</span>` : ""}
          ${item.duplicate ? `<span class="tag tag-orange">疑似重复</span>` : ""}
        </div>
        <p>${escapeHtml(item.title)} · ${escapeHtml(item.level || "")} · ${escapeHtml(item.award || "")}</p>
        <button data-action="approve">通过</button>
        <button data-action="reject">驳回</button>
      </div>
    `).join("");

    // 事件委托：一个监听器处理所有卡片按钮
    container.addEventListener("click", async (event) => {
      const button = event.target.closest("button[data-action]");
      if (!button) return;
      const card = button.closest(".review-card");
      const id = card.dataset.id;

      try {
        if (button.dataset.action === "approve") {
          await BaoyanAPI.approveMaterial(id, { remark: "材料核验无误" });
        } else {
          const reason = prompt("请填写驳回原因（学生端会看到）");
          if (!reason) return;
          await BaoyanAPI.rejectMaterial(id, reason);
        }
        card.remove();
        showMessage("已处理", "success");
      } catch (error) {
        showMessage(error.message, "error");
      }
    });
  } catch (error) {
    showMessage(error.message, "error");
  }
}

/* ------------------------------------------------------------
 * 示例 6：通知红点
 * ---------------------------------------------------------- */
async function loadNotificationBadge(studentNo) {
  const badge = document.getElementById("notice-badge");
  if (!badge) return;   // 页面上没有红点元素就不发请求

  try {
    const data = await BaoyanAPI.listNotifications(studentNo, true);
    badge.textContent = data.unread_count;
    badge.style.display = data.unread_count > 0 ? "inline-block" : "none";
  } catch (error) {
    // 通知加载失败不影响主流程，静默处理
  }
}

/* ------------------------------------------------------------
 * 五、通用小工具（直接复制，不用改）
 * ---------------------------------------------------------- */
function showMessage(message, type = "info") {
  // 有 toast 容器就用 toast，没有就先用 alert 兜底
  let box = document.getElementById("toast");
  if (!box) {
    box = document.createElement("div");
    box.id = "toast";
    box.style.cssText =
      "position:fixed;top:20px;right:20px;z-index:9999;padding:10px 16px;" +
      "border-radius:8px;font-size:13px;color:#fff;display:none;max-width:320px;";
    document.body.appendChild(box);
  }
  box.textContent = message;
  box.style.background = type === "error" ? "#c0392b" : type === "success" ? "#27ae60" : "#2c3e50";
  box.style.display = "block";
  clearTimeout(box._timer);
  box._timer = setTimeout(() => { box.style.display = "none"; }, 3200);
}

function escapeHtml(text) {
  return String(text == null ? "" : text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderCountdown(countdown, prefix) {
  const box = document.getElementById("countdown");
  if (!box || !countdown) return;
  if (countdown.expired) {
    box.textContent = prefix + "：已结束";
    return;
  }
  box.textContent = `${prefix}：${countdown.days} 天 ${pad(countdown.hours)}:${pad(countdown.minutes)}:${pad(countdown.seconds)}`;
}

function pad(number) {
  return String(number).padStart(2, "0");
}

/* ------------------------------------------------------------
 * 六、自动初始化（按页面里存在的元素决定跑哪段）
 * ---------------------------------------------------------- */
document.addEventListener("DOMContentLoaded", () => {
  bindLoginPage();

  const user = BaoyanAPI.currentUser();
  const studentNo = (user && user.student_no) || "2023010101"; // 演示用默认学号

  loadStudentScores(studentNo);
  loadRanking(studentNo);
  bindMaterialForm(studentNo);
  loadReviewTodos("");
  loadNotificationBadge(studentNo);
});
