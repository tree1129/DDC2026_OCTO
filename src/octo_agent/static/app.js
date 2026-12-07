import { OctoVisionEngine } from "./vision.js";
import { OctoStageRenderer } from "./octo_canvas.js";

const state = {
  scene: "fun", // fun | help | care
  proactiveEnabled: true,
  mealtimeActive: false,
  ttsEnabled: true,
  handsBusy: true,
  pendingAction: null,
  listening: false,
  proactivePromptedForMeal: false,
  llmConfig: {
    api_key: localStorage.getItem("octo_api_key") || "",
    base_url: localStorage.getItem("octo_base_url") || "https://api.deepseek.com/v1",
    model: localStorage.getItem("octo_model") || "deepseek-chat"
  },
  rdkWebhook: localStorage.getItem("octo_rdk_webhook") || ""
};

// DOM References
const stageCanvas = document.getElementById("octoStageCanvas");
const octoSpeechText = document.getElementById("octoSpeechText");
const pendingBanner = document.getElementById("pendingBanner");
const pendingLabel = document.getElementById("pendingLabel");
const telemetryPre = document.getElementById("telemetryPre");
const intentFeed = document.getElementById("intentFeed");
const gestureToast = document.getElementById("gestureToast");
const mealtimePill = document.getElementById("mealtimePill");
const mealtimeToggle = document.getElementById("mealtimeToggle");
const rdkCountEl = document.getElementById("rdkCount");

const renderer = new OctoStageRenderer(stageCanvas);

// Mouse fallback for Octopus eye contact when camera isn't active
window.addEventListener("mousemove", (e) => {
  if (!vision || !vision.running) {
    renderer.setGaze(e.clientX / window.innerWidth, e.clientY / window.innerHeight);
  }
});

// 1. Check Real Clock for Mealtime / Late-Night Hackathon Energy Window
function checkNaturalMealtime() {
  const hr = new Date().getHours();
  const min = new Date().getMinutes();
  const hm = hr + min / 60;
  // Breakfast (7-9), Lunch (11.5-13.5), Dinner (17.5-20), or Late-Night Hackathon Crunch (23-6)!
  const isNaturalMealWindow =
    (hm >= 7 && hm <= 9) ||
    (hm >= 11.4 && hm <= 13.5) ||
    (hm >= 17.5 && hm <= 20.2) ||
    hm >= 23 ||
    hm <= 6;
  return isNaturalMealWindow;
}

function updateMealtimeUI(active, triggerProactiveNow = false) {
  state.mealtimeActive = active;
  mealtimeToggle.checked = active;
  if (active) {
    mealtimePill.classList.remove("hidden");
    mealtimePill.innerHTML = `<span class="dot" style="background:#f59e0b"></span> 🍱 用餐/能量补给时段`;
    if (triggerProactiveNow && state.proactiveEnabled) {
      triggerProactiveMealCheck();
    }
  } else {
    mealtimePill.classList.add("hidden");
    state.proactivePromptedForMeal = false;
  }
}

// Speak warmly via Web Speech Synthesis
function speakOcto(text) {
  octoSpeechText.textContent = text;
  if (!state.ttsEnabled || !("speechSynthesis" in window)) return;
  try {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text.replace(/[～~]/g, "，"));
    utter.lang = "zh-CN";
    utter.rate = 1.06;
    utter.pitch = 1.18; // Cute friendly Octopus pitch
    window.speechSynthesis.speak(utter);
  } catch (_) {}
}

function showGestureToast(msg, bg = "rgba(16, 185, 129, 0.94)") {
  gestureToast.textContent = msg;
  gestureToast.style.background = bg;
  gestureToast.classList.add("show");
  clearTimeout(showGestureToast._t);
  showGestureToast._t = setTimeout(() => gestureToast.classList.remove("show"), 2000);
}

function appendIntentLog(res) {
  const timeStr = new Date().toLocaleTimeString("zh-CN", { hour12: false });
  const item = document.createElement("div");
  item.className = "feed-item";
  const title = res.propose_only ? `💡 主动询问：${res.pending_action}` : `🤖 执行：${res.label || res.action_id}`;
  item.innerHTML = `
    <div class="feed-meta">
      <span>${res.trigger_source || "多模态感知"}</span>
      <span>${timeStr} · ${res.latency_ms ?? 1}ms</span>
    </div>
    <div class="feed-title">${title}</div>
    <div class="feed-reason">${res.reasoning || ""}</div>
  `;
  intentFeed.prepend(item);
  while (intentFeed.children.length > 18) {
    intentFeed.removeChild(intentFeed.lastChild);
  }
}

function setPendingProposal(actionKey, desc) {
  state.pendingAction = actionKey;
  if (actionKey) {
    pendingLabel.textContent = desc || `等待你【点个头】确认执行：${actionKey}`;
    pendingBanner.classList.remove("hidden");
    renderer.setMood("curious");
  } else {
    pendingBanner.classList.add("hidden");
  }
}

// Core Multimodal Intent Request to OCTO Backend
async function sendIntentToOcto({ utterance = "", head_gesture = "none", mouth_open = false, proactive_tick = false }) {
  const payload = {
    utterance,
    scene: state.scene,
    context: {
      mealtime: state.mealtimeActive,
      hands_busy: state.handsBusy,
      mouth_open,
      head_gesture,
      pending_action: state.pendingAction,
      proactive_tick
    },
    llm_config: state.llmConfig,
    rdk_webhook: state.rdkWebhook
  };

  try {
    const resp = await fetch("/api/intent", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const res = await resp.json();

    if (typeof res.connected_rdk_clients === "number") {
      rdkCountEl.textContent = res.connected_rdk_clients;
    }

    if (res.propose_only) {
      setPendingProposal(
        res.pending_action,
        "💡 小八猜你想吃东西/需要帮忙：对着镜头【点点头】立刻执行，【摇摇头】取消"
      );
      speakOcto(res.speech);
      appendIntentLog(res);
      return;
    }

    // Action confirmed & dispatched!
    setPendingProposal(null);
    renderer.applyAction(res);
    if (res.speech) speakOcto(res.speech);
    if (res.arm_command) {
      telemetryPre.textContent = JSON.stringify(
        {
          action_id: res.action_id,
          trigger: res.trigger_source,
          confidence: res.confidence,
          arm_command: res.arm_command
        },
        null,
        2
      );
    }
    appendIntentLog(res);
  } catch (err) {
    console.error("[OCTO Intent Error]", err);
  }
}

async function triggerProactiveMealCheck() {
  if (!state.proactiveEnabled) return;
  await sendIntentToOcto({ proactive_tick: true });
}

// 2. Setup Camera Vision Engine
let vision = null;
const startCamBtn = document.getElementById("startCamBtn");
const camPlaceholder = document.getElementById("camPlaceholder");
const visionEngineBadge = document.getElementById("visionEngineBadge");

startCamBtn.addEventListener("click", async () => {
  try {
    startCamBtn.textContent = "正在开启视觉感知...";
    vision = new OctoVisionEngine({
      videoEl: document.getElementById("webcamVideo"),
      overlayEl: document.getElementById("visionOverlay"),
      onGesture: (gestureType) => {
        if (gestureType === "nod") {
          showGestureToast("✅ 识别到【点头】！小八秒懂执行", "rgba(16, 185, 129, 0.95)");
          sendIntentToOcto({ head_gesture: "nod" });
        } else if (gestureType === "shake") {
          showGestureToast("↩️ 识别到【摇头】！已取消/柔顺撤回", "rgba(245, 158, 11, 0.95)");
          sendIntentToOcto({ head_gesture: "shake" });
        } else if (gestureType === "mouth_open") {
          if (state.proactiveEnabled) {
            showGestureToast("👄 检测到【张嘴想吃】！主动夹取投喂", "rgba(139, 116, 234, 0.95)");
            sendIntentToOcto({ mouth_open: true });
          }
        }
      },
      onMetrics: (m) => {
        visionEngineBadge.textContent = m.engine;
        document.getElementById("barNod").style.width = `${Math.round(m.nodEnergy * 100)}%`;
        document.getElementById("barShake").style.width = `${Math.round(m.shakeEnergy * 100)}%`;
        document.getElementById("barMouth").style.width = `${Math.round(m.mouthScore * 100)}%`;
        document.getElementById("valHands").textContent = m.handsBusy ? "忙碌中" : "空闲";
        state.handsBusy = m.handsBusy;
        if (m.facePos?.detected) {
          renderer.setGaze(m.facePos.x, m.facePos.y);
        }
      }
    });
    await vision.start();
    camPlaceholder.classList.add("hidden");
  } catch (err) {
    startCamBtn.textContent = "摄像头权限受限（可用下方模拟按钮）";
    console.warn("Camera error:", err);
  }
});

// Simulation Buttons (for effortless live demo even without camera)
document.getElementById("simNodBtn").addEventListener("click", () => {
  showGestureToast("✅ 触发【点头】信号！小八立刻响应");
  sendIntentToOcto({ head_gesture: "nod" });
});

document.getElementById("simShakeBtn").addEventListener("click", () => {
  showGestureToast("↩️ 触发【摇头】信号！柔顺退回", "rgba(245, 158, 11, 0.95)");
  sendIntentToOcto({ head_gesture: "shake" });
});

document.getElementById("simMouthBtn").addEventListener("click", () => {
  showGestureToast("👄 触发【张嘴待投喂】信号！", "rgba(139, 116, 234, 0.95)");
  sendIntentToOcto({ mouth_open: true });
});

document.getElementById("simMealBtn").addEventListener("click", () => {
  updateMealtimeUI(true, true);
  showGestureToast("🍱 已进入【饭点/饥饿】上下文，点个头试试！", "rgba(234, 88, 12, 0.95)");
});

document.getElementById("confirmPendingBtn").addEventListener("click", () => {
  sendIntentToOcto({ head_gesture: "nod" });
});

document.getElementById("cancelPendingBtn").addEventListener("click", () => {
  sendIntentToOcto({ head_gesture: "shake" });
});

// Scene Switcher Tabs
document.querySelectorAll(".scene-tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".scene-tab").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.scene = btn.dataset.scene;
    const greetMap = {
      fun: "已切换到【For fun 娱乐模式】🎮 打游戏手离不了手柄时，张嘴或点个头我就喂你吃零食～",
      help: "已切换到【For help 贴身副手】🛠️ 双手焊接正忙时，点个头我就递上补光灯，冒烟自动帮你吹散！",
      care: "已切换到【For care 温柔守护】💛 单手不方便拧瓶盖或想喝水时，点个头或说一声，小八马上探过来～"
    };
    speakOcto(greetMap[state.scene]);
  });
});

// Context Toggles
document.getElementById("proactiveToggle").addEventListener("change", (e) => {
  state.proactiveEnabled = e.target.checked;
});
mealtimeToggle.addEventListener("change", (e) => {
  updateMealtimeUI(e.target.checked, e.target.checked);
});
document.getElementById("ttsToggle").addEventListener("change", (e) => {
  state.ttsEnabled = e.target.checked;
});

// 3. Continuous Speech Recognition (Web Speech API) + Text Input
const micBtn = document.getElementById("micBtn");
const voiceInput = document.getElementById("voiceTextInput");
let recognition = null;

const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
if (SpeechRec) {
  recognition = new SpeechRec();
  recognition.lang = "zh-CN";
  recognition.continuous = true;
  recognition.interimResults = true;

  recognition.onstart = () => {
    state.listening = true;
    micBtn.classList.add("listening");
    micBtn.textContent = "🛑 正在倾听语音...";
    renderer.setMood("listening");
  };

  recognition.onresult = (event) => {
    let interim = "";
    let finalTxt = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const tr = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalTxt += tr;
      } else {
        interim += tr;
      }
    }
    if (interim) {
      voiceInput.value = interim;
    }
    if (finalTxt.trim()) {
      voiceInput.value = finalTxt.trim();
      sendIntentToOcto({ utterance: finalTxt.trim() });
      setTimeout(() => {
        if (voiceInput.value === finalTxt.trim()) voiceInput.value = "";
      }, 1200);
    }
  };

  recognition.onend = () => {
    if (state.listening) {
      try {
        recognition.start();
      } catch (_) {}
    } else {
      micBtn.classList.remove("listening");
      micBtn.textContent = "🎙️ 开启语音控制";
      renderer.setMood("observing");
    }
  };

  recognition.onerror = () => {
    state.listening = false;
    micBtn.classList.remove("listening");
    micBtn.textContent = "🎙️ 开启语音控制";
  };
}

micBtn.addEventListener("click", () => {
  if (!recognition) {
    alert("当前浏览器不支持原生 Web Speech 语音识别，建议使用 Chrome 打开或直接输入指令～");
    return;
  }
  if (state.listening) {
    state.listening = false;
    recognition.stop();
  } else {
    window.speechSynthesis?.cancel();
    recognition.start();
  }
});

// Text submit & quick voice chips
function submitTextCommand() {
  const txt = voiceInput.value.trim();
  if (!txt) return;
  sendIntentToOcto({ utterance: txt });
  voiceInput.value = "";
}
document.getElementById("sendTextBtn").addEventListener("click", submitTextCommand);
voiceInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") submitTextCommand();
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    sendIntentToOcto({ utterance: chip.dataset.say });
  });
});

// Direct Robotic Arm Preset Buttons
document.querySelectorAll(".arm-action-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const actionId = btn.dataset.action;
    const resp = await fetch("/api/arm/direct", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action_id: actionId, rdk_webhook: state.rdkWebhook })
    });
    const res = await resp.json();
    setPendingProposal(null);
    renderer.applyAction(res);
    speakOcto(res.speech);
    telemetryPre.textContent = JSON.stringify(
      { action_id: res.action_id, trigger: res.trigger_source, arm_command: res.arm_command },
      null,
      2
    );
    appendIntentLog(res);
  });
});

// Settings Modal (Optional LLM + RDK Hardware Endpoint)
const modal = document.getElementById("settingsModal");
document.getElementById("openSettingsBtn").addEventListener("click", () => {
  document.getElementById("cfgApiKey").value = state.llmConfig.api_key;
  document.getElementById("cfgBaseUrl").value = state.llmConfig.base_url;
  document.getElementById("cfgModel").value = state.llmConfig.model;
  document.getElementById("cfgRdkWebhook").value = state.rdkWebhook;
  modal.classList.remove("hidden");
});
document.getElementById("closeSettingsBtn").addEventListener("click", () => modal.classList.add("hidden"));
document.getElementById("saveSettingsBtn").addEventListener("click", () => {
  state.llmConfig.api_key = document.getElementById("cfgApiKey").value.trim();
  state.llmConfig.base_url = document.getElementById("cfgBaseUrl").value.trim();
  state.llmConfig.model = document.getElementById("cfgModel").value.trim();
  state.rdkWebhook = document.getElementById("cfgRdkWebhook").value.trim();
  localStorage.setItem("octo_api_key", state.llmConfig.api_key);
  localStorage.setItem("octo_base_url", state.llmConfig.base_url);
  localStorage.setItem("octo_model", state.llmConfig.model);
  localStorage.setItem("octo_rdk_webhook", state.rdkWebhook);
  modal.classList.add("hidden");
  showGestureToast("✅ 已保存大模型与硬件桥接配置");
});

// Initialize natural mealtime detection & initial proactive greeting after 2.2s
const naturalMeal = checkNaturalMealtime();
updateMealtimeUI(naturalMeal, false);
if (naturalMeal) {
  setTimeout(() => {
    if (!state.pendingAction && state.proactiveEnabled) {
      triggerProactiveMealCheck();
    }
  }, 2200);
}
