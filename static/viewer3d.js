/**
 * CarTruth — Lightweight Interactive 3D Studio Vehicle Viewer
 * Uses Three.js when available, and gracefully falls back to a crisp
 * model-accurate SVG studio profile when running strictly offline.
 */

window.CarTruth3D = (function () {
  let activeRenderer = null;
  let activeAnimFrame = null;

  function dispose() {
    if (activeAnimFrame) {
      cancelAnimationFrame(activeAnimFrame);
      activeAnimFrame = null;
    }
    if (activeRenderer) {
      try {
        activeRenderer.dispose();
      } catch (e) {}
      activeRenderer = null;
    }
  }

  function renderStudioSVG(container, bodyType, modelLabel, ch) {
    const isSUV = (bodyType || "").toLowerCase().includes("suv") || (bodyType || "").toLowerCase().includes("mpv");
    const isSedan = (bodyType || "").toLowerCase().includes("sedan");
    const accent = isSUV ? "#F59E0B" : isSedan ? "#38BDF8" : "#C6FF00";

    const pathD = isSUV
      ? "M38 78 L40 44 C42 29 52 22 70 22 L185 22 C200 22 212 29 224 46 L282 49 C292 51 298 58 298 69 L298 78 L260 78 A20 20 0 0 0 220 78 L106 78 A20 20 0 0 0 66 78 L42 78 Z"
      : isSedan
      ? "M28 80 L30 57 L72 51 L108 29 L182 29 L222 51 L284 56 C293 58 297 65 297 76 L294 80 L258 80 A18 18 0 0 0 222 80 L102 80 A18 18 0 0 0 66 80 L33 80 Z"
      : "M46 80 L52 51 C58 35 72 26 94 26 L176 26 C196 26 212 36 226 50 L268 55 C279 57 284 64 284 75 L284 80 L251 80 A18 18 0 0 0 215 80 L107 80 A18 18 0 0 0 71 80 L51 80 Z";

    const engineScore = ch ? ch.engine : 88;
    const suspScore = ch ? ch.suspension : 82;
    const tyreScore = ch ? ch.tires : 78;

    container.innerHTML = `
      <div class="relative w-full h-56 rounded-2xl overflow-hidden border border-slate-700/40 bg-gradient-to-br from-slate-900 via-slate-950 to-slate-900 flex flex-col items-center justify-center p-4">
        <div class="absolute top-3 left-3 flex items-center gap-2">
          <span class="px-2.5 py-0.5 rounded-full text-[10px] font-mono-code font-bold bg-slate-800/90 text-slate-200 border border-slate-700">${(bodyType || "VEHICLE").toUpperCase()} STUDIO VIEW</span>
        </div>
        <div class="absolute top-3 right-3 text-[10px] font-mono-code text-slate-400">
          Engine ${engineScore}% • Susp ${suspScore}% • Tyres ${tyreScore}%
        </div>
        <svg viewBox="0 0 320 112" class="w-full max-w-md h-32">
          <ellipse cx="165" cy="96" rx="125" ry="6" fill="rgba(0,0,0,0.45)" />
          <path d="${pathD}" fill="#172030" stroke="${accent}" stroke-width="2.2" />
          <circle cx="84" cy="80" r="15" fill="#090C11" stroke="${accent}" stroke-width="2.5" />
          <circle cx="84" cy="80" r="5" fill="${accent}" />
          <circle cx="238" cy="80" r="15" fill="#090C11" stroke="${accent}" stroke-width="2.5" />
          <circle cx="238" cy="80" r="5" fill="${accent}" />
        </svg>
        <p class="text-xs text-slate-300 font-medium mt-1">${modelLabel} • Studio Silhouette</p>
      </div>`;
  }

  function mount(containerId, opts) {
    const container = document.getElementById(containerId);
    if (!container) return;
    dispose();

    const bodyType = (opts && opts.bodyType) || "Hatchback";
    const modelLabel = (opts && opts.modelLabel) || "Selected Vehicle";
    const ch = opts && opts.componentHealth;

    if (typeof window.THREE === "undefined") {
      renderStudioSVG(container, bodyType, modelLabel, ch);
      return;
    }

    try {
      const THREE = window.THREE;
      container.innerHTML = "";
      const wrapper = document.createElement("div");
      wrapper.className = "relative w-full h-60 rounded-2xl overflow-hidden border border-slate-700/40 bg-gradient-to-b from-slate-900 to-slate-950";
      container.appendChild(wrapper);

      const width = wrapper.clientWidth || 520;
      const height = wrapper.clientHeight || 240;

      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(36, width / height, 0.1, 100);
      camera.position.set(4.2, 2.1, 4.6);
      camera.lookAt(0, 0.45, 0);

      const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
      renderer.setSize(width, height);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      wrapper.appendChild(renderer.domElement);
      activeRenderer = renderer;

      // Studio lighting
      scene.add(new THREE.AmbientLight(0xffffff, 0.75));
      const keyLight = new THREE.DirectionalLight(0xffffff, 1.35);
      keyLight.position.set(5, 8, 6);
      scene.add(keyLight);
      const rimLight = new THREE.DirectionalLight(0x38bdf8, 0.8);
      rimLight.position.set(-5, 3, -4);
      scene.add(rimLight);

      // Subtle turntable disc
      const discGeo = new THREE.CylinderGeometry(2.35, 2.45, 0.08, 48);
      const discMat = new THREE.MeshStandardMaterial({ color: 0x161f30, metalness: 0.4, roughness: 0.6 });
      const disc = new THREE.Mesh(discGeo, discMat);
      disc.position.y = -0.04;
      scene.add(disc);

      const ringGeo = new THREE.RingGeometry(2.3, 2.36, 48);
      const ringMat = new THREE.MeshBasicMaterial({ color: 0xc6ff00, side: THREE.DoubleSide });
      const ring = new THREE.Mesh(ringGeo, ringMat);
      ring.rotation.x = -Math.PI / 2;
      ring.position.y = 0.01;
      scene.add(ring);

      // Stylized body proportions by vehicle type
      const carGroup = new THREE.Group();
      const isSUV = bodyType.toLowerCase().includes("suv") || bodyType.toLowerCase().includes("mpv");
      const isSedan = bodyType.toLowerCase().includes("sedan");
      const isLux = bodyType.toLowerCase().includes("luxury");

      const bodyColor = isLux ? 0x1e293b : isSUV ? 0x2563eb : isSedan ? 0x475569 : 0x334155;
      const bodyMat = new THREE.MeshStandardMaterial({ color: bodyColor, metalness: 0.65, roughness: 0.25 });
      const glassMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.85, roughness: 0.1 });

      const chassisLen = isSedan ? 3.5 : isSUV ? 3.35 : 2.95;
      const chassisH = isSUV ? 0.68 : 0.52;
      const groundClear = isSUV ? 0.36 : 0.24;

      const lowerBody = new THREE.Mesh(new THREE.BoxGeometry(chassisLen, chassisH, 1.52), bodyMat);
      lowerBody.position.y = groundClear + chassisH / 2;
      carGroup.add(lowerBody);

      const cabinLen = isSUV ? 2.15 : isSedan ? 1.75 : 1.85;
      const cabinH = isSUV ? 0.54 : 0.44;
      const cabin = new THREE.Mesh(new THREE.BoxGeometry(cabinLen, cabinH, 1.34), glassMat);
      cabin.position.set(isSedan ? -0.05 : -0.15, groundClear + chassisH + cabinH / 2 - 0.02, 0);
      carGroup.add(cabin);

      // Headlights & Taillights
      const headMat = new THREE.MeshBasicMaterial({ color: 0xfef08a });
      const tailMat = new THREE.MeshBasicMaterial({ color: 0xef4444 });
      [-0.52, 0.52].forEach((z) => {
        const hl = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.14, 0.28), headMat);
        hl.position.set(chassisLen / 2, groundClear + chassisH * 0.55, z);
        carGroup.add(hl);
        const tl = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.14, 0.28), tailMat);
        tl.position.set(-chassisLen / 2, groundClear + chassisH * 0.6, z);
        carGroup.add(tl);
      });

      // 4 Wheels
      const wheelMat = new THREE.MeshStandardMaterial({ color: 0x090c11, roughness: 0.8 });
      const rimMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.8, roughness: 0.2 });
      const wheelR = isSUV ? 0.34 : 0.28;
      const wheelX = chassisLen * 0.32;
      [
        [wheelX, 0.78],
        [wheelX, -0.78],
        [-wheelX, 0.78],
        [-wheelX, -0.78],
      ].forEach(([wx, wz]) => {
        const tire = new THREE.Mesh(new THREE.CylinderGeometry(wheelR, wheelR, 0.22, 24), wheelMat);
        tire.rotation.x = Math.PI / 2;
        tire.position.set(wx, wheelR, wz);
        carGroup.add(tire);
        const alloy = new THREE.Mesh(new THREE.CylinderGeometry(wheelR * 0.58, wheelR * 0.58, 0.23, 16), rimMat);
        alloy.rotation.x = Math.PI / 2;
        alloy.position.set(wx, wheelR, wz);
        carGroup.add(alloy);
      });

      scene.add(carGroup);

      // Overlay badge & drag-to-rotate
      const overlay = document.createElement("div");
      overlay.className = "pointer-events-none absolute inset-x-3 top-3 flex items-center justify-between text-[10px] font-mono-code";
      overlay.innerHTML = `
        <span class="px-2.5 py-1 rounded-full bg-black/70 text-slate-100 border border-slate-700">3D STUDIO • ${bodyType.toUpperCase()}</span>
        <span class="px-2.5 py-1 rounded-full bg-black/70 text-slate-300 border border-slate-700">Drag to inspect 360°</span>`;
      wrapper.appendChild(overlay);

      const footer = document.createElement("div");
      footer.className = "pointer-events-none absolute inset-x-3 bottom-2.5 flex items-center justify-between text-[11px] text-slate-300";
      footer.innerHTML = `
        <span class="font-semibold">${modelLabel}</span>
        ${ch ? `<span class="font-mono-code text-[10px]">Engine ${ch.engine}% • Brakes ${ch.brakes}% • Tyres ${ch.tires}%</span>` : ""}`;
      wrapper.appendChild(footer);

      let isDragging = false;
      let prevX = 0;
      let manualRot = 0.55;
      wrapper.addEventListener("pointerdown", (e) => { isDragging = true; prevX = e.clientX; });
      window.addEventListener("pointerup", () => { isDragging = false; });
      wrapper.addEventListener("pointermove", (e) => {
        if (!isDragging) return;
        manualRot += (e.clientX - prevX) * 0.01;
        prevX = e.clientX;
      });

      function animate() {
        activeAnimFrame = requestAnimationFrame(animate);
        if (!isDragging) manualRot += 0.0045;
        carGroup.rotation.y = manualRot;
        renderer.render(scene, camera);
      }
      animate();
    } catch (err) {
      renderStudioSVG(container, bodyType, modelLabel, ch);
    }
  }

  return { mount, dispose };
})();
