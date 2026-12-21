"use strict";

const sheets = [
  { file: "/office-sprites.webp", matte: true, grounds: [323, 688, 1050, 1424] },
  { file: "/office-sprites-bob.webp", matte: false, grounds: [326, 692, 1053, 1430] },
  { file: "/office-sprites-curls.webp", matte: false, grounds: [326, 692, 1053, 1430] },
];
// Jacket tints give each member a DevThread outfit on the shared sprite sheets.
const appearances = [
  { character: 0, tint: [0, 0, 0] }, { character: 1, tint: [0, 0, 0] }, { character: 2, tint: [0, 0, 0] },
  { character: 0, tint: [32, 12, -19] }, { character: 1, tint: [36, -10, 8] }, { character: 2, tint: [1, -22, -25] },
  { character: 0, tint: [28, 16, -19] }, { character: 1, tint: [-12, 11, -14] },
];
const jackets = [
  (r, g, b) => r - g >= -4 && r - g <= 21 && g - b > 12 && g - b < 58,
  (r, g, b) => g - r > 8 && b - g > 5,
  (r, g, b) => b - g > 8 && r - g > 10,
];
const sources = new Map();
const atlases = new Map();

function atlasFor(index) {
  if (atlases.has(index)) return atlases.get(index);
  const { character, tint } = appearances[index];
  const sheet = sheets[character];
  if (!sources.has(sheet.file)) {
    sources.set(sheet.file, new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = reject;
      image.src = sheet.file;
    }));
  }
  const processed = sources.get(sheet.file).then((image) => {
    const atlas = document.createElement("canvas");
    atlas.width = image.naturalWidth;
    atlas.height = image.naturalHeight;
    const ctx = atlas.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(image, 0, 0);
    if (!sheet.matte && tint.every((value) => value === 0)) return atlas;
    const pixels = ctx.getImageData(0, 0, atlas.width, atlas.height);
    const { data } = pixels;
    for (let i = 0; i < data.length; i += 4) {
      const [r, g, b] = [data[i], data[i + 1], data[i + 2]];
      if (sheet.matte) {
        const tone = Math.min(r, g, b);
        // Remove the neutral matte from this atlas while retaining warm highlights.
        data[i + 3] = tone > 205 && Math.max(r, g, b) - tone < 22 ? Math.max(0, (239 - tone) * 7) : 255;
      }
      if (data[i + 3] && r > 62 && r < 203 && jackets[character](r, g, b)) {
        data[i] = r + tint[0];
        data[i + 1] = g + tint[1];
        data[i + 2] = b + tint[2];
      }
    }
    ctx.putImageData(pixels, 0, 0);
    return atlas;
  });
  atlases.set(index, processed);
  return processed;
}

function appearanceFor(name) {
  let seed = 0;
  for (const char of name) seed = (seed * 31 + char.charCodeAt(0)) >>> 0;
  return seed % appearances.length;
}

function sprite(name, pose = "idle", direction = "front") {
  const canvas = node("canvas", undefined, "avatar");
  canvas.width = 112;
  canvas.height = 128;
  canvas.setAttribute("aria-hidden", "true");
  const side = direction === "left";
  // Rear-facing desks need the rear silhouette; the atlas typing cell is a side view.
  const [row, column] = { idle: [0, 0], coffee: [1, 3], type: [2, 0], rest: [3, 1] }[pose];
  const index = appearanceFor(name);
  atlasFor(index).then((atlas) => {
    const ctx = canvas.getContext("2d");
    const cell = atlas.width / 4;
    const ratio = atlas.height / 1448;
    const ground = sheets[appearances[index].character].grounds[row] * ratio;
    if (side) ctx.setTransform(-1, 0, 0, 1, 112, 0);
    ctx.drawImage(atlas, cell * column, Math.max(0, ground - 330 * ratio), cell, 330 * ratio, 8, 10, 96, 116);
  }).catch(() => {});
  return canvas;
}

const desks = [
  { home: [20.3, 36.5], pose: "type" }, { home: [45, 36.5], pose: "type" }, { home: [71.3, 36.5], pose: "type" },
];
const lounge = [
  { home: [27, 77], pose: "coffee", facing: "left" }, { home: [45, 70], pose: "idle" }, { home: [37, 91], pose: "idle" },
  { home: [82, 84], pose: "rest", facing: "left" }, { home: [11, 90], pose: "idle" },
];
const stages = [["in_progress", "진행"], ["suspended", "보류"], ["pending", "대기"], ["completed", "완료"]];
const dialog = byId("dialog");
const form = byId("form");
let view;
let people = [];
let focus = null; // Person chosen in the office; filters the board.
let opened = null;
let seating = new Map();
const expanded = new Set();

// Desks are for people with claimed work or recent activity; others use the lounge.
function seat() {
  const next = new Map();
  for (const person of people) {
    const place = seating.get(person.name);
    if (place && desks.includes(place) === person.active) next.set(person.name, place);
  }
  for (const person of people) {
    if (next.has(person.name)) continue;
    const taken = new Set(next.values());
    const place = (person.active ? [...desks, ...lounge] : lounge).find((entry) => !taken.has(entry));
    if (place) next.set(person.name, place);
  }
  seating = next;
}

function statusOf(person) {
  if (person.sessions.length) return phaseOf(person.sessions[0]);
  return person.active ? "작업 맡음 · 활동 미확인" : "활동 미확인";
}

function renderOffice() {
  const previousSeats = seating;
  seat();
  refill(byId("office"), people.filter((person) => seating.has(person.name)).map((person) => {
    const { home: [x, y], pose, facing } = seating.get(person.name);
    const actor = node("button", undefined, "actor");
    actor.type = "button";
    actor.dataset.key = person.name;
    actor.title = person.name + (person.lastSeen ? ` · 마지막 연결 ${new Date(person.lastSeen).toLocaleString("ko")}` : " · 연결 미확인");
    actor.setAttribute("aria-pressed", String(focus === person.name));
    actor.style.left = `${x}%`;
    actor.style.top = `${y}%`;
    actor.style.zIndex = Math.round(y);
    if (pose === "type") actor.classList.add("seated");
    if (person.sessions.some(session => ["작업", "검사"].includes(phaseOf(session)))) actor.classList.add("observed-working");
    const label = node("span", undefined, "label");
    label.append(node("b", person.name), node("small", statusOf(person)));
    actor.append(sprite(person.name, pose, facing), label);
    actor.addEventListener("click", () => { focus = focus === person.name ? null : person.name; render(); });
    const previous = previousSeats.get(person.name);
    if (previous && (previous.home[0] !== x || previous.home[1] !== y)) {
      actor.animate([{left: `${previous.home[0]}%`, top: `${previous.home[1]}%`},
                     {left: `${x}%`, top: `${y}%`}], {duration: 950, easing: "ease-in-out"});
    }
    return actor;
  }));
  const outside = people.length - seating.size;
  byId("office-note").textContent = !people.length ? "작업을 맡은 사람이 아직 없습니다"
    : outside ? `자리가 없어 ${outside}명은 보이지 않습니다` : "사람을 누르면 그 사람의 작업만 모아 봅니다";
}

const works = () => view.recorded_work;
const workById = (id) => works().find((work) => work.id === id);
const dependenciesOf = (work) => [...new Set([...(work.scope?.dependencies || []), ...(work.relations?.depends_on || [])])]
  .filter((id) => workById(id)?.status !== "completed");

function workButton(work, text) {
  const button = node("button", text, "inline");
  button.type = "button";
  button.addEventListener("click", () => showWork(work.id));
  return button;
}

// Only situations where one person has to know about another person's work.
function renderCollaboration() {
  const rows = [];
  for (const overlap of view.declared_scope_overlaps) rows.push(["범위가 겹칩니다", overlapNote(overlap, works())]);
  for (const work of works()) {
    if (["completed", "cancelled"].includes(work.status)) continue;
    const add = (title, text) => {
      const note = group("overlap", workButton(work, work.title), node("span", text, "muted"));
      rows.push([title, note]);
    };
    if (work.handoff) add("인계를 기다립니다", `${work.owner} → ${work.handoff.to}`);
    if (work.status === "pending" && work.implementation) add("이어받을 구현이 있습니다", work.implementation.remaining);
    const waiting = dependenciesOf(work);
    if (waiting.length) add("먼저 끝나야 할 작업이 있습니다", waiting.map((id) => workById(id)?.title || id).join(", "));
  }
  byId("tab-collaboration").textContent = rows.length ? `협업 ${rows.length}` : "협업";
  byId("collaboration").replaceChildren(...(rows.length ? rows.map(([title, note]) => group("signal", node("h3", title), note))
    : [node("p", "서로 부딪히거나 기다리는 작업이 없습니다.", "muted")]));
}

function card(work) {
  const item = node("button", undefined, "card");
  item.type = "button";
  item.dataset.key = work.id;
  item.title = work.owner ? `${work.title} · ${work.owner}` : work.title;
  const who = group("who", work.owner ? sprite(work.owner) : null,
    node("span", work.owner || "맡은 사람 없음"), work.status === "cancelled" ? node("span", "취소", "tag") : null);
  item.append(node("strong", work.title), group("card-foot", who, threadLine(work)));
  item.addEventListener("click", () => showWork(work.id));
  return item;
}

function renderBoard() {
  const query = byId("query").value.trim().toLocaleLowerCase();
  const rows = works().slice().reverse().filter((work) => (!focus || work.owner === focus) &&
    [work.title, work.requirements.purpose, ...work.requirements.items].join("\n").toLocaleLowerCase().includes(query));
  byId("filter").hidden = !focus;
  byId("filter").textContent = `${focus}의 작업만 보는 중 ✕`;
  // Cards fill the width stage by stage, so one long stage does not leave empty columns beside it.
  const sections = stages.map(([state, title]) => {
    const mine = rows.filter((work) => work.status === state || (state === "completed" && work.status === "cancelled"));
    if (!mine.length) return null;
    const shown = expanded.has(state) ? mine : mine.slice(0, 6);
    const section = node("section", undefined, `stage ${state}`);
    const heading = node("h3", title);
    heading.append(node("span", mine.length));
    section.append(heading, group("cards", ...shown.map(card)));
    if (mine.length > shown.length) {
      const more = node("button", `${title} ${mine.length - shown.length}개 더 보기`, "inline");
      more.type = "button";
      more.addEventListener("click", () => { expanded.add(state); renderBoard(); });
      section.append(more);
    }
    return section;
  }).filter(Boolean);
  refill(byId("board"), sections.length ? sections
    : [node("p", works().length ? "조건에 맞는 작업이 없습니다." : "등록된 작업이 없습니다. 위의 작업 등록으로 시작하세요.", "muted")]);
}

function facts(rows) {
  const list = node("dl", undefined, "facts");
  for (const [title, values] of rows) list.append(node("dt", title), ...[values].flat().map((value) => node("dd", value)));
  return list;
}

const areas = { project: "개요", features: "기능", architecture: "구조", rules: "규칙" };
function renderProject() {
  const { integration, development_branch: branch, context } = view.project;
  const rows = [["이 PC의 작업 브랜치", branch || "확인할 수 없음"],
    ["통합 브랜치", integration ? `${integration.ref.replace("refs/remotes/", "")} @ ${integration.commit.slice(0, 8)} (마지막으로 가져온 시점)` : "아직 가져온 원격 브랜치가 없음"]];
  if (integration) rows.push(["통합 브랜치의 문서", (integration.project_documents || []).join(", ") || "README 등 기준 문서 없음"]);
  const notes = Object.entries(context).filter(([, area]) => area.summary || area.refs?.length).map(([key, area]) => {
    const note = node("details", undefined, "area");
    note.dataset.key = key;
    const head = node("summary");
    head.append(node("strong", areas[key] || key), node("span", area.summary || "", "preview"));
    note.append(head, node("p", area.summary));
    if (area.refs?.length) note.append(node("code", `근거: ${area.refs.join(", ")}`));
    if (area.related_features?.length) note.append(node("p", `연결 기능: ${area.related_features.join(", ")}`));
    return note;
  });
  refill(byId("project"), [facts(rows), ...(notes.length ? [node("h3", "공식 Project Context"), ...notes] : [])]);
}

let tab = "collaboration";
function showTab(name) {
  tab = name;
  for (const button of document.querySelectorAll("[role=tab]")) {
    const chosen = button.getAttribute("aria-controls") === name;
    button.setAttribute("aria-selected", String(chosen));
    button.tabIndex = chosen ? 0 : -1;
    byId(button.getAttribute("aria-controls")).hidden = !chosen;
  }
}
for (const button of document.querySelectorAll("[role=tab]")) {
  button.addEventListener("click", () => showTab(button.getAttribute("aria-controls")));
  button.addEventListener("keydown", (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const all = [...document.querySelectorAll("[role=tab]")];
    const next = all[(all.indexOf(button) + step + all.length) % all.length];
    showTab(next.getAttribute("aria-controls"));
    next.focus();
  });
}
showTab(tab);

function renderInsights() {
  const done = works().filter((work) => work.status === "completed");
  const steps = [["완료", done.length], ["검사 통과 기록", done.filter((work) => work.verification === 0).length],
    ["코드 게시 확인", done.filter((work) => work.code_published).length], ["통합 확인", done.filter((work) => work.integrated).length]];
  const funnel = node("ol", undefined, "funnel");
  funnel.append(...steps.map(([title, count]) => {
    const row = node("li");
    row.style.setProperty("--share", done.length ? count / done.length : 0);
    row.append(node("span", title), node("strong", count));
    return row;
  }));
  const recent = view.sessions.filter(isRecent);
  const count = (...names) => recent.filter((session) => names.includes(session.mode)).length;
  byId("insights").replaceChildren(funnel, facts([["최근 10분의 세션", recent.length
    ? `관리 ${count("managed", "mixed")} · 직접 ${count("direct")} · 미확인 ${count("unknown")}` : "받은 활동 없음"]]),
    node("p", "기록된 사실만 셉니다. 비용과 절감률은 측정하지 않습니다.", "muted"));
}

function showWork(id) {
  opened = id;
  form.hidden = true;
  byId("detail").hidden = false;
  renderDetail();
  if (!dialog.open) dialog.showModal();
}

function renderDetail() {
  const work = workById(opened);
  if (!work || !form.hidden) return;
  const rows = [["맡은 사람", work.owner || "없음"], ["등록", `${work.created_by} · ${agoLabel(work.created_at)}`],
    ["검사", work.verification === 0 ? "필수 검사 통과" : "완료 시 기록된 검사 없음"]];
  if (work.branch) rows.push(["브랜치", work.branch]);
  const paths = Array.isArray(work.scope?.paths) ? work.scope.paths : [];
  if (paths.length) rows.push(["작업 범위", paths]);
  const followups = works().filter(other => Object.values(other.relations || {}).some(targets => targets.includes(work.id)));
  if (followups.length) rows.push(["후속·관련 작업", followups.map(row=>row.title+' · '+row.id)]);
  const sessions = view.sessions.filter((session) => session.work_id === work.id);
  if (sessions.length) rows.push(["관측된 활동", sessions.map((session) =>
    [session.member, agentName(session), activities[session.activity], tokenLabel(session)].filter(Boolean).join(" · "))]);
  const columns = group("detail-columns", requirementList(work), facts(rows));
  const actions = [];
  if (work.status === "pending") {
    const edit = node("button", "요구사항 고치기", "primary");
    edit.type = "button";
    edit.addEventListener("click", () => openForm(work));
    actions.push(edit);
  }
  byId("detail").replaceChildren(node("h2", work.title), threadLine(work), columns, ...(actions.length ? [group("actions", ...actions)] : []));
}

function openForm(work) {
  form.reset();
  const values = form.elements;
  values.id.value = work?.id || "";
  values.revision.value = work?.revision || "";
  if (work) {
    values.title.value = work.title;
    values.purpose.value = work.requirements.purpose;
    values.items.value = work.requirements.items.join("\n");
    values.acceptance.value = work.requirements.acceptance.join("\n");
  }
  byId("form-title").textContent = work ? "요구사항 고치기" : "새 작업 등록";
  byId("form-note").textContent = view?.shared ? "저장하면 공식 작업 저장소를 통해 팀에 공유됩니다. 비밀번호나 키 같은 민감한 내용은 적지 마세요."
    : "이 프로젝트 폴더에만 저장됩니다.";
  byId("form-error").textContent = "";
  byId("detail").hidden = true;
  form.hidden = false;
  if (!dialog.open) dialog.showModal();
  values.title.focus();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const save = byId("save");
  if (save.disabled) return;
  const values = form.elements;
  const lines = (name) => values[name].value.split("\n").map((text) => text.trim()).filter(Boolean);
  save.disabled = true;
  try {
    await api("/api/work", { id: values.id.value, revision: Number(values.revision.value), title: values.title.value,
      requirements: { purpose: values.purpose.value, items: lines("items"), acceptance: lines("acceptance") } });
    dialog.close();
    await load();
  } catch (error) {
    byId("form-error").textContent = error.message;
  } finally {
    save.disabled = false;
  }
});

function render() {
  const entries = new Map();
  const entryFor = (name) => {
    if (!entries.has(name)) entries.set(name, { name, sessions: [], active: false });
    return entries.get(name);
  };
  for (const work of works()) if (work.owner) entryFor(work.owner).active ||= work.status === "in_progress";
  // Without Team publishers, local sessions belong to whoever runs this project.
  for (const session of view.sessions.filter(isRecent)) entryFor(session.member_username || session.member || view.member).sessions.push(session);
  for (const [name, stamp] of Object.entries(view.last_observed || {})) entryFor(name).lastSeen = stamp;
  people = [...entries.values()].sort((a, b) => a.name.localeCompare(b.name));
  for (const person of people) {
    person.sessions.sort((a, b) => b.last_log_write.localeCompare(a.last_log_write));
    person.active ||= person.sessions.length > 0;
  }
  if (focus && !entries.has(focus)) focus = null;
  byId("place").replaceChildren(node("strong", view.project_name), ` · 작업 ${view.shared ? (view.storage === "team" ? "Team 공유" : "Git 공유") : "이 PC에만 저장"}`);
  renderOffice();
  renderCollaboration();
  renderBoard();
  renderProject();
  renderInsights();
  if (dialog.open) renderDetail();
}

byId("add").addEventListener("click", () => openForm());
byId("filter").addEventListener("click", () => { focus = null; render(); });
byId("query").addEventListener("input", () => view && renderBoard());
for (const button of document.querySelectorAll("[data-close]")) button.addEventListener("click", () => dialog.close());

let multiProject = undefined;
const selectProject = byId('project-select');
async function loadProjects() {
  try {
    multiProject = await api('/api/projects');
  } catch (error) {
    if (multiProject === undefined) multiProject = null;
    return;
  }
  if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  selectProject.hidden = false;
  byId('team-summary').hidden = false;
  byId('team-settings').hidden = multiProject.role !== 'admin';
  const list = multiProject.projects;
  if (!list.some(project => project.id === selectedTeamProject)) selectedTeamProject = list[0]?.id || null;
  selectProject.replaceChildren(...list.map(project => {
    const option = node('option', project.name);
    option.value = project.id;
    return option;
  }));
  selectProject.value = selectedTeamProject || '';
  const summary = byId('team-summary');
  summary.replaceChildren(node('h2', '전체 프로젝트'), ...list.map(project => {
    const counts = project.counts;
    return node('p', project.name + ' · ' + (counts ? Object.entries(counts).map(([name, count]) => (states[name] || name) + ' ' + count).join(' / ') || '등록 작업 0' : '진행 상태 미확인'));
  }));
}
selectProject.addEventListener('change', () => {
  selectedTeamProject = selectProject.value;
  focus = null;
  if (dialog.open) dialog.close();
  load().catch(error => { byId('status').textContent = error.message; });
});
const settings = byId('settings-dialog');
byId('team-settings').onclick = async () => {
  settings.showModal();
  try {
    const members = await api('/api/admin/members');
    byId('settings-members').replaceChildren(...members.map(row => node('p',
      row.name + ' · ' + row.username + ' · ' + row.role + ' · ' + row.id)));
  } catch (error) { byId('settings-status').textContent = error.message; }
};
byId('settings-close').onclick = () => settings.close();
byId('settings-form').onsubmit = async event => {
  event.preventDefault();
  const fields = new FormData(event.target);
  const action = fields.get('action');
  const payload = Object.fromEntries(fields);
  payload.base_branch = payload.base;
  payload.projects = payload.projects.split('\n').map(x=>x.trim()).filter(Boolean);
  if (action === 'revoke') payload.revoke = true;
  try {
    const result = await api('/api/admin/' + (action === 'revoke' ? 'rotate' : action), payload);
    byId('settings-status').textContent = result.issued_file
      ? '인증 키가 Team 서버의 issued 폴더에 생성됐습니다. 관리자에게 안전하게 전달받으세요.'
      : '저장했습니다.';
    await loadProjects();
    await load();
  } catch(error) { byId('settings-status').textContent = error.message; }
};
async function load() {
  if (multiProject !== null) await loadProjects();
  if (multiProject && !selectedTeamProject) {
    byId('status').textContent = '참여 프로젝트가 없습니다.';
    byId('add').disabled = true;
    return;
  }
  byId('add').disabled = false;
  view = await api("/api/view");
  render();
  byId("status").className = "";
  byId("status").textContent = `${new Date().toLocaleTimeString("ko")} 확인`;
}
async function refresh() {
  try {
    if (!document.hidden) await load();
  } catch (error) {
    byId("status").className = "bad";
    byId("status").textContent = error.message;
  } finally {
    setTimeout(refresh, 5000);
  }
}
if (token) refresh();
else showGate("주소에 접속 열쇠가 빠져 있습니다.");
