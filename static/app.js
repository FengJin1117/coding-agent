const $ = (selector) => document.querySelector(selector);

const form = $("#job-form");
const requirements = $("#requirements");
const runButton = $("#run-button");
const errorBox = $("#form-error");
const emptyState = $("#empty-state");
const traceContent = $("#trace-content");
const timeline = $("#timeline");
const resultSection = $("#result-section");
const dynamicFields = $("#dynamic-fields");
const exampleCards = $("#example-cards");
const modelOptions = $("#model-options");

let examples = [];
let models = [];
let selectedExample = null;
let selectedModel = "deepseek-v4-pro";
let eventSource = null;
let timerHandle = null;
let startedAt = null;
let previewUrl = null;
let generationHeartbeatCount = 0;

const stageLabels = {
  queued: "任务已排队",
  analyzing: "理解任务",
  planning: "制定计划",
  editing: "生成代码",
  testing: "检查与验证",
  completed: "交付完成",
  failed: "执行失败",
};

const labels = {
  easy: "简单",
  normal: "标准",
  hard: "困难",
  slow: "慢速",
  fast: "快速",
  green: "森林绿",
  neon: "霓虹",
  retro: "复古",
  small: "小",
  medium: "中",
  large: "大",
  bubble: "冒泡排序",
  selection: "选择排序",
  insertion: "插入排序",
  blue: "蓝色",
  purple: "紫色",
  sunset: "日落",
};

requirements.addEventListener("input", () => {
  $("#char-count").textContent = `${requirements.value.length} / 200`;
});

async function loadBootstrap() {
  const [exampleResponse, modelResponse] = await Promise.all([
    fetch("/api/examples"),
    fetch("/api/models"),
  ]);
  examples = await exampleResponse.json();
  models = await modelResponse.json();
  selectedModel = models.find((model) => model.default)?.id || "deepseek-v4-pro";
  renderExampleCards();
  renderModelOptions();
}

function renderExampleCards() {
  exampleCards.innerHTML = "";
  examples.forEach((example) => {
    const card = document.createElement("button");
    card.type = "button";
    card.className = `example-card ${example.id}`;
    card.dataset.id = example.id;
    card.innerHTML = `
      <div class="card-visual">${visualMarkup(example.id)}</div>
      <div class="example-meta"><span>${example.kind}</span><span>${example.estimated_seconds}s</span></div>
      <h3>${example.title}</h3>
      <p>${example.description}</p>
      <small>${example.language} · 多模型可选</small>
    `;
    card.addEventListener("click", () => selectExample(example.id));
    exampleCards.appendChild(card);
  });
}

function renderModelOptions() {
  modelOptions.innerHTML = "";
  models.forEach((model) => {
    const option = document.createElement("button");
    option.type = "button";
    option.className = `model-option vendor-${vendorClass(model.vendor)}`;
    option.dataset.model = model.id;
    option.innerHTML = `
      <span class="model-logo">${model.logo}</span>
      <span><b>${model.label}</b><small>${model.vendor}</small></span>
    `;
    option.addEventListener("click", () => selectModel(model.id));
    modelOptions.appendChild(option);
  });
  selectModel(selectedModel);
}

function vendorClass(vendor) {
  return String(vendor).toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

function selectModel(modelId) {
  selectedModel = modelId;
  document.querySelectorAll(".model-option").forEach((option) => {
    option.classList.toggle("selected", option.dataset.model === modelId);
  });
}

function visualMarkup(id) {
  if (id === "snake-game") {
    return `<div class="snake-thumb"><i></i><i></i><i></i><b></b></div>`;
  }
  if (id === "sorting-animation") {
    return `<div class="sort-thumb"><i style="height:28%"></i><i style="height:62%"></i><i style="height:42%"></i><i style="height:82%"></i><i style="height:52%"></i></div>`;
  }
  return `<div class="code-thumb"><span>def</span><b>two_sum()</b><em>✓ 5 tests</em></div>`;
}

function selectExample(id) {
  selectedExample = examples.find((example) => example.id === id);
  document.querySelectorAll(".example-card").forEach((card) => {
    card.classList.toggle("selected", card.dataset.id === id);
  });
  $("#selected-title").textContent = selectedExample.title;
  $("#selected-description").textContent = selectedExample.description;
  renderConfig();
  runButton.disabled = false;
  $("#workspace").scrollIntoView({behavior: "smooth", block: "start"});
}

function renderConfig() {
  if (!selectedExample) return;
  if (selectedExample.id === "two-sum") {
    dynamicFields.innerHTML = `
      <label class="field-label" for="custom-tests">自定义测试 <span>可选 JSON</span></label>
      <textarea id="custom-tests" rows="6" spellcheck="false" placeholder='[{"nums":[2,7,11,15],"target":9,"expected":[0,1]}]'></textarea>
      <p class="field-help">最多 5 组；expected 可省略，系统会自动判断。</p>
      <label class="toggle-row">
        <input id="complexity" type="checkbox" checked>
        <span class="toggle"></span><span>输出复杂度分析</span>
      </label>
    `;
    return;
  }
  if (selectedExample.id === "snake-game") {
    dynamicFields.innerHTML = `
      ${selectField("difficulty", "难度", ["easy", "normal", "hard"], "normal")}
      ${selectField("speed", "速度", ["slow", "normal", "fast"], "normal")}
      ${selectField("theme", "主题色", ["green", "neon", "retro"], "green")}
      ${selectField("board_size", "棋盘尺寸", ["small", "medium", "large"], "medium")}
    `;
    return;
  }
  dynamicFields.innerHTML = `
    ${selectField("algorithm", "算法", ["bubble", "selection", "insertion"], "bubble")}
    ${selectField("item_count", "数据数量", [10, 20, 30], 20)}
    ${selectField("animation_speed", "动画速度", ["slow", "normal", "fast"], "normal")}
    ${selectField("palette", "配色", ["blue", "purple", "sunset"], "blue")}
  `;
}

function selectField(name, text, values, selected) {
  const options = values.map((value) => {
    const label = labels[value] || value;
    return `<option value="${value}" ${value === selected ? "selected" : ""}>${label}</option>`;
  }).join("");
  return `<label class="field-label" for="${name}">${text}</label><select id="${name}" name="${name}">${options}</select>`;
}

function parseTests() {
  const input = $("#custom-tests");
  if (!input) return [];
  const value = input.value.trim();
  if (!value) return [];
  let tests;
  try { tests = JSON.parse(value); } catch { throw new Error("自定义测试必须是有效的 JSON 数组"); }
  if (!Array.isArray(tests)) throw new Error("自定义测试必须是 JSON 数组");
  return tests;
}

function buildPayload() {
  if (!selectedExample) throw new Error("请先选择一个案例");
  const payload = {
    example_id: selectedExample.id,
    model: selectedModel,
    extra_requirements: requirements.value,
  };
  if (selectedExample.id === "two-sum") {
    payload.include_complexity = $("#complexity").checked;
    payload.custom_tests = parseTests();
  } else if (selectedExample.id === "snake-game") {
    ["difficulty", "speed", "theme", "board_size"].forEach((key) => payload[key] = $(`#${key}`).value);
  } else {
    payload.algorithm = $("#algorithm").value;
    payload.item_count = Number($("#item_count").value);
    payload.animation_speed = $("#animation_speed").value;
    payload.palette = $("#palette").value;
  }
  return payload;
}

function resetRun() {
  if (eventSource) eventSource.close();
  if (timerHandle) clearInterval(timerHandle);
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = null;
  generationHeartbeatCount = 0;
  timeline.innerHTML = "";
  resultSection.classList.add("hidden");
  $("#python-result").classList.add("hidden");
  $("#html-result").classList.add("hidden");
  $("#html-code-card").classList.add("hidden");
  $("#preview-frame").removeAttribute("src");
  emptyState.classList.add("hidden");
  traceContent.classList.remove("hidden");
  $("#status-banner").className = "status-banner";
  runButton.disabled = true;
  errorBox.textContent = "";
  startedAt = Date.now();
  updateTimer();
  timerHandle = setInterval(updateTimer, 1000);
}

function updateTimer() {
  const seconds = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
  const remaining = Math.max(0, 180 - seconds);
  $("#elapsed").textContent = `${String(Math.floor(seconds / 60)).padStart(2,"0")}:${String(seconds % 60).padStart(2,"0")}`;
  $("#remaining").textContent = `剩余 ${String(Math.floor(remaining / 60)).padStart(2,"0")}:${String(remaining % 60).padStart(2,"0")}`;
}

function addEvent(event) {
  $("#status-title").textContent = stageLabels[event.status] || event.status;
  $("#status-message").textContent = event.message;
  $("#status-banner").className = `status-banner ${event.status}`;

  if (event.data?.heartbeat) {
    generationHeartbeatCount += 1;
    $("#status-title").textContent = "生成代码中";
    $("#status-message").textContent = `模型仍在生成中，已等待约 ${generationHeartbeatCount * 10} 秒。`;
    $("#status-banner").classList.add("waiting");
    return;
  }

  const item = document.createElement("li");
  item.className = "done";
  const time = new Date(event.timestamp * 1000).toLocaleTimeString("zh-CN", {hour12:false});
  item.innerHTML = `<time>${time}</time><b>${stageLabels[event.status] || event.status}</b><p></p>`;
  item.querySelector("p").textContent = event.message;
  timeline.appendChild(item);
  item.scrollIntoView({behavior:"smooth", block:"nearest"});
}

async function loadResult(jobId) {
  const response = await fetch(`/api/jobs/${jobId}`);
  const job = await response.json();
  if (job.status === "completed") {
    renderResult(job.result);
  } else {
    errorBox.textContent = job.error || "任务执行失败，请稍后重试。";
  }
  runButton.disabled = false;
  if (timerHandle) clearInterval(timerHandle);
}

function renderResult(result) {
  resultSection.classList.remove("hidden");
  $("#test-cases").innerHTML = "";
  if (result.artifact_type === "python_solution") {
    $("#python-result").classList.remove("hidden");
    $("#checks-title").textContent = "测试用例";
    $("#result-code").textContent = result.code;
    $("#test-score").textContent = `${result.tests.passed}/${result.tests.total}`;
    $("#complexity-result").textContent = result.complexity || "未要求";
    $("#token-result").textContent = result.token_usage.total_tokens || "—";
    $("#time-result").textContent = `${result.elapsed_seconds} 秒`;
    $("#explanation-result").textContent = result.explanation || "已生成并验证代码。";
    $("#tests-caption").textContent = `${result.tests.passed} passed`;
    result.tests.cases.forEach((test, index) => addCase(`CASE ${String(index + 1).padStart(2,"0")}`, `nums=${JSON.stringify(test.nums)}, target=${test.target} → ${JSON.stringify(test.actual)}`, test.passed));
  } else {
    const html = result.preview_html || result.code || "";
    $("#html-result").classList.remove("hidden");
    $("#html-code-card").classList.remove("hidden");
    $("#checks-title").textContent = "静态安全检查";
    $("#preview-title").textContent = result.artifact_type === "html_game" ? "贪吃蛇预览" : "排序动画预览";
    previewUrl = URL.createObjectURL(new Blob([html], {type: "text/html;charset=utf-8"}));
    $("#preview-frame").src = previewUrl;
    $("#html-code").textContent = html;
    $("#html-score").textContent = `${result.tests.passed}/${result.tests.total}`;
    $("#html-token-result").textContent = result.token_usage.total_tokens || "—";
    $("#html-time-result").textContent = `${result.elapsed_seconds} 秒`;
    $("#artifact-result").textContent = result.artifact_type === "html_game" ? "HTML 小游戏" : "HTML 可视化";
    $("#html-explanation-result").textContent = result.explanation || "已生成并通过静态安全检查。";
    $("#tests-caption").textContent = `${result.tests.passed} checks`;
    result.tests.cases.forEach((test) => addCase(test.name, test.passed ? "通过" : "失败", test.passed));
  }
  resultSection.scrollIntoView({behavior:"smooth"});
}

function addCase(title, body, passed) {
  const node = document.createElement("div");
  node.className = `test-case ${passed ? "pass" : "fail"}`;
  node.innerHTML = `<b>${passed ? "✓" : "×"} ${title}</b><br>`;
  node.append(document.createTextNode(body));
  $("#test-cases").appendChild(node);
}

function connectEvents(jobId) {
  eventSource = new EventSource(`/api/jobs/${jobId}/events`);
  ["queued","analyzing","planning","editing","testing","completed","failed"].forEach((name) => {
    eventSource.addEventListener(name, async (message) => {
      const event = JSON.parse(message.data);
      addEvent(event);
      if (name === "completed" || name === "failed") {
        eventSource.close();
        await loadResult(jobId);
      }
    });
  });
  eventSource.onerror = () => {
    $("#status-message").textContent = "连接暂时中断，浏览器正在自动重连…";
  };
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const payload = buildPayload();
    resetRun();
    const response = await fetch("/api/jobs", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      const detail = Array.isArray(data.detail) ? data.detail.map(x => x.msg).join("；") : data.detail;
      throw new Error(detail || "无法创建任务");
    }
    connectEvents(data.job_id);
  } catch (error) {
    errorBox.textContent = error.message;
    runButton.disabled = false;
    if (timerHandle) clearInterval(timerHandle);
  }
});

$("#rerun-button").addEventListener("click", () => {
  resultSection.classList.add("hidden");
  $("#workspace").scrollIntoView({behavior:"smooth"});
});

document.addEventListener("click", async (event) => {
  const button = event.target.closest(".copy-button");
  if (!button) return;
  const target = $(`#${button.dataset.copyTarget}`);
  await navigator.clipboard.writeText(target.textContent);
  const old = button.textContent;
  button.textContent = "已复制";
  setTimeout(() => button.textContent = old, 1200);
});

loadBootstrap().catch(() => {
  exampleCards.innerHTML = `<p class="form-error">无法加载案例或模型，请确认后端服务已启动。</p>`;
});
