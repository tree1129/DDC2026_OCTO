#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OCTO Embodied Intent Agent — Local Edge Server & Hardware Bridge
- HTTP UI & Multimodal Intent API: http://127.0.0.1:8780
- WebSocket Robotic Arm Bridge:    ws://0.0.0.0:8781
"""

import asyncio
import datetime
import json
import mimetypes
import os
import re
import ssl
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import rdk_hardware_driver
except ImportError:
    rdk_hardware_driver = None

try:
    import websockets
    HAS_WEBSOCKETS = True
except ImportError:
    HAS_WEBSOCKETS = False

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

HTTP_PORT = int(os.environ.get("OCTO_HTTP_PORT", "8780"))
HTTPS_PORT = int(os.environ.get("OCTO_HTTPS_PORT", "8443"))
WS_PORT = int(os.environ.get("OCTO_WS_PORT", "8781"))

# Global state for connected hardware bridges & telemetry
CONNECTED_ARM_CLIENTS = set()
WS_LOOP = None
RECENT_COMMANDS = []

# Preset Continuum Soft Arm Action Library (3-segment curvature + base yaw + soft gripper)
ARM_ACTIONS = {
    "FEED_SNACK": {
        "action_id": "FEED_SNACK",
        "label": "夹取零食投喂嘴边",
        "scene": "fun",
        "held_item": "snack",
        "speech": "来啦～张嘴，小八把好吃的稳稳送到嘴边，手不用离开手柄哦！",
        "octo_mood": "feeding",
        "arm_command": {
            "task": "pick_and_feed_mouth",
            "mode": "soft_face_safe",
            "base_yaw_deg": 18.0,
            "segment_curvatures_deg": [32.0, 48.0, -22.0],
            "gripper_aperture": 0.35,
            "gripper_force_limit_n": 0.8,
            "speed_profile": "gentle_approach"
        }
    },
    "HELP_DRINK": {
        "action_id": "HELP_DRINK",
        "label": "柔顺递水到嘴边",
        "scene": "care",
        "held_item": "water",
        "speech": "来喝口水润润嗓子吧，我稳稳托着水瓶递到你嘴边～",
        "octo_mood": "caring",
        "arm_command": {
            "task": "deliver_water_bottle",
            "mode": "soft_face_safe",
            "base_yaw_deg": 12.0,
            "segment_curvatures_deg": [26.0, 44.0, -18.0],
            "gripper_aperture": 0.55,
            "gripper_force_limit_n": 3.5,
            "speed_profile": "ultra_smooth"
        }
    },
    "UNSCREW_CAP": {
        "action_id": "UNSCREW_CAP",
        "label": "协同稳夹拧开瓶盖",
        "scene": "care",
        "held_item": "cap",
        "speech": "我从肩头探过来夹稳瓶盖啦，你单手轻轻一转就能打开，瓶盖我先替你拿着！",
        "octo_mood": "caring",
        "arm_command": {
            "task": "stabilize_and_unscrew_cap",
            "mode": "collaborative_torque",
            "base_yaw_deg": -8.0,
            "segment_curvatures_deg": [40.0, 52.0, 15.0],
            "gripper_aperture": 0.28,
            "gripper_force_limit_n": 4.2,
            "wrist_roll_deg": -120.0,
            "speed_profile": "steady_hold"
        }
    },
    "ADJUST_LIGHT": {
        "action_id": "ADJUST_LIGHT",
        "label": "主动凑近焊点补光",
        "scene": "help",
        "held_item": "light",
        "speech": "看你双手都在忙，我把光递到焊点正上方啦，细节看得更清楚～",
        "octo_mood": "helping",
        "arm_command": {
            "task": "position_work_light",
            "mode": "workspace_hover",
            "base_yaw_deg": -16.0,
            "segment_curvatures_deg": [35.0, 38.0, 28.0],
            "gripper_aperture": 0.30,
            "gripper_force_limit_n": 2.5,
            "speed_profile": "precise_hover"
        }
    },
    "BLOW_FUME": {
        "action_id": "BLOW_FUME",
        "label": "主动吹散焊锡白烟",
        "scene": "help",
        "held_item": "fan",
        "speech": "察觉到冒白烟啦，小风扇已经凑过来替你把烟轻轻吹散！",
        "octo_mood": "helping",
        "arm_command": {
            "task": "extract_solder_fume",
            "mode": "workspace_hover",
            "base_yaw_deg": -10.0,
            "segment_curvatures_deg": [30.0, 45.0, 20.0],
            "gripper_aperture": 0.32,
            "fan_pwm": 0.85,
            "speed_profile": "gentle_sweep"
        }
    },
    "HANDOVER_ITEM": {
        "action_id": "HANDOVER_ITEM",
        "label": "主动接物与递送小物",
        "scene": "help",
        "held_item": "item",
        "speech": "把东西交给我吧，小八替你稳稳拿好！",
        "octo_mood": "happy",
        "arm_command": {
            "task": "compliant_handover",
            "mode": "zero_gravity_assist",
            "base_yaw_deg": 0.0,
            "segment_curvatures_deg": [22.0, 35.0, -5.0],
            "gripper_aperture": 0.70,
            "gripper_force_limit_n": 2.0,
            "speed_profile": "responsive"
        }
    },
    "TURN_PAGE": {
        "action_id": "TURN_PAGE",
        "label": "轻柔翻动书页/琴谱",
        "scene": "fun",
        "held_item": "page",
        "speech": "手不用离开琴键，这一页谱子我悄悄帮你翻过去啦～",
        "octo_mood": "happy",
        "arm_command": {
            "task": "gentle_page_turn",
            "mode": "soft_surface_swipe",
            "base_yaw_deg": -22.0,
            "segment_curvatures_deg": [28.0, 40.0, 12.0],
            "gripper_aperture": 0.15,
            "gripper_force_limit_n": 0.5,
            "speed_profile": "feather_touch"
        }
    },
    "SAFE_RETRACT": {
        "action_id": "SAFE_RETRACT",
        "label": "柔顺收回待机姿态",
        "scene": "idle",
        "held_item": "none",
        "speech": "好嘞，小八先轻轻缩回旁边待命，有需要随时看我或点点头～",
        "octo_mood": "observing",
        "arm_command": {
            "task": "retract_home",
            "mode": "passive_compliant",
            "base_yaw_deg": 0.0,
            "segment_curvatures_deg": [-15.0, 20.0, -10.0],
            "gripper_aperture": 0.50,
            "gripper_force_limit_n": 0.5,
            "speed_profile": "gentle_retract"
        }
    }
}


def infer_local_intent(payload: dict) -> dict:
    """
    Fast on-device multimodal intent resolver (<5ms latency).
    Combines spoken text, head gestures (nod/shake), visual mouth/hand cues, and mealtime context.
    """
    utterance = (payload.get("utterance") or "").strip()
    scene = payload.get("scene") or "fun"
    ctx = payload.get("context") or {}
    gesture = ctx.get("head_gesture") or "none"
    pending_action = ctx.get("pending_action") or ""
    mealtime = bool(ctx.get("mealtime"))
    hands_busy = bool(ctx.get("hands_busy"))
    mouth_open = bool(ctx.get("mouth_open"))

    # 1. Head Gesture Resolution (Nod = Confirm / Context Default; Shake = Cancel / Retract)
    if not utterance and gesture in ("nod", "shake"):
        if gesture == "shake":
            base = dict(ARM_ACTIONS["SAFE_RETRACT"])
            if pending_action:
                base["speech"] = "收到你摇头啦，那我先不打扰你，安静在旁边陪着你～"
            else:
                base["speech"] = "看到你摇头啦，小八马上柔顺退回安全待机位～"
            base["reasoning"] = "视觉捕捉到用户【摇头】手势 → 识别为拒绝/取消意图，机械臂柔顺撤回不打扰。"
            base["confidence"] = 0.95
            base["trigger_source"] = "视觉手势 · 摇头取消"
            return base

        if gesture == "nod":
            if pending_action and pending_action in ARM_ACTIONS:
                chosen = dict(ARM_ACTIONS[pending_action])
                chosen["reasoning"] = f"视觉捕捉到用户【点头】动作 → 确认执行挂起的主动意图【{chosen['label']}】，零语音无感触发！"
                chosen["confidence"] = 0.97
                chosen["trigger_source"] = "视觉手势 · 点头确认"
                return chosen
            # Context-aware direct nod without a pending popup!
            scene_default_map = {
                "fun": ("FEED_SNACK", "看到你在游戏场景下向我【点头】啦 → 默契识别为“再来一口零食”，立刻夹取投喂！"),
                "help": ("ADJUST_LIGHT", "看到你在工作台前向我【点头】啦 → 默契识别为“递上补光辅助”，立刻凑近照亮！"),
                "care": ("UNSCREW_CAP", "看到你向我【点头】示意啦 → 默契识别为“贴身协助拧瓶盖/递水”，马上探过来帮忙！")
            }
            act_key, reason = scene_default_map.get(scene, scene_default_map["fun"])
            if mealtime:
                act_key = "FEED_SNACK"
                reason = "当前正值用餐/补充能量时段，捕捉到你【点头】示意 → 识别为“我要吃一口”，立刻夹取喂食！"
            chosen = dict(ARM_ACTIONS[act_key])
            chosen["reasoning"] = reason
            chosen["confidence"] = 0.93
            chosen["trigger_source"] = "视觉手势 · 默契点头"
            return chosen

    # 2. Proactive Mouth-Open Feeding Cue (no speech needed!)
    if not utterance and mouth_open:
        chosen = dict(ARM_ACTIONS["FEED_SNACK"])
        chosen["speech"] = "看到你张嘴啦！不用开口喊我，薯片已经稳稳送到嘴边咯～"
        chosen["reasoning"] = "视觉检测到用户【张嘴等待投喂】且视线朝前" + ("（同时双手正忙）" if hands_busy else "") + " → 主动触发近身轻柔喂食。"
        chosen["confidence"] = 0.94
        chosen["trigger_source"] = "主动视觉 · 张嘴即喂"
        return chosen

    # 3. Proactive Mealtime / Hunger Suggestion (propose first, let user nod!)
    if not utterance and ctx.get("proactive_tick"):
        if mealtime:
            return {
                "propose_only": True,
                "pending_action": "FEED_SNACK",
                "octo_mood": "curious",
                "speech": "咕噜～察觉到到饭点啦，你双手还在忙，要小八喂你吃口东西垫垫肚子吗？点点头我就递过来～",
                "reasoning": "时间与场景上下文触发【用餐时段 + 持续专注】→ 主动发起无打扰询问，等待用户点头即可执行投喂。",
                "confidence": 0.91,
                "trigger_source": "主动意图 · 到点知饥"
            }

    # 4. Fine-grained incremental posture voice commands (微调机械臂姿态)
    if utterance:
        u = utterance.lower()
        delta_match = {
            "左": ("yaw_delta", -12.0, "往左微调一点点"),
            "右": ("yaw_delta", 12.0, "往右微调一点点"),
            "高": ("pitch_delta", -10.0, "往上抬高一点"),
            "上": ("pitch_delta", -10.0, "往上抬高一点"),
            "低": ("pitch_delta", 10.0, "往下放低一点"),
            "下": ("pitch_delta", 10.0, "往下放低一点"),
            "近": ("reach_delta", 12.0, "再往你身边凑近一点"),
            "远": ("reach_delta", -12.0, "稍微往后退一点保持舒适距离"),
            "松开": ("gripper", 0.85, "轻轻张开柔性夹爪"),
            "张开": ("gripper", 0.85, "轻轻张开柔性夹爪"),
            "夹紧": ("gripper", 0.20, "温柔夹稳目标物体"),
        }
        # Check if it's purely a fine adjustment without a main task keyword
        task_keywords = ["吃", "饿", "零食", "薯片", "棉花糖", "喂", "饭", "水", "渴", "瓶盖", "拧", "光", "灯", "暗", "亮", "烟", "呛", "吹", "风扇", "翻页", "谱", "接", "拿", "停", "回", "休息", "不用"]
        if not any(tk in u for tk in task_keywords):
            for key, (field, val, desc) in delta_match.items():
                if key in u:
                    return {
                        "action_id": "FINE_ADJUST",
                        "label": f"姿态柔顺微调：{desc}",
                        "scene": scene,
                        "octo_mood": "helping",
                        "speech": f"好嘞，已经替你{desc}啦，现在位置刚刚好吗？",
                        "reasoning": f"解析语音空间方位词“{utterance}” → 生成连续体曲率增量控制指令 ({field}={val})。",
                        "confidence": 0.92,
                        "trigger_source": "语音控制 · 空间微调",
                        "arm_command": {
                            "task": "incremental_adjust",
                            "mode": "compliant_jog",
                            field: val
                        }
                    }

        # 5. Semantic Natural Language Intent Classification
        rules = [
            (["停", "回去", "退回", "休息", "不用了", "算了", "取消", "待机", "收回", "别动"], "SAFE_RETRACT",
             "识别到停止/撤回语义 → 立即柔顺收拢连续体机械臂回到安全待机位。"),
            (["拧", "瓶盖", "打不开", "开一下瓶", "单手开"], "UNSCREW_CAP",
             "识别到单手开瓶困难意图 → 肩部/桌面柔性臂探出稳夹瓶盖，配合单手旋拧。"),
            (["渴", "喝水", "喝口", "递水", "水杯", "矿泉水", "饮料"], "HELP_DRINK",
             "识别到饮水需求 → 柔性夹爪稳持水瓶，以贴脸安全模式柔顺递送至嘴边。"),
            (["吃", "饿", "馋", "零食", "薯片", "棉花糖", "投喂", "喂我", "来一口", "到饭点", "吃饭", "肚子"], "FEED_SNACK",
             "识别到进食/补充能量意图 → 腕部相机定位盘中食物，无损夹取并轻柔送到嘴边。"),
            (["烟", "呛", "松香", "吹", "风扇", "排烟", "味道大", "散散"], "BLOW_FUME",
             "识别到焊接起烟/气味不适意图 → 主动夹持排烟小风扇凑近焊点轻轻吹散白烟。"),
            (["光", "灯", "太暗", "看不清", "照一下", "亮一点", "眼睛酸", "焊接"], "ADJUST_LIGHT",
             "识别到工作区光线不足/精细作业意图 → 主动递送补光灯悬停照亮目标区域。"),
            (["翻页", "翻一下", "琴谱", "乐谱", "下一页", "看书"], "TURN_PAGE",
             "识别到双手弹奏/阅读翻页意图 → 以羽量级柔顺接触轻轻翻过书页。"),
            (["接着", "拿着", "递给", "帮我拿", "接一下", "托着", "给我"], "HANDOVER_ITEM",
             "识别到物品交接意图 → 伸出柔性夹爪进入零重力顺应接物模式。"),
            (["点头", "好的", "可以", "来吧", "要", "嗯", "行"], pending_action if pending_action in ARM_ACTIONS else "FEED_SNACK",
             "识别到肯定确认语义 → 执行当前上下文最优协助动作。")
        ]

        for keywords, action_key, reason in rules:
            if any(k in u for k in keywords):
                chosen = dict(ARM_ACTIONS[action_key])
                chosen["reasoning"] = f"语音输入：“{utterance}” → {reason}"
                chosen["confidence"] = 0.95
                chosen["trigger_source"] = "语音交互 · 意图直达"
                return chosen

    return None


def call_optional_llm(payload: dict) -> dict:
    """
    Optional OpenAI-compatible LLM reasoning for complex open-ended natural language.
    Falls back cleanly if no API key is configured or network is unavailable.
    """
    llm_cfg = payload.get("llm_config") or {}
    api_key = (llm_cfg.get("api_key") or os.environ.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        return None

    base_url = (llm_cfg.get("base_url") or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    model = (llm_cfg.get("model") or os.environ.get("OPENAI_MODEL") or "gpt-4o-mini").strip()
    utterance = payload.get("utterance") or ""
    scene = payload.get("scene") or "fun"
    ctx = payload.get("context") or {}

    system_prompt = (
        "你是 OCTO（小八），用户身边温暖有爱、聪明默契的八爪鱼连续体柔性机械臂第三只手。"
        "请根据用户的语音或当前场景上下文，推断用户的真实潜在意图，并从以下动作中选择最合适的一个返回 JSON：\n"
        "可选 action_id: FEED_SNACK(喂食零食/吃饭), HELP_DRINK(递水助饮), UNSCREW_CAP(协同拧瓶盖), "
        "ADJUST_LIGHT(凑近补光), BLOW_FUME(吹散焊烟), TURN_PAGE(轻柔翻页), HANDOVER_ITEM(接物递物), SAFE_RETRACT(收回待机)。\n"
        "严格输出纯 JSON 对象：{\"action_id\": \"...\", \"speech\": \"用第一人称小八的温柔简短回复(35字内)\", \"reasoning\": \"简短意图推理链\"}"
    )
    user_msg = json.dumps({"utterance": utterance, "scene": scene, "context": ctx}, ensure_ascii=False)

    req_body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_msg}
        ],
        "temperature": 0.3
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=req_body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        },
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            content = raw["choices"][0]["message"]["content"]
            match = re.search(r"\{.*\}", content, re.S)
            if match:
                parsed = json.loads(match.group(0))
                act_id = parsed.get("action_id", "HANDOVER_ITEM")
                if act_id in ARM_ACTIONS:
                    chosen = dict(ARM_ACTIONS[act_id])
                    if parsed.get("speech"):
                        chosen["speech"] = parsed["speech"]
                    chosen["reasoning"] = parsed.get("reasoning") or f"LLM 深度理解：“{utterance}” → 映射动作 {act_id}"
                    chosen["confidence"] = 0.96
                    chosen["trigger_source"] = f"大模型推理 ({model})"
                    return chosen
    except Exception as exc:
        print(f"[OCTO LLM Fallback] {exc}")
    return None


def broadcast_to_hardware(packet: dict, rdk_webhook: str = ""):
    """Broadcasts robotic arm control packet to WebSocket hardware bridges & optional HTTP webhook."""
    packet["timestamp"] = round(time.time(), 3)
    RECENT_COMMANDS.append(packet)
    if len(RECENT_COMMANDS) > 30:
        RECENT_COMMANDS.pop(0)

    msg_str = json.dumps(packet, ensure_ascii=False)

    # Direct in-process RDK hardware driver hook (Serial / ROS2 / GPIO)
    if rdk_hardware_driver and packet.get("arm_command"):
        try:
            rdk_hardware_driver.execute_arm_command(
                packet.get("action_id", ""),
                packet["arm_command"],
                packet
            )
        except Exception as exc:
            print(f"[RDK Driver Error] {exc}")

    # Broadcast to connected RDK / ROS2 WebSocket clients
    if HAS_WEBSOCKETS and WS_LOOP and CONNECTED_ARM_CLIENTS:
        async def _send_all():
            dead = []
            for ws in list(CONNECTED_ARM_CLIENTS):
                try:
                    await ws.send(msg_str)
                except Exception:
                    dead.append(ws)
            for d in dead:
                CONNECTED_ARM_CLIENTS.discard(d)
        asyncio.run_coroutine_threadsafe(_send_all(), WS_LOOP)

    # Optional HTTP POST to RDK board endpoint
    if rdk_webhook and rdk_webhook.startswith("http"):
        def _post_webhook():
            try:
                req = urllib.request.Request(
                    rdk_webhook,
                    data=msg_str.encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST"
                )
                urllib.request.urlopen(req, timeout=1.5).read()
            except Exception as exc:
                print(f"[RDK Webhook Warn] {exc}")
        threading.Thread(target=_post_webhook, daemon=True).start()


class OctoRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # Keep console clean

    def _send_json(self, data: dict, status: int = 200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/status":
            now = datetime.datetime.now()
            self._send_json({
                "ok": True,
                "agent": "OCTO Soft Third Hand Agent",
                "ws_port": WS_PORT,
                "connected_rdk_clients": len(CONNECTED_ARM_CLIENTS),
                "server_time": now.strftime("%H:%M:%S"),
                "recent_commands": RECENT_COMMANDS[-5:]
            })
            return

        if path == "/" or path == "":
            file_path = STATIC_DIR / "index.html"
        else:
            rel = path.lstrip("/")
            file_path = (STATIC_DIR / rel).resolve()
            if not str(file_path).startswith(str(STATIC_DIR)):
                self._send_json({"error": "Forbidden"}, 403)
                return

        if not file_path.is_file():
            self._send_json({"error": "Not found"}, 404)
            return

        mime, _ = mimetypes.guess_type(str(file_path))
        content = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        try:
            payload = json.loads(raw_body)
        except Exception:
            payload = {}

        if path == "/api/intent":
            t0 = time.perf_counter()
            result = infer_local_intent(payload)
            if result is None:
                result = call_optional_llm(payload)
            if result is None:
                # Graceful conversational fallback with scene awareness
                utterance = payload.get("utterance") or ""
                result = dict(ARM_ACTIONS["HANDOVER_ITEM"])
                result["propose_only"] = True
                result["pending_action"] = "FEED_SNACK" if payload.get("scene") == "fun" else "ADJUST_LIGHT"
                result["octo_mood"] = "curious"
                result["speech"] = f"小八听到你说“{utterance}”啦～需要我递块零食还是过来搭把手？点个头我就行动！"
                result["reasoning"] = f"收到开放式表达“{utterance}” → 结合当前场景主动追问确认，支持点头无感触发。"
                result["confidence"] = 0.82
                result["trigger_source"] = "多模态对话 · 意图澄清"

            latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            result["latency_ms"] = latency_ms
            result["connected_rdk_clients"] = len(CONNECTED_ARM_CLIENTS)

            if not result.get("propose_only") and "arm_command" in result:
                rdk_webhook = (payload.get("rdk_webhook") or "").strip()
                broadcast_to_hardware({
                    "type": "OCTO_ARM_CMD",
                    "action_id": result.get("action_id"),
                    "label": result.get("label"),
                    "trigger_source": result.get("trigger_source"),
                    "confidence": result.get("confidence"),
                    "arm_command": result["arm_command"]
                }, rdk_webhook=rdk_webhook)

            self._send_json(result)
            return

        if path == "/api/arm/direct":
            action_id = payload.get("action_id", "SAFE_RETRACT")
            chosen = dict(ARM_ACTIONS.get(action_id, ARM_ACTIONS["SAFE_RETRACT"]))
            chosen["trigger_source"] = payload.get("trigger_source", "面板快捷指令")
            chosen["reasoning"] = payload.get("reasoning", f"直接触发预设柔顺动作【{chosen['label']}】。")
            chosen["confidence"] = 0.99
            chosen["latency_ms"] = 1.2
            broadcast_to_hardware({
                "type": "OCTO_ARM_CMD",
                "action_id": chosen["action_id"],
                "label": chosen["label"],
                "trigger_source": chosen["trigger_source"],
                "confidence": chosen["confidence"],
                "arm_command": chosen["arm_command"]
            }, rdk_webhook=(payload.get("rdk_webhook") or "").strip())
            self._send_json(chosen)
            return

        self._send_json({"error": "Unknown endpoint"}, 404)


async def ws_arm_handler(websocket):
    CONNECTED_ARM_CLIENTS.add(websocket)
    await websocket.send(json.dumps({
        "type": "OCTO_HELLO",
        "message": "Connected to OCTO Embodied Intent Agent Bridge"
    }, ensure_ascii=False))
    try:
        async for _ in websocket:
            pass
    finally:
        CONNECTED_ARM_CLIENTS.discard(websocket)


def start_ws_bridge():
    global WS_LOOP
    if not HAS_WEBSOCKETS:
        return
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    WS_LOOP = loop

    async def _runner():
        async with websockets.serve(ws_arm_handler, "0.0.0.0", WS_PORT):
            await asyncio.Future()

    try:
        loop.run_until_complete(_runner())
    except Exception as exc:
        print(f"[WS Bridge Warning] Could not bind port {WS_PORT}: {exc}")


def main():
    if HAS_WEBSOCKETS:
        threading.Thread(target=start_ws_bridge, daemon=True).start()

    # Optional HTTPS server on :8443 for cross-device LAN Camera & Mic permissions
    cert_file = BASE_DIR / "cert.pem"
    key_file = BASE_DIR / "key.pem"
    https_started = False
    if cert_file.is_file() and key_file.is_file():
        try:
            https_srv = ThreadingHTTPServer(("0.0.0.0", HTTPS_PORT), OctoRequestHandler)
            ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ssl_ctx.load_cert_chain(certfile=str(cert_file), keyfile=str(key_file))
            https_srv.socket = ssl_ctx.wrap_socket(https_srv.socket, server_side=True)
            threading.Thread(target=https_srv.serve_forever, daemon=True).start()
            https_started = True
        except Exception as exc:
            print(f"[HTTPS Warning] {exc}")

    server = ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), OctoRequestHandler)
    print("=" * 62)
    print(" 🐙 OCTO Embodied Intent Agent 已启动！")
    print(f" 👉 HTTP 控制台地址  : http://127.0.0.1:{HTTP_PORT}")
    if https_started:
        print(f" 🔐 HTTPS 局域网地址 : https://0.0.0.0:{HTTPS_PORT} (支持跨设备摄像头/语音)")
    if HAS_WEBSOCKETS:
        print(f" 🤖 机械臂硬件桥接   : ws://0.0.0.0:{WS_PORT}")
    print("=" * 62)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n🐙 OCTO Agent 已安全退出。")


if __name__ == "__main__":
    main()
