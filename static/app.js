const $ = (selector) => document.querySelector(selector);
const form = $("#job-form");
const requirements = $("#requirements");
const testsInput = $("#custom-tests");
const runButton = $("#run-button");
const errorBox = $("#form-error");
const emptyState = $("#empty-state");
const traceContent = $("#trace-content");
const timeline = $("#timeline");
const resultSection = $("#result-section");
let eventSource = null;
let timerHandle = null;
let startedAt = null;

const stageLabels = {
  queued: "任务已排队",
  analyzing: "理解任务",
  planning: "制定计划",
  editing: "生成代码",
  testing: "安全检查与测试",
  completed: "交付完成",
  failed: "执行失败",
};

requirements.addEventListener("input", () => {
  $("#char-count").textContent = `${requirements.value.length} / 200`;
});

function parseTests() {
  const value = testsInput.value.trim();
  if (!value) return [];
  let tests;
  try { tests = JSON.parse(value); } catch { throw new Error("自定义测试必须是有效的 JSON 数组"); }
  if (!Array.isArray(tests)) throw new Error("自定义测试必须是 JSON 数组");
  return tests;
}

function resetRun() {
  if (eventSource) eventSource.close();
  if (timerHandle) clearInterval(timerHandle);
  timeline.innerHTML = "";
  resultSection.classList.add("hidden");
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
  const remaining = Math.max(0, 120 - seconds);
  $("#elapsed").textContent = `${String(Math.floor(seconds / 60)).padStart(2,"0")}:${String(seconds % 60).padStart(2,"0")}`;
  $("#remaining").textContent = `剩余 ${String(Math.floor(remaining / 60)).padStart(2,"0")}:${String(remaining % 60).padStart(2,"0")}`;
}

function addEvent(event) {
  const item = document.createElement("li");
  item.className = event.data?.heartbeat ? "heartbeat active" : "done";
  const time = new Date(event.timestamp * 1000).toLocaleTimeString("zh-CN", {hour12:false});
  item.innerHTML = `<time>${time}</time><b>${stageLabels[event.status] || event.status}</b><p></p>`;
  item.querySelector("p").textContent = event.message;
  timeline.appendChild(item);
  item.scrollIntoView({behavior:"smooth", block:"nearest"});
  $("#status-title").textContent = stageLabels[event.status] || event.status;
  $("#status-message").textContent = event.message;
  $("#status-banner").className = `status-banner ${event.status}`;
}

async function loadResult(jobId) {
  const response = await fetch(`/api/jobs/${jobId}`);
  const job = await response.json();
  if (job.status === "completed") {
    const result = job.result;
    $("#result-code").textContent = result.code;
    $("#test-score").textContent = `${result.tests.passed}/${result.tests.total}`;
    $("#tests-caption").textContent = `${result.tests.passed} passed`;
    $("#complexity-result").textContent = result.complexity || "未要求";
    $("#token-result").textContent = result.token_usage.total_tokens || "—";
    $("#time-result").textContent = `${result.elapsed_seconds} 秒`;
    $("#explanation-result").textContent = result.explanation || "已生成并验证代码。";
    $("#test-cases").innerHTML = "";
    result.tests.cases.forEach((test, index) => {
      const node = document.createElement("div");
      node.className = "test-case";
      node.innerHTML = `<b>✓ CASE ${String(index + 1).padStart(2,"0")}</b><br>`;
      node.append(document.createTextNode(`nums=${JSON.stringify(test.nums)}, target=${test.target} → ${JSON.stringify(test.actual)}`));
      $("#test-cases").appendChild(node);
    });
    resultSection.classList.remove("hidden");
    resultSection.scrollIntoView({behavior:"smooth"});
  } else {
    errorBox.textContent = job.error || "任务执行失败，请稍后重试。";
  }
  runButton.disabled = false;
  if (timerHandle) clearInterval(timerHandle);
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
  eventSource.onerror = () => { $("#status-message").textContent = "连接暂时中断，浏览器正在自动重连…"; };
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const customTests = parseTests();
    resetRun();
    const response = await fetch("/api/jobs", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({
        example_id: "two-sum",
        model: "deepseek-v4-flash",
        include_complexity: $("#complexity").checked,
        custom_tests: customTests,
        extra_requirements: requirements.value,
      }),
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
  $(".workspace").scrollIntoView({behavior:"smooth"});
});

$("#copy-button").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("#result-code").textContent);
  $("#copy-button").textContent = "已复制";
  setTimeout(() => $("#copy-button").textContent = "复制代码", 1200);
});
