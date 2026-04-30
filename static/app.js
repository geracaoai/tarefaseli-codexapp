const loginView = document.querySelector("#loginView");
const appView = document.querySelector("#appView");
const loginForm = document.querySelector("#loginForm");
const loginMessage = document.querySelector("#loginMessage");
const logoutButton = document.querySelector("#logoutButton");

const taskForm = document.querySelector("#taskForm");
const formTitle = document.querySelector("#formTitle");
const taskName = document.querySelector("#taskName");
const taskDescription = document.querySelector("#taskDescription");
const taskPriority = document.querySelector("#taskPriority");
const taskDueDate = document.querySelector("#taskDueDate");
const taskCompleted = document.querySelector("#taskCompleted");
const taskMessage = document.querySelector("#taskMessage");
const saveTaskButton = document.querySelector("#saveTaskButton");
const cancelEditButton = document.querySelector("#cancelEditButton");
const taskList = document.querySelector("#taskList");
const filterPriority = document.querySelector("#filterPriority");
const statsGrid = document.querySelector("#statsGrid");

let tasks = [];
let editingId = null;

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || "Algo deu errado.");
  }
  return data;
}

function showApp() {
  loginView.classList.add("hidden");
  appView.classList.remove("hidden");
}

function showLogin() {
  appView.classList.add("hidden");
  loginView.classList.remove("hidden");
}

async function checkSession() {
  const session = await api("/api/session");
  if (session.authenticated) {
    showApp();
    await loadTasks();
  } else {
    showLogin();
  }
}

function formatDate(value) {
  const [year, month, day] = value.split("-");
  return `${day}/${month}/${year}`;
}

function priorityLabel(priority) {
  return {
    p1: "P1 - Alta",
    p2: "P2 - Media",
    p3: "P3 - Baixa",
  }[priority];
}

function isOverdue(task) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const due = new Date(`${task.due_date}T00:00:00`);
  return !task.completed && due < today;
}

function renderStats() {
  const total = tasks.length;
  const completed = tasks.filter((task) => task.completed).length;
  const pending = total - completed;
  const overdue = tasks.filter(isOverdue).length;

  statsGrid.innerHTML = [
    ["Total", total],
    ["Pendentes", pending],
    ["Concluidas", completed],
    ["Vencidas", overdue],
  ]
    .map(([label, value]) => `<article class="stat"><strong>${value}</strong><span>${label}</span></article>`)
    .join("");
}

function renderTasks() {
  renderStats();
  const selectedPriority = filterPriority.value;
  const visibleTasks = tasks.filter((task) => selectedPriority === "all" || task.priority === selectedPriority);

  if (visibleTasks.length === 0) {
    taskList.innerHTML = `<div class="empty-state"><strong>Nenhuma tarefa encontrada.</strong></div>`;
    return;
  }

  taskList.innerHTML = visibleTasks
    .map(
      (task) => `
        <article class="task-card ${task.priority} ${task.completed ? "completed" : ""}">
          <div class="task-head">
            <h3>${escapeHtml(task.name)}</h3>
            <div class="badges">
              <span class="badge ${task.priority}">${priorityLabel(task.priority)}</span>
              <span class="badge">${formatDate(task.due_date)}</span>
              ${isOverdue(task) ? `<span class="badge p1">Vencida</span>` : ""}
            </div>
          </div>
          <p>${escapeHtml(task.description)}</p>
          <div class="actions">
            <button class="toggle-button" type="button" data-action="toggle" data-id="${task.id}">
              ${task.completed ? "Reabrir" : "Concluir"}
            </button>
            <button class="edit-button" type="button" data-action="edit" data-id="${task.id}">Editar</button>
            <button class="delete-button" type="button" data-action="delete" data-id="${task.id}">Excluir</button>
          </div>
        </article>
      `
    )
    .join("");
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function loadTasks() {
  tasks = await api("/api/tasks");
  renderTasks();
}

function resetForm() {
  editingId = null;
  taskForm.reset();
  taskPriority.value = "p1";
  formTitle.textContent = "Nova tarefa";
  saveTaskButton.textContent = "Salvar tarefa";
  cancelEditButton.classList.add("hidden");
  taskMessage.textContent = "";
}

function fillForm(task) {
  editingId = task.id;
  taskName.value = task.name;
  taskDescription.value = task.description;
  taskPriority.value = task.priority;
  taskDueDate.value = task.due_date;
  taskCompleted.checked = task.completed;
  formTitle.textContent = "Editar tarefa";
  saveTaskButton.textContent = "Atualizar tarefa";
  cancelEditButton.classList.remove("hidden");
  taskName.focus();
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginMessage.textContent = "";
  const formData = new FormData(loginForm);
  try {
    await api("/api/login", {
      method: "POST",
      body: JSON.stringify(Object.fromEntries(formData)),
    });
    loginForm.reset();
    showApp();
    await loadTasks();
  } catch (error) {
    loginMessage.textContent = error.message;
  }
});

logoutButton.addEventListener("click", async () => {
  await api("/api/logout", { method: "POST", body: "{}" });
  resetForm();
  tasks = [];
  showLogin();
});

taskForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  taskMessage.textContent = "";

  const payload = {
    name: taskName.value,
    description: taskDescription.value,
    priority: taskPriority.value,
    due_date: taskDueDate.value,
    completed: taskCompleted.checked,
  };

  try {
    if (editingId) {
      await api(`/api/tasks/${editingId}`, { method: "PUT", body: JSON.stringify(payload) });
    } else {
      await api("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
    }
    resetForm();
    await loadTasks();
  } catch (error) {
    taskMessage.textContent = error.message;
  }
});

taskList.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;

  const id = Number(button.dataset.id);
  const task = tasks.find((item) => item.id === id);
  if (!task) return;

  if (button.dataset.action === "edit") {
    fillForm(task);
    return;
  }

  if (button.dataset.action === "toggle") {
    await api(`/api/tasks/${id}`, {
      method: "PUT",
      body: JSON.stringify({ ...task, completed: !task.completed }),
    });
    await loadTasks();
    return;
  }

  if (button.dataset.action === "delete" && confirm(`Excluir "${task.name}"?`)) {
    await api(`/api/tasks/${id}`, { method: "DELETE" });
    if (editingId === id) resetForm();
    await loadTasks();
  }
});

filterPriority.addEventListener("change", renderTasks);
cancelEditButton.addEventListener("click", resetForm);

checkSession().catch(() => showLogin());
