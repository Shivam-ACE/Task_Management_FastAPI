const $ = (selector) => document.querySelector(selector);
const authView = $("#auth-view");
const workspace = $("#workspace");
const loginForm = $("#login-form");
const loginMethod = $("#login-method");
const registerForm = $("#register-form");
const taskForm = $("#task-form");
const deleteForm = $("#delete-form");
const usernameForm = $("#username-form");
const forgotForm = $("#forgot-form");
const resetForm = $("#reset-form");
const taskDialog = $("#task-dialog");
const deleteDialog = $("#delete-dialog");
const projectDialog = $("#project-dialog");
const deleteProjectDialog = $("#delete-project-dialog");
const projectForm = $("#project-form");
const projectFilter = $("#project-filter");
const projectList = $("#project-list");
const workspaceLinks = document.querySelectorAll(".workspace-links [data-scope]");
const taskProject = $("#task-project");
const quickAdd = $("#quick-add");
const quickTitle = $("#quick-title");
const listAction = $("#list-action");
const accountDialog = $("#account-dialog");
const usernameDialog = $("#username-dialog");
const forgotDialog = $("#forgot-dialog");
const resetDialog = $("#reset-dialog");
const taskList = $("#task-list");
const search = $("#task-search");
const filterButtons = document.querySelectorAll("[data-filter]");

let user = null;
let tasks = [];
let projects = [];
let selectedProject = "all";
let listStatus = "loading";
const defaultTaskFilter = "open";
let filter = defaultTaskFilter;
let activeTask = null;
let activeProject = null;
let authPending = false;
let googleCredential = null;
let googleScript;
let googleRender = 0;
let resetToken = null;
let quickSaving = false;
let undoCompletion = null;
const pendingTasks = new Set();

function message(selector, text = "") {
  const element = $(selector);
  element.textContent = text;
  element.hidden = !text;
}

async function api(path, { method = "GET", body, sessionRequired = false } = {}) {
  const session = user;
  const headers = { "X-Task-CSRF": "1" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const result = await fetch(path, { method, headers, body: JSON.stringify(body), cache: "no-store" });
  if (result.status === 204) return;
  const data = await result.json().catch(() => null);
  if (result.ok) return data;
  if (result.status === 401 && sessionRequired && session && session === user) {
    showAuth("Your session has ended. Log in to continue.");
  }
  const detail = data?.detail ?? data?.error;
  const text = Array.isArray(detail) ? detail.map((issue) => issue.msg).join(" ") : detail;
  const error = new Error(text || "The request failed. Please try again.");
  error.status = result.status;
  throw error;
}

function showMode(signUp) {
  loginForm.hidden = signUp;
  registerForm.hidden = !signUp;
  $("#login-tab").setAttribute("aria-pressed", String(!signUp));
  $("#register-tab").setAttribute("aria-pressed", String(signUp));
  $("#auth-heading").textContent = signUp ? "Create an account" : "Welcome back";
  $("#auth-description").textContent = signUp
    ? "Set up a workspace for the things you want to get done."
    : "Log in to pick up where you left off.";
  message("#auth-success");
  message("#auth-error");
  loginMethod.hidden = true;
  loginForm.elements.method.value = "";
}

function showAuth(error = "") {
  user = null;
  tasks = [];
  projects = [];
  taskList.replaceChildren();
  pendingTasks.clear();
  activeTask = null;
  activeProject = null;
  googleCredential = null;
  quickSaving = false;
  quickAdd.reset();
  message("#quick-error");
  taskFeedback();
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
  workspace.hidden = true;
  $("#boot-message").hidden = true;
  authView.hidden = false;
  loginForm.reset();
  registerForm.reset();
  showMode(false);
  message("#auth-error", error);
  renderGuestGoogle();
}

function chooseFilter(next) {
  filter = next;
  writeView();
  renderTasks();
}

function restoreView() {
  const params = new URLSearchParams(location.search);
  const scope = params.get("project");
  const status = params.get("status");
  selectedProject = scope === "unassigned" || (scope && /^\d+$/.test(scope)) ? scope : "all";
  filter = status === "completed" || status === "all" ? status : defaultTaskFilter;
  if (listStatus === "ready" && /^\d+$/.test(selectedProject) && !currentProject()) {
    selectedProject = "all";
    writeView(true);
  }
}

function writeView(replace = false) {
  const url = new URL(location.href);
  if (selectedProject === "all") url.searchParams.delete("project");
  else url.searchParams.set("project", selectedProject);
  if (filter === defaultTaskFilter) url.searchParams.delete("status");
  else url.searchParams.set("status", filter);
  if (url.href === location.href) return;
  if (replace) history.replaceState(null, "", url);
  else history.pushState(null, "", url);
}

function showWorkspace(profile) {
  googleRender++;
  user = profile;
  tasks = [];
  projects = [];
  listStatus = "loading";
  $("#profile-name").textContent = profile.name;
  $("#profile-initials").textContent = profile.name.trim().split(/\s+/).slice(0, 2)
    .map((part) => Array.from(part)[0]).join("").toUpperCase() || "?";
  search.value = "";
  message("#workspace-error");
  restoreView();
  authView.hidden = true;
  $("#boot-message").hidden = true;
  workspace.hidden = false;
  loadWorkspace();
}

async function loadWorkspace() {
  const session = user;
  listStatus = "loading";
  message("#workspace-error");
  renderWorkspace();
  try {
    const [taskResult, projectResult] = await Promise.all([
      api("/tasks/all", { sessionRequired: true }),
      api("/projects", { sessionRequired: true }),
    ]);
    if (session !== user) return;
    tasks = taskResult;
    projects = projectResult;
    listStatus = "ready";
    restoreView();
  } catch (error) {
    if (session !== user) return;
    listStatus = "error";
    message("#workspace-error", error.message);
  }
  renderWorkspace();
}

function visibleTasks(scopedTasks) {
  const query = search.value.trim().toLocaleLowerCase();
  return scopedTasks.filter((task) => {
    if (filter === "open" && task.is_completed) return false;
    if (filter === "completed" && !task.is_completed) return false;
    return task.title.toLocaleLowerCase().includes(query);
  });
}

function sortedProjects() {
  return [...projects].sort((first, second) => first.name.localeCompare(second.name));
}

function projectOptions() {
  return sortedProjects().map((project) => new Option(project.name, String(project.id)));
}

function currentProject() {
  return projects.find((project) => String(project.id) === selectedProject);
}

function renderProjects() {
  const focused = document.activeElement?.closest("#project-list button")?.dataset.scope;
  const ready = listStatus === "ready";
  projectFilter.replaceChildren(
    new Option("My tasks", "all"),
    new Option("Unassigned", "unassigned"),
    ...projectOptions(),
  );
  projectFilter.value = selectedProject;
  projectFilter.disabled = !ready;
  $("#new-project").disabled = !ready;
  $("#no-projects").hidden = !ready || projects.length > 0;
  workspaceLinks.forEach((button) => {
    button.disabled = !ready;
    button.setAttribute("aria-pressed", String(button.dataset.scope === selectedProject));
  });

  const openCounts = new Map();
  for (const task of tasks) {
    if (!task.is_completed) openCounts.set(task.project_id, (openCounts.get(task.project_id) || 0) + 1);
  }
  const projectButtons = sortedProjects().map((project) => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    const dot = document.createElement("span");
    const name = document.createElement("span");
    const count = document.createElement("span");
    button.type = "button";
    button.className = "sidebar-task-link";
    button.dataset.scope = String(project.id);
    button.disabled = !ready;
    button.setAttribute("aria-pressed", String(button.dataset.scope === selectedProject));
    dot.className = "project-dot";
    dot.dataset.tone = String(project.id % 4);
    dot.setAttribute("aria-hidden", "true");
    name.className = "project-name";
    name.textContent = project.name;
    count.className = "project-nav-count";
    count.textContent = openCounts.get(project.id) || 0;
    count.setAttribute("aria-hidden", "true");
    count.title = `${count.textContent} open tasks`;
    button.append(dot, name, count);
    item.append(button);
    return item;
  });
  projectList.replaceChildren(...projectButtons);
  if (focused) projectButtons.find((item) => item.firstElementChild.dataset.scope === focused)?.firstElementChild.focus();

  const selected = currentProject();
  const unassigned = selectedProject === "unassigned";
  const title = selected?.name || (unassigned ? "Unassigned" : "My tasks");
  $("#view-heading").textContent = title;
  $("#current-view").textContent = title;
  const projectActions = $("#project-actions");
  projectActions.hidden = !ready || !selected;
  if (projectActions.hidden) projectActions.open = false;
  if (selected) $("#greeting").textContent = "Everything you’re working on in this project.";
  else if (unassigned) $("#greeting").textContent = "Tasks that haven’t been assigned to a project yet.";
  else $("#greeting").textContent = `Hi, ${user.name}. Here’s what’s on your list.`;
}

function renderWorkspace() {
  renderProjects();
  renderTasks();
}

function renderListState(listsEmpty, shownCount) {
  $("#list-state").hidden = shownCount > 0;
  if (shownCount > 0) return;

  let title = "No tasks here yet";
  let detail = "Add a task to get started.";
  let action = "add";
  let label = "Add a task";
  if (listStatus === "loading") {
    title = "Loading your tasks…";
    detail = "";
    action = null;
  } else if (listStatus === "error") {
    title = "Couldn’t load your tasks";
    detail = "Try loading your workspace again.";
    action = "retry";
    label = "Try again";
  } else if (search.value.trim()) {
    title = "No matching tasks";
    detail = "Clear your search to see the tasks in this view.";
    action = "clear";
    label = "Clear search";
  } else if (!listsEmpty && filter === "open") {
    title = "All caught up";
    detail = "There are no open tasks in this view.";
    action = "completed";
    label = "View completed";
  } else if (!listsEmpty && filter === "completed") {
    title = "No completed tasks yet";
    detail = "Tasks will appear here when you complete them.";
    action = "open";
    label = "View open tasks";
  }
  $("#list-heading").textContent = title;
  $("#list-detail").textContent = detail;
  listAction.hidden = !action;
  listAction.dataset.action = action || "";
  listAction.textContent = label;
}

function renderTasks() {
  const ready = listStatus === "ready";
  const scoped = selectedProject === "all" ? tasks : tasks.filter((task) =>
    selectedProject === "unassigned" ? task.project_id === null : String(task.project_id) === selectedProject,
  );
  const completed = scoped.filter((task) => task.is_completed).length;
  $("#total-count").textContent = ready ? scoped.length : "—";
  $("#open-count").textContent = ready ? scoped.length - completed : "—";
  $("#completed-count").textContent = ready ? completed : "—";
  $("#progress-total").textContent = ready ? `${completed} of ${scoped.length} complete` : "—";
  const progress = $("#task-progress");
  progress.max = Math.max(scoped.length, 1);
  progress.value = completed;
  $("#new-task").disabled = !ready;
  quickAdd.hidden = !ready;
  quickAdd.querySelectorAll("button").forEach((button) => { button.disabled = !ready || quickSaving; });
  quickTitle.readOnly = quickSaving;
  filterButtons.forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.filter === filter)));

  const shown = ready ? visibleTasks(scoped) : [];
  renderListState(scoped.length === 0, shown.length);

  const focused = document.activeElement?.closest(".task-row");
  const action = document.activeElement?.dataset.taskAction;
  const rowIndex = focused ? [...taskList.children].indexOf(focused) : -1;
  const rows = shown.map((task) => {
    const row = $("#task-row").content.firstElementChild.cloneNode(true);
    row.dataset.taskId = task.id;
    row.classList.toggle("completed", task.is_completed);
    row.querySelector(".task-title").textContent = task.title;
    const description = row.querySelector(".task-description");
    description.textContent = task.description;
    description.hidden = !task.description;
    const projectLabel = row.querySelector(".task-project");
    const project = projects.find((entry) => entry.id === task.project_id);
    projectLabel.textContent = project?.name || "";
    projectLabel.hidden = !project || selectedProject !== "all";
    row.querySelector(".task-badge").hidden = !task.is_completed;
    const check = row.querySelector(".task-check");
    check.setAttribute("aria-label", `Completed: ${task.title}`);
    check.setAttribute("aria-pressed", String(task.is_completed));
    row.querySelector(".task-menu summary").setAttribute("aria-label", `More actions for ${task.title}`);
    row.querySelector('[data-task-action="edit"]').setAttribute("aria-label", `Edit ${task.title}`);
    row.querySelector(".delete-task").setAttribute("aria-label", `Delete ${task.title}`);
    if (pendingTasks.has(task.id)) {
      row.querySelectorAll("button").forEach((button) => button.setAttribute("aria-disabled", "true"));
    }
    return row;
  });
  taskList.replaceChildren(...rows);
  if (focused) {
    const row = rows.find((element) => element.dataset.taskId === focused.dataset.taskId);
    if (row && focused.querySelector("details").open) row.querySelector("details").open = true;
    const closest = rows[Math.min(rowIndex, rows.length - 1)];
    const control = row?.querySelector(`[data-task-action="${action}"]`) || closest?.querySelector(".task-check") || quickTitle;
    control.focus();
  }
}

function dialogBusy(dialog, busy) {
  dialog.dataset.busy = String(busy);
  dialog.querySelectorAll("button").forEach((button) => { button.disabled = busy; });
}

function openTask(task = null) {
  activeTask = task;
  taskForm.reset();
  message("#task-error");
  $("#task-dialog-heading").textContent = task ? "Edit task" : "New task";
  if (task) {
    taskForm.elements.title.value = task.title;
    taskForm.elements.description.value = task.description;
  } else {
    taskForm.elements.title.value = quickTitle.value;
  }
  taskProject.replaceChildren(new Option("Unassigned", ""), ...projectOptions());
  const projectId = task ? task.project_id : selectedProject;
  taskProject.value = projects.some((project) => String(project.id) === String(projectId)) ? String(projectId) : "";
  taskDialog.showModal();
}

function replaceTask(updated) {
  tasks = tasks.map((task) => task.id === updated.id ? updated : task);
}

function taskFeedback(text = "", undo = null) {
  undoCompletion = undo;
  $("#task-feedback").hidden = !text;
  $("#feedback-text").textContent = text;
  $("#task-announcement").textContent = text;
  $("#undo-task").hidden = !undo;
}

async function setTaskCompletion(task, completed, undoing = false) {
  const session = user;
  pendingTasks.add(task.id);
  renderTasks();
  message("#workspace-error");
  try {
    const updated = await api(`/tasks/${task.id}`, {
      method: "PATCH", body: { is_completed: completed }, sessionRequired: true,
    });
    if (session !== user) return;
    replaceTask(updated);
    taskFeedback(completed ? "Task completed." : "Task reopened.", undoing ? null : {
      taskId: task.id,
      previous: task.is_completed,
    });
  } catch (error) {
    if (session === user) message("#workspace-error", error.message);
  } finally {
    if (session === user) {
      pendingTasks.delete(task.id);
      renderWorkspace();
    }
  }
}

taskList.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  const id = Number(button.closest(".task-row").dataset.taskId);
  const task = tasks.find((entry) => entry.id === id);
  if (!task || pendingTasks.has(id)) return;
  if (button.matches(".task-check")) return setTaskCompletion(task, !task.is_completed);
  const menu = button.closest("details");
  if (menu) {
    menu.open = false;
    menu.querySelector("summary").focus();
  }
  if (button.matches(".edit-task")) return openTask(task);
  activeTask = task;
  $("#delete-description").textContent = `“${task.title}” will be permanently removed from your list.`;
  message("#delete-error");
  deleteDialog.showModal();
});

$("#undo-task").addEventListener("click", async (event) => {
  if (!undoCompletion) return;
  const task = tasks.find((entry) => entry.id === undoCompletion.taskId);
  if (!task || pendingTasks.has(task.id)) return;
  const button = event.currentTarget;
  const hadFocus = button === document.activeElement;
  button.disabled = true;
  try {
    await setTaskCompletion(task, undoCompletion.previous, true);
  } finally {
    button.disabled = false;
    if (hadFocus && !workspace.hidden && document.activeElement === document.body) {
      if (undoCompletion) button.focus();
      else quickTitle.focus();
    }
  }
});

$("#close-feedback").addEventListener("click", () => {
  taskFeedback();
  quickTitle.focus();
});

function focusQuickAdd() {
  quickTitle.focus();
}

quickAdd.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (quickSaving) return;
  const title = quickTitle.value.trim();
  if (!title) {
    message("#quick-error", "Enter a task title.");
    return;
  }
  const scope = selectedProject;
  const session = user;
  quickSaving = true;
  message("#quick-error");
  renderTasks();
  try {
    const body = { title, description: "", project_id: currentProject()?.id ?? null };
    const task = await api("/tasks/create", { method: "POST", body, sessionRequired: true });
    if (session !== user) return;
    tasks = [task, ...tasks];
    quickAdd.reset();
    if (scope === selectedProject) {
      search.value = "";
      if (filter === "completed") chooseFilter(defaultTaskFilter);
      if (document.activeElement === document.body) focusQuickAdd();
    }
    taskFeedback("Task added.");
  } catch (error) {
    if (session === user) message("#quick-error", error.message);
  } finally {
    if (session === user) {
      quickSaving = false;
      renderWorkspace();
    }
  }
});

listAction.addEventListener("click", () => {
  const action = listAction.dataset.action;
  if (action === "retry") return loadWorkspace();
  if (action === "add") return focusQuickAdd();
  if (action === "clear") {
    search.value = "";
    search.focus();
    return renderTasks();
  }
  chooseFilter(action);
  $(`[data-filter="${filter}"]`).focus();
});

taskForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const session = user;
  const editing = activeTask;
  const body = Object.fromEntries(new FormData(taskForm));
  body.project_id = body.project_id ? Number(body.project_id) : null;
  message("#task-error");
  dialogBusy(taskDialog, true);
  try {
    const task = await api(editing ? `/tasks/${editing.id}` : "/tasks/create", {
      method: editing ? "PATCH" : "POST", body, sessionRequired: true,
    });
    if (session !== user) return;
    if (editing) replaceTask(task);
    else {
      tasks = [task, ...tasks];
      quickAdd.reset();
    }
    taskDialog.close();
    if (!editing && filter === "completed") chooseFilter(defaultTaskFilter);
    taskFeedback(editing ? "Task updated." : "Task added.");
    renderWorkspace();
  } catch (error) {
    if (session === user) message("#task-error", error.message);
  } finally {
    dialogBusy(taskDialog, false);
  }
});

deleteForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const session = user;
  const id = activeTask.id;
  dialogBusy(deleteDialog, true);
  message("#delete-error");
  try {
    await api(`/tasks/delete/${id}`, { method: "DELETE", sessionRequired: true });
    if (session !== user) return;
    tasks = tasks.filter((task) => task.id !== id);
    deleteDialog.close();
    taskFeedback("Task deleted.");
    renderWorkspace();
  } catch (error) {
    if (session === user) message("#delete-error", error.message);
  } finally {
    dialogBusy(deleteDialog, false);
  }
});

function selectProject(project) {
  selectedProject = project;
  writeView();
  renderWorkspace();
}

function openProject(project = null) {
  activeProject = project;
  projectForm.reset();
  message("#project-error");
  $("#project-heading").textContent = project ? "Rename project" : "New project";
  projectForm.elements.namedItem("name").value = project?.name || "";
  projectDialog.showModal();
}

projectFilter.addEventListener("change", () => selectProject(projectFilter.value));
workspaceLinks.forEach((button) => {
  button.addEventListener("click", () => selectProject(button.dataset.scope));
});
projectList.addEventListener("click", (event) => {
  const button = event.target.closest("[data-scope]");
  if (button) selectProject(button.dataset.scope);
});
window.addEventListener("popstate", () => {
  if (!user) return;
  restoreView();
  renderWorkspace();
});
$("#new-project").addEventListener("click", () => openProject());
$("#rename-project").addEventListener("click", () => {
  const project = currentProject();
  $("#project-actions").open = false;
  $("#project-actions summary").focus();
  if (project) openProject(project);
});
$("#delete-project").addEventListener("click", () => {
  activeProject = currentProject();
  if (!activeProject) return;
  $("#project-actions").open = false;
  $("#project-actions summary").focus();
  message("#delete-project-error");
  $("#delete-project-description").textContent = `Delete “${activeProject.name}”? Its tasks will be kept under Unassigned.`;
  deleteProjectDialog.showModal();
});

projectForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const session = user;
  const editing = activeProject;
  const body = Object.fromEntries(new FormData(projectForm));
  message("#project-error");
  dialogBusy(projectDialog, true);
  try {
    const project = await api(editing ? `/projects/${editing.id}` : "/projects", {
      method: editing ? "PATCH" : "POST", body, sessionRequired: true,
    });
    if (session !== user) return;
    projects = editing
      ? projects.map((entry) => entry.id === project.id ? project : entry)
      : [...projects, project];
    projectDialog.close();
    selectProject(String(project.id));
  } catch (error) {
    if (session === user) message("#project-error", error.message);
  } finally {
    dialogBusy(projectDialog, false);
  }
});

$("#delete-project-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const session = user;
  const id = activeProject.id;
  message("#delete-project-error");
  dialogBusy(deleteProjectDialog, true);
  try {
    await api(`/projects/${id}`, { method: "DELETE", sessionRequired: true });
    if (session !== user) return;
    projects = projects.filter((project) => project.id !== id);
    tasks = tasks.map((task) => task.project_id === id ? { ...task, project_id: null } : task);
    deleteProjectDialog.close();
    selectProject("unassigned");
    if (projectFilter.offsetParent) projectFilter.focus();
    else $('.workspace-links [data-scope="unassigned"]').focus();
  } catch (error) {
    if (session === user) message("#delete-project-error", error.message);
  } finally {
    dialogBusy(deleteProjectDialog, false);
  }
});

function authBusy(busy) {
  authPending = busy;
  $("#google-auth").inert = busy;
  document.querySelectorAll(".auth-content form button, .auth-switch button").forEach((button) => {
    button.disabled = busy;
  });
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (authPending) return;
  const method = loginMethod.hidden ? "identifier" : loginForm.elements.method.value;
  if (!method) {
    message("#auth-error", "Choose whether to log in using your username or email.");
    loginForm.elements.method.focus();
    return;
  }
  message("#auth-error");
  authBusy(true);
  try {
    const body = {
      [method]: loginForm.elements.identifier.value,
      password: loginForm.elements.password.value,
    };
    const profile = await api("/users/session", { method: "POST", body });
    loginForm.reset();
    showWorkspace(profile);
  } catch (error) {
    message("#auth-error", error.message);
    if (error.status === 409) {
      loginMethod.hidden = false;
      loginForm.elements.method.focus();
    }
  } finally {
    authBusy(false);
  }
});
loginForm.elements.identifier.addEventListener("input", () => {
  if (loginMethod.hidden) return;
  loginMethod.hidden = true;
  loginForm.elements.method.value = "";
  message("#auth-error");
});

registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (authPending) return;
  message("#auth-error");
  authBusy(true);
  try {
    const body = Object.fromEntries(new FormData(registerForm));
    const account = await api("/users/register", { method: "POST", body });
    showMode(false);
    registerForm.reset();
    loginForm.elements.identifier.value = account.username;
    message("#auth-success", "Account created. Log in to open your workspace.");
    loginForm.elements.password.focus();
  } catch (error) {
    message("#auth-error", error.message);
  } finally {
    authBusy(false);
  }
});

$("#forgot-password").addEventListener("click", () => {
  message("#forgot-error");
  message("#auth-success");
  forgotForm.reset();
  forgotDialog.showModal();
});

forgotForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  message("#forgot-error");
  dialogBusy(forgotDialog, true);
  try {
    const body = { email: forgotForm.elements.email.value };
    const result = await api("/users/password-reset/request", { method: "POST", body });
    forgotDialog.close();
    message("#auth-success", result.message);
  } catch (error) {
    message("#forgot-error", error.message);
  } finally {
    dialogBusy(forgotDialog, false);
  }
});

function openResetLink() {
  const params = new URLSearchParams(location.hash.slice(1));
  if (!params.has("reset")) return false;
  history.replaceState(history.state, "", location.pathname + location.search);

  if (!resetDialog.open) showAuth();
  resetToken = params.get("reset");
  resetForm.reset();
  message("#reset-error");
  if (!/^[A-Za-z0-9_-]{43}$/.test(resetToken)) {
    resetDialog.close();
    message("#auth-error", "That password reset link is invalid. Request a new one.");
  } else if (!resetDialog.open) {
    resetDialog.showModal();
  }
  return true;
}

resetForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const password = resetForm.elements.password.value;
  if (password !== resetForm.elements.confirmation.value) {
    message("#reset-error", "The two passwords don’t match.");
    resetForm.elements.confirmation.focus();
    return;
  }

  message("#reset-error");
  dialogBusy(resetDialog, true);
  try {
    await api("/users/password-reset/confirm", { method: "POST", body: { token: resetToken, password } });
    resetDialog.close();
    message("#auth-success", "Password reset. Log in with your new password.");
    loginForm.elements.identifier.focus();
  } catch (error) {
    message("#reset-error", error.message);
  } finally {
    dialogBusy(resetDialog, false);
  }
});
resetDialog.addEventListener("close", () => {
  resetToken = null;
  resetForm.reset();
});
window.addEventListener("hashchange", openResetLink);

function loadGoogleScript() {
  if (!googleScript) {
    googleScript = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://accounts.google.com/gsi/client";
      script.onload = resolve;
      script.onerror = () => {
        script.remove();
        googleScript = null;
        reject(new Error("Couldn’t load Google sign-in. Please try again."));
      };
      document.head.append(script);
    });
  }
  return googleScript;
}

function waitForGoogleButton(container) {
  return new Promise((resolve, reject) => {
    const frame = container.querySelector("iframe");
    const unavailable = new Error(`Google sign-in couldn’t load for ${location.origin}. You can still log in with your password.`);
    if (!frame) {
      reject(unavailable);
      return;
    }

    // Google leaves the iframe at zero size when the button request is rejected.
    const observer = new ResizeObserver(([entry]) => {
      if (!entry.contentRect.width || !entry.contentRect.height) return;
      clearTimeout(timeout);
      observer.disconnect();
      resolve();
    });
    const timeout = setTimeout(() => {
      observer.disconnect();
      reject(unavailable);
    }, 6000);
    observer.observe(frame);
  });
}

async function renderGoogle(container, status, { fields, onCredential, readyMessage = "" }) {
  const render = ++googleRender;
  const placeholder = fields ? null : $("#google-placeholder");
  container.replaceChildren();
  container.setAttribute("aria-busy", "true");
  if (placeholder) {
    placeholder.hidden = false;
    status.hidden = false;
    status.textContent = "Checking Google sign-in…";
  }
  try {
    const config = await api("/users/google/config");
    if (render !== googleRender) return;
    if (!config.client_id) {
      container.removeAttribute("aria-busy");
      status.textContent = "Google sign-in isn’t available on this server.";
      return;
    }
    status.hidden = false;
    status.textContent = "Loading Google sign-in…";
    await loadGoogleScript();
    if (render !== googleRender) return;
    google.accounts.id.initialize({
      client_id: config.client_id,
      nonce: config.nonce,
      callback: ({ credential }) => {
        if (render === googleRender) onCredential(credential);
      },
    });
    if (placeholder) placeholder.hidden = true;
    google.accounts.id.renderButton(container, {
      type: "standard", theme: "outline", size: "large",
      text: "signin_with", width: Math.min(container.clientWidth, 400),
    });
    await waitForGoogleButton(container);
    if (render !== googleRender) return;
    container.removeAttribute("aria-busy");
    if (fields) fields.hidden = false;
    status.hidden = !readyMessage;
    status.textContent = readyMessage;
  } catch (error) {
    if (render !== googleRender) return;
    container.replaceChildren();
    container.removeAttribute("aria-busy");
    if (placeholder) placeholder.hidden = false;
    status.hidden = false;
    status.textContent = error.message;
  }
}

function renderGuestGoogle() {
  renderGoogle($("#google-signin-button"), $("#google-signin-message"), {
    onCredential(credential) {
      if (!user && !authPending && !usernameDialog.open) signInWithGoogle(credential);
    },
  });
}

async function signInWithGoogle(credential, username) {
  const target = usernameDialog.open ? "#username-error" : "#auth-error";
  authBusy(true);
  message(target);
  try {
    const result = await api("/users/google", { method: "POST", body: { credential, username } });
    if (result.needs_username) {
      googleCredential = credential;
      usernameForm.reset();
      message("#username-error");
      usernameDialog.showModal();
    } else {
      usernameDialog.close();
      showWorkspace(result.user);
    }
  } catch (error) {
    if (error.status === 401) {
      usernameDialog.close();
      message("#auth-error", error.message);
      renderGuestGoogle();
    } else {
      message(target, error.message);
    }
  } finally {
    authBusy(false);
  }
}

usernameForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const username = usernameForm.elements.username.value;
  dialogBusy(usernameDialog, true);
  try {
    await signInWithGoogle(googleCredential, username);
  } finally {
    dialogBusy(usernameDialog, false);
  }
});
usernameDialog.addEventListener("close", () => { googleCredential = null; });

function openAccount() {
  const linkFields = $("#link-password-field");
  const setPasswordFields = $("#set-password-fields");
  const googleButton = $("#account-google-button");
  const status = $("#account-google-status");
  $("#account-identity").textContent = `@${user.username}${user.email ? ` · ${user.email}` : ""}`;
  status.hidden = false;
  message("#account-error");
  linkFields.hidden = true;
  setPasswordFields.hidden = true;
  googleButton.replaceChildren();
  accountDialog.showModal();
  if (user.google_linked && user.has_password) {
    status.textContent = "You can sign in with Google or with your username or email and password.";
    return;
  }

  const settingPassword = user.google_linked;
  status.textContent = "Checking Google sign-in availability…";
  renderGoogle(googleButton, status, {
    fields: settingPassword ? setPasswordFields : linkFields,
    readyMessage: settingPassword
      ? "Add a Taskboard password, then confirm with the same Google account you used to sign up."
      : "Enter your current password, then choose your Google account.",
    onCredential(credential) {
      if (accountDialog.open && accountDialog.dataset.busy !== "true") {
        saveGoogleAccount(credential, settingPassword);
      }
    },
  });
}

async function saveGoogleAccount(credential, settingPassword) {
  const field = settingPassword ? $("#set-password") : $("#link-password");
  const password = field.value;
  if (!field.reportValidity()) return;
  if (settingPassword && password !== $("#set-password-confirmation").value) {
    message("#account-error", "The two passwords don’t match.");
    $("#set-password-confirmation").focus();
    return;
  }
  message("#account-error");
  const session = user;
  dialogBusy(accountDialog, true);
  try {
    const path = settingPassword ? "/users/google/password" : "/users/google/link";
    const profile = await api(path, { method: "POST", body: { credential, password } });
    if (session !== user) return;
    // Keep the same session identity while requests for tasks are in progress.
    Object.assign(user, profile);
    $("#account-google-status").textContent = settingPassword
      ? "Password set. You can now log in with your username or email and password."
      : "Google is linked to your account.";
    $("#link-password-field").hidden = true;
    $("#set-password-fields").hidden = true;
    $("#account-google-button").replaceChildren();
    field.value = "";
    $("#set-password-confirmation").value = "";
  } catch (error) {
    if (session === user) message("#account-error", error.message);
  } finally {
    dialogBusy(accountDialog, false);
  }
}

$("#logout").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    await api("/users/session", { method: "DELETE" });
    if (user) {
      selectedProject = "all";
      filter = defaultTaskFilter;
      writeView(true);
      showAuth();
    }
  } catch (error) {
    message("#workspace-error", error.message);
  } finally {
    button.disabled = false;
  }
});

$("#login-tab").addEventListener("click", () => showMode(false));
$("#register-tab").addEventListener("click", () => showMode(true));
$("#new-task").addEventListener("click", focusQuickAdd);
$("#quick-details").addEventListener("click", () => openTask());
$("#open-account").addEventListener("click", openAccount);
accountDialog.addEventListener("close", () => {
  if (user) googleRender++;
  $("#link-password").value = "";
  $("#set-password").value = "";
  $("#set-password-confirmation").value = "";
});
search.addEventListener("input", renderTasks);
filterButtons.forEach((button) => button.addEventListener("click", () => chooseFilter(button.dataset.filter)));
document.addEventListener("click", (event) => {
  document.querySelectorAll(".actions-menu[open]").forEach((menu) => {
    if (!menu.contains(event.target)) menu.open = false;
  });
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  const menu = event.target.closest(".actions-menu[open]");
  if (!menu) return;
  event.preventDefault();
  menu.open = false;
  menu.querySelector("summary").focus();
});
document.querySelectorAll("[data-close]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});
document.querySelectorAll("dialog").forEach((dialog) => {
  dialog.addEventListener("cancel", (event) => {
    if (dialog.dataset.busy === "true") event.preventDefault();
  });
});

if (!openResetLink()) {
  try {
    showWorkspace(await api("/users/session"));
  } catch (error) {
    showAuth(error.status === 401 ? "" : "Couldn’t check your session. Please try again.");
  }
}
