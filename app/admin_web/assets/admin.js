"use strict";

const element = (id) => document.getElementById(id);
const search = element("search");
const statusFilter = element("status");
const rows = element("interview-rows");
const results = element("results");
const notice = element("notice");
const noticeAction = element("notice-action");
const refresh = element("refresh");
const previous = element("previous");
const next = element("next");
const details = element("interview-details");

const statuses = { pending: "Pending", in_progress: "In progress", completed: "Completed" };
const number = new Intl.NumberFormat();
const tableDate = new Intl.DateTimeFormat(undefined, {
    month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit",
});
const fullDate = new Intl.DateTimeFormat(undefined, {
    month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit",
    second: "2-digit", timeZoneName: "short",
});

let page = 1;
let pageCount = 1;
let searchTimer;
let activeRequest;

function create(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
}

function formatDate(formatter, value) {
    return value ? formatter.format(new Date(value)) : "—";
}

function statusBadge(status) {
    return create("span", statuses[status], `status-badge status-${status}`);
}

function initials(name) {
    return name.trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0]).join("").toUpperCase();
}

function showNotice(title, description = "", actionLabel = "", action = null) {
    notice.hidden = !title;
    element("notice-title").textContent = title;
    element("notice-description").textContent = description;
    element("notice-description").hidden = !description;
    noticeAction.textContent = actionLabel;
    noticeAction.hidden = !actionLabel;
    noticeAction.onclick = action;
}

function clearFilters() {
    search.value = "";
    statusFilter.value = "";
    setPage(1);
}

function openDetails(interview) {
    const candidate = create("div", undefined, "detail-candidate");
    candidate.append(create("h3", interview.name), statusBadge(interview.status), create("p", interview.email));

    const fields = create("dl", undefined, "detail-fields");
    const resume = interview.resume;
    const resumeLabel = `${resume.filename || "Unnamed PDF"} · ${number.format(resume.size)} bytes`;
    const dateFields = [
        ["Created", interview.created_at], ["Session expires", interview.session_expires_at],
        ["Started", interview.started_at], ["Ends", interview.ends_at], ["Completed", interview.completed_at],
    ];
    const values = [
        ["Interview ID", interview.interview_id], ["Duration", `${interview.duration} min`], ["Resume", resumeLabel],
        ...dateFields.map(([label, date]) => [label, formatDate(fullDate, date)]),
    ];
    for (const [label, value] of values) {
        const field = create("div");
        field.append(create("dt", label), create("dd", value));
        fields.append(field);
    }
    element("detail-content").replaceChildren(candidate, fields);
    details.showModal();
}

function interviewRow(interview) {
    const row = create("tr");
    const candidateCell = create("td");
    const candidate = create("div", undefined, "candidate");
    const avatar = create("span", initials(interview.name), "candidate-avatar");
    avatar.setAttribute("aria-hidden", "true");
    const candidateInfo = create("div");
    candidateInfo.append(
        create("span", interview.name, "candidate-name"),
        create("span", interview.email, "candidate-email"),
    );
    candidate.append(avatar, candidateInfo);
    candidateCell.append(candidate);

    const statusCell = create("td");
    statusCell.append(statusBadge(interview.status));
    const actionCell = create("td");
    const button = create("button", "View", "button row-action");
    button.type = "button";
    button.setAttribute("aria-label", `View interview for ${interview.name}`);
    button.addEventListener("click", () => openDetails(interview));
    actionCell.append(button);
    row.append(candidateCell, statusCell, create("td", `${interview.duration} min`),
        create("td", formatDate(tableDate, interview.created_at)), actionCell);
    return row;
}

function updatePagination(total, size) {
    pageCount = Math.max(1, Math.ceil(total / size));
    const count = element("result-count");
    if (total) {
        const first = number.format((page - 1) * size + 1);
        const last = number.format(Math.min(page * size, total));
        count.textContent = `${first}–${last} of ${number.format(total)}`;
    } else {
        count.textContent = "0 interviews";
    }
    element("page-number").textContent = `Page ${number.format(page)} of ${number.format(pageCount)}`;
    previous.disabled = page <= 1;
    next.disabled = page >= pageCount;
}

function renderPage(data) {
    for (const [key, count] of Object.entries(data.counts)) {
        element(`count-${key}`).textContent = number.format(count);
    }
    rows.replaceChildren(...data.items.map(interviewRow));
    updatePagination(data.matched, data.page_size);

    if (data.items.length) {
        showNotice("");
    } else if (search.value.trim() || statusFilter.value) {
        showNotice("No matching interviews", "Try a different search or status.", "Clear filters", clearFilters);
    } else {
        showNotice("No interviews yet", "Interviews will appear here after a candidate completes setup.");
    }
}

async function loadInterviews() {
    activeRequest?.abort();
    const request = new AbortController();
    activeRequest = request;
    results.setAttribute("aria-busy", "true");
    refresh.disabled = true;
    previous.disabled = true;
    next.disabled = true;

    const query = new URLSearchParams({ page: String(page) });
    if (search.value.trim()) query.set("search", search.value.trim());
    if (statusFilter.value) query.set("status", statusFilter.value);

    try {
        const response = await fetch(`api/interviews?${query}`, { signal: request.signal });
        if (response.status === 401) {
            window.location.replace("login");
            return;
        }
        if (!response.ok) throw new Error(`Interview request failed (${response.status})`);
        const data = await response.json();
        if (request.signal.aborted) return;

        const lastPage = Math.max(1, Math.ceil(data.matched / data.page_size));
        if (page > lastPage) {
            setPage(lastPage);
            return;
        }
        renderPage(data);
    } catch {
        if (request.signal.aborted) return;
        rows.replaceChildren();
        element("result-count").textContent = "—";
        showNotice("Could not load interviews", "Check your connection and try again.", "Try again", loadInterviews);
    } finally {
        if (activeRequest === request && !request.signal.aborted) {
            results.setAttribute("aria-busy", "false");
            refresh.disabled = false;
        }
    }
}

function setPage(nextPage) {
    clearTimeout(searchTimer);
    page = nextPage;
    void loadInterviews();
}

function updateNavigation() {
    const section = window.location.hash === "#interviews" ? "#interviews" : "#overview";
    document.querySelectorAll(".navigation a").forEach((link) => {
        if (link.hash === section) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
    });
    element("breadcrumb").textContent = section === "#interviews" ? "Interviews" : "Overview";
}

search.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => setPage(1), 230);
});
statusFilter.addEventListener("change", () => setPage(1));
refresh.addEventListener("click", () => setPage(page));
previous.addEventListener("click", () => setPage(page - 1));
next.addEventListener("click", () => setPage(page + 1));
window.addEventListener("hashchange", updateNavigation);
window.addEventListener("pageshow", (event) => {
    if (event.persisted) window.location.reload();
});
updateNavigation();
void loadInterviews();
