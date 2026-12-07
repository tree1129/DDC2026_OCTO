/**
 * OCTO Octopus Mascot ("小八") + Continuum Soft Robotic Arm Digital Twin
 * Renders at 60fps on HTML5 Canvas.
 */

export class OctoStageRenderer {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");

    this.mood = "observing"; // observing | listening | curious | feeding | helping | caring | happy
    this.heldItem = "none";  // none | snack | water | cap | light | fan | page | item
    this.gaze = { x: 0.5, y: 0.45 };

    // Continuum arm target & current state (3 segments + yaw + gripper)
    this.targetArm = { c1: -15, c2: 20, c3: -10, yaw: 0, grip: 0.5 };
    this.currArm = { c1: -15, c2: 20, c3: -10, yaw: 0, grip: 0.5 };

    this.bubbles = Array.from({ length: 12 }, () => ({
      x: Math.random(),
      y: Math.random(),
      r: 2.5 + Math.random() * 5,
      s: 0.0008 + Math.random() * 0.0014
    }));

    this.smokeParticles = Array.from({ length: 14 }, (_, i) => ({
      phase: i * 0.45,
      xOff: (Math.random() - 0.5) * 18
    }));

    this._resize();
    window.addEventListener("resize", () => this._resize());
    requestAnimationFrame((t) => this._render(t));
  }

  _resize() {
    const dpr = window.devicePixelRatio || 1;
    const rect = this.canvas.getBoundingClientRect();
    if (rect.width > 0 && rect.height > 0) {
      this.canvas.width = rect.width * dpr;
      this.canvas.height = rect.height * dpr;
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.w = rect.width;
      this.h = rect.height;
    }
  }

  setGaze(x, y) {
    this.gaze.x = x;
    this.gaze.y = y;
  }

  applyAction(actionData) {
    if (!actionData) return;
    if (actionData.octo_mood) this.mood = actionData.octo_mood;
    if (actionData.held_item) this.heldItem = actionData.held_item;

    const cmd = actionData.arm_command;
    if (!cmd) return;

    if (Array.isArray(cmd.segment_curvatures_deg)) {
      this.targetArm.c1 = cmd.segment_curvatures_deg[0];
      this.targetArm.c2 = cmd.segment_curvatures_deg[1];
      this.targetArm.c3 = cmd.segment_curvatures_deg[2];
    }
    if (typeof cmd.base_yaw_deg === "number") {
      this.targetArm.yaw = cmd.base_yaw_deg;
    }
    if (typeof cmd.gripper_aperture === "number") {
      this.targetArm.grip = cmd.gripper_aperture;
    }

    // Incremental voice jogs ("往左一点", "高一点", "松开夹爪")
    if (cmd.task === "incremental_adjust") {
      if (typeof cmd.yaw_delta === "number") {
        this.targetArm.yaw = Math.max(-45, Math.min(45, this.targetArm.yaw + cmd.yaw_delta));
      }
      if (typeof cmd.pitch_delta === "number") {
        this.targetArm.c2 = Math.max(-30, Math.min(75, this.targetArm.c2 + cmd.pitch_delta));
      }
      if (typeof cmd.reach_delta === "number") {
        this.targetArm.c1 = Math.max(-30, Math.min(65, this.targetArm.c1 + cmd.reach_delta));
      }
      if (typeof cmd.gripper === "number") {
        this.targetArm.grip = cmd.gripper;
      }
    }
  }

  setMood(mood) {
    this.mood = mood;
  }

  _render(ts) {
    const t = ts * 0.001;
    if (!this.w) this._resize();
    const ctx = this.ctx;
    const w = this.w || 680;
    const h = this.h || 410;

    ctx.clearRect(0, 0, w, h);

    // Smoothly interpolate continuum arm state
    const lerp = 0.075;
    this.currArm.c1 += (this.targetArm.c1 - this.currArm.c1) * lerp;
    this.currArm.c2 += (this.targetArm.c2 - this.currArm.c2) * lerp;
    this.currArm.c3 += (this.targetArm.c3 - this.currArm.c3) * lerp;
    this.currArm.yaw += (this.targetArm.yaw - this.currArm.yaw) * lerp;
    this.currArm.grip += (this.targetArm.grip - this.currArm.grip) * 0.12;

    this._drawAmbientBubbles(ctx, w, h, t);
    this._drawDeskFloor(ctx, w, h);
    this._drawOctopusMascot(ctx, w * 0.27, h * 0.56, t);
    this._drawContinuumArm(ctx, w * 0.63, h * 0.83, t);

    requestAnimationFrame((nextTs) => this._render(nextTs));
  }

  _drawAmbientBubbles(ctx, w, h, t) {
    ctx.save();
    for (const b of this.bubbles) {
      b.y -= b.s;
      if (b.y < 0.08) b.y = 0.95;
      const bx = b.x * w + Math.sin(t * 1.5 + b.r) * 8;
      const by = b.y * h;
      ctx.fillStyle = "rgba(139, 116, 234, 0.11)";
      ctx.beginPath();
      ctx.arc(bx, by, b.r, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  _drawDeskFloor(ctx, w, h) {
    ctx.save();
    ctx.fillStyle = "rgba(219, 234, 254, 0.55)";
    ctx.beginPath();
    ctx.ellipse(w * 0.52, h * 0.86, w * 0.42, 26, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  _drawOctopusMascot(ctx, cx, cy, t) {
    const bob = Math.sin(t * 2.3) * 6;
    const ox = cx;
    const oy = cy + bob;

    ctx.save();

    // Listening acoustic wave rings
    if (this.mood === "listening") {
      for (let i = 0; i < 3; i++) {
        const pulse = ((t * 1.4 + i * 0.33) % 1);
        ctx.strokeStyle = `rgba(239, 68, 68, ${(1 - pulse) * 0.45})`;
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.arc(ox, oy - 8, 56 + pulse * 42, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    // 8 Waving Octopus Tentacles
    for (let i = 0; i < 8; i++) {
      const spread = (i - 3.5) * 15;
      const phase = t * 3.1 + i * 0.75;
      const waveX = Math.sin(phase) * 10;
      const waveY = Math.cos(phase * 0.8) * 5;

      ctx.strokeStyle = i % 2 === 0 ? "#8b74ea" : "#9d88f7";
      ctx.lineWidth = 11;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(ox + spread * 0.55, oy + 26);
      ctx.quadraticCurveTo(
        ox + spread * 1.15 + waveX * 0.6,
        oy + 54 + waveY,
        ox + spread * 1.45 + waveX,
        oy + 76 + Math.sin(phase + 1) * 6
      );
      ctx.stroke();

      // Cute suction cup dots
      ctx.fillStyle = "#e9d5ff";
      ctx.beginPath();
      ctx.arc(ox + spread * 1.2 + waveX * 0.7, oy + 63 + waveY * 0.5, 2.6, 0, Math.PI * 2);
      ctx.fill();
    }

    // Octopus Head Dome
    const grad = ctx.createRadialGradient(ox - 16, oy - 24, 10, ox, oy, 62);
    grad.addColorStop(0, "#b4a3ff");
    grad.addColorStop(0.65, "#8b74ea");
    grad.addColorStop(1, "#6f56d9");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.ellipse(ox, oy - 6, 54, 48, 0, 0, Math.PI * 2);
    ctx.fill();

    // Forehead glossy highlight
    ctx.fillStyle = "rgba(255, 255, 255, 0.35)";
    ctx.beginPath();
    ctx.ellipse(ox - 20, oy - 30, 14, 7, -0.45, 0, Math.PI * 2);
    ctx.fill();

    // Rosy Cheeks
    ctx.fillStyle = "rgba(255, 138, 165, 0.55)";
    ctx.beginPath();
    ctx.ellipse(ox - 30, oy + 5, 9, 5.5, 0, 0, Math.PI * 2);
    ctx.ellipse(ox + 30, oy + 5, 9, 5.5, 0, 0, Math.PI * 2);
    ctx.fill();

    // Expressive Eyes
    const happyMood = ["feeding", "helping", "caring", "happy"].includes(this.mood);
    if (happyMood) {
      ctx.strokeStyle = "#1e1b4b";
      ctx.lineWidth = 3.4;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.arc(ox - 18, oy - 4, 8, Math.PI * 1.15, Math.PI * 1.85);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(ox + 18, oy - 4, 8, Math.PI * 1.15, Math.PI * 1.85);
      ctx.stroke();
    } else {
      const lookDx = (this.gaze.x - 0.5) * 8;
      const lookDy = (this.gaze.y - 0.45) * 7;
      for (const side of [-1, 1]) {
        const ex = ox + side * 18;
        const ey = oy - 6;
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(ex, ey, 10.5, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = "#1e1b4b";
        ctx.beginPath();
        ctx.arc(ex + lookDx, ey + lookDy, 5.5, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(ex + lookDx - 2, ey + lookDy - 2, 2, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // Cute Mouth
    ctx.strokeStyle = "#1e1b4b";
    ctx.lineWidth = 2.6;
    ctx.lineCap = "round";
    ctx.beginPath();
    if (this.mood === "curious") {
      ctx.arc(ox, oy + 8, 4.5, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      ctx.arc(ox, oy + 4, 7.5, 0.15 * Math.PI, 0.85 * Math.PI);
      ctx.stroke();
    }

    // Mood Thought Badge above Octopus
    if (this.mood === "curious") {
      ctx.fillStyle = "#ffffff";
      ctx.strokeStyle = "#8b74ea";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(ox + 34, oy - 72, 74, 32, 12);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#4c1d95";
      ctx.font = "bold 12px sans-serif";
      ctx.fillText("💡 点头即懂", ox + 41, oy - 52);
    }

    // Label below mascot
    ctx.fillStyle = "#5b46b8";
    ctx.font = "bold 12.5px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("OCTO 小八 · 意图感知大脑", ox, oy + 102);

    ctx.restore();
  }

  _drawContinuumArm(ctx, baseX, baseY, t) {
    ctx.save();

    // Base Motor Unit (inspired by physical OCTO base)
    ctx.fillStyle = "#475569";
    ctx.beginPath();
    ctx.roundRect(baseX - 42, baseY - 26, 84, 34, 10);
    ctx.fill();

    ctx.fillStyle = "#1e293b";
    ctx.beginPath();
    ctx.roundRect(baseX - 30, baseY - 18, 60, 22, 6);
    ctx.fill();

    // Blue RDK Edge Status LED
    ctx.fillStyle = "#38bdf8";
    ctx.shadowColor = "#38bdf8";
    ctx.shadowBlur = 8;
    ctx.beginPath();
    ctx.arc(baseX + 18, baseY - 7, 3.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;

    // Forward kinematics of 3-segment continuum soft arm
    const segLengths = [68, 66, 54];
    const anglesDeg = [
      this.currArm.c1 + this.currArm.yaw * 0.35 + Math.sin(t * 1.8) * 1.4,
      this.currArm.c2 + Math.cos(t * 1.6) * 1.4,
      this.currArm.c3
    ];

    const spine = [{ x: baseX, y: baseY - 26, ang: -Math.PI / 2 }];
    let px = baseX;
    let py = baseY - 26;
    let heading = -Math.PI / 2;

    const stepsPerSeg = 9;
    for (let s = 0; s < 3; s++) {
      const totalBend = (anglesDeg[s] * Math.PI) / 180;
      const ds = segLengths[s] / stepsPerSeg;
      const dTheta = totalBend / stepsPerSeg;
      for (let k = 0; k < stepsPerSeg; k++) {
        heading += dTheta;
        px += Math.cos(heading) * ds;
        py += Math.sin(heading) * ds;
        spine.push({ x: px, y: py, ang: heading });
      }
    }

    // Draw Soft Knit Sleeve Continuum Body (warm ivory/white ribbed segments like OCTO video!)
    for (let i = 0; i < spine.length; i++) {
      const p = spine[i];
      const radius = 17 - (i / spine.length) * 6.5;
      ctx.fillStyle = i % 2 === 0 ? "#f8fafc" : "#e2e8f0";
      ctx.strokeStyle = "#94a3b8";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.ellipse(p.x, p.y, radius, radius * 0.68, p.ang + Math.PI / 2, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }

    // Wrist Collar & Eye-in-Hand Camera
    const tip = spine[spine.length - 1];
    ctx.save();
    ctx.translate(tip.x, tip.y);
    ctx.rotate(tip.ang);

    // Black wrist mount
    ctx.fillStyle = "#1e293b";
    ctx.beginPath();
    ctx.roundRect(-4, -12, 18, 24, 5);
    ctx.fill();

    // Eye-in-Hand Miniature Camera lens on side of wrist
    ctx.fillStyle = "#0f172a";
    ctx.beginPath();
    ctx.arc(8, -14, 5.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#38bdf8";
    ctx.beginPath();
    ctx.arc(9, -14, 2.3, 0, Math.PI * 2);
    ctx.fill();

    // Soft Foam Gripper Fingers
    const openSpread = 5 + this.currArm.grip * 13;
    ctx.fillStyle = "#334155";
    // Upper finger + soft foam pad
    ctx.beginPath();
    ctx.roundRect(12, -openSpread - 5, 22, 6, 3);
    ctx.fill();
    ctx.fillStyle = "#475569";
    ctx.beginPath();
    ctx.arc(28, -openSpread + 1, 6.5, 0, Math.PI * 2);
    ctx.fill();

    // Lower finger + soft foam pad
    ctx.fillStyle = "#334155";
    ctx.beginPath();
    ctx.roundRect(12, openSpread - 1, 22, 6, 3);
    ctx.fill();
    ctx.fillStyle = "#475569";
    ctx.beginPath();
    ctx.arc(28, openSpread - 1, 6.5, 0, Math.PI * 2);
    ctx.fill();

    // Render Held Item & Interactive Effects!
    this._drawHeldEffect(ctx, t);

    ctx.restore();

    // Caption under arm
    ctx.fillStyle = "#334155";
    ctx.font = "bold 12.5px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(
      `连续体柔性臂数字孪生 (Yaw ${Math.round(this.currArm.yaw)}° | 曲率 [${Math.round(this.currArm.c1)}°, ${Math.round(this.currArm.c2)}°])`,
      baseX,
      baseY + 24
    );

    ctx.restore();
  }

  _drawHeldEffect(ctx, t) {
    if (this.heldItem === "snack") {
      // Golden Potato Chip / Rainbow Marshmallow
      ctx.fillStyle = "#fbbf24";
      ctx.strokeStyle = "#d97706";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.ellipse(38, 0, 13, 9, 0.25, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    } else if (this.heldItem === "water") {
      ctx.fillStyle = "rgba(56, 189, 248, 0.78)";
      ctx.strokeStyle = "#0284c7";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.roundRect(28, -10, 26, 20, 5);
      ctx.fill();
      ctx.stroke();
    } else if (this.heldItem === "cap") {
      ctx.fillStyle = "#ffffff";
      ctx.strokeStyle = "#64748b";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(30, -7, 12, 14, 3);
      ctx.fill();
      ctx.stroke();
    } else if (this.heldItem === "light") {
      // LED Spotlight Cone
      const coneGrad = ctx.createLinearGradient(32, 0, 145, 0);
      coneGrad.addColorStop(0, "rgba(253, 224, 71, 0.72)");
      coneGrad.addColorStop(1, "rgba(253, 224, 71, 0.0)");
      ctx.fillStyle = coneGrad;
      ctx.beginPath();
      ctx.moveTo(32, -5);
      ctx.lineTo(145, -46);
      ctx.lineTo(145, 46);
      ctx.lineTo(32, 5);
      ctx.closePath();
      ctx.fill();
    } else if (this.heldItem === "fan") {
      // White Mini Fan + Dispersing Smoke Wisps
      ctx.fillStyle = "#ffffff";
      ctx.strokeStyle = "#94a3b8";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(36, 0, 11, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      for (const sp of this.smokeParticles) {
        const prog = ((t * 0.9 + sp.phase) % 1);
        ctx.fillStyle = `rgba(148, 163, 184, ${(1 - prog) * 0.45})`;
        ctx.beginPath();
        ctx.arc(48 + prog * 75, sp.xOff * prog, 4 + prog * 7, 0, Math.PI * 2);
        ctx.fill();
      }
    } else if (this.heldItem === "page") {
      ctx.fillStyle = "#fef3c7";
      ctx.strokeStyle = "#d97706";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.roundRect(30, -12, 22, 24, 3);
      ctx.fill();
      ctx.stroke();
    }
  }
}
