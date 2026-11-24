/**
 * 保研评估系统 V2.0 · 前端接口封装
 * ------------------------------------------------------------
 * 用法：
 *   1. 把本文件保存为 api.js，和静态 HTML 放同一目录
 *   2. 在页面 </body> 前加：<script src="api.js"></script>
 *   3. 打开页面后按 F12 看 Console，或在代码里调用 API.xxx()
 *
 * 注意：静态页面用 file:// 直接打开也能请求（后端已开跨域），
 *      但如果浏览器策略较严，建议用 VSCode Live Server 起一个本地服务。
 */

// 后端地址：换端口只改这一行
const API_BASE = "http://127.0.0.1:5000/api";

/* ============================================================
 * 一、核心请求函数
 * ============================================================ */
async function request(path, options = {}) {
  const { method = "GET", body, token, isForm = false, query } = options;

  // 拼接 query string，自动跳过空值
  let url = API_BASE + path;
  if (query) {
    const params = new URLSearchParams();
    Object.entries(query).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== "") {
        params.append(key, value);
      }
    });
    const qs = params.toString();
    if (qs) url += "?" + qs;
  }

  const headers = {};
  // GET 请求不需要 Content-Type，避免浏览器多发一次预检请求
  if (!isForm && body) headers["Content-Type"] = "application/json";
  if (token) headers["X-Token"] = token;

  const response = await fetch(url, {
    method,
    headers,
    body: isForm ? body : body ? JSON.stringify(body) : undefined,
  });

  // 后端所有接口都返回 JSON，直接解析
  const json = await response.json().catch(() => ({
    code: response.status,
    message: "返回内容不是 JSON，请检查后端是否启动",
    data: null,
  }));

  if (json.code !== 0) {
    // 统一抛错，调用处用 try/catch 接
    const error = new Error(json.message || "请求失败");
    error.code = json.code;
    error.response = json;
    throw error;
  }
  return json.data;
}

/* ============================================================
 * 二、接口方法（和后端文档一一对应）
 * ============================================================ */
const API = {
  // ---------- 登录 ----------
  login: (username, password) =>
    request("/auth/login", { method: "POST", body: { username, password } }),
  logout: (token) =>
    request("/auth/logout", { method: "POST", token }),
  me: (token) => request("/auth/me", { token }),

  // ---------- 批次与概览 ----------
  health: () => request("/health"),
  currentTerm: () => request("/terms/current"),
  dashboard: (studentNo) =>
    request("/dashboard/summary", { query: { student_no: studentNo } }),

  // ---------- 学生与排名 ----------
  students: (params = {}) =>
    request("/students", {
      query: {
        major: params.major,
        keyword: params.keyword,
        page: params.page,
        page_size: params.pageSize,
      },
    }),
  student: (studentNo) => request(`/students/${studentNo}`),
  scores: (studentNo) => request(`/students/${studentNo}/scores`),
  progress: (studentNo) => request(`/students/${studentNo}/progress`),
  suggestions: (studentNo) => request(`/students/${studentNo}/ai-suggestions`),
  ranking: (params = {}) =>
    request("/ranking", {
      query: {
        major: params.major,
        student_no: params.studentNo,
        page: params.page,
        page_size: params.pageSize,
      },
    }),

  // ---------- 材料 ----------
  materials: (params = {}) =>
    request("/materials", {
      query: {
        student_no: params.studentNo,
        type: params.type,
        status: params.status,
        page: params.page,
        page_size: params.pageSize,
      },
    }),
  material: (id) => request(`/materials/${id}`),
  createMaterial: (data) =>
    request("/materials", { method: "POST", body: data }),
  updateMaterial: (id, data) =>
    request(`/materials/${id}`, { method: "PUT", body: data }),
  deleteMaterial: (id) =>
    request(`/materials/${id}`, { method: "DELETE" }),
  submitMaterial: (id) =>
    request(`/materials/${id}/submit`, { method: "POST" }),
  uploadFile: (file) => {
    const form = new FormData();
    form.append("file", file);
    return request("/materials/upload", { method: "POST", body: form, isForm: true });
  },

  // ---------- 审核 ----------
  reviewSummary: () => request("/review/summary"),
  reviewStudents: (params = {}) =>
    request("/review/students", {
      query: {
        status: params.status,
        keyword: params.keyword,
        page: params.page,
        page_size: params.pageSize,
      },
    }),
  approve: (id, comment = "") =>
    request(`/review/materials/${id}/approve`, { method: "POST", body: { comment } }),
  reject: (id, reason, comment) =>
    request(`/review/materials/${id}/reject`, {
      method: "POST",
      body: { reason, comment },
    }),

  // ---------- 规则 ----------
  rules: () => request("/admin/rules"),
  updateWeights: (data) =>
    request("/admin/rules/weights", { method: "PUT", body: data }),
  weightHistory: () => request("/admin/rules/history"),
  bonusRules: () => request("/admin/bonus-rules"),
  createBonusRule: (data) =>
    request("/admin/bonus-rules", { method: "POST", body: data }),
  updateBonusRule: (id, data) =>
    request(`/admin/bonus-rules/${id}`, { method: "PUT", body: data }),
  deleteBonusRule: (id) =>
    request(`/admin/bonus-rules/${id}`, { method: "DELETE" }),
  updateTerm: (data) =>
    request("/admin/term", { method: "PUT", body: data }),
  logs: () => request("/admin/logs"),

  // ---------- 申诉 ----------
  appeals: (params = {}) =>
    request("/appeals", {
      query: { status: params.status, page: params.page, page_size: params.pageSize },
    }),
  appeal: (appealNo) => request(`/appeals/${appealNo}`),
  createAppeal: (data) =>
    request("/appeals", { method: "POST", body: data }),
  upholdAppeal: (appealNo, reason = "") =>
    request(`/appeals/${appealNo}/uphold`, { method: "POST", body: { reason } }),
  overturnAppeal: (appealNo, reason = "") =>
    request(`/appeals/${appealNo}/overturn`, { method: "POST", body: { reason } }),

  // ---------- 导入 ----------
  imports: () => request("/admin/imports"),
  importDetail: (id) => request(`/admin/imports/${id}`),
  previewImport: (fileOrRows) => {
    if (fileOrRows instanceof File) {
      const form = new FormData();
      form.append("file", fileOrRows);
      return request("/admin/imports/preview", {
        method: "POST",
        body: form,
        isForm: true,
      });
    }
    return request("/admin/imports/preview", {
      method: "POST",
      body: { rows: fileOrRows },
    });
  },
  commitImport: (batchId, conflictStrategy = "skip") =>
    request(`/admin/imports/${batchId}/commit`, {
      method: "POST",
      body: { conflict_strategy: conflictStrategy },
    }),
};

/* ============================================================
 * 三、页面接入示例
 * 下面每个函数都先判断元素是否存在，所以整段粘到任意页面都不会报错。
 * 选择器按你的 HTML 实际 id 改一下即可。
 * ============================================================ */

// 小工具：安全写入文本，避免 null 报错
function setText(selector, text) {
  const el = document.querySelector(selector);
  if (el) el.textContent = text;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

/* -------- 示例 1：我的成绩页 -------- */
async function renderScoresPage(studentNo = "2023010101") {
  const tbody = document.querySelector("#score-tbody");
  if (!tbody) return; // 不是成绩页，直接跳过

  try {
    const data = await API.scores(studentNo);

    setText("#total-score", data.total_score.toFixed(2));
    setText("#my-rank", `${data.rank} / ${data.total_students}`);
    setText("#quota-line", data.quota_line.toFixed(2));

    tbody.innerHTML = data.modules.map((m) => `
      <tr>
        <td>${escapeHtml(m.module)}</td>
        <td>${m.weight}%</td>
        <td>${m.score ?? "-"}</td>
        <td>${m.weighted}</td>
        <td>${escapeHtml(m.source)}</td>
        <td>${m.verified ? "已核验" : "待核验"}</td>
      </tr>
    `).join("");
  } catch (error) {
    console.error("成绩加载失败：", error.message);
    tbody.innerHTML = `<tr><td colspan="6">加载失败：${escapeHtml(error.message)}</td></tr>`;
  }
}

/* -------- 示例 2：排名榜 -------- */
async function renderRankingPage(studentNo = "2023010101") {
  const tbody = document.querySelector("#ranking-tbody");
  if (!tbody) return;

  try {
    const data = await API.ranking({ studentNo, pageSize: 20 });
    setText("#my-position", data.mine ? `${data.mine.rank} / ${data.total_students}` : "-");
    setText("#quota-line", data.quota_line);

    tbody.innerHTML = data.list.map((row) => `
      <tr class="${row.is_me ? "bg-blue-50" : ""}">
        <td>${String(row.rank).padStart(2, "0")}</td>
        <td>${escapeHtml(row.name)}${row.is_me ? "（我）" : ""}</td>
        <td>${escapeHtml(row.class_name)}</td>
        <td>${row.total.toFixed(2)}</td>
        <td>${row.gpa_score}</td>
        <td>${row.comp_score}</td>
        <td>${row.paper_score}</td>
        <td>${row.gap_to_line > 0 ? `差 ${row.gap_to_line} 分` : "在名额内"}</td>
      </tr>
    `).join("");
  } catch (error) {
    tbody.innerHTML = `<tr><td colspan="8">加载失败：${escapeHtml(error.message)}</td></tr>`;
  }
}

/* -------- 示例 3：材料填报表单 -------- */
function bindMaterialForm(studentNo = "2023010101") {
  const form = document.querySelector("#material-form");
  if (!form) return;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const formData = new FormData(form);

    // 先上传附件（如果有）
    let files = [];
    const fileInput = form.querySelector('input[type="file"]');
    if (fileInput && fileInput.files.length > 0) {
      for (const file of fileInput.files) {
        try {
          const uploaded = await API.uploadFile(file);
          files.push({
            filename: uploaded.filename,
            size: uploaded.size,
            mime: file.type,
          });
        } catch (error) {
          alert("附件上传失败：" + error.message);
          return;
        }
      }
    }

    const payload = {
      student_no: studentNo,
      type: formData.get("type"),
      title: formData.get("title"),
      level: formData.get("level"),
      award: formData.get("award"),
      award_date: formData.get("award_date"),
      team_rank: Number(formData.get("team_rank") || 1),
      status: formData.get("action") === "submit" ? "SUBMITTED" : "DRAFT",
      files,
    };

    try {
      const created = await API.createMaterial(payload);
      alert(payload.status === "SUBMITTED" ? "已提交审核" : "已保存草稿");
      console.log("新材料：", created);
      form.reset();
    } catch (error) {
      alert("保存失败：" + error.message);
    }
  });
}

/* -------- 示例 4：辅导员材料审核 -------- */
async function initReviewPage() {
  const container = document.querySelector("#review-list");
  if (!container) return;

  try {
    const [summary, data] = await Promise.all([
      API.reviewSummary(),
      API.reviewStudents({ status: "SUBMITTED", pageSize: 50 }),
    ]);

    setText("#pending-count", summary.pending);
    setText("#appealing-count", summary.appealing);
    setText("#reviewed-today", summary.reviewed_today);

    container.innerHTML = data.list.map((item) => `
      <div class="review-card" data-student="${item.student_no}">
        <div>
          <strong>${escapeHtml(item.name)}</strong>
          <span>${escapeHtml(item.class_name)} · ${item.student_no}</span>
        </div>
        <div>综合 ${item.total} · 材料 ${item.material_total} 项 · 待审 ${item.submitted_count} 项</div>
        <button class="btn-approve" data-id="${item.student_no}">查看并审核</button>
      </div>
    `).join("");
  } catch (error) {
    container.innerHTML = `<p>加载失败：${escapeHtml(error.message)}</p>`;
  }
}

/* -------- 示例 5：审核按钮（通过 / 驳回） -------- */
async function reviewMaterial(materialId, action, extra = {}) {
  try {
    if (action === "approve") {
      await API.approve(materialId, extra.comment || "材料齐全，予以认定");
      alert("已通过");
    } else {
      await API.reject(materialId, extra.reason, extra.comment);
      alert("已驳回");
    }
    location.reload();
  } catch (error) {
    alert("操作失败：" + error.message);
  }
}

/* -------- 示例 6：管理员改权重 -------- */
async function saveWeights(gpa, comp, paper) {
  try {
    const result = await API.updateWeights({
      gpa_weight: gpa, comp_weight: comp, paper_weight: paper,
    });
    alert(`已发布 ${result.version}，榜单将按新权重重算`);
  } catch (error) {
    alert("保存失败：" + error.message);
  }
}

/* -------- 示例 7：申诉提交与终审 -------- */
async function submitAppeal(studentNo, materialId, reason, supplement = "") {
  try {
    const appeal = await API.createAppeal({
      student_no: studentNo, material_id: materialId, reason, supplement,
    });
    alert("申诉已提交，编号 " + appeal.appeal_no);
  } catch (error) {
    alert("提交失败：" + error.message);
  }
}

async function finalReview(appealNo, pass) {
  try {
    if (pass) {
      await API.overturnAppeal(appealNo, "经复核，材料符合认定口径");
    } else {
      await API.upholdAppeal(appealNo, "经复核，维持原审核结论");
    }
    alert("终审完成");
  } catch (error) {
    alert("操作失败：" + error.message);
  }
}

/* -------- 示例 8：数据导入 -------- */
async function importCsv(file, strategy = "skip") {
  try {
    const preview = await API.previewImport(file);
    console.log("预检结果：", preview);
    if (!confirm(`有效 ${preview.valid_rows} 条，错误 ${preview.error_rows} 行，确认入库？`)) {
      return;
    }
    const result = await API.commitImport(preview.batch_id, strategy);
    alert(`入库完成：新增 ${result.inserted}，更新 ${result.updated}，跳过 ${result.skipped}`);
  } catch (error) {
    alert("导入失败：" + error.message);
  }
}

/* ============================================================
 * 四、页面加载后自动执行（按需删改）
 * ============================================================ */
document.addEventListener("DOMContentLoaded", () => {
  renderScoresPage();
  renderRankingPage();
  bindMaterialForm();
  initReviewPage();
});

// 暴露到全局，方便在 Console 里直接试：
// API.health().then(console.log)
// API.scores("2023010101").then(console.log)
window.API = API;
