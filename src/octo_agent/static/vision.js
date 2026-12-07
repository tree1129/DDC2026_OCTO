/**
 * OCTO Real-Time Camera Vision Engine (Dual Mode)
 * - Mode 1: MediaPipe FaceLandmarker (478 3D landmarks) when reachable
 * - Mode 2: Zero-Dependency Pure-JS Optical Feature & Mouth/Skin Tracker (100% offline safe!)
 * Detects:
 *   1. Head Nod (点头确认 / 默契触发)
 *   2. Head Shake (摇头取消 / 柔顺撤回)
 *   3. Mouth Open (张嘴待投喂)
 *   4. Hands / Workspace Motion (双手忙碌状态)
 *   5. Normalized Face X/Y for Octopus eye-gaze tracking!
 */

export class OctoVisionEngine {
  constructor({ videoEl, overlayEl, onGesture, onMetrics }) {
    this.video = videoEl;
    this.overlay = overlayEl;
    this.ctx = overlayEl.getContext("2d");
    this.onGesture = onGesture;
    this.onMetrics = onMetrics;

    this.running = false;
    this.engineMode = "offline-cv"; // "mediapipe" | "offline-cv"
    this.faceLandmarker = null;

    // Offscreen low-res canvas for fast pure-JS vision fallback (160x120)
    this.procCanvas = document.createElement("canvas");
    this.procCanvas.width = 160;
    this.procCanvas.height = 120;
    this.procCtx = this.procCanvas.getContext("2d", { willReadFrequently: true });
    this.prevGray = null;

    // Sliding buffers for gesture recognition (~1.1s @ 30fps)
    this.pitchHistory = [];
    this.yawHistory = [];
    this.mouthOpenSince = 0;
    this.lastGestureAt = 0;
    this.mouthBaseline = 0.08;

    // Smoothed state for UI & Octopus eye contact
    this.facePos = { x: 0.5, y: 0.45, detected: false };
    this.handsBusyScore = 0;
  }

  async start() {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" },
      audio: false
    });
    this.video.srcObject = stream;
    await this.video.play();

    this.overlay.width = this.video.videoWidth || 640;
    this.overlay.height = this.video.videoHeight || 480;
    this.running = true;

    // Try upgrading to MediaPipe 3D FaceLandmarker asynchronously (non-blocking!)
    this._tryLoadMediaPipe();
    requestAnimationFrame(() => this._loop());
  }

  async _tryLoadMediaPipe() {
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 4500);
      const visionPkg = await import("https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/+esm");
      clearTimeout(timer);

      const fileset = await visionPkg.FilesetResolver.forVisionTasks(
        "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm"
      );
      this.faceLandmarker = await visionPkg.FaceLandmarker.createFromOptions(fileset, {
        baseOptions: {
          modelAssetPath:
            "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
          delegate: "GPU"
        },
        runningMode: "VIDEO",
        numFaces: 1
      });
      this.engineMode = "mediapipe";
      console.log("[OCTO Vision] Upgraded to MediaPipe 3D FaceLandmarker");
    } catch (err) {
      this.engineMode = "offline-cv";
      console.log("[OCTO Vision] Using built-in zero-latency local CV engine:", err?.message || err);
    }
  }

  _loop() {
    if (!this.running) return;
    if (this.video.readyState >= 2) {
      if (this.engineMode === "mediapipe" && this.faceLandmarker) {
        this._stepMediaPipe();
      } else {
        this._stepLocalCV();
      }
    }
    requestAnimationFrame(() => this._loop());
  }

  _stepMediaPipe() {
    const now = performance.now();
    const res = this.faceLandmarker.detectForVideo(this.video, now);
    const w = this.overlay.width;
    const h = this.overlay.height;
    this.ctx.clearRect(0, 0, w, h);

    // Also compute lower-frame hand/workspace activity from fast canvas
    const handActivity = this._computeWorkspaceActivity();

    if (res.faceLandmarks && res.faceLandmarks.length > 0) {
      const lm = res.faceLandmarks[0];
      const nose = lm[1];
      const leftEye = lm[33];
      const rightEye = lm[263];
      const forehead = lm[10];
      const chin = lm[152];
      const lipTop = lm[13];
      const lipBot = lm[14];
      const mouthL = lm[78];
      const mouthR = lm[308];

      const faceH = Math.max(0.05, Math.hypot(chin.x - forehead.x, chin.y - forehead.y));
      const faceW = Math.max(0.05, Math.hypot(rightEye.x - leftEye.x, rightEye.y - leftEye.y));
      const eyeMidX = (leftEye.x + rightEye.x) * 0.5;
      const eyeMidY = (leftEye.y + rightEye.y) * 0.5;

      // Normalized pitch & yaw ratios invariant to distance
      const pitchVal = (nose.y - eyeMidY) / faceH;
      const yawVal = (nose.x - eyeMidX) / faceW;

      const mouthW = Math.max(0.02, Math.hypot(mouthR.x - mouthL.x, mouthR.y - mouthL.y));
      const mouthH = Math.hypot(lipBot.x - lipTop.x, lipBot.y - lipTop.y);
      const mar = mouthH / mouthW;

      // Mirrored X for display & Octopus eye contact
      const mirrorX = 1.0 - nose.x;
      this.facePos = { x: mirrorX, y: nose.y, detected: true };

      this._drawFaceHUD(
        (1.0 - Math.max(leftEye.x, rightEye.x)) * w - faceW * w * 0.45,
        forehead.y * h - 18,
        faceW * w * 1.9,
        faceH * h * 1.15,
        (1.0 - nose.x) * w,
        nose.y * h,
        mar > 0.34
      );

      this._evaluateSignals({
        now,
        pitch: pitchVal,
        yaw: -yawVal,
        mouthScore: Math.min(1, mar / 0.45),
        isMouthOpen: mar > 0.35,
        handActivity,
        pitchThresh: 0.095,
        yawThresh: 0.16
      });
    } else {
      this.facePos.detected = false;
      this.onMetrics?.({
        engine: "MediaPipe 3D",
        nodEnergy: 0,
        shakeEnergy: 0,
        mouthScore: 0,
        handsBusy: handActivity > 0.25,
        facePos: this.facePos
      });
    }
  }

  _computeWorkspaceActivity() {
    const pw = this.procCanvas.width;
    const ph = this.procCanvas.height;
    this.procCtx.drawImage(this.video, 0, 0, pw, ph);
    const img = this.procCtx.getImageData(0, 0, pw, ph).data;
    const gray = new Float32Array(pw * ph);
    for (let i = 0, p = 0; i < img.length; i += 4, p++) {
      gray[p] = 0.299 * img[i] + 0.587 * img[i + 1] + 0.114 * img[i + 2];
    }
    let lowerDiff = 0;
    let count = 0;
    if (this.prevGray) {
      for (let y = Math.floor(ph * 0.65); y < ph; y++) {
        for (let x = 0; x < pw; x++) {
          const idx = y * pw + x;
          lowerDiff += Math.abs(gray[idx] - this.prevGray[idx]);
          count++;
        }
      }
    }
    this.prevGray = gray;
    const norm = count > 0 ? Math.min(1, (lowerDiff / count) / 14.0) : 0;
    this.handsBusyScore = this.handsBusyScore * 0.82 + norm * 0.18;
    return this.handsBusyScore;
  }

  _stepLocalCV() {
    const now = performance.now();
    const pw = this.procCanvas.width;
    const ph = this.procCanvas.height;
    this.procCtx.drawImage(this.video, 0, 0, pw, ph);
    const rgba = this.procCtx.getImageData(0, 0, pw, ph).data;

    const gray = new Float32Array(pw * ph);
    let skinSumX = 0;
    let skinSumY = 0;
    let skinCount = 0;
    let minX = pw, maxX = 0, minY = ph, maxY = 0;

    for (let y = 8; y < ph - 10; y++) {
      for (let x = 16; x < pw - 16; x++) {
        const idx = y * pw + x;
        const o = idx * 4;
        const r = rgba[o], g = rgba[o + 1], b = rgba[o + 2];
        gray[idx] = 0.299 * r + 0.587 * g + 0.114 * b;

        // YCbCr skin chrominance test
        const cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b;
        const cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b;
        if (r > 60 && cb >= 77 && cb <= 129 && cr >= 132 && cr <= 176 && y < ph * 0.82) {
          skinSumX += x;
          skinSumY += y;
          skinCount++;
          if (x < minX) minX = x;
          if (x > maxX) maxX = x;
          if (y < minY) minY = y;
          if (y > maxY) maxY = y;
        }
      }
    }

    const w = this.overlay.width;
    const h = this.overlay.height;
    this.ctx.clearRect(0, 0, w, h);

    if (skinCount < 90) {
      this.prevLocalGray = gray;
      this.facePos.detected = false;
      this.onMetrics?.({
        engine: "端侧本地视觉",
        nodEnergy: 0,
        shakeEnergy: 0,
        mouthScore: 0,
        handsBusy: false,
        facePos: this.facePos
      });
      return;
    }

    const cx = skinSumX / skinCount;
    const cy = skinSumY / skinCount;
    const fw = Math.max(26, Math.min(76, (maxX - minX) * 0.82));
    const fh = Math.max(32, Math.min(90, (maxY - minY) * 0.85));

    // Sub-pixel block matching optical flow inside central face feature patch (eyes + nose bridge)
    let bestDx = 0, bestDy = 0;
    if (this.prevLocalGray) {
      const px0 = Math.max(12, Math.round(cx - fw * 0.28));
      const px1 = Math.min(pw - 12, Math.round(cx + fw * 0.28));
      const py0 = Math.max(10, Math.round(cy - fh * 0.26));
      const py1 = Math.min(ph - 12, Math.round(cy + fh * 0.14));

      let minSad = Infinity;
      for (let dy = -5; dy <= 5; dy++) {
        for (let dx = -5; dx <= 5; dx++) {
          let sad = 0;
          for (let y = py0; y <= py1; y += 2) {
            for (let x = px0; x <= px1; x += 2) {
              sad += Math.abs(gray[y * pw + x] - this.prevLocalGray[(y - dy) * pw + (x - dx)]);
            }
          }
          // Slight bias toward zero to suppress flat noise
          sad += (Math.abs(dx) + Math.abs(dy)) * 2.2;
          if (sad < minSad) {
            minSad = sad;
            bestDx = dx;
            bestDy = dy;
          }
        }
      }
    }

    // Integrate damped position from velocity for clean nod/shake wave detection
    this.integPitch = (this.integPitch || 0) * 0.88 + (bestDy / fh);
    this.integYaw = (this.integYaw || 0) * 0.88 + (-bestDx / fw);

    // Mouth dark-cavity detector in lower face third
    const mx0 = Math.max(4, Math.round(cx - fw * 0.22));
    const mx1 = Math.min(pw - 4, Math.round(cx + fw * 0.22));
    const my0 = Math.max(4, Math.round(cy + fh * 0.12));
    const my1 = Math.min(ph - 4, Math.round(cy + fh * 0.36));
    let faceLumSum = 0, faceLumCnt = 0;
    for (let y = Math.max(4, Math.round(cy - fh * 0.2)); y <= Math.min(ph - 4, Math.round(cy)); y += 2) {
      for (let x = mx0; x <= mx1; x += 2) {
        faceLumSum += gray[y * pw + x];
        faceLumCnt++;
      }
    }
    const avgFaceLum = faceLumCnt > 0 ? faceLumSum / faceLumCnt : 130;
    let darkLipPixels = 0, mouthTotal = 0;
    for (let y = my0; y <= my1; y++) {
      for (let x = mx0; x <= mx1; x++) {
        mouthTotal++;
        if (gray[y * pw + x] < avgFaceLum * 0.56) {
          darkLipPixels++;
        }
      }
    }
    const cavityRatio = mouthTotal > 0 ? darkLipPixels / mouthTotal : 0;
    // Adaptive mouth closed baseline
    if (cavityRatio < this.mouthBaseline + 0.08) {
      this.mouthBaseline = this.mouthBaseline * 0.96 + cavityRatio * 0.04;
    }
    const mouthDelta = Math.max(0, cavityRatio - this.mouthBaseline);
    const isMouthOpen = mouthDelta > 0.13;

    // Lower workspace motion
    let lowerDiff = 0, lCnt = 0;
    if (this.prevLocalGray) {
      for (let y = Math.floor(ph * 0.72); y < ph; y += 2) {
        for (let x = 0; x < pw; x += 2) {
          const i = y * pw + x;
          lowerDiff += Math.abs(gray[i] - this.prevLocalGray[i]);
          lCnt++;
        }
      }
    }
    this.prevLocalGray = gray;
    const handAct = lCnt > 0 ? Math.min(1, (lowerDiff / lCnt) / 13.0) : 0;
    this.handsBusyScore = this.handsBusyScore * 0.85 + handAct * 0.15;

    const mirrorCx = 1.0 - cx / pw;
    const normCy = cy / ph;
    this.facePos = {
      x: this.facePos.x * 0.7 + mirrorCx * 0.3,
      y: this.facePos.y * 0.7 + normCy * 0.3,
      detected: true
    };

    const boxW = (fw / pw) * w;
    const boxH = (fh / ph) * h;
    this._drawFaceHUD(
      mirrorCx * w - boxW * 0.5,
      normCy * h - boxH * 0.5,
      boxW,
      boxH,
      mirrorCx * w,
      normCy * h,
      isMouthOpen
    );

    this._evaluateSignals({
      now,
      pitch: this.integPitch,
      yaw: this.integYaw,
      mouthScore: Math.min(1, mouthDelta / 0.22),
      isMouthOpen,
      handActivity: this.handsBusyScore,
      pitchThresh: 0.075,
      yawThresh: 0.085
    });
  }

  _drawFaceHUD(x, y, bw, bh, nx, ny, mouthOpen) {
    const ctx = this.ctx;
    ctx.strokeStyle = mouthOpen ? "#f59e0b" : "#8b74ea";
    ctx.lineWidth = 2.5;
    const r = 14;
    ctx.beginPath();
    ctx.roundRect(x, y, bw, bh, r);
    ctx.stroke();

    // Nose tracking crosshair
    ctx.fillStyle = "#38bdf8";
    ctx.beginPath();
    ctx.arc(nx, ny, 4.5, 0, Math.PI * 2);
    ctx.fill();
  }

  _evaluateSignals({ now, pitch, yaw, mouthScore, isMouthOpen, handActivity, pitchThresh, yawThresh }) {
    this.pitchHistory.push({ t: now, v: pitch });
    this.yawHistory.push({ t: now, v: yaw });

    const windowMs = 1150;
    while (this.pitchHistory.length && now - this.pitchHistory[0].t > windowMs) {
      this.pitchHistory.shift();
    }
    while (this.yawHistory.length && now - this.yawHistory[0].t > windowMs) {
      this.yawHistory.shift();
    }

    const pStats = this._waveStats(this.pitchHistory);
    const yStats = this._waveStats(this.yawHistory);

    const nodEnergy = Math.min(1, pStats.amp / (pitchThresh * 1.25));
    const shakeEnergy = Math.min(1, yStats.amp / (yawThresh * 1.25));

    this.onMetrics?.({
      engine: this.engineMode === "mediapipe" ? "MediaPipe 3D" : "端侧光流视觉",
      nodEnergy,
      shakeEnergy,
      mouthScore,
      handsBusy: handActivity > 0.22,
      facePos: this.facePos
    });

    if (now - this.lastGestureAt < 2300) return;

    // 1. Head Nod detection (clear vertical oscillation & stronger than horizontal shake)
    if (pStats.amp >= pitchThresh && pStats.crossings >= 2 && pStats.amp > yStats.amp * 1.18) {
      this.lastGestureAt = now;
      this.pitchHistory = [];
      this.onGesture?.("nod");
      return;
    }

    // 2. Head Shake detection (clear horizontal oscillation & stronger than vertical nod)
    if (yStats.amp >= yawThresh && yStats.crossings >= 2 && yStats.amp > pStats.amp * 1.2) {
      this.lastGestureAt = now;
      this.yawHistory = [];
      this.onGesture?.("shake");
      return;
    }

    // 3. Sustained Mouth Open (> 580ms) -> proactive feeding!
    if (isMouthOpen) {
      if (!this.mouthOpenSince) {
        this.mouthOpenSince = now;
      } else if (now - this.mouthOpenSince > 580) {
        this.lastGestureAt = now;
        this.mouthOpenSince = 0;
        this.onGesture?.("mouth_open");
      }
    } else {
      this.mouthOpenSince = 0;
    }
  }

  _waveStats(arr) {
    if (arr.length < 8) return { amp: 0, crossings: 0 };
    let sum = 0;
    let min = Infinity;
    let max = -Infinity;
    for (const pt of arr) {
      sum += pt.v;
      if (pt.v < min) min = pt.v;
      if (pt.v > max) max = pt.v;
    }
    const mean = sum / arr.length;
    const deadband = (max - min) * 0.16;
    let crossings = 0;
    let prevSign = 0;
    for (const pt of arr) {
      const d = pt.v - mean;
      const sign = d > deadband ? 1 : d < -deadband ? -1 : 0;
      if (sign !== 0 && prevSign !== 0 && sign !== prevSign) {
        crossings++;
      }
      if (sign !== 0) prevSign = sign;
    }
    return { amp: max - min, crossings };
  }
}
