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
const allTasks = $("#all-tasks");
const taskProject = $("#task-project");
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
  filterButtons.forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.filter === next)));
  renderTasks();
}

function showWorkspace(profile) {
  googleRender++;
  user = profile;
  tasks = [];
  projects = [];
  selectedProject = "all";
  listStatus = "loading";
  $("#profile-name").textContent = profile.name;
  $("#profile-initials").textContent = profile.name.trim().split(/\s+/).slice(0, 2)
    .map((part) => Array.from(part)[0]).join("").toUpperCase() || "?";
  $("#greeting").textContent = `Hi, ${profile.name}. Here’s what’s on your list.`;
  search.value = "";
  message("#workspace-error");
  chooseFilter(defaultTaskFilter);
  authView.hidden = true;
  $("#boot-message").hidden = true;
  workspace.hidden = false;
  loadWorkspace();
}

async function loadWorkspace() {
  const session = user;
  listStatus = "loading";
  message("#workspace-error");
  renderTasks();
  renderProjects();
  try {
    const [taskResult, projectResult] = await Promise.all([
      api("/tasks/all", { sessionRequired: true }),
      api("/projects", { sessionRequired: true }),
    ]);
    if (session !== user) return;
    tasks = taskResult;
    projects = projectResult;
    listStatus = "ready";
  } catch (error) {
    if (session !== user) return;
    listStatus = "error";
    message("#workspace-error", error.message);
  }
  renderTasks();
  renderProjects();
}

function visibleTasks(scopedTasks) {
  const query = search.value.trim().toLocaleLowerCase();
  return scopedTasks.filter((task) => {
    if (filter === "open" && task.is_completed) return false;
    if (filter === "completed" && !task.is_completed) return false;
    return task.title.toLocaleLowerCase().includes(query);
  });
}

function projectOptions() {
  return [...projects]
    .sort((first, second) => first.name.localeCompare(second.name))
    .map((project) => new Option(project.name, String(project.id)));
}

function renderProjects() {
  projectFilter.replaceChildren(
    new Option("All tasks", "all"),
    new Option("Unassigned", "unassigned"),
    ...projectOptions(),
  );
  projectFilter.value = selectedProject;
  const ready = listStatus === "ready";
  allTasks.disabled = !ready;
  allTasks.setAttribute("aria-pressed", String(selectedProject === "all"));
  projectFilter.disabled = !ready;
  $("#new-project").disabled = !ready;
  const selected = ready && projects.some((project) => String(project.id) === selectedProject);
  $("#rename-project").hidden = !selected;
  $("#delete-project").hidden = !selected;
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
  $("#new-task").disabled = !ready;

  const shown = ready ? visibleTasks(scoped) : [];
  $("#list-state").hidden = shown.length > 0;
  $("#retry-tasks").hidden = listStatus !== "error";
  if (listStatus === "loading") {
    $("#list-heading").textContent = "Loading your tasks…";
    $("#list-detail").textContent = "";
  } else if (listStatus === "error") {
    $("#list-heading").textContent = "Couldn’t load your tasks";
    $("#list-detail").textContent = "Try loading your list again.";
  } else {
    const filtered = scoped.length > 0;
    $("#list-heading").textContent = filtered ? "No matching tasks" : "Your list is clear";
    $("#list-detail").textContent = filtered ? "Try another search or filter." : "Add a task to this view to get started.";
  }

  const focused = document.activeElement?.closest(".task-row");
  const focusedButton = document.activeElement?.classList[0];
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
    row.querySelector(".task-badge").textContent = task.is_completed ? "Completed" : "Open";
    const check = row.querySelector(".task-check");
    check.setAttribute("aria-label", `Completed: ${task.title}`);
    check.setAttribute("aria-pressed", String(task.is_completed));
    row.querySelector(".edit-task").setAttribute("aria-label", `Edit ${task.title}`);
    row.querySelector(".delete-task").setAttribute("aria-label", `Delete ${task.title}`);
    if (pendingTasks.has(task.id)) {
      row.querySelectorAll("button").forEach((button) => button.setAttribute("aria-disabled", "true"));
    }
    return row;
  });
  taskList.replaceChildren(...rows);
  if (focused) {
    const row = rows.find((element) => element.dataset.taskId === focused.dataset.taskId);
    const control = row?.querySelector(`.${focusedButton}`) || $(`[data-filter="${filter}"]`);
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
  }
  taskProject.replaceChildren(new Option("Unassigned", ""), ...projectOptions());
  const projectId = task ? task.project_id : selectedProject;
  taskProject.value = projects.some((project) => String(project.id) === String(projectId)) ? String(projectId) : "";
  taskDialog.showModal();
}

function replaceTask(updated) {
  tasks = tasks.map((task) => task.id === updated.id ? updated : task);
}

async function toggleTask(task) {
  const session = user;
  pendingTasks.add(task.id);
  renderTasks();
  message("#workspace-error");
  try {
    const updated = await api(`/tasks/${task.id}`, {
      method: "PATCH", body: { is_completed: !task.is_completed }, sessionRequired: true,
    });
    if (session === user) replaceTask(updated);
  } catch (error) {
    if (session === user) message("#workspace-error", error.message);
  } finally {
    if (session === user) {
      pendingTasks.delete(task.id);
      renderTasks();
    }
  }
}

taskList.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  const id = Number(button.closest(".task-row").dataset.taskId);
  const task = tasks.find((entry) => entry.id === id);
  if (!task || pendingTasks.has(id)) return;
  if (button.matches(".task-check")) return toggleTask(task);
  if (button.matches(".edit-task")) return openTask(task);
  activeTask = task;
  $("#delete-description").textContent = `“${task.title}” will be permanently removed from your list.`;
  message("#delete-error");
  deleteDialog.showModal();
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
    else tasks = [task, ...tasks];
    taskDialog.close();
    renderTasks();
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
    renderTasks();
  } catch (error) {
    if (session === user) message("#delete-error", error.message);
  } finally {
    dialogBusy(deleteDialog, false);
  }
});

function selectProject(project) {
  selectedProject = project;
  renderProjects();
  renderTasks();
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
allTasks.addEventListener("click", () => selectProject("all"));
$("#new-project").addEventListener("click", () => openProject());
$("#rename-project").addEventListener("click", () => {
  const project = projects.find((entry) => String(entry.id) === selectedProject);
  if (project) openProject(project);
});
$("#delete-project").addEventListener("click", () => {
  activeProject = projects.find((entry) => String(entry.id) === selectedProject);
  if (!activeProject) return;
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
    projectFilter.focus();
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
    if (user) showAuth();
  } catch (error) {
    message("#workspace-error", error.message);
  } finally {
    button.disabled = false;
  }
});

$("#login-tab").addEventListener("click", () => showMode(false));
$("#register-tab").addEventListener("click", () => showMode(true));
$("#new-task").addEventListener("click", () => openTask());
$("#retry-tasks").addEventListener("click", loadWorkspace);
$("#open-account").addEventListener("click", openAccount);
accountDialog.addEventListener("close", () => {
  if (user) googleRender++;
  $("#link-password").value = "";
  $("#set-password").value = "";
  $("#set-password-confirmation").value = "";
});
search.addEventListener("input", renderTasks);
filterButtons.forEach((button) => button.addEventListener("click", () => chooseFilter(button.dataset.filter)));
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
