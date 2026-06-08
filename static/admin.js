const loginView = document.querySelector("#loginView");
const dashboardView = document.querySelector("#dashboardView");
const loginForm = document.querySelector("#loginForm");
const loginError = document.querySelector("#loginError");
const logoutBtn = document.querySelector("#logoutBtn");
const statsEl = document.querySelector("#stats");
const listEl = document.querySelector("#feedbackList");
const searchInput = document.querySelector("#searchInput");
const statusFilter = document.querySelector("#statusFilter");

let feedbackItems = [];

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "Request failed");
  return payload;
}

async function boot() {
  const me = await api("/api/me");
  if (me.user) {
    showDashboard();
  } else {
    showLogin();
  }
}

function showLogin() {
  loginView.classList.remove("hidden");
  dashboardView.classList.add("hidden");
}

async function showDashboard() {
  loginView.classList.add("hidden");
  dashboardView.classList.remove("hidden");
  await Promise.all([loadStats(), loadFeedback()]);
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginError.classList.add("hidden");
  try {
    await api("/api/login", {
      method: "POST",
      body: JSON.stringify(Object.fromEntries(new FormData(loginForm).entries())),
    });
    await showDashboard();
  } catch (error) {
    loginError.textContent = error.message;
    loginError.classList.remove("hidden");
  }
});

logoutBtn.addEventListener("click", async () => {
  await api("/api/logout", { method: "POST", body: "{}" });
  showLogin();
});

searchInput.addEventListener("input", renderFeedback);
statusFilter.addEventListener("change", renderFeedback);

async function loadStats() {
  const stats = await api("/api/stats");
  const statusText = stats.by_status.map((item) => `${title(item.status)}: ${item.count}`).join(", ") || "No feedback";
  const categoryText = stats.by_category.map((item) => `${item.category}: ${item.count}`).join(", ") || "No categories";
  statsEl.innerHTML = `
    <article class="stat-card stat-total"><span>Total feedback</span><strong>${stats.total}</strong><p>All submitted tickets</p></article>
    <article class="stat-card stat-rating"><span>Average rating</span><strong>${stats.avg_rating}</strong><p>Customer happiness score</p></article>
    <article class="stat-card stat-status"><span>Status groups</span><strong>${stats.by_status.length}</strong><p>${escapeHtml(statusText)}</p></article>
    <article class="stat-card stat-category"><span>Category groups</span><strong>${stats.by_category.length}</strong><p>${escapeHtml(categoryText)}</p></article>
  `;
}

async function loadFeedback() {
  const payload = await api("/api/feedback");
  feedbackItems = payload.items;
  renderFeedback();
}

function renderFeedback() {
  const query = searchInput.value.trim().toLowerCase();
  const status = statusFilter.value;
  const filtered = feedbackItems.filter((item) => {
    const haystack = `${item.ticket_id} ${item.customer_name} ${item.email} ${item.title} ${item.message}`.toLowerCase();
    return (!status || item.status === status) && (!query || haystack.includes(query));
  });

  if (!filtered.length) {
    listEl.innerHTML = `<article class="feedback-card empty-card">No feedback found.</article>`;
    return;
  }

  listEl.innerHTML = filtered.map((item) => `
    <article class="feedback-card" data-id="${item.id}">
      <div class="feedback-top">
        <div>
          <h2>${escapeHtml(item.title)}</h2>
          <p class="feedback-meta">
            ${escapeHtml(item.ticket_id)} &bull; ${escapeHtml(item.customer_name)} &bull; ${escapeHtml(item.email)} &bull; Rating ${item.rating}/5
          </p>
          <p>${escapeHtml(item.message)}</p>
        </div>
        <span class="badge ${item.status}">${title(item.status)}</span>
      </div>
      <p class="feedback-meta">Category: ${escapeHtml(item.category)} &bull; Created: ${escapeHtml(item.created_at)}</p>
      ${renderReplies(item.replies)}
      <div class="card-actions">
        <select class="statusSelect">
          ${["new", "in_progress", "resolved", "closed"].map((value) => `<option value="${value}" ${value === item.status ? "selected" : ""}>${title(value)}</option>`).join("")}
        </select>
        <input class="replyInput" placeholder="Write a reply">
        <button class="replyBtn">Send</button>
      </div>
    </article>
  `).join("");

  listEl.querySelectorAll(".feedback-card").forEach((card) => {
    const id = card.dataset.id;
    card.querySelector(".statusSelect").addEventListener("change", async (event) => {
      await api(`/api/feedback/${id}/status`, { method: "POST", body: JSON.stringify({ status: event.target.value }) });
      await Promise.all([loadStats(), loadFeedback()]);
    });
    card.querySelector(".replyBtn").addEventListener("click", async () => {
      const input = card.querySelector(".replyInput");
      if (!input.value.trim()) return;
      await api(`/api/feedback/${id}/reply`, { method: "POST", body: JSON.stringify({ message: input.value }) });
      input.value = "";
      await Promise.all([loadStats(), loadFeedback()]);
    });
  });
}

function renderReplies(replies) {
  if (!replies.length) return "";
  return `<div class="reply-list">${replies.map((reply) => `
    <div class="reply"><strong>${escapeHtml(reply.user_name)}</strong>: ${escapeHtml(reply.message)}</div>
  `).join("")}</div>`;
}

function title(value) {
  return String(value).replaceAll("_", " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  }[char]));
}

boot().catch(showLogin);
