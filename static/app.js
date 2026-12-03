(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const statuses = [
    { id: "todo", label: "To do", tone: "todo" },
    { id: "in_progress", label: "In progress", tone: "progress" },
    { id: "review", label: "Review", tone: "review" },
    { id: "done", label: "Done", tone: "done" },
  ];
  const state = {
    user: null,
    member: null,
    workspace: null,
    projects: [],
    members: [],
    tasks: [],
    activity: [],
    invites: [],
    shareLinks: [],
    activeProjectId: null,
    view: "overview",
    search: "",
    assignee: "",
    priority: "",
    busy: false,
  };

  const escapeHtml = (value = "") => String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
  const initials = (value = "?") => String(value).trim().split(/\s+/).slice(0, 2).map((p) => p[0] || "").join("").toUpperCase() || "?";
  const formatDate = (value, options = { day: "numeric", month: "short" }) => {
    if (!value) return "No date";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "No date" : new Intl.DateTimeFormat(undefined, options).format(date);
  };
  const dateOnly = (value) => value ? String(value).slice(0, 10) : "";
  const isOverdue = (value, status) => Boolean(value && status !== "done" && dateOnly(value) < new Date().toISOString().slice(0, 10));
  const project = () => state.projects.find((item) => item.id === state.activeProjectId) || state.projects[0] || null;
  const isAdmin = () => state.member?.role === "admin";
  const canEditTask = (task) => isAdmin() || task.assignee_id === state.user?.id;
  const activeTasks = () => state.tasks.filter((task) => !project() || task.project_id === project().id);

  async function api(path, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    const response = await fetch(path, {
      method: options.method || "GET",
      headers,
      credentials: "same-origin",
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
    let data = {};
    try { data = await response.json(); } catch (_) { /* empty response */ }
    if (!response.ok) throw new Error(data.error || data.message || "Something went wrong. Please try again.");
    return data;
  }

  function toast(message, type = "success") {
    const item = document.createElement("div");
    item.className = "toast" + (type === "error" ? " error" : "");
    item.textContent = message;
    $("#toast-region").append(item);
    window.setTimeout(() => item.remove(), 3400);
  }

  function setMessage(selector, message, type = "error") {
    const node = $(selector);
    if (!node) return;
    node.textContent = message || "";
    node.classList.toggle("success", type === "success");
  }

  function showScreen(name) {
    $("#auth-screen").hidden = name !== "auth";
    $("#onboarding-screen").hidden = name !== "onboarding";
    $("#app-shell").hidden = name !== "app";
    $("#share-screen").hidden = name !== "share";
  }

  function setBusy(form, busy, label) {
    const button = $("button[type=submit]", form);
    if (!button) return;
    if (busy) {
      button.dataset.originalText = button.textContent;
      button.disabled = true;
      button.textContent = label || "Please wait…";
    } else {
      button.disabled = false;
      button.textContent = button.dataset.originalText || "Submit";
    }
  }

  function openDialog(id) {
    const dialog = document.getElementById(id);
    if (dialog?.showModal) dialog.showModal();
  }
  function closeDialog(id) {
    const dialog = document.getElementById(id);
    if (dialog?.open) dialog.close();
  }
  function copyText(text, label = "Copied to clipboard") {
    if (!text) return;
    const fallback = () => {
      const helper = document.createElement("textarea");
      helper.value = text;
      document.body.append(helper);
      helper.select();
      document.execCommand("copy");
      helper.remove();
      toast(label);
    };
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(text).then(() => toast(label)).catch(fallback);
    } else {
      fallback();
    }
  }

  function showAuthMode(mode) {
    const signup = mode === "signup";
    $("#login-form").hidden = signup;
    $("#signup-form").hidden = !signup;
    $("#auth-switch-copy").textContent = signup ? "Already have an account?" : "New to PyNexus?";
    $("#auth-switch").textContent = signup ? "Sign in" : "Create an account";
    $("#auth-heading").innerHTML = signup
      ? '<span class="eyebrow">YOUR TEAM STARTS HERE</span><h2>Claim your place.</h2><p class="muted">Create your PyNexus identity. No email verification step.</p>'
      : '<span class="eyebrow">GOOD TO SEE YOU AGAIN</span><h2>Welcome back.</h2><p class="muted">Sign in and get straight back to the work.</p>';
    setMessage("#auth-message", "");
  }

  async function handleAuthenticated() {
    const pendingInvite = localStorage.getItem("pynexus_pending_invite");
    try {
      let me = await api("/api/me");
      const profileName = me.user?.full_name || localStorage.getItem("pynexus_full_name") || "";
      const profileMatric = me.user?.matric_number || localStorage.getItem("pynexus_matric_number") || "";

      if (me.needs_workspace && pendingInvite && profileName && profileMatric) {
        await api("/api/invites/accept", {
          method: "POST",
          body: { invite_token: pendingInvite, full_name: profileName, matric_number: profileMatric }
        });
        localStorage.removeItem("pynexus_pending_invite");
        me = await api("/api/me");
      }

      if (me.needs_workspace) {
        state.user = me.user;
        $("#bootstrap-name").value = profileName;
        $("#bootstrap-matric").value = profileMatric;
        $("#invite-full-name").value = profileName;
        $("#invite-matric-number").value = profileMatric;
        const hasInvite = Boolean(localStorage.getItem("pynexus_pending_invite"));
        $("#bootstrap-form").hidden = hasInvite;
        $("#invite-accept-form").hidden = !hasInvite;
        $("#onboarding-title").textContent = hasInvite ? "Join your team." : "Set up your team.";
        $("#onboarding-copy").textContent = hasInvite
          ? "Your invitation is ready. Confirm your name and matric number to join SEN GROUP 06."
          : "You’re the first person here, so you’ll become the workspace administrator. Your matric number helps the team identify members.";
        showScreen("onboarding");
        return;
      }
      state.user = me.user;
      state.member = me.member;
      state.workspace = me.workspace;
      await loadWorkspace();
    } catch (error) {
      showScreen("auth");
      setMessage("#auth-message", error.message);
    }
  }


  async function loadWorkspace() {
    showScreen("app");
    const [projectsData, membersData, activityData] = await Promise.all([
      api("/api/projects"),
      api("/api/members"),
      api("/api/activity"),
    ]);
    state.projects = projectsData.projects || [];
    state.members = membersData.members || [];
    state.activity = activityData.activity || [];
    if (!state.activeProjectId || !state.projects.some((item) => item.id === state.activeProjectId)) {
      state.activeProjectId = state.projects.find((item) => !item.is_archived)?.id || state.projects[0]?.id || null;
    }
    await loadTasks();
    if (isAdmin()) {
      const [invitesData, shareData] = await Promise.all([
        api("/api/invites"),
        api("/api/share-links"),
      ]);
      state.invites = invitesData.invites || [];
      state.shareLinks = shareData.share_links || [];
    } else {
      state.invites = [];
      state.shareLinks = [];
    }
    updateIdentity();
    renderAll();
    navigate(state.view);
  }

  async function loadTasks() {
    const visibleProjects = state.projects.filter((item) => !item.is_archived);
    if (!visibleProjects.length) {
      state.tasks = [];
      return;
    }
    const results = await Promise.all(visibleProjects.map((item) =>
      api("/api/projects/" + encodeURIComponent(item.id) + "/tasks")
    ));
    state.tasks = results.flatMap((item) => item.tasks || []);
  }

  function updateIdentity() {
    const name = state.member?.full_name || state.user?.email || "Your account";
    $("#profile-name").textContent = name;
    $("#profile-role").textContent = state.member?.role || "Member";
    $("#profile-avatar").textContent = initials(name);
    $("#welcome-heading").textContent = "Good to have you back, " + (name.split(" ")[0] || "there") + ".";
    $("#today-date").textContent = new Intl.DateTimeFormat(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(new Date());
    $$(".admin-only").forEach((item) => { item.hidden = !isAdmin(); });
    const select = $("#project-select");
    select.innerHTML = state.projects.filter((p) => !p.is_archived).map((p) =>
      '<option value="' + escapeHtml(p.id) + '">' + escapeHtml(p.name) + '</option>'
    ).join("");
    if (state.activeProjectId) select.value = state.activeProjectId;
    $("#share-project-select").innerHTML = state.projects.filter((p) => !p.is_archived).map((p) =>
      '<option value="' + escapeHtml(p.id) + '">' + escapeHtml(p.name) + '</option>'
    ).join("");
    $("#task-assignee").innerHTML = '<option value="">Unassigned</option>' + state.members.map((m) =>
      '<option value="' + escapeHtml(m.user_id) + '">' + escapeHtml(m.full_name) + '</option>'
    ).join("");
    $("#assignee-filter").innerHTML = '<option value="">All assignees</option>' + state.members.map((m) =>
      '<option value="' + escapeHtml(m.user_id) + '">' + escapeHtml(m.full_name) + '</option>'
    ).join("");
  }

  function renderAll() {
    renderOverview();
    renderBoard();
    renderMembers();
    renderInvites();
    renderShareLinks();
  }

  function taskCountFor(projectId) {
    return state.tasks.filter((task) => task.project_id === projectId).length;
  }

  function renderOverview() {
    const tasks = state.tasks;
    const today = new Date().toISOString().slice(0, 10);
    $("#stat-total").textContent = tasks.length;
    $("#stat-progress").textContent = tasks.filter((task) => task.status === "in_progress").length;
    $("#stat-done").textContent = tasks.filter((task) => task.status === "done").length;
    $("#stat-overdue").textContent = tasks.filter((task) => task.due_date && task.due_date < today && task.status !== "done").length;

    $("#overview-projects").innerHTML = state.projects.length ? state.projects.map((item) => {
      const swatch = ["green", "blue", "amber", "violet"].includes(item.accent) ? item.accent : "green";
      const count = taskCountFor(item.id);
      return '<div class="project-row" data-project="' + escapeHtml(item.id) + '">' +
        '<span class="project-swatch swatch-' + swatch + '">' + escapeHtml(initials(item.name)) + '</span>' +
        '<span class="project-row-main"><strong class="project-row-title">' + escapeHtml(item.name) + '</strong><small class="project-row-desc">' + escapeHtml(item.description || "No description yet") + '</small></span>' +
        '<span class="project-row-count">' + count + ' tasks</span><span class="project-row-arrow">›</span></div>';
    }).join("") : emptyState("No projects yet", isAdmin() ? "Create a project to organise the team's work." : "Your admin has not created a project yet.");

    const memberById = new Map(state.members.map((m) => [m.user_id, m.full_name]));
    $("#activity-list").innerHTML = state.activity.length ? state.activity.slice(0, 8).map((item) => {
      const who = memberById.get(item.actor_id) || "A teammate";
      const detail = item.details || {};
      let verb = "updated the workspace";
      if (item.event_type === "task_created") verb = 'created "' + (detail.title || "a task") + '"';
      if (item.event_type === "task_updated") verb = 'updated "' + (detail.title || "a task") + '"';
      if (item.event_type === "project_created") verb = 'created the project "' + (detail.name || "a project") + '"';
      if (item.event_type === "project_updated") verb = "updated a project";
      if (item.event_type === "member_joined") verb = "joined the team";
      if (item.event_type === "share_link_created") verb = "created a project share link";
      if (item.event_type === "workspace_created") verb = "created the workspace";
      return '<div class="activity-row"><span class="activity-bullet">↗</span><div class="activity-copy"><strong>' + escapeHtml(who) + '</strong> ' + escapeHtml(verb) + '<small class="activity-time">' + escapeHtml(timeAgo(item.created_at)) + '</small></div></div>';
    }).join("") : emptyState("Nothing to report yet", "Your team's activity will appear here.");

    const upcoming = tasks.filter((task) => task.due_date && task.status !== "done").sort((a, b) => a.due_date.localeCompare(b.due_date)).slice(0, 3);
    $("#upcoming-list").innerHTML = upcoming.length ? upcoming.map((task) => {
      const date = new Date(task.due_date + "T12:00:00");
      const overdue = isOverdue(task.due_date, task.status);
      return '<div class="upcoming-item"><span class="date-tile"><strong>' + date.getDate() + '</strong><small>' + date.toLocaleDateString(undefined, { month: "short" }) + '</small></span><span class="upcoming-copy"><strong>' + escapeHtml(task.title) + '</strong><small>' + (overdue ? "Overdue · " : "") + escapeHtml(task.status.replace("_", " ")) + '</small></span></div>';
    }).join("") : emptyState("No upcoming deadlines", "Add due dates to keep important work visible.");
  }

  function timeAgo(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "Recently";
    const mins = Math.floor((Date.now() - date.getTime()) / 60000);
    if (mins < 1) return "Just now";
    if (mins < 60) return mins + "m ago";
    const hours = Math.floor(mins / 60);
    if (hours < 24) return hours + "h ago";
    const days = Math.floor(hours / 24);
    if (days < 7) return days + "d ago";
    return formatDate(value, { day: "numeric", month: "short" });
  }

  function emptyState(title, copy) {
    return '<div class="empty-state"><span class="empty-icon">✳</span><strong>' + escapeHtml(title) + '</strong>' + escapeHtml(copy) + '</div>';
  }

  function renderBoard() {
    const selectedProject = project();
    if (!selectedProject) {
      $("#kanban-board").innerHTML = emptyState("No project selected", isAdmin() ? "Create a project to start using your board." : "Ask your admin to create a project.");
      $("#board-count").textContent = "0 tasks";
      $("#board-project-description").textContent = "";
      return;
    }
    $("#board-project-description").textContent = selectedProject.description || "Your team board";
    const tasks = activeTasks().filter((task) => {
      const q = state.search.toLowerCase();
      const matchesSearch = !q || (task.title + " " + (task.description || "")).toLowerCase().includes(q);
      const matchesAssignee = !state.assignee || task.assignee_id === state.assignee;
      const matchesPriority = !state.priority || task.priority === state.priority;
      return matchesSearch && matchesAssignee && matchesPriority;
    });
    $("#board-count").textContent = tasks.length + (tasks.length === 1 ? " task" : " tasks");
    $("#kanban-board").innerHTML = statuses.map((column) => {
      const columnTasks = tasks.filter((task) => task.status === column.id);
      return '<section class="kanban-column column-' + column.tone + '" data-status="' + column.id + '">' +
        '<div class="column-heading"><span class="column-title"><span class="column-dot"></span>' + column.label + '</span>' +
        '<span class="column-count">' + columnTasks.length + '</span>' +
        (isAdmin() ? '<button class="column-add" data-add-status="' + column.id + '" title="Add task to ' + column.label + '">＋</button>' : '') + '</div>' +
        '<div class="task-list" data-drop-status="' + column.id + '">' +
        (columnTasks.length ? columnTasks.map(taskCard).join("") : '<div class="empty-column">Drop work here</div>') +
        '</div></section>';
    }).join("");
    $$(".task-card", $("#kanban-board")).forEach((card) => {
      card.draggable = canEditTask(state.tasks.find((task) => task.id === card.dataset.task));
      card.addEventListener("click", () => {
        const task = state.tasks.find((item) => item.id === card.dataset.task);
        if (task) openTaskDialog(task);
      });
      card.addEventListener("dragstart", (event) => {
        if (!card.draggable) { event.preventDefault(); return; }
        card.classList.add("dragging");
        event.dataTransfer.setData("text/plain", card.dataset.task);
        event.dataTransfer.effectAllowed = "move";
      });
      card.addEventListener("dragend", () => card.classList.remove("dragging"));
    });
    $$(".kanban-column").forEach((column) => {
      column.addEventListener("dragover", (event) => { event.preventDefault(); column.classList.add("drag-over"); });
      column.addEventListener("dragleave", () => column.classList.remove("drag-over"));
      column.addEventListener("drop", async (event) => {
        event.preventDefault();
        column.classList.remove("drag-over");
        const id = event.dataTransfer.getData("text/plain");
        const task = state.tasks.find((item) => item.id === id);
        const status = column.dataset.status;
        if (!task || task.status === status || !canEditTask(task)) return;
        try {
          await api("/api/tasks/" + id, { method: "PATCH", body: { status } });
          task.status = status;
          renderAll();
          toast("Task moved to " + statuses.find((item) => item.id === status).label + ".");
        } catch (error) { toast(error.message, "error"); }
      });
    });
  }

  function taskCard(task) {
    const assignee = state.members.find((member) => member.user_id === task.assignee_id);
    const overdue = isOverdue(task.due_date, task.status);
    const due = task.due_date ? formatDate(task.due_date + "T12:00:00") : "No due date";
    return '<article class="task-card" data-task="' + escapeHtml(task.id) + '">' +
      '<div class="task-card-top"><span class="priority-pill priority-' + escapeHtml(task.priority) + '">' + escapeHtml(task.priority) + '</span>' +
      (overdue ? '<span class="status-pill priority-urgent">Overdue</span>' : '') + '</div>' +
      '<h3>' + escapeHtml(task.title) + '</h3>' +
      (task.description ? '<p class="task-desc">' + escapeHtml(task.description) + '</p>' : '') +
      '<div class="task-card-foot"><span class="task-assignee">' +
      (assignee ? '<span class="assignee-avatar">' + escapeHtml(initials(assignee.full_name)) + '</span>' + escapeHtml(assignee.full_name.split(" ")[0]) : '<span class="assignee-avatar">—</span> Unassigned') +
      '</span><span class="task-due' + (overdue ? ' overdue' : '') + '">' + escapeHtml(due) + '</span></div></article>';
  }

  function renderMembers() {
    $("#member-count").textContent = state.members.length + (state.members.length === 1 ? " person" : " people");
    $("#members-list").innerHTML = state.members.length ? state.members.map((member) => {
      const isSelf = member.user_id === state.user.id;
      return '<div class="member-row"><span class="member-avatar">' + escapeHtml(initials(member.full_name)) + '</span>' +
        '<div class="member-main"><strong>' + escapeHtml(member.full_name) + (isSelf ? ' <span class="muted">(you)</span>' : '') + '</strong><small>' + escapeHtml(member.email) + ' · ' + escapeHtml(member.matric_number || "No matric number") + '</small></div>' +
        (isAdmin() ? '<div class="member-controls"><select data-member-role="' + escapeHtml(member.user_id) + '" aria-label="Role for ' + escapeHtml(member.full_name) + '"' + (isSelf ? ' disabled' : '') + '><option value="member"' + (member.role === "member" ? " selected" : "") + '>Member</option><option value="admin"' + (member.role === "admin" ? " selected" : "") + '>Admin</option></select>' +
          (!isSelf ? '<button class="danger-button" data-remove-member="' + escapeHtml(member.user_id) + '">Remove</button>' : '') + '</div>' :
          '<span class="role-chip">' + escapeHtml(member.role) + '</span>') +
        '</div>';
    }).join("") : emptyState("No team members", "Invite a teammate to start collaborating.");
    $$("[data-member-role]").forEach((select) => select.addEventListener("change", async () => {
      try {
        await api("/api/members/" + select.dataset.memberRole, { method: "PATCH", body: { role: select.value } });
        toast("Member role updated.");
        await loadWorkspace();
      } catch (error) { toast(error.message, "error"); }
    }));
    $$("[data-remove-member]").forEach((button) => button.addEventListener("click", async () => {
      if (!window.confirm("Remove this member from the workspace?")) return;
      try {
        await api("/api/members/" + button.dataset.removeMember, { method: "DELETE" });
        toast("Member removed.");
        await loadWorkspace();
      } catch (error) { toast(error.message, "error"); }
    }));
  }

  function renderInvites() {
    if (!isAdmin()) return;
    $("#invites-list").innerHTML = state.invites.length ? state.invites.map((invite) => {
      const status = invite.accepted_at ? "Accepted" : invite.revoked_at ? "Revoked" : new Date(invite.expires_at) < new Date() ? "Expired" : "Pending";
      return '<div class="invite-row"><span class="member-avatar">✉</span><div class="invite-main"><strong>' + escapeHtml(invite.email || "Open invitation") + '</strong><small>' + status + ' · Expires ' + escapeHtml(formatDate(invite.expires_at)) + '</small></div>' +
        (status === "Pending" ? '<button class="danger-button" data-revoke-invite="' + escapeHtml(invite.id) + '">Revoke</button>' : '<span class="link-state">' + status + '</span>') + '</div>';
    }).join("") : emptyState("No invitations yet", "Generate a one-time invite link for your teammates.");
    $$("[data-revoke-invite]").forEach((button) => button.addEventListener("click", async () => {
      try {
        await api("/api/invites/" + button.dataset.revokeInvite, { method: "DELETE" });
        toast("Invitation revoked.");
        await loadWorkspace();
      } catch (error) { toast(error.message, "error"); }
    }));
  }

  function renderShareLinks() {
    if (!isAdmin()) return;
    const names = new Map(state.projects.map((item) => [item.id, item.name]));
    $("#share-links-list").innerHTML = state.shareLinks.length ? state.shareLinks.map((link) => {
      const expired = link.revoked_at || (link.expires_at && new Date(link.expires_at) < new Date());
      return '<div class="share-link-row"><span class="project-swatch swatch-green">↗</span><div class="share-link-main"><strong>' + escapeHtml(names.get(link.project_id) || "Project") + '</strong><small>' + (link.revoked_at ? "Revoked" : link.expires_at ? "Expires " + escapeHtml(formatDate(link.expires_at)) : "No expiry") + ' · Created ' + escapeHtml(formatDate(link.created_at)) + '</small></div>' +
        '<span class="link-state' + (expired ? ' expired' : '') + '">' + (link.revoked_at ? "Revoked" : "Read only") + '</span>' +
        (!expired ? '<button class="danger-button" data-revoke-share="' + escapeHtml(link.id) + '">Revoke</button>' : '') + '</div>';
    }).join("") : emptyState("No shared links", "Create a read-only link when you need to share progress outside the workspace.");
    $$("[data-revoke-share]").forEach((button) => button.addEventListener("click", async () => {
      if (!window.confirm("Revoke this share link? Anyone using it will lose access.")) return;
      try {
        await api("/api/share-links/" + button.dataset.revokeShare, { method: "DELETE" });
        toast("Share link revoked.");
        await loadWorkspace();
      } catch (error) { toast(error.message, "error"); }
    }));
  }

  function navigate(view) {
    if (!["overview", "board", "members", "sharing"].includes(view)) view = "overview";
    if ((view === "members" || view === "sharing") && !isAdmin()) view = "overview";
    state.view = view;
    $$(".page-section").forEach((section) => { section.hidden = section.id !== view + "-view"; });
    $$(".nav-link").forEach((button) => button.classList.toggle("active", button.dataset.view === view));
    $("#breadcrumb-page").textContent = view === "sharing" ? "Shared links" : view[0].toUpperCase() + view.slice(1);
    $("#sidebar")?.classList.remove("mobile-open");
  }

  function openTaskDialog(task = null, status = "todo") {
    if (!isAdmin() && !task) return;
    const form = $("#task-form");
    form.reset();
    form.elements.task_id.value = task?.id || "";
    form.elements.title.value = task?.title || "";
    form.elements.description.value = task?.description || "";
    form.elements.status.value = task?.status || status;
    form.elements.priority.value = task?.priority || "medium";
    form.elements.assignee_id.value = task?.assignee_id || "";
    form.elements.due_date.value = dateOnly(task?.due_date);
    const memberEdit = Boolean(task && !isAdmin());
    const readOnly = Boolean(task && !canEditTask(task));
    $("#task-modal-title").textContent = task ? (readOnly ? "Task details" : "Edit task") : "Create a task";
    $("#task-modal-eyebrow").textContent = task ? "TASK DETAILS" : "NEW WORK ITEM";
    form.elements.title.disabled = memberEdit;
    form.elements.priority.disabled = memberEdit;
    form.elements.assignee_id.disabled = memberEdit;
    form.elements.due_date.disabled = memberEdit;
    form.elements.status.disabled = readOnly;
    form.elements.description.disabled = readOnly;
    $("button[type=submit]", form).hidden = readOnly;
    $("#task-form-message").textContent = readOnly ? "You can view this task, but only its assignee or a workspace admin can update it." : "";
    const deleteButton = $("#task-delete-button");
    if (deleteButton) deleteButton.remove();
    if (task && isAdmin()) {
      const button = document.createElement("button");
      button.type = "button";
      button.id = "task-delete-button";
      button.className = "danger-button";
      button.textContent = "Delete task";
      button.addEventListener("click", async () => {
        if (!window.confirm("Delete this task permanently?")) return;
        try {
          await api("/api/tasks/" + task.id, { method: "DELETE" });
          closeDialog("task-dialog");
          state.tasks = state.tasks.filter((item) => item.id !== task.id);
          renderAll();
          toast("Task deleted.");
        } catch (error) { setMessage("#task-form-message", error.message); }
      });
      $(".modal-actions", form).prepend(button);
    }
    openDialog("task-dialog");
  }

  async function saveTask(event) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(form, true, "Saving…");
    try {
      const taskId = form.elements.task_id.value;
      const payload = {
        title: form.elements.title.value.trim(),
        description: form.elements.description.value.trim(),
        status: form.elements.status.value,
        priority: form.elements.priority.value,
        assignee_id: form.elements.assignee_id.value || null,
        due_date: form.elements.due_date.value || null,
      };
      if (taskId) {
        if (!isAdmin()) {
          await api("/api/tasks/" + taskId, { method: "PATCH", body: { description: payload.description, status: payload.status } });
        } else {
          await api("/api/tasks/" + taskId, { method: "PATCH", body: payload });
        }
        toast("Task updated.");
      } else {
        await api("/api/projects/" + state.activeProjectId + "/tasks", { method: "POST", body: payload });
        toast("Task created.");
      }
      closeDialog("task-dialog");
      await loadWorkspace();
    } catch (error) {
      setMessage("#task-form-message", error.message);
    } finally { setBusy(form, false); }
  }

  function bindForms() {
    $("#auth-switch").addEventListener("click", () => showAuthMode($("#signup-form").hidden ? "signup" : "login"));
    $("#login-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      setBusy(form, true, "Signing in…");
      try {
        await api("/api/auth/login", { method: "POST", body: Object.fromEntries(new FormData(form)) });
        setMessage("#auth-message", "");
        await handleAuthenticated();
      } catch (error) { setMessage("#auth-message", error.message); }
      finally { setBusy(form, false); }
    });
    $("#signup-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const values = Object.fromEntries(new FormData(form));
      setBusy(form, true, "Creating account…");
      try {
        values.matric_number = String(values.matric_number || "").trim().toUpperCase();
        localStorage.setItem("pynexus_full_name", values.full_name);
        localStorage.setItem("pynexus_matric_number", values.matric_number);
        await api("/api/auth/signup", { method: "POST", body: values });
        setMessage("#auth-message", "");
        await handleAuthenticated();
      } catch (error) { setMessage("#auth-message", error.message); }
      finally { setBusy(form, false); }
    });
    $("#bootstrap-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const values = Object.fromEntries(new FormData(form));
      values.matric_number = String(values.matric_number || "").trim().toUpperCase();
      localStorage.setItem("pynexus_full_name", values.full_name);
      localStorage.setItem("pynexus_matric_number", values.matric_number);
      setBusy(form, true, "Creating workspace…");
      try {
        await api("/api/bootstrap", { method: "POST", body: values });
        toast("Your workspace is ready.");
        await handleAuthenticated();
      } catch (error) { setMessage("#bootstrap-message", error.message); }
      finally { setBusy(form, false); }
    });
    $("#invite-accept-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const fullName = form.elements.full_name.value.trim();
      const matricNumber = form.elements.matric_number.value.trim().toUpperCase();
      setBusy(form, true, "Joining workspace…");
      try {
        await api("/api/invites/accept", {
          method: "POST",
          body: {
            invite_token: localStorage.getItem("pynexus_pending_invite"),
            full_name: fullName,
            matric_number: matricNumber
          }
        });
        localStorage.removeItem("pynexus_pending_invite");
        localStorage.setItem("pynexus_full_name", fullName);
        localStorage.setItem("pynexus_matric_number", matricNumber);
        toast("You joined SEN GROUP 06.");
        await handleAuthenticated();
      } catch (error) { setMessage("#invite-accept-message", error.message); }
      finally { setBusy(form, false); }
    });
    $("#task-form").addEventListener("submit", saveTask);
    $("#project-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      setBusy(form, true, "Creating…");
      try {
        const values = Object.fromEntries(new FormData(form));
        await api("/api/projects", { method: "POST", body: values });
        closeDialog("project-dialog");
        form.reset();
        toast("Project created.");
        await loadWorkspace();
      } catch (error) { setMessage("#project-form-message", error.message); }
      finally { setBusy(form, false); }
    });
    $("#invite-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      setBusy(form, true, "Generating…");
      try {
        const values = Object.fromEntries(new FormData(form));
        const result = await api("/api/invites", { method: "POST", body: values });
        $("#invite-result").hidden = false;
        $("#invite-result").innerHTML = '<strong>Invitation ready · expires in 7 days</strong><a href="' + escapeHtml(result.invite_url) + '">' + escapeHtml(result.invite_url) + '</a><br><button class="link-copy-button" type="button" id="copy-invite">Copy invitation link</button>';
        $("#copy-invite").addEventListener("click", () => copyText(result.invite_url, "Invitation link copied"));
        toast("Invite link generated.");
        await loadWorkspace();
      } catch (error) { setMessage("#invite-form-message", error.message); }
      finally { setBusy(form, false); }
    });
    $("#share-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      setBusy(form, true, "Creating link…");
      try {
        const values = Object.fromEntries(new FormData(form));
        const result = await api("/api/share-links", { method: "POST", body: values });
        $("#share-result").hidden = false;
        $("#share-result").innerHTML = '<strong>' + (result.password_protected ? "Password-protected link created" : "Read-only link created") + '</strong><a href="' + escapeHtml(result.share_url) + '" target="_blank" rel="noopener">' + escapeHtml(result.share_url) + '</a><br><button class="link-copy-button" type="button" id="copy-share">Copy share link</button>';
        $("#copy-share").addEventListener("click", () => copyText(result.share_url, "Share link copied"));
        toast("Share link created.");
        await loadWorkspace();
      } catch (error) { setMessage("#share-form-message", error.message); }
      finally { setBusy(form, false); }
    });
    $("#share-password-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      setBusy(form, true, "Checking…");
      try {
        const result = await api("/api/share/" + encodeURIComponent(window.PYNEXUS.shareToken) + "/unlock", { method: "POST", body: { password: form.elements.password.value } });
        renderSharedProject(result);
      } catch (error) { setMessage("#share-password-message", error.message); }
      finally { setBusy(form, false); }
    });
  }

  function bindControls() {
    $$(".nav-link").forEach((button) => button.addEventListener("click", () => navigate(button.dataset.view)));
    $$("[data-close-dialog]").forEach((button) => button.addEventListener("click", () => closeDialog(button.dataset.closeDialog)));
    $$("[data-go-board]").forEach((button) => button.addEventListener("click", () => navigate("board")));
    $("#overview-new-project").addEventListener("click", () => openDialog("project-dialog"));
    $("#new-task-button").addEventListener("click", () => openTaskDialog());
    $("#top-new-task").addEventListener("click", () => { navigate("board"); openTaskDialog(); });
    $("#overview-new-project").addEventListener("click", () => $("#project-form").reset());
    $("#invite-member-button").addEventListener("click", () => {
      $("#invite-form").reset(); $("#invite-result").hidden = true; setMessage("#invite-form-message", "");
      openDialog("invite-dialog");
    });
    $("#share-project-button").addEventListener("click", openShareDialog);
    $("#new-share-button").addEventListener("click", openShareDialog);
    $("#project-select").addEventListener("change", async (event) => {
      state.activeProjectId = event.target.value;
      await loadTasks();
      renderAll();
    });
    $("#assignee-filter").addEventListener("change", (event) => { state.assignee = event.target.value; renderBoard(); });
    $("#priority-filter").addEventListener("change", (event) => { state.priority = event.target.value; renderBoard(); });
    $("#global-search").addEventListener("input", (event) => { state.search = event.target.value.trim(); renderBoard(); });
    $("#logout-button").addEventListener("click", async () => {
      try { await api("/api/auth/logout", { method: "POST" }); } catch (_) {}
      state.user = null; state.member = null; state.projects = []; state.tasks = [];
      showScreen("auth"); showAuthMode("login"); toast("You have signed out.");
    });
    $("#mobile-menu").addEventListener("click", () => $(".sidebar").classList.toggle("mobile-open"));
    $("#kanban-board").addEventListener("click", (event) => {
      const add = event.target.closest("[data-add-status]");
      if (add) openTaskDialog(null, add.dataset.addStatus);
      const projectRow = event.target.closest("[data-project]");
      if (projectRow) {
        state.activeProjectId = projectRow.dataset.project;
        navigate("board");
        $("#project-select").value = state.activeProjectId;
        loadTasks().then(renderAll);
      }
    });
    $("#overview-projects").addEventListener("click", (event) => {
      const row = event.target.closest("[data-project]");
      if (!row) return;
      state.activeProjectId = row.dataset.project;
      navigate("board");
      $("#project-select").value = state.activeProjectId;
      loadTasks().then(renderAll);
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") $(".sidebar")?.classList.remove("mobile-open");
      const tag = document.activeElement?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key.toLowerCase() === "n" && isAdmin() && !$("#app-shell").hidden) { event.preventDefault(); openTaskDialog(); }
      if (event.key === "/" && !$("#app-shell").hidden) { event.preventDefault(); $("#global-search").focus(); }
    });
  }

  function openShareDialog() {
    $("#share-form").reset();
    $("#share-result").hidden = true;
    setMessage("#share-form-message", "");
    $("#share-project-select").value = state.activeProjectId || "";
    openDialog("share-dialog");
  }

  function renderSharedProject(data) {
    $("#share-password-panel").hidden = true;
    $("#share-error").hidden = true;
    $("#share-board-view").hidden = false;
    $("#shared-project-name").textContent = data.project?.name || "Shared project";
    $("#shared-project-description").textContent = data.project?.description || "A read-only view of this project.";
    const tasks = data.tasks || [];
    $("#shared-kanban").innerHTML = statuses.map((column) => {
      const items = tasks.filter((task) => task.status === column.id);
      return '<section class="kanban-column column-' + column.tone + '"><div class="column-heading"><span class="column-title"><span class="column-dot"></span>' + column.label + '</span><span class="column-count">' + items.length + '</span></div><div class="task-list">' +
        (items.length ? items.map((task) =>
          '<article class="task-card"><div class="task-card-top"><span class="priority-pill priority-' + escapeHtml(task.priority) + '">' + escapeHtml(task.priority) + '</span></div><h3>' + escapeHtml(task.title) + '</h3>' +
          (task.description ? '<p class="task-desc">' + escapeHtml(task.description) + '</p>' : '') +
          '<div class="task-card-foot"><span class="task-assignee">' + escapeHtml(task.assignee_name || "Unassigned") + '</span><span class="task-due">' + escapeHtml(task.due_date ? formatDate(task.due_date + "T12:00:00") : "No due date") + '</span></div></article>'
        ).join("") : '<div class="empty-column">Nothing here yet</div>') +
        '</div></section>';
    }).join("");
  }

  async function loadSharePage() {
    showScreen("share");
    try {
      const result = await api("/api/share/" + encodeURIComponent(window.PYNEXUS.shareToken));
      if (result.password_required) {
        $("#share-password-panel").hidden = false;
        $("#share-board-view").hidden = true;
      } else {
        renderSharedProject(result);
      }
    } catch (error) {
      $("#share-password-panel").hidden = true;
      $("#share-board-view").hidden = true;
      $("#share-error").hidden = false;
      $("#share-error-message").textContent = error.message;
    }
  }

  async function init() {
    bindForms();
    bindControls();
    if (window.PYNEXUS.inviteToken) localStorage.setItem("pynexus_pending_invite", window.PYNEXUS.inviteToken);
    if (window.PYNEXUS.shareToken) {
      await loadSharePage();
      return;
    }
    showAuthMode("login");
    try {
      await handleAuthenticated();
    } catch (error) {
      showScreen("auth");
      setMessage("#auth-message", error.message);
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
