"use strict";

const byId = (id) => document.getElementById(id);

// Remember the key for this browser tab. The remote Team removes it from the address.
const storageKey = "devthread-key";
const token = location.hash.slice(1) || sessionStorage.getItem(storageKey) || "";
if (token) {
  sessionStorage.setItem(storageKey, token);
}
addEventListener("hashchange", () => location.reload());

// Without a valid key there is nothing to show, so explain how to get in.
function showGate(message) {
  byId("gate-reason").textContent = message;
  byId("gate").hidden = false;
  document.querySelector("main").hidden = true;
  byId("status").textContent = "";
}
byId("gate").addEventListener("submit", (event) => {
  event.preventDefault();
  const value = byId("gate-address").value.trim();
  const key = value.includes('#') ? value.split('#')[1] : value;
  if (!key) byId("gate-reason").textContent = "주소에 # 뒷부분이 없습니다. 끝까지 복사해 주세요.";
  else if (/^http:\/\/127\.0\.0\.1:\d+\/?#/.test(value) && new URL(value).origin !== location.origin) location.href = value;
  else if (key === location.hash.slice(1)) location.reload();
  else location.hash = key;
});

let selectedTeamProject = null;
async function api(path, body) {
  if (selectedTeamProject && ['/api/view', '/api/work'].includes(path)) {
    path += '?project=' + encodeURIComponent(selectedTeamProject);
  }
  const options = { headers: { Authorization: "Bearer " + token }, signal: AbortSignal.timeout(30000) };
  if (body) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options).catch(() => {
    throw new Error("연결이 끊겼습니다. DevThread를 다시 실행하고 새 주소로 열어 주세요");
  });
  if (response.status === 401) {
    sessionStorage.removeItem(storageKey);
    showGate("이 주소의 열쇠가 지금 실행 중인 DevThread와 맞지 않습니다.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

function node(tag, text, className) {
  const result = document.createElement(tag);
  if (text !== undefined && text !== null) result.textContent = text;
  if (className) result.className = className;
  return result;
}

function group(className, ...children) {
  const result = node("div", undefined, className);
  result.append(...children.filter(Boolean));
  return result;
}

// Replace a live region without closing what the reader opened or moving their focus.
function refill(target, children) {
  const open = new Set([...target.querySelectorAll("details[open]")].map((item) => item.dataset.key));
  const focused = target.contains(document.activeElement)
    ? document.activeElement.closest("[data-key]")?.dataset.key : undefined;
  target.replaceChildren(...children);
  for (const item of target.querySelectorAll("details")) if (open.has(item.dataset.key)) item.open = true;
  if (focused === undefined) return;
  const item = [...target.querySelectorAll("[data-key]")].find((entry) => entry.dataset.key === focused);
  (item?.matches("button") ? item : item?.querySelector("summary, button"))?.focus({ preventScroll: true });
}

const states = { pending: "대기", in_progress: "진행", suspended: "보류", completed: "완료", cancelled: "취소" };
const modes = { managed: "관리 개발", direct: "직접 개발", mixed: "관리·직접 혼합", unknown: "방식 미확인" };
const activities = {
  started: "응답 시작", responded: "응답 작성", input_observed: "입력 수신", tool_started: "도구 실행",
  tool_finished: "도구 완료", patch_applied: "파일 수정", completed: "응답 완료", aborted: "중단", error: "오류",
  check_run: "검사 실행", unknown: "활동 미확인",
};
const agentName = (session) => session.agent === "codex" ? "Codex" : "Claude";
// A recent log write is evidence of recent activity, not of a live connection.
function phaseOf(session) {
  if (["error", "aborted"].includes(session.activity)) return "멈춤";
  if (session.steps?.at(-1)?.kind === "ask" && session.steps.at(-1).state === "running") return "답변 필요";
  if (session.live_status === "idle") return "대기";
  if (session.live_status === "busy") return session.activity === "check_run" ? "검사" : "작업";
  if (session.activity === "completed" || Date.now() - Date.parse(session.last_log_write) > 90000) return "대기";
  return session.activity === "check_run" ? "검사" : "작업";
}
const stepNames = { edit: "수정", read: "읽기", search: "찾기", run: "실행", test: "테스트", check: "필수 검사", web: "웹 조회",
  agent: "하위 Agent", ask: "답변 요청", tool: "도구" };
const baseName = (path) => path.split("/").at(-1);

// What one observed step did, in words; `short` fits a name tag.
function stepLabel(step, short) {
  const files = (step.target && !["run", "test", "check", "tool"].includes(step.kind) ? [step.target] : step.files || [])
    .map((path) => short ? baseName(path) : path);
  if (step.kind === "check") return "필수 검사 실행";
  if (step.kind === "search") return files[0] ? `${files[0]}에서 찾기` : "파일 찾기";
  if (["edit", "read"].includes(step.kind)) return `${files[0] || "프로젝트 밖 파일"} ${stepNames[step.kind]}`;
  if (["web", "agent", "ask"].includes(step.kind)) return stepNames[step.kind];
  if (step.note) return step.note;
  const command = step.target || "명령";
  return [command, ...files].join(" ") + (step.kind === "run" ? " 실행" : ` ${stepNames[step.kind]}`);
}

// The answer to "what is this session doing?".
function doing(session) {
  // Of several steps running at once, name the one that says the most.
  const step = session.steps?.findLast((row) => row.state === "running" && (row.target || row.note)) || session.steps?.at(-1);
  if (step?.kind === "ask" && step.state === "running") return { title: "내 답변을 기다리는 중", step };
  if (["error", "aborted"].includes(session.activity)) return { title: activities[session.activity], step };
  if (session.activity === "completed") return { title: "응답을 마치고 대기 중", step };
  if (step?.state === "running") return { title: stepLabel(step), step };
  return { title: step ? stepLabel(step) : activities[session.activity], step };
}
const isRecent = (session) => Date.now() - Date.parse(session.last_log_write) < 600000;
// Claude Code registers its open sessions. Where no such record exists, recent activity is the best estimate.
const isOpen = (session) => session.connection === "open" || session.connection === "unknown" && isRecent(session);

function agoLabel(value) {
  const minutes = Math.max(0, Math.floor((Date.now() - Date.parse(value)) / 60000));
  if (minutes < 1) return "방금";
  if (minutes < 60) return `${minutes}분 전`;
  return minutes < 1440 ? `${Math.floor(minutes / 60)}시간 전` : `${Math.floor(minutes / 1440)}일 전`;
}

function tokenLabel(session) {
  const usage = session.usage;
  if (!usage) return "토큰 미수집";
  const total = usage.total_tokens ?? ["input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"]
    .reduce((sum, key) => sum + (usage[key] || 0), 0);
  return `${total.toLocaleString()} 토큰${session.usage_basis === "session_total" ? "" : " (마지막 응답)"}`;
}

// One Work Record is one thread; each knot is a stage the Core has recorded.
function threadLine(work) {
  const stages = [["등록", true], ["진행", Boolean(work.owner)], ["완료", work.status === "completed"],
    ["게시", work.code_published === true], ["통합", work.integrated === true]];
  const line = node("ol", undefined, `thread ${work.status}`);
  const last = stages.findLastIndex(([, reached]) => reached);
  line.style.setProperty("--reached", last / (stages.length - 1));
  line.append(...stages.map(([title, reached], index) => {
    const knot = node("li", title, [reached && "reached", index === last && "current"].filter(Boolean).join(" "));
    knot.append(node("span", reached ? " 기록됨" : " 기록 없음", "sr"));
    return knot;
  }));
  return line;
}

function requirementList(work) {
  const rows = [["목적", [work.requirements.purpose]], ["요구사항", work.requirements.items], ["완료 기준", work.requirements.acceptance]];
  if (work.result_summary) rows.push(["결과", [work.result_summary]]);
  if (work.verification !== undefined && work.verification !== null) rows.push(["품질 검사", [work.verification === 0 ? "통과" : "실패"]]);
  const relationLabels = {depends_on: "선행 작업", fixes: "결함 수정 대상", extends: "확장 대상", supersedes: "대체 대상", related_to: "관련 작업"};
  for (const [kind, ids] of Object.entries(work.relations || {})) {
    if (ids.length) rows.push([relationLabels[kind] || kind, ids]);
  }
  const list = node("dl", undefined, "facts");
  for (const [title, values] of rows) list.append(node("dt", title), ...values.map((value) => node("dd", value)));
  return list;
}

function overlapNote(overlap, works) {
  const titles = overlap.work_ids.map((id) => works.find((work) => work.id === id)?.title || id);
  const paths = overlap.declared_paths.map(([left, right]) => left === right ? left : `${left} ↔ ${right}`);
  return group("overlap", node("strong", titles.join(" × ")), node("code", paths.join(", ")));
}
