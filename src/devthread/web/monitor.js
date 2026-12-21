"use strict";

// Characters come from the SpecThread sprite sheet, recoloured for DevThread.
const cell = 192;
const colors = ["#ff9466", "#74d8cf", "#f6d365", "#a8e07f", "#9db8ff", "#f2a7c3", "#d8c3a5", "#c3d3cb"];
const sheet = new Image();
sheet.src = "/office-characters.webp";
// Desk centres and floor lines, as fractions of the room.
const desks = [[.2, .369], [.381, .369], [.562, .369], [.743, .369], [.2, .753], [.381, .753], [.562, .753], [.743, .753]];
const phaseTone = { 작업: "busy", 검사: "check", "답변 필요": "ask", 대기: "idle", 멈춤: "stop" };
const keyOf = (session) => `${session.agent}:${session.session}`;
const looks = new Map();
const seats = new Map();
let view;
let selected; // undefined: open the latest session; null: the reader closed it
let page = "now";

function lookOf(session) {
  const key = keyOf(session);
  if (!looks.has(key)) {
    // Prefer a character nobody in the room is using yet.
    const used = [...seats.keys()].map((other) => looks.get(other)?.character);
    const start = [...key].reduce((sum, char) => (sum * 31 + char.charCodeAt(0)) >>> 0, 7) % 8;
    const free = [...Array(8).keys()].map((step) => (start + step) % 8).find((index) => !used.includes(index)) ?? start;
    looks.set(key, { character: free, color: colors[free] });
  }
  return looks.get(key);
}

const ordered = () => view.sessions.slice().sort((a, b) => b.last_log_write.localeCompare(a.last_log_write));
const listed = () => ordered().filter((session) => isOpen(session) === (page === "now"));
const openKey = () => selected === undefined ? listed().map(keyOf)[0] : selected;
const workOf = (session) => view.recorded_work.find((work) => work.id === session.work_id);
const titleOf = (session) => workOf(session)?.title || agentName(session);

function select(session) {
  selected = openKey() === keyOf(session) ? null : keyOf(session);
  render();
  if (selected) [...document.querySelectorAll(".session")].find((item) => item.dataset.key === selected)
    ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function seat(sessions) {
  const present = new Set(sessions.map(keyOf));
  for (const key of seats.keys()) if (!present.has(key)) seats.delete(key);
  for (const session of sessions) {
    if (seats.has(keyOf(session))) continue;
    const taken = new Set(seats.values());
    const free = desks.findIndex((_, index) => !taken.has(index));
    if (free === -1) break;
    lookOf(session);
    seats.set(keyOf(session), free);
  }
  return sessions.filter((session) => seats.has(keyOf(session)));
}

function drawOffice(seated) {
  const canvas = byId("office");
  const ctx = canvas.getContext("2d");
  const size = canvas.width * .171;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.imageSmoothingQuality = "high";
  const spot = (session) => {
    const [x, y] = desks[seats.get(keyOf(session))];
    return [x * canvas.width, y * canvas.height];
  };
  // Sessions working on the same record are tied together along the floor.
  const ties = Map.groupBy(seated.filter((session) => session.work_id), (session) => session.work_id);
  ctx.strokeStyle = "#7ee2b0";
  ctx.lineWidth = 5;
  ctx.lineCap = "round";
  for (const tied of ties.values()) {
    for (let index = 1; index < tied.length; index++) {
      const [[x1, y1], [x2, y2]] = [spot(tied[index - 1]), spot(tied[index])];
      ctx.beginPath();
      ctx.moveTo(x1, y1 - 6);
      ctx.bezierCurveTo(x1 + (x2 - x1) * .3, y1 + 42, x1 + (x2 - x1) * .7, y2 + 42, x2, y2 - 6);
      ctx.stroke();
    }
  }
  if (!sheet.complete || !sheet.naturalWidth) return;
  for (const session of seated) {
    const [x, y] = spot(session);
    const { character } = lookOf(session);
    ctx.drawImage(sheet, character % 4 * cell, Math.floor(character / 4) * cell, cell, cell, x - size / 2, y - size, size, size);
  }
}

function face(session) {
  const canvas = node("canvas");
  canvas.width = canvas.height = 88;
  canvas.setAttribute("aria-hidden", "true");
  const { character } = lookOf(session);
  if (sheet.naturalWidth) {
    canvas.getContext("2d").drawImage(sheet, character % 4 * cell + 16, Math.floor(character / 4) * cell + 8, 84, 84, 0, 0, 88, 88);
  }
  return canvas;
}

function stepItem(step) {
  const item = node("li", undefined, step.state);
  const text = node("span", stepLabel(step));
  if (step.count > 1) text.append(" ", node("small", `${step.count}번`));
  if (step.state === "failed") text.append(" ", node("small", "실패", "failed"));
  if (step.state === "running") text.append(" ", node("small", "진행 중"));
  // The agent's own description leads; the command itself stays visible beneath it.
  if (step.note && step.target) text.append(node("code", [step.target, ...step.files].join(" ")));
  item.append(text, node("time", step.at ? agoLabel(step.at) : ""));
  return item;
}

// One line per session; only the opened one lists its steps.
function sessionRow(session) {
  const key = keyOf(session);
  const phase = phaseOf(session);
  const opened = openKey() === key;
  const work = workOf(session);
  const row = node("article", undefined, `session ${session.mode}${opened ? " opened" : ""}`);
  row.dataset.key = key;
  row.style.setProperty("--color", lookOf(session).color);
  const head = node("button", undefined, "session-head");
  head.type = "button";
  head.setAttribute("aria-expanded", String(opened));
  const last = session.steps?.at(-1);
  // A finished turn is better described by what it did last than by the fact that it ended.
  const title = session.activity === "completed" && last ? stepLabel(last)
    : !last && !isOpen(session) ? "파일이나 명령 기록이 없는 세션"
    : session.activity === "unknown" && !last ? "아직 요청이 없습니다" : doing(session).title;
  head.append(face(session), node("strong", title), group("line", node("span", agentName(session)),
    isOpen(session) ? node("span", phase, `tag ${phaseTone[phase]}`) : null,
    node("span", agoLabel(session.last_log_write)), node("span", work ? work.title : modes[session.mode])));
  head.addEventListener("click", () => select(session));
  row.append(head);
  if (!opened) return row;

  const body = group("session-body");
  if (session.plan) body.append(group("plan", node("span", "계획"), node("p", session.plan)));
  if (work) body.append(threadLine(work));
  const steps = (session.steps || []).slice().reverse();
  const list = node("ol", undefined, "steps");
  list.append(...steps.slice(0, 5).map(stepItem));
  body.append(steps.length ? list : node("p", "로그에 파일이나 명령 기록이 없습니다", "muted"));
  if (steps.length > 5) {
    const more = node("details");
    more.dataset.key = `${key}:steps`;
    const rest = node("ol", undefined, "steps");
    rest.append(...steps.slice(5).map(stepItem));
    more.append(node("summary", `이전 활동 ${steps.length - 5}개`), rest);
    body.append(more);
  }
  if (session.edited_files?.length) {
    const more = node("details");
    more.dataset.key = `${key}:files`;
    const files = node("ul", undefined, "files");
    files.append(...session.edited_files.map((file) => {
      const item = node("li");
      item.append(node("code", file.path), node("small", `${file.edits}번`));
      return item;
    }));
    more.append(node("summary", `고친 파일 ${session.edited_count}개`), files);
    body.append(more);
  }
  if (work) {
    const more = node("details");
    more.dataset.key = `${key}:work`;
    more.append(node("summary", "작업 요구사항"), requirementList(work));
    body.append(more);
  }
  body.append(node("p", `${modes[session.mode]} · ${tokenLabel(session)}`, "muted"));
  row.append(body);
  return row;
}

function workRow(work) {
  const item = node("details", undefined, "work");
  item.dataset.key = work.id;
  const head = node("summary");
  head.append(node("strong", work.title), node("span", `${states[work.status]} · ${work.owner || "맡은 사람 없음"}`, "muted"));
  item.append(head, threadLine(work), requirementList(work));
  const followups = view.recorded_work.filter(other => Object.values(other.relations || {}).some(ids => ids.includes(work.id)));
  if (followups.length) item.append(node("p", "후속·관련 작업: " + followups.map(other => other.title).join(", "), "muted"));
  return item;
}

function lane(title, caption, rows) {
  if (!rows.length) return null;
  const section = node("section", undefined, "lane");
  const heading = node("h2", title);
  heading.append(node("span", caption || `${rows.length}개`, "muted"));
  section.append(heading, group("stack", ...rows));
  return section;
}

const changeNames = { M: "수정", A: "추가", D: "삭제", R: "이동", C: "복사", U: "충돌", "?": "새 파일" };
function renderChanges(rows) {
  const target = byId("changes");
  target.hidden = !rows?.length;
  if (target.hidden) return;
  const items = [];
  for (let index = 0; index < rows.length; index++) {
    const code = rows[index].slice(0, 2);
    const item = node("li");
    item.append(node("span", changeNames[code.trim()[0]] || code, "tag"), node("code", rows[index].slice(3)));
    items.push(item);
    if (/[RC]/.test(code)) index++; // -z lists the previous path separately.
  }
  target.querySelector("summary").textContent = `아직 커밋하지 않은 파일 ${items.length}개`;
  target.querySelector("ul").replaceChildren(...items);
}

function dayLabel(value) {
  const day = new Date(value);
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(day).setHours(0, 0, 0, 0)) / 86400000);
  return days < 1 ? "오늘" : days === 1 ? "어제" : day.toLocaleDateString("ko", { month: "long", day: "numeric", weekday: "short" });
}

function renderHistory(sessions) {
  const days = Map.groupBy(sessions, (session) => dayLabel(session.last_log_write));
  const past = view.recorded_work.filter(work => ["completed", "cancelled"].includes(work.status));
  const sessionLanes = sessions.length ? [...days].map(([day, rows]) => lane(day, "", rows.map(sessionRow)))
    : [node("p", "끝난 세션이 없습니다.", "muted")];
  refill(byId("history"), [...sessionLanes, lane("완료·취소 작업", `${past.length}개`, past.map(workRow))].filter(Boolean));
}

function render() {
  const sessions = listed();
  for (const button of document.querySelectorAll(".pages button")) {
    if (button.dataset.page === page) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  byId("now").hidden = page !== "now";
  byId("history").hidden = page !== "history";
  byId("place").replaceChildren(node("strong", view.project_name), ` · 작업 ${view.shared ? (view.storage === "team" ? "Team 공유" : "Git 공유") : "로컬 저장"}`);
  if (page === "history") {
    renderHistory(sessions);
    return;
  }
  const seated = seat(sessions);
  byId("quiet").hidden = seated.length > 0;
  drawOffice(seated);
  refill(byId("names"), seated.map((session) => {
    const [x, y] = desks[seats.get(keyOf(session))];
    const tag = node("button", undefined, session.mode);
    tag.type = "button";
    tag.dataset.key = keyOf(session);
    tag.setAttribute("aria-pressed", String(openKey() === keyOf(session)));
    tag.style.left = `${x * 100}%`;
    tag.style.top = `${y * 100 + 1}%`;
    tag.style.setProperty("--color", lookOf(session).color);
    const step = doing(session).step;
    const now = ["작업", "검사"].includes(phaseOf(session)) && step ? stepLabel(step, true)
      : `${phaseOf(session)} · ${agoLabel(session.last_log_write)}`;
    tag.append(node("span", titleOf(session)), node("small", now));
    tag.title = `${titleOf(session)} · ${modes[session.mode]} · ${doing(session).title}`;
    tag.addEventListener("click", () => select(session));
    return tag;
  }));
  renderChanges(view.worktree_status);

  const guessed = sessions.some((session) => session.connection === "unknown");
  refill(byId("threads"), sessions.length ? [lane("열린 세션", "", sessions.map(sessionRow)),
    guessed ? node("p", "Codex는 세션이 열려 있는지 기록하지 않아 10분 안에 활동한 세션을 표시합니다.", "muted") : null].filter(Boolean)
    : [node("p", "지금 열린 세션이 없습니다. 이 프로젝트에서 Codex나 Claude Code를 실행하면 무엇을 하는지 여기에 나타납니다.", "muted")]);
  const open = view.recorded_work.slice().reverse().filter((work) => ["in_progress", "suspended", "pending"].includes(work.status))
    .sort((a, b) => (a.status === "pending") - (b.status === "pending"));
  refill(byId("around"), [
    lane("남은 작업", `${open.length}개`, open.map(workRow)),
    lane("겹치는 범위", "", view.declared_scope_overlaps.map((overlap) => overlapNote(overlap, view.recorded_work))),
  ].filter(Boolean));
}

for (const button of document.querySelectorAll(".pages button")) {
  button.addEventListener("click", () => {
    page = button.dataset.page;
    selected = undefined;
    if (view) render();
  });
}
sheet.addEventListener("load", () => view && render());

async function refresh() {
  try {
    if (!document.hidden) {
      view = await api("/api/view");
      render();
      byId("status").className = "push";
      byId("status").textContent = `${new Date().toLocaleTimeString("ko")} 관측 · ${view.freshness === "unavailable" ? "공유 연결 미확인" : view.freshness === "cached" ? "저장된 작업 정보" : "작업 최신 조회"}`;
    }
  } catch (error) {
    byId("status").className = "push bad";
    byId("status").textContent = error.message;
  } finally {
    setTimeout(refresh, 3000);
  }
}
if (token) refresh();
else showGate("주소에 접속 열쇠가 빠져 있습니다.");
