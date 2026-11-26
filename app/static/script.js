const fileInput = document.getElementById("fileInput");
const dropZone = document.getElementById("dropZone");
const fileTableBody = document.getElementById("fileTableBody");
const emptyState = document.getElementById("emptyState");
const fileCount = document.getElementById("fileCount");
const searchInput = document.getElementById("searchInput");
const uploadProgressWrap = document.getElementById("uploadProgressWrap");
const toastRegion = document.getElementById("toastRegion");
let searchTimer = null;

const icons = {
  pdf: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h5M8.5 14h7M8.5 17h5"/></svg>',
  txt: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h5M8.5 13h7M8.5 16h7M8.5 19h4"/></svg>',
  preview: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2.5 12s3.3-6 9.5-6 9.5 6 9.5 6-3.3 6-9.5 6-9.5-6-9.5-6Z"/><circle cx="12" cy="12" r="2.5"/></svg>',
  download: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m-4-4 4 4 4-4M5 17v4h14v-4"/></svg>',
  trash: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6m4-6v6M6 7l1 14h10l1-14M9 7V4h6v3"/></svg>',
};

function showToast(message, type = "success") {
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;
  toastRegion.appendChild(toast);
  window.setTimeout(() => toast.remove(), 3800);
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(undefined, {
    day: "numeric", month: "short", year: "numeric",
    hour: "numeric", minute: "2-digit"
  }).format(date);
}

function makeActionButton(label, icon, className, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `icon-button ${className || ""}`.trim();
  button.setAttribute("aria-label", label);
  button.title = label;
  button.innerHTML = icon;
  button.addEventListener("click", onClick);
  return button;
}

function renderFiles(files) {
  fileTableBody.replaceChildren();
  fileCount.textContent = String(files.length);

  if (files.length === 0) {
    emptyState.hidden = false;
    document.querySelector(".file-table").hidden = true;
    const hasSearch = Boolean(searchInput.value.trim());
    document.getElementById("emptyTitle").textContent = hasSearch ? "No matching documents" : "No documents yet";
    document.getElementById("emptyMessage").textContent = hasSearch
      ? "Try another filename or clear your search."
      : "Upload your first PDF or TXT document to get started.";
    document.getElementById("emptyUploadButton").hidden = hasSearch;
    return;
  }

  emptyState.hidden = true;
  document.querySelector(".file-table").hidden = false;

  for (const file of files) {
    const row = document.createElement("tr");

    const nameCell = document.createElement("td");
    const nameWrap = document.createElement("div");
    nameWrap.className = "file-name-cell";
    const extension = file.filename.toLowerCase().endsWith(".pdf") ? "pdf" : "txt";
    const fileIcon = document.createElement("span");
    fileIcon.className = `file-icon ${extension}`;
    fileIcon.innerHTML = icons[extension];
    const nameCopy = document.createElement("div");
    nameCopy.className = "file-name-copy";
    const name = document.createElement("strong");
    name.textContent = file.filename;
    name.title = file.filename;
    const type = document.createElement("span");
    type.textContent = `${extension.toUpperCase()} document`;
    nameCopy.append(name, type);
    nameWrap.append(fileIcon, nameCopy);
    nameCell.append(nameWrap);

    const sizeCell = document.createElement("td");
    sizeCell.textContent = formatBytes(file.size_bytes);

    const dateCell = document.createElement("td");
    dateCell.textContent = formatDate(file.uploaded_at);

    const storageCell = document.createElement("td");
    const chip = document.createElement("span");
    chip.className = `storage-chip ${file.storage === "Amazon S3" ? "s3" : ""}`;
    chip.textContent = file.storage;
    storageCell.append(chip);

    const actionCell = document.createElement("td");
    actionCell.className = "action-cell";
    const actions = document.createElement("div");
    actions.className = "action-group";
    actions.append(
      makeActionButton("Open preview", icons.preview, "", () => {
        window.open(`/api/files/${encodeURIComponent(file.id)}/view`, "_blank", "noopener,noreferrer");
      }),
      makeActionButton("Download file", icons.download, "", () => {
        window.location.href = `/api/files/${encodeURIComponent(file.id)}/download`;
      }),
      makeActionButton("Delete file", icons.trash, "delete", () => deleteFile(file.id, file.filename))
    );
    actionCell.append(actions);
    row.append(nameCell, sizeCell, dateCell, storageCell, actionCell);
    fileTableBody.append(row);
  }
}

async function loadFiles(search = "") {
  fileTableBody.innerHTML = '<tr><td colspan="5" class="loading-cell"><span class="spinner"></span> Loading your documents…</td></tr>';
  emptyState.hidden = true;
  try {
    const query = search ? `?search=${encodeURIComponent(search)}` : "";
    const response = await fetch(`/api/files${query}`);
    if (!response.ok) throw new Error("Could not load documents.");
    const payload = await response.json();
    renderFiles(payload.files || []);
  } catch (error) {
    fileTableBody.replaceChildren();
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 5;
    cell.className = "loading-cell";
    cell.textContent = error.message || "Could not connect to CloudDoc.";
    row.append(cell);
    fileTableBody.append(row);
    showToast(error.message || "Could not load documents.", "error");
  }
}

function uploadOneFile(file) {
  if (!file) return;
  const extension = file.name.split(".").pop().toLowerCase();
  if (!["pdf", "txt"].includes(extension)) {
    showToast("Only PDF and TXT files are supported.", "error");
    return;
  }
  if (file.size > 10 * 1024 * 1024) {
    showToast("The maximum file size is 10 MB.", "error");
    return;
  }

  uploadProgressWrap.hidden = false;
  document.getElementById("progressName").textContent = `Uploading ${file.name}`;
  document.getElementById("progressPercent").textContent = "0%";
  document.getElementById("progressFill").style.width = "0%";

  const formData = new FormData();
  formData.append("file", file);
  const request = new XMLHttpRequest();
  request.open("POST", "/api/files");
  request.upload.addEventListener("progress", (event) => {
    if (!event.lengthComputable) return;
    const percentage = Math.round((event.loaded / event.total) * 100);
    document.getElementById("progressPercent").textContent = `${percentage}%`;
    document.getElementById("progressFill").style.width = `${percentage}%`;
  });
  request.addEventListener("load", () => {
    uploadProgressWrap.hidden = true;
    if (request.status >= 200 && request.status < 300) {
      showToast("Document uploaded successfully.");
      searchInput.value = "";
      loadFiles();
    } else {
      let message = "Upload failed. Please try again.";
      try { message = JSON.parse(request.responseText).detail || message; } catch (_) { /* Keep fallback message. */ }
      showToast(message, "error");
    }
  });
  request.addEventListener("error", () => {
    uploadProgressWrap.hidden = true;
    showToast("Network error while uploading. Check that CloudDoc is running.", "error");
  });
  request.addEventListener("abort", () => {
    uploadProgressWrap.hidden = true;
    showToast("Upload cancelled.", "error");
  });
  request.send(formData);
}

async function deleteFile(fileId, filename) {
  const confirmed = window.confirm(`Delete “${filename}”? This cannot be undone.`);
  if (!confirmed) return;
  try {
    const response = await fetch(`/api/files/${encodeURIComponent(fileId)}`, { method: "DELETE" });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "Could not delete the file.");
    showToast("Document deleted.");
    loadFiles(searchInput.value.trim());
  } catch (error) {
    showToast(error.message || "Could not delete the file.", "error");
  }
}

function openFilePicker() { fileInput.click(); }

document.getElementById("topUploadButton").addEventListener("click", openFilePicker);
document.getElementById("browseButton").addEventListener("click", openFilePicker);
document.getElementById("emptyUploadButton").addEventListener("click", openFilePicker);
fileInput.addEventListener("change", () => {
  if (fileInput.files.length) uploadOneFile(fileInput.files[0]);
  fileInput.value = "";
});

["dragenter", "dragover"].forEach((eventName) => dropZone.addEventListener(eventName, (event) => {
  event.preventDefault();
  dropZone.classList.add("drag-over");
}));
["dragleave", "drop"].forEach((eventName) => dropZone.addEventListener(eventName, (event) => {
  event.preventDefault();
  dropZone.classList.remove("drag-over");
}));
dropZone.addEventListener("drop", (event) => {
  const files = event.dataTransfer?.files;
  if (files?.length) uploadOneFile(files[0]);
});

searchInput.addEventListener("input", () => {
  window.clearTimeout(searchTimer);
  searchTimer = window.setTimeout(() => loadFiles(searchInput.value.trim()), 250);
});

document.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    searchInput.focus();
  }
  if (event.key === "Escape" && document.activeElement === searchInput) {
    searchInput.value = "";
    loadFiles();
    searchInput.blur();
  }
});

async function checkHealth() {
  const connectionStatus = document.getElementById("connectionStatus");
  const storageMode = document.getElementById("storageMode");
  const storageHint = document.getElementById("storageHint");
  try {
    const response = await fetch("/api/health");
    if (!response.ok) throw new Error("API is unavailable");
    const health = await response.json();
    connectionStatus.textContent = "Connected";
    document.querySelector(".topbar-status .status-dot").classList.add("online");
    if (health.storage_backend === "s3") {
      storageMode.textContent = "Amazon S3";
      storageHint.textContent = "Documents are stored in your AWS S3 bucket.";
    } else {
      storageMode.textContent = "Local development";
      storageHint.textContent = "Switch to S3 mode to use AWS cloud storage.";
    }
    document.querySelector(".storage-mode .status-dot").classList.add("online");
  } catch (_) {
    connectionStatus.textContent = "Disconnected";
    storageMode.textContent = "Unavailable";
    storageHint.textContent = "Start the FastAPI server to connect.";
  }
}

checkHealth();
loadFiles();
