/* 鲜知 · 聊天前端：调用 /api/chat，渲染回复与「智能体协同记录」 */
const state = {
  sessionId: localStorage.getItem("fridge_session") || null,
  busy: false,
};

const $ = (id) => document.getElementById(id);

function scrollToBottom() {
  const box = $("messages");
  box.scrollTop = box.scrollHeight;
}

function addUserMessage(text) {
  const wrap = document.createElement("div");
  wrap.className = "msg user";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  wrap.appendChild(bubble);
  $("messages").appendChild(wrap);
  scrollToBottom();
}

function addAssistantShell(initialText) {
  const wrap = document.createElement("div");
  wrap.className = "msg assistant";
  const avatar = document.createElement("div");
  avatar.className = "avatar-bot";
  avatar.textContent = "🧊";
  const content = document.createElement("div");
  content.className = "assistant-content";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = initialText;
  content.appendChild(bubble);
  wrap.appendChild(avatar);
  wrap.appendChild(content);
  $("messages").appendChild(wrap);
  scrollToBottom();
  return { wrap, content, bubble };
}

function renderAgentTrace(container, trace) {
  if (!trace || !trace.length) return;
  const box = document.createElement("div");
  box.className = "agent-trace";
  const title = document.createElement("div");
  title.className = "agent-trace-title";
  title.textContent = "🧠 智能体协同记录";
  box.appendChild(title);

  trace.forEach((step) => {
    const row = document.createElement("div");
    row.className = "agent-trace-row";
    const icon = document.createElement("span");
    icon.className = "trace-icon";
    icon.textContent = step.icon || "🤖";
    const body = document.createElement("div");

    const head = document.createElement("div");
    head.className = "trace-head";
    const name = document.createElement("b");
    name.textContent = step.name || "智能体";
    const role = document.createElement("small");
    role.textContent = step.role || "";
    head.append(name, role);

    const summary = document.createElement("p");
    summary.className = "trace-summary";
    summary.textContent = step.summary || "";

    body.appendChild(head);
    body.appendChild(summary);

    if (step.detail) {
      const detail = document.createElement("p");
      detail.className = "trace-detail";
      detail.textContent = step.detail;
      body.appendChild(detail);
    }
    row.appendChild(icon);
    row.appendChild(body);
    box.appendChild(row);
  });
  container.appendChild(box);
  scrollToBottom();
}

function updateEngine(mode) {
  const note = $("engineNote");
  const chip = $("engineChip");
  if (mode === "llm") {
    note.textContent = "当前引擎：大模型 Function Calling";
    chip.textContent = "大模型在线";
  } else if (mode === "local-fallback") {
    note.textContent = "大模型暂不可用 → 本地协同引擎已接管";
    chip.textContent = "本地兜底";
  } else if (mode === "local") {
    note.textContent = "当前引擎：本地协同引擎（无需 API Key）";
    chip.textContent = "本地协同引擎";
  }
}

function speak(text) {
  if (!$("speakToggle").checked || !window.speechSynthesis) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "zh-CN";
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}

async function send(preset) {
  if (state.busy) return;
  const input = $("message");
  const text = (typeof preset === "string" ? preset : input.value).trim();
  if (!text) return;

  state.busy = true;
  $("sendBtn").disabled = true;
  input.value = "";
  input.style.height = "auto";
  addUserMessage(text);
  const shell = addAssistantShell("智能体团队正在协同…");

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sessionId: state.sessionId, message: text }),
    });
    if (!resp.ok) throw new Error("HTTP " + resp.status);
    const data = await resp.json();

    if (data.sessionId) {
      state.sessionId = data.sessionId;
      localStorage.setItem("fridge_session", state.sessionId);
    }

    shell.bubble.textContent = data.reply || "（无回复）";
    renderAgentTrace(shell.content, data.agentTrace);
    updateEngine(data.mode);
    speak(data.reply || "");
  } catch (err) {
    shell.bubble.textContent = "请求失败：" + err.message;
  } finally {
    state.busy = false;
    $("sendBtn").disabled = false;
    scrollToBottom();
    input.focus();
  }
}

function startVoice() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    alert("当前浏览器不支持语音输入，请使用 Chrome 或 Edge。");
    return;
  }
  const recognition = new SR();
  recognition.lang = "zh-CN";
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  recognition.onresult = (event) => {
    $("message").value = event.results[0][0].transcript;
  };
  recognition.onerror = (event) => {
    alert("语音识别失败：" + event.error);
  };
  recognition.start();
}

$("sendBtn").addEventListener("click", () => send());
$("voiceBtn").addEventListener("click", startVoice);
$("message").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    send();
  }
});
$("message").addEventListener("input", (e) => {
  e.target.style.height = "auto";
  e.target.style.height = Math.min(e.target.scrollHeight, 140) + "px";
});
document.querySelectorAll("#suggestions button").forEach((btn) => {
  btn.addEventListener("click", () => send(btn.dataset.say));
});
