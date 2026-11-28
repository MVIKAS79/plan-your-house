import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import * as BufferGeometryUtils from 'three/addons/utils/BufferGeometryUtils.js';

const P = (x, y, h = 0) => new THREE.Vector3(x, h, -y);

function makeOakTexture() {
  const c = document.createElement('canvas');
  c.width = 512; c.height = 512;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#B88D5E';
  ctx.fillRect(0, 0, 512, 512);
  let seed = 42;
  const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
  const rows = 8;
  const rh = 512 / rows;
  for (let r = 0; r < rows; r++) {
    const y0 = r * rh;
    let x = -(r * 73) % 160;
    while (x < 512) {
      const pw = 150 + Math.floor(rnd() * 60);
      const tone = 0.88 + rnd() * 0.24;
      const R = Math.min(255, Math.round(182 * tone));
      const G = Math.min(255, Math.round(138 * tone));
      const B = Math.min(255, Math.round(92 * tone));
      ctx.fillStyle = `rgb(${R},${G},${B})`;
      ctx.fillRect(x + 1, y0 + 1, pw - 2, rh - 2);
      ctx.strokeStyle = 'rgba(72,44,20,0.12)';
      ctx.lineWidth = 1;
      for (let g = 0; g < 6; g++) {
        const gy = y0 + 4 + rnd() * (rh - 8);
        ctx.beginPath();
        ctx.moveTo(x + 2, gy);
        ctx.bezierCurveTo(x + pw * 0.35, gy + (rnd() - 0.5) * 4, x + pw * 0.7, gy + (rnd() - 0.5) * 4, x + pw - 2, gy);
        ctx.stroke();
      }
      ctx.fillStyle = 'rgba(55,34,16,0.34)';
      ctx.fillRect(x, y0, pw, 1.5);
      ctx.fillRect(x, y0, 1.5, rh);
      x += pw;
    }
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 3);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeTileTexture(baseHex = '#ECEFF3', groutHex = '#CBD5E1', cells = 4) {
  const c = document.createElement('canvas');
  c.width = 512; c.height = 512;
  const ctx = c.getContext('2d');
  ctx.fillStyle = baseHex;
  ctx.fillRect(0, 0, 512, 512);
  let seed = 109;
  const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
  const step = 512 / cells;
  for (let iy = 0; iy < cells; iy++) {
    for (let ix = 0; ix < cells; ix++) {
      const shade = Math.round((rnd() - 0.5) * 10);
      ctx.fillStyle = shade >= 0 ? `rgba(255,255,255,${shade * 0.015})` : `rgba(15,23,42,${-shade * 0.012})`;
      ctx.fillRect(ix * step + 3, iy * step + 3, step - 6, step - 6);
    }
  }
  ctx.strokeStyle = groutHex;
  ctx.lineWidth = 4;
  for (let i = 0; i <= cells; i++) {
    const p = i * step;
    ctx.beginPath(); ctx.moveTo(p, 0); ctx.lineTo(p, 512); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, p); ctx.lineTo(512, p); ctx.stroke();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 3);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makePlasterTexture(hex = '#F4F2ED') {
  const c = document.createElement('canvas');
  c.width = 256; c.height = 256;
  const ctx = c.getContext('2d');
  ctx.fillStyle = hex;
  ctx.fillRect(0, 0, 256, 256);
  let seed = 17;
  const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
  for (let i = 0; i < 1600; i++) {
    ctx.fillStyle = rnd() > 0.5 ? 'rgba(0,0,0,0.018)' : 'rgba(255,255,255,0.028)';
    ctx.fillRect(rnd() * 256, rnd() * 256, 2, 2);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(2, 2);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeGroundTexture() {
  const c = document.createElement('canvas');
  c.width = 512; c.height = 512;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#DFE6EA';
  ctx.fillRect(0, 0, 512, 512);
  ctx.strokeStyle = 'rgba(100,116,139,0.12)';
  ctx.lineWidth = 1;
  for (let p = 0; p < 512; p += 64) {
    ctx.beginPath(); ctx.moveTo(p, 0); ctx.lineTo(p, 512); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, p); ctx.lineTo(512, p); ctx.stroke();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(14, 14);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export class House3DEngine {
  constructor(canvas, hudEls) {
    this.canvas = canvas;
    this.hud = hudEls;
    this.mode = 'orbit';

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color('#EBF0F5');
    this.scene.fog = new THREE.Fog('#EBF0F5', 42, 95);

    this.camera = new THREE.PerspectiveCamera(48, 16 / 9, 0.08, 160);
    this.camera.position.set(10, 12, 12);

    this.renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      preserveDrawingBuffer: true,
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.06;

    this.orbit = new OrbitControls(this.camera, canvas);
    this.orbit.enableDamping = true;
    this.orbit.dampingFactor = 0.08;
    this.orbit.maxPolarAngle = Math.PI * 0.48;
    this.orbit.minDistance = 3;
    this.orbit.maxDistance = 55;

    // Bright daylight architectural lighting
    this.scene.add(new THREE.HemisphereLight(0xfdfbf7, 0xb8c4d0, 0.85));
    const sun = new THREE.DirectionalLight(0xfff7ea, 1.45);
    sun.position.set(-14, 22, 16);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    sun.shadow.bias = -0.0005;
    sun.shadow.normalBias = 0.02;
    this.sun = sun;
    this.scene.add(sun);
    this.scene.add(sun.target);

    const fill = new THREE.DirectionalLight(0xdce8fa, 0.55);
    fill.position.set(16, 12, -14);
    this.scene.add(fill);

    const ground = new THREE.Mesh(
      new THREE.PlaneGeometry(140, 140),
      new THREE.MeshStandardMaterial({ map: makeGroundTexture(), roughness: 0.96, metalness: 0.0 })
    );
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.025;
    ground.receiveShadow = true;
    this.scene.add(ground);

    this.houseGroup = new THREE.Group();
    this.scene.add(this.houseGroup);

    this.floorFinishMode = 'oak';
    this.walnutTarget = 0;
    this.walnutVal = 0;
    this.oakTint = new THREE.Color('#ffffff');
    this.walnutTint = new THREE.Color('#6f4730');
    this.tileTint = new THREE.Color('#e6e2da');
    this.floorMat = null;
    this.woodTex = makeOakTexture();
    this.tileTex = makeTileTexture('#E9ECEF', '#CBD5E1', 4);
    this.roofGroup = null;
    this.showRoof = false;

    this.planModel = null;
    this.isArchitectural = false;
    this.minimapImg = null;
    this.minimapCanvas = null;
    this.state = { x: 0, y: 0, yaw: 0, pitch: -0.04, target: null, stuck: 0, walked: 0 };
    this.hudState = { zone: null, seen: new Set(), toastT: -9, chipT: -9, rippleT: -9, rx: 0, ry: 0 };
    this.simT = 0;

    this._bindInputs();
    this.resize();
    window.addEventListener('resize', () => this.resize());
    if (window.ResizeObserver && canvas.parentElement) {
      this._ro = new ResizeObserver(() => this.resize());
      this._ro.observe(canvas.parentElement);
    }

    this._lastT = performance.now();
    const tick = (now) => {
      const dt = Math.min(0.05, (now - this._lastT) / 1000);
      this._lastT = now;
      this.step(dt);
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  resize() {
    const parent = this.canvas.parentElement;
    let w = parent ? parent.clientWidth : window.innerWidth;
    let h = parent ? parent.clientHeight : window.innerHeight;
    if (w < 40) w = Math.max(320, window.innerWidth * 0.65);
    if (h < 40) h = Math.max(240, window.innerHeight * 0.72);
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.fov = this.mode === 'walk' ? (w < h ? 70 : 60) : 46;
    this.camera.updateProjectionMatrix();
  }

  clear() {
    this._clearHouse();
    this.planModel = null;
    this.isArchitectural = false;
    this.minimapImg = null;
    this.minimapCanvas = null;
    this.hudState = { zone: null, seen: new Set(), toastT: -9, chipT: -9, rippleT: -9, rx: 0, ry: 0 };
    if (this.hud?.count) this.hud.count.textContent = '0/0';
    if (this.hud?.dots) this.hud.dots.innerHTML = '';
    if (this.hud?.toast) this.hud.toast.style.opacity = '0';
    if (this.hud?.mapCanvas) {
      const ctx = this.hud.mapCanvas.getContext('2d');
      ctx.clearRect(0, 0, this.hud.mapCanvas.width, this.hud.mapCanvas.height);
    }
  }

  // Legacy uploaded 2D trace loader preserved intact for imported image mode
  loadPlan(planModel, sourceImg) {
    this.planModel = planModel;
    this.isArchitectural = false;
    this.minimapImg = null;
    this._clearHouse();

    const { walls, floorGrid, bounds, wallHeightM } = planModel;
    const cx = (bounds[0] + bounds[2]) * 0.5;
    const cy = (bounds[1] + bounds[3]) * 0.5;
    const span = Math.max(bounds[2] - bounds[0], bounds[3] - bounds[1], 8);

    this._aimSun(cx, cy, span);

    const floorTex = makeOakTexture();
    const initMat = (planModel.style?.floor_material || 'oak').toLowerCase();
    this.floorFinishMode = initMat.includes('walnut') ? 'walnut' : 'oak';
    this.walnutTarget = this.floorFinishMode === 'walnut' ? 1 : 0;
    this.walnutVal = this.walnutTarget;
    this.floorMat = new THREE.MeshStandardMaterial({
      map: floorTex,
      roughness: 0.62,
      metalness: 0.04,
      color: this.walnutVal ? this.walnutTint : this.oakTint,
    });
    const slabMat = new THREE.MeshStandardMaterial({ color: '#94A3B8', roughness: 0.9 });

    const slab = new THREE.Mesh(new THREE.BoxGeometry(span * 1.4, 0.08, span * 1.4), slabMat);
    slab.position.set(cx, -0.055, -cy);
    slab.receiveShadow = true;
    this.houseGroup.add(slab);

    if (floorGrid && floorGrid.length) {
      const geos = [];
      for (const box of floorGrid) {
        const w = box[2] - box[0];
        const l = box[3] - box[1];
        const g = new THREE.BoxGeometry(w, 0.04, l);
        g.translate((box[0] + box[2]) * 0.5, -0.015, -(box[1] + box[3]) * 0.5);
        geos.push(g);
      }
      const merged = BufferGeometryUtils.mergeGeometries(geos);
      const floorMesh = new THREE.Mesh(merged, this.floorMat);
      floorMesh.receiveShadow = true;
      this.houseGroup.add(floorMesh);
    }

    const wallMat = new THREE.MeshStandardMaterial({ map: makePlasterTexture('#F5F2EB'), roughness: 0.88 });
    const wallTopMat = new THREE.MeshStandardMaterial({ color: '#334155', roughness: 0.7 });
    const wallGeos = [];
    const capGeos = [];

    for (const wall of walls) {
      const dx = wall.end[0] - wall.start[0];
      const dy = wall.end[1] - wall.start[1];
      const len = Math.hypot(dx, dy);
      if (len < 0.05) continue;
      const mx = (wall.start[0] + wall.end[0]) * 0.5;
      const my = (wall.start[1] + wall.end[1]) * 0.5;
      const angle = Math.atan2(dy, dx);

      const g = new THREE.BoxGeometry(len, wall.height, wall.thickness);
      g.rotateY(angle);
      g.translate(mx, wall.height * 0.5, -my);
      wallGeos.push(g);

      const cg = new THREE.BoxGeometry(len + 0.01, 0.03, wall.thickness + 0.01);
      cg.rotateY(angle);
      cg.translate(mx, wall.height + 0.015, -my);
      capGeos.push(cg);
    }

    if (wallGeos.length) {
      const wm = new THREE.Mesh(BufferGeometryUtils.mergeGeometries(wallGeos), wallMat);
      wm.castShadow = true;
      wm.receiveShadow = true;
      this.houseGroup.add(wm);
      this.houseGroup.add(new THREE.Mesh(BufferGeometryUtils.mergeGeometries(capGeos), wallTopMat));
    }

    this._buildRoof(bounds[0], bounds[1], bounds[2], bounds[3], wallHeightM);
    this._buildMinimap(planModel, sourceImg);
    this._resetWalkHudState(planModel.start[0], planModel.start[1], 0.35, planModel.rooms.length);
    this.setMode(this.mode);
  }

  // Full Architectural 3D Scene Builder from validated `model_3d.json`
  loadArchitecturalPlan(model3d, minimapImg = null) {
    this.planModel = {
      bounds: [model3d.bounds.x0, model3d.bounds.y0, model3d.bounds.x1, model3d.bounds.y1],
      minimapBounds: model3d.minimap?.bounds || [model3d.bounds.x0, model3d.bounds.y0, model3d.bounds.x1, model3d.bounds.y1],
      wallHeightM: model3d.wall_height_m || 2.9,
      planWidthM: model3d.bounds.width_m,
      planHeightM: model3d.bounds.length_m,
      walls: model3d.walls || [],
      openings: model3d.openings || [],
      rooms: model3d.rooms || [],
      fixtures: model3d.fixtures || [],
      navigation: model3d.navigation || {},
      style: model3d.style || {},
      plot: model3d.plot || {},
      start: model3d.navigation?.start || [1.5, 1.5],
      startYaw: model3d.navigation?.start_yaw ?? 0.25,
    };
    this.isArchitectural = true;
    this.minimapImg = minimapImg;
    this._clearHouse();

    const { bounds, wallHeightM, walls, openings, rooms, fixtures, style, plot } = this.planModel;
    const fx0 = bounds[0], fy0 = bounds[1], fx1 = bounds[2], fy1 = bounds[3];
    const fw = fx1 - fx0, fl = fy1 - fy0;
    const cx = (fx0 + fx1) * 0.5;
    const cy = (fy0 + fy1) * 0.5;
    const span = Math.max(fw, fl, 8);

    this._aimSun(cx, cy, span);

    // 1. Site Lawn Parcel + Architectural Foundation Plinth
    const pw = plot.width_m || fw + 1.8;
    const pl = plot.length_m || fl + 1.8;
    const lawn = new THREE.Mesh(
      new THREE.BoxGeometry(pw + 1.2, 0.03, pl + 1.2),
      new THREE.MeshStandardMaterial({ color: '#D3DFCC', roughness: 0.95 })
    );
    lawn.position.set(cx, -0.02, -cy);
    lawn.receiveShadow = true;
    this.houseGroup.add(lawn);

    const plinth = new THREE.Mesh(
      new THREE.BoxGeometry(fw + 0.34, 0.09, fl + 0.34),
      new THREE.MeshStandardMaterial({ color: '#9CA3AF', roughness: 0.85 })
    );
    plinth.position.set(cx, -0.045, -cy);
    plinth.receiveShadow = true;
    this.houseGroup.add(plinth);

    // 2. Per-Room Floor Finishes (Oak / Walnut / Tile / Paver / Concrete / Marble)
    const initFloor = (style.floor_material || 'wood').toLowerCase();
    this.floorFinishMode = initFloor.includes('walnut') ? 'walnut' : (initFloor.includes('tile') ? 'tile' : 'oak');
    this.walnutTarget = this.floorFinishMode === 'walnut' ? 1 : 0;
    this.walnutVal = this.walnutTarget;

    this.floorMat = new THREE.MeshStandardMaterial({
      map: this.floorFinishMode === 'tile' ? this.tileTex : this.woodTex,
      roughness: 0.58,
      metalness: 0.04,
      color: this.floorFinishMode === 'walnut' ? this.walnutTint : this.oakTint,
    });
    const wetTileMat = new THREE.MeshStandardMaterial({ map: makeTileTexture('#E7EEF2', '#CBD5E1', 5), roughness: 0.42 });
    const kitTileMat = new THREE.MeshStandardMaterial({ map: makeTileTexture('#EFECE6', '#CBD5E1', 4), roughness: 0.48 });
    const paverMat = new THREE.MeshStandardMaterial({ map: makeTileTexture('#CBD5C0', '#94A392', 3), roughness: 0.82 });
    const parkMat = new THREE.MeshStandardMaterial({ map: makeTileTexture('#CBD5E1', '#94A3B8', 2), roughness: 0.90 });

    const woodGeos = [];
    const wetGeos = [];
    const kitGeos = [];
    const paverGeos = [];
    const parkGeos = [];

    for (const rm of rooms) {
      const [x0, y0, x1, y1] = rm.rect;
      const rw = x1 - x0, rl = y1 - y0;
      if (rw <= 0.05 || rl <= 0.05) continue;
      const g = new THREE.BoxGeometry(rw, 0.025, rl);
      g.translate((x0 + x1) * 0.5, 0.008, -(y0 + y1) * 0.5);
      const fm = rm.floor_material || rm.floor || 'oak';
      if (rm.type === 'bathroom' || rm.type === 'utility') wetGeos.push(g);
      else if (rm.type === 'kitchen') kitGeos.push(g);
      else if (rm.type === 'balcony' || fm === 'paver') paverGeos.push(g);
      else if (rm.type === 'parking' || fm === 'concrete') parkGeos.push(g);
      else woodGeos.push(g);
    }

    const addFloorBatch = (geos, mat) => {
      if (!geos.length) return;
      const m = new THREE.Mesh(BufferGeometryUtils.mergeGeometries(geos), mat);
      m.receiveShadow = true;
      this.houseGroup.add(m);
    };
    addFloorBatch(woodGeos, this.floorMat);
    addFloorBatch(wetGeos, wetTileMat);
    addFloorBatch(kitGeos, kitTileMat);
    addFloorBatch(paverGeos, paverMat);
    addFloorBatch(parkGeos, parkMat);

    // 3. Sliced Walls Around Doors, Windows, Sliders & Garage Doors
    const wallColor = style.wall_color_hex || '#F4F2ED';
    const extWallMat = new THREE.MeshStandardMaterial({ map: makePlasterTexture(wallColor), roughness: 0.84 });
    const intWallMat = new THREE.MeshStandardMaterial({ map: makePlasterTexture(wallColor), roughness: 0.86 });
    const capMat = new THREE.MeshStandardMaterial({ color: '#1E293B', roughness: 0.65 });

    const extGeos = [];
    const intGeos = [];
    const capGeos = [];

    for (const w of walls) {
      const horiz = Math.abs(w.start[1] - w.end[1]) < 1e-5;
      const coord = horiz ? w.start[1] : w.start[0];
      const wlo = horiz ? Math.min(w.start[0], w.end[0]) - (w.ext_start || 0) : Math.min(w.start[1], w.end[1]) - (w.ext_start || 0);
      const whi = horiz ? Math.max(w.start[0], w.end[0]) + (w.ext_end || 0) : Math.max(w.start[1], w.end[1]) + (w.ext_end || 0);
      const wh = w.height || wallHeightM;
      const wt = w.thickness;
      const targetList = w.kind === 'exterior' ? extGeos : intGeos;

      const ops = openings.filter((o) => o.wall === w.id).sort((a, b) => a.lo - b.lo);
      let cur = wlo;

      const pushBox = (s0, s1, h0, h1, list = targetList, extraT = 0) => {
        const slen = s1 - s0;
        const sh = h1 - h0;
        if (slen <= 0.015 || sh <= 0.015) return;
        const smid = (s0 + s1) * 0.5;
        const hmid = (h0 + h1) * 0.5;
        const g = horiz
          ? new THREE.BoxGeometry(slen, sh, wt + extraT)
          : new THREE.BoxGeometry(wt + extraT, sh, slen);
        if (horiz) g.translate(smid, hmid, -coord);
        else g.translate(coord, hmid, -smid);
        list.push(g);
      };

      for (const op of ops) {
        if (op.lo > cur + 0.015) {
          pushBox(cur, op.lo, 0, wh);
          pushBox(cur, op.lo, wh, wh + 0.025, capGeos, 0.012);
        }
        // Sill wall below windows
        if (op.sill > 0.02) {
          pushBox(op.lo, op.hi, 0, op.sill);
        }
        // Lintel/Header wall above openings
        if (op.head < wh - 0.02) {
          pushBox(op.lo, op.hi, op.head, wh);
          pushBox(op.lo, op.hi, wh, wh + 0.025, capGeos, 0.012);
        }
        cur = Math.max(cur, op.hi);
      }

      if (whi > cur + 0.015) {
        pushBox(cur, whi, 0, wh);
        pushBox(cur, whi, wh, wh + 0.025, capGeos, 0.012);
      }
    }

    if (extGeos.length) {
      const m = new THREE.Mesh(BufferGeometryUtils.mergeGeometries(extGeos), extWallMat);
      m.castShadow = true; m.receiveShadow = true;
      this.houseGroup.add(m);
    }
    if (intGeos.length) {
      const m = new THREE.Mesh(BufferGeometryUtils.mergeGeometries(intGeos), intWallMat);
      m.castShadow = true; m.receiveShadow = true;
      this.houseGroup.add(m);
    }
    if (capGeos.length) {
      this.houseGroup.add(new THREE.Mesh(BufferGeometryUtils.mergeGeometries(capGeos), capMat));
    }

    // 4. Doors, Windows, Sliding Glass Balcony Doors, Garage Door & Balcony Railings
    this._buildOpenings3D(walls, openings);

    // 5. Detailed 3D Furniture & Appliances (if show_furniture !== false)
    if (style.show_furniture !== false) {
      this._buildFixtures3D(fixtures, style);
    }

    // 6. Roof Assembly + Minimap + Walk Inside Initialization
    this._buildRoof(fx0, fy0, fx1, fy1, wallHeightM);
    if (!minimapImg) {
      this._buildMinimap(this.planModel, null);
    }
    this._resetWalkHudState(
      this.planModel.start[0],
      this.planModel.start[1],
      this.planModel.startYaw ?? 0.25,
      rooms.length
    );
    this.setMode(this.mode);
  }

  _aimSun(cx, cy, span) {
    this.sun.position.set(cx - span * 0.9, span * 1.25, -cy + span * 0.85);
    this.sun.target.position.set(cx, 0, -cy);
    const d = span * 1.15;
    this.sun.shadow.camera.left = -d;
    this.sun.shadow.camera.right = d;
    this.sun.shadow.camera.top = d;
    this.sun.shadow.camera.bottom = -d;
    this.sun.shadow.camera.near = 1;
    this.sun.shadow.camera.far = span * 4.5;
    this.sun.shadow.camera.updateProjectionMatrix();
  }

  _resetWalkHudState(sx, sy, syaw, nRooms) {
    this.state = { x: sx, y: sy, yaw: syaw, pitch: -0.04, target: null, stuck: 0, walked: 0 };
    const startZone = this._zoneAt(sx, sy) || 'Living Room';
    this.hudState = {
      zone: startZone,
      seen: new Set([startZone]),
      toastT: this.simT,
      chipT: this.simT,
      rippleT: -9,
      rx: 0,
      ry: 0,
    };
    if (this.hud?.toastName) this.hud.toastName.textContent = startZone.toUpperCase();
    if (this.hud?.count) this.hud.count.textContent = `1/${Math.max(1, nRooms)}`;
    if (this.hud?.dots) {
      this.hud.dots.innerHTML = '';
      for (let i = 0; i < Math.max(1, nRooms); i++) {
        const d = document.createElement('span');
        d.className = 'dot' + (i === 0 ? ' on' : '');
        this.hud.dots.appendChild(d);
      }
    }
  }

  _buildOpenings3D(walls, openings) {
    const wallsById = Object.fromEntries(walls.map((w) => [w.id, w]));
    const frameDark = new THREE.MeshStandardMaterial({ color: '#334155', roughness: 0.45, metalness: 0.2 });
    const entryWood = new THREE.MeshStandardMaterial({ color: '#78350F', roughness: 0.55 });
    const doorWhite = new THREE.MeshStandardMaterial({ color: '#F8FAFC', roughness: 0.50 });
    const brassMat = new THREE.MeshStandardMaterial({ color: '#D97706', metalness: 0.75, roughness: 0.25 });
    const glassMat = new THREE.MeshStandardMaterial({
      color: '#BAE6FD',
      transparent: true,
      opacity: 0.36,
      roughness: 0.08,
      metalness: 0.15,
      side: THREE.DoubleSide,
    });
    const garageMat = new THREE.MeshStandardMaterial({ color: '#CBD5E1', roughness: 0.55, metalness: 0.15 });

    for (const op of openings) {
      const w = wallsById[op.wall];
      if (!w) continue;
      const horiz = Math.abs(w.start[1] - w.end[1]) < 1e-5;
      const coord = horiz ? w.start[1] : w.start[0];
      const len = op.hi - op.lo;
      const mid = (op.lo + op.hi) * 0.5;
      const wt = w.thickness;
      const oh = op.head - op.sill;

      if (op.type === 'window') {
        // Sill & outer frame
        const fDepth = wt + 0.03;
        const gSill = horiz ? new THREE.BoxGeometry(len + 0.06, 0.04, fDepth + 0.04) : new THREE.BoxGeometry(fDepth + 0.04, 0.04, len + 0.06);
        gSill.translate(horiz ? mid : coord, op.sill + 0.02, horiz ? -coord : -mid);
        const sillM = new THREE.Mesh(gSill, frameDark);
        this.houseGroup.add(sillM);

        // Top rail + center vertical mullion + glazing
        const gTop = horiz ? new THREE.BoxGeometry(len, 0.04, fDepth) : new THREE.BoxGeometry(fDepth, 0.04, len);
        gTop.translate(horiz ? mid : coord, op.head - 0.02, horiz ? -coord : -mid);
        this.houseGroup.add(new THREE.Mesh(gTop, frameDark));

        const gGlass = horiz ? new THREE.PlaneGeometry(len - 0.06, oh - 0.06) : new THREE.PlaneGeometry(len - 0.06, oh - 0.06);
        if (!horiz) gGlass.rotateY(Math.PI / 2);
        const gm = new THREE.Mesh(gGlass, glassMat);
        gm.position.set(horiz ? mid : coord, op.sill + oh * 0.5, horiz ? -coord : -mid);
        this.houseGroup.add(gm);

        const gMul = new THREE.BoxGeometry(0.035, oh, 0.04);
        const mul = new THREE.Mesh(gMul, frameDark);
        mul.position.set(horiz ? mid : coord, op.sill + oh * 0.5, horiz ? -coord : -mid);
        this.houseGroup.add(mul);
      } else if (op.type === 'slider') {
        const gGlass = horiz ? new THREE.PlaneGeometry(len - 0.04, oh - 0.04) : new THREE.PlaneGeometry(len - 0.04, oh - 0.04);
        if (!horiz) gGlass.rotateY(Math.PI / 2);
        // Slightly ajar right half + fixed left half
        const gm = new THREE.Mesh(gGlass, glassMat);
        gm.position.set(horiz ? mid - len * 0.14 : coord, oh * 0.5, horiz ? -coord : -(mid - len * 0.14));
        gm.scale.set(0.55, 1, 1);
        this.houseGroup.add(gm);

        const gTop = horiz ? new THREE.BoxGeometry(len, 0.05, wt + 0.02) : new THREE.BoxGeometry(wt + 0.02, 0.05, len);
        gTop.translate(horiz ? mid : coord, op.head - 0.025, horiz ? -coord : -mid);
        this.houseGroup.add(new THREE.Mesh(gTop, frameDark));
      } else if (op.type === 'door') {
        // Casing jambs
        for (const endPos of [op.lo + 0.02, op.hi - 0.02]) {
          const jGeo = horiz ? new THREE.BoxGeometry(0.04, oh, wt + 0.02) : new THREE.BoxGeometry(wt + 0.02, oh, 0.04);
          const jm = new THREE.Mesh(jGeo, frameDark);
          jm.position.set(horiz ? endPos : coord, oh * 0.5, horiz ? -coord : -endPos);
          this.houseGroup.add(jm);
        }
        // Semi-open wooden leaf (angled ~70 deg so passable cleanly and visible in Orbit & Walk!)
        const dw = Math.max(0.55, len - 0.05);
        const leafPivot = new THREE.Group();
        const hx = horiz ? (op.hinge === 'hi' ? op.hi - 0.02 : op.lo + 0.02) : coord;
        const hy = horiz ? coord : (op.hinge === 'hi' ? op.hi - 0.02 : op.lo + 0.02);
        leafPivot.position.set(hx, 0, -hy);

        const sw = op.swing || 1;
        const leafGeo = new THREE.BoxGeometry(dw, oh - 0.04, 0.042);
        leafGeo.translate(op.hinge === 'hi' ? -dw * 0.5 : dw * 0.5, (oh - 0.04) * 0.5, 0);
        const leafMesh = new THREE.Mesh(leafGeo, op.is_main_entrance ? entryWood : doorWhite);
        leafMesh.castShadow = true;
        leafPivot.add(leafMesh);

        // Door handle
        const hGeo = new THREE.BoxGeometry(0.11, 0.03, 0.09);
        const hMesh = new THREE.Mesh(hGeo, brassMat);
        hMesh.position.set((op.hinge === 'hi' ? -1 : 1) * (dw - 0.12), 1.0, 0);
        leafPivot.add(hMesh);

        // Rotate leaf into open swing angle in Three.js XZ (-y plan = +Z Three.js)
        let baseAngle = 0;
        if (horiz) {
          baseAngle = (op.hinge === 'hi' ? -1.18 : 1.18) * sw;
        } else {
          leafPivot.rotation.y = Math.PI / 2;
          baseAngle = (op.hinge === 'hi' ? 1.18 : -1.18) * sw;
        }
        leafPivot.rotation.y += baseAngle;
        this.houseGroup.add(leafPivot);
      } else if (op.type === 'garage_door') {
        const gPanel = horiz ? new THREE.BoxGeometry(len - 0.06, 0.45, 0.06) : new THREE.BoxGeometry(0.06, 0.45, len - 0.06);
        const pm = new THREE.Mesh(gPanel, garageMat);
        pm.position.set(horiz ? mid : coord, op.head - 0.24, horiz ? -coord : -mid);
        this.houseGroup.add(pm);
      }
    }
  }

  _buildFixtures3D(fixtures, style) {
    const sofaMat = new THREE.MeshStandardMaterial({ color: style.sofa_color_hex || '#64748B', roughness: 0.78 });
    const sofaCushionMat = new THREE.MeshStandardMaterial({ color: style.sofa_color_hex || '#78889D', roughness: 0.85 });
    const cabMat = new THREE.MeshStandardMaterial({ color: style.cabinet_color_hex || '#E2DDD5', roughness: 0.62 });
    const counterTopMat = new THREE.MeshStandardMaterial({ color: '#F8FAFC', roughness: 0.35 });
    const darkWoodMat = new THREE.MeshStandardMaterial({ color: '#785032', roughness: 0.58 });
    const lightWoodMat = new THREE.MeshStandardMaterial({ color: '#B98C5F', roughness: 0.60 });
    const linenMat = new THREE.MeshStandardMaterial({ color: '#F4F1EA', roughness: 0.90 });
    const blanketMat = new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.88 });
    const steelMat = new THREE.MeshStandardMaterial({ color: '#CBD5E1', roughness: 0.28, metalness: 0.72 });
    const blackGlassMat = new THREE.MeshStandardMaterial({ color: '#0F172A', roughness: 0.14, metalness: 0.3 });
    const ceramicMat = new THREE.MeshStandardMaterial({ color: '#FFFFFF', roughness: 0.25 });
    const rugMat = new THREE.MeshStandardMaterial({ color: '#DDD6CE', roughness: 0.96 });
    const plantGreen = new THREE.MeshStandardMaterial({ color: '#3E7B52', roughness: 0.8 });
    const potMat = new THREE.MeshStandardMaterial({ color: '#B45309', roughness: 0.75 });
    const carBody = new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.35, metalness: 0.45 });

    const addBox = (x0, y0, z0, x1, y1, z1, mat, cast = true) => {
      const w = Math.max(0.02, Math.abs(x1 - x0));
      const h = Math.max(0.015, Math.abs(z1 - z0));
      const d = Math.max(0.02, Math.abs(y1 - y0));
      const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
      m.position.set((x0 + x1) * 0.5, (z0 + z1) * 0.5, -(y0 + y1) * 0.5);
      m.castShadow = cast;
      m.receiveShadow = true;
      this.houseGroup.add(m);
      return m;
    };

    for (const fx of fixtures) {
      if (fx.type === 'circle' && fx.c && fx.r) {
        const [cx, cy] = fx.c;
        if (fx.detail === 'plant') {
          const pot = new THREE.Mesh(new THREE.CylinderGeometry(fx.r * 0.72, fx.r * 0.52, 0.28, 12), potMat);
          pot.position.set(cx, 0.14, -cy);
          pot.castShadow = true;
          this.houseGroup.add(pot);
          const leaf = new THREE.Mesh(new THREE.SphereGeometry(fx.r * 0.95, 12, 10), plantGreen);
          leaf.position.set(cx, 0.42, -cy);
          leaf.castShadow = true;
          this.houseGroup.add(leaf);
        } else {
          // Coffee table
          const top = new THREE.Mesh(new THREE.CylinderGeometry(fx.r, fx.r, 0.04, 24), lightWoodMat);
          top.position.set(cx, 0.40, -cy);
          top.castShadow = true;
          this.houseGroup.add(top);
          const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 0.38, 12), blackGlassMat);
          leg.position.set(cx, 0.19, -cy);
          this.houseGroup.add(leg);
        }
        continue;
      }

      if (!fx.rect) continue;
      const [x0, y0, x1, y1] = fx.rect;
      const w = x1 - x0, l = y1 - y0;
      const det = fx.detail;

      if (det === 'rug') {
        addBox(x0, y0, 0.008, x1, y1, 0.022, rugMat, false);
      } else if (det === 'bed') {
        // Timber frame + mattress + blanket + pillows + headboard
        addBox(x0, y0, 0.05, x1, y1, 0.24, darkWoodMat);
        addBox(x0 + 0.04, y0 + 0.04, 0.24, x1 - 0.04, y1 - 0.04, 0.45, linenMat);
        const [fxDir, fyDir] = fx.facing || [0, -1];
        if (Math.abs(fyDir) >= Math.abs(fxDir)) {
          const headTop = fyDir < 0;
          const hy = headTop ? y1 - 0.08 : y0 + 0.08;
          addBox(x0, hy - 0.04, 0.24, x1, hy + 0.04, 0.96, darkWoodMat);
          const bx0 = x0 + 0.03, bx1 = x1 - 0.03;
          const bCoverY0 = headTop ? y0 + 0.03 : y0 + l * 0.35;
          const bCoverY1 = headTop ? y1 - l * 0.35 : y1 - 0.03;
          addBox(bx0, bCoverY0, 0.45, bx1, bCoverY1, 0.49, blanketMat);
          const py0 = headTop ? y1 - 0.42 : y0 + 0.12;
          const py1 = headTop ? y1 - 0.12 : y0 + 0.42;
          addBox(x0 + 0.12, py0, 0.45, (x0 + x1) * 0.5 - 0.06, py1, 0.57, linenMat);
          addBox((x0 + x1) * 0.5 + 0.06, py0, 0.45, x1 - 0.12, py1, 0.57, linenMat);
        } else {
          const headLeft = fxDir > 0;
          const hx = headLeft ? x0 + 0.08 : x1 - 0.08;
          addBox(hx - 0.04, y0, 0.24, hx + 0.04, y1, 0.96, darkWoodMat);
          const bCovX0 = headLeft ? x0 + w * 0.35 : x0 + 0.03;
          const bCovX1 = headLeft ? x1 - 0.03 : x1 - w * 0.35;
          addBox(bCovX0, y0 + 0.03, 0.45, bCovX1, y1 - 0.03, 0.49, blanketMat);
          const px0 = headLeft ? x0 + 0.12 : x1 - 0.42;
          const px1 = headLeft ? x0 + 0.42 : x1 - 0.12;
          addBox(px0, y0 + 0.12, 0.45, px1, (y0 + y1) * 0.5 - 0.06, 0.57, linenMat);
          addBox(px0, (y0 + y1) * 0.5 + 0.06, 0.45, px1, y1 - 0.12, 0.57, linenMat);
        }
      } else if (det === 'sofa') {
        addBox(x0, y0, 0.06, x1, y1, 0.34, sofaMat);
        addBox(x0 + 0.12, y0 + 0.06, 0.34, x1 - 0.12, y1 - 0.06, 0.44, sofaCushionMat);
        addBox(x0, y0, 0.34, x0 + 0.14, y1, 0.62, sofaMat);
        addBox(x1 - 0.14, y0, 0.34, x1, y1, 0.62, sofaMat);
        const fy = (fx.facing && fx.facing[1]) || -1;
        if (fy <= 0) addBox(x0 + 0.14, y1 - 0.22, 0.34, x1 - 0.14, y1, 0.80, sofaMat);
        else addBox(x0 + 0.14, y0, 0.34, x1 - 0.14, y0 + 0.22, 0.80, sofaMat);
      } else if (det === 'tv_unit') {
        addBox(x0, y0, 0.06, x1, y1, 0.46, darkWoodMat);
        const tx0 = x0 + w * 0.14, tx1 = x1 - w * 0.14;
        const ty = (y0 + y1) * 0.5;
        addBox(tx0, ty - 0.03, 0.52, tx1, ty + 0.03, 1.24, blackGlassMat);
      } else if (det === 'counter') {
        addBox(x0, y0, 0, x1, y1, 0.84, cabMat);
        addBox(x0 - 0.015, y0 - 0.015, 0.84, x1 + 0.015, y1 + 0.015, 0.89, counterTopMat);
      } else if (det === 'hob') {
        addBox(x0, y0, 0.89, x1, y1, 0.92, blackGlassMat);
      } else if (det === 'sink') {
        addBox(x0, y0, 0.88, x1, y1, 0.905, steelMat);
      } else if (det === 'fridge') {
        addBox(x0, y0, 0.02, x1, y1, 1.85, steelMat);
      } else if (det === 'dining') {
        addBox(x0, y0, 0.72, x1, y1, 0.76, lightWoodMat);
        for (const lx of [x0 + 0.06, x1 - 0.11]) {
          for (const ly of [y0 + 0.06, y1 - 0.11]) {
            addBox(lx, ly, 0, lx + 0.05, ly + 0.05, 0.72, darkWoodMat);
          }
        }
      } else if (det === 'chair') {
        addBox(x0, y0, 0.42, x1, y1, 0.46, lightWoodMat);
        const fy = (fx.facing && fx.facing[1]) || 1;
        const by0 = fy > 0 ? y0 : y1 - 0.05;
        const by1 = fy > 0 ? y0 + 0.05 : y1;
        addBox(x0, by0, 0.46, x1, by1, 0.84, darkWoodMat);
      } else if (det === 'vanity') {
        addBox(x0, y0, 0.12, x1, y1, 0.82, cabMat);
        addBox(x0, y0, 0.82, x1, y1, 0.86, ceramicMat);
      } else if (det === 'wc') {
        addBox(x0 + 0.04, y0 + 0.04, 0, x1 - 0.04, y1 - 0.04, 0.40, ceramicMat);
        addBox(x0 + 0.02, y1 - 0.18, 0.40, x1 - 0.02, y1 - 0.02, 0.78, ceramicMat);
      } else if (det === 'tub') {
        addBox(x0, y0, 0, x1, y1, 0.48, ceramicMat);
      } else if (det === 'wd') {
        addBox(x0, y0, 0, x1, y1, 0.88, steelMat);
      } else if (det === 'shelf') {
        addBox(x0, y0, 0, x1, y1, fx.h || 2.0, darkWoodMat);
      } else if (det === 'nightstand') {
        addBox(x0, y0, 0, x1, y1, fx.h || 0.48, darkWoodMat);
        const lx = (x0 + x1) * 0.5, ly = (y0 + y1) * 0.5;
        const lamp = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.11, 0.22, 12), linenMat);
        lamp.position.set(lx, (fx.h || 0.48) + 0.11, -ly);
        this.houseGroup.add(lamp);
      } else if (det === 'car') {
        addBox(x0, y0, 0.18, x1, y1, 0.82, carBody);
        addBox(x0 + 0.14, y0 + l * 0.24, 0.82, x1 - 0.14, y1 - l * 0.18, 1.38, carBody);
      } else {
        addBox(x0, y0, 0, x1, y1, fx.h || 0.75, lightWoodMat);
      }
    }
  }

  _buildRoof(bx0, by0, bx1, by1, wallHeightM) {
    this.roofGroup = new THREE.Group();
    const rw = bx1 - bx0 + 0.55;
    const rl = by1 - by0 + 0.55;
    const cx = (bx0 + bx1) * 0.5;
    const cy = (by0 + by1) * 0.5;

    const slab = new THREE.Mesh(
      new THREE.BoxGeometry(rw, 0.14, rl),
      new THREE.MeshStandardMaterial({ color: '#E2E8F0', roughness: 0.75 })
    );
    slab.position.set(cx, wallHeightM + 0.08, -cy);
    slab.castShadow = true;
    slab.receiveShadow = true;
    this.roofGroup.add(slab);

    // Subtle architectural parapet trim around flat modern roof
    const rimMat = new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.55 });
    const t = 0.16, ph = 0.24;
    const rimSpecs = [
      [rw, ph, t, cx, wallHeightM + 0.20, -(by0 - 0.20)],
      [rw, ph, t, cx, wallHeightM + 0.20, -(by1 + 0.20)],
      [t, ph, rl, bx0 - 0.20, wallHeightM + 0.20, -cy],
      [t, ph, rl, bx1 + 0.20, wallHeightM + 0.20, -cy],
    ];
    for (const [gw, gh, gd, px, py, pz] of rimSpecs) {
      const m = new THREE.Mesh(new THREE.BoxGeometry(gw, gh, gd), rimMat);
      m.position.set(px, py, pz);
      this.roofGroup.add(m);
    }

    this.roofGroup.visible = this.showRoof;
    this.houseGroup.add(this.roofGroup);
  }

  _clearHouse() {
    while (this.houseGroup.children.length > 0) {
      const child = this.houseGroup.children.pop();
      child.traverse((obj) => {
        if (obj.geometry) obj.geometry.dispose();
        if (obj.material) {
          const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
          mats.forEach((m) => {
            if (m.map && m.map !== this.woodTex && m.map !== this.tileTex) m.map.dispose();
            m.dispose();
          });
        }
      });
    }
    this.roofGroup = null;
    this.floorMat = null;
  }

  _buildMinimap(planModel, sourceImg) {
    const w = 360;
    const h = Math.max(120, Math.round(360 * (planModel.planHeightM / Math.max(0.5, planModel.planWidthM))));
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const ctx = c.getContext('2d');
    ctx.fillStyle = '#F8FAFC';
    ctx.fillRect(0, 0, w, h);

    if (sourceImg) {
      ctx.globalAlpha = 0.25;
      ctx.drawImage(sourceImg, 0, 0, w, h);
      ctx.globalAlpha = 1;
    }

    const mm = planModel.minimapBounds || [0, 0, planModel.planWidthM, planModel.planHeightM];
    const sx = w / (mm[2] - mm[0]);
    const sy = h / (mm[3] - mm[1]);
    ctx.strokeStyle = '#0F172A';
    ctx.lineCap = 'round';
    for (const wall of planModel.walls) {
      ctx.lineWidth = Math.max(2, wall.thickness * sx);
      ctx.beginPath();
      ctx.moveTo((wall.start[0] - mm[0]) * sx, h - (wall.start[1] - mm[1]) * sy);
      ctx.lineTo((wall.end[0] - mm[0]) * sx, h - (wall.end[1] - mm[1]) * sy);
      ctx.stroke();
    }
    this.minimapCanvas = c;
  }

  setMode(mode) {
    this.mode = mode;
    if (mode === 'orbit') {
      this.orbit.enabled = true;
      if (this.roofGroup) this.roofGroup.visible = this.showRoof;
      this.setCameraPreset('iso');
    } else {
      this.orbit.enabled = false;
      this.camera.rotation.order = 'YXZ';
      if (this.roofGroup) this.roofGroup.visible = this.showRoof;
    }
    this.resize();
  }

  setCameraPreset(preset = 'iso') {
    if (!this.planModel) return;
    if (this.mode !== 'orbit') this.setMode('orbit');
    const { bounds, wallHeightM } = this.planModel;
    const cx = (bounds[0] + bounds[2]) * 0.5;
    const cy = (bounds[1] + bounds[3]) * 0.5;
    const span = Math.max(bounds[2] - bounds[0], bounds[3] - bounds[1], 8);
    this.orbit.target.set(cx, wallHeightM * 0.25, -cy);
    if (preset === 'top') {
      this.camera.position.set(cx, span * 1.45, -cy + 0.01);
    } else {
      this.camera.position.set(cx + span * 0.85, span * 0.92, -cy + span * 0.92);
    }
    this.orbit.update();
  }

  zoomBy(factor = 0.82) {
    if (this.mode !== 'orbit') return;
    const offset = this.camera.position.clone().sub(this.orbit.target);
    const len = offset.length();
    const nextLen = Math.max(this.orbit.minDistance, Math.min(this.orbit.maxDistance, len * factor));
    offset.setLength(nextLen);
    this.camera.position.copy(this.orbit.target).add(offset);
    this.orbit.update();
  }

  toggleRoof(on) {
    this.showRoof = on;
    if (this.roofGroup) this.roofGroup.visible = on;
    return this.showRoof;
  }

  toggleFloorFinish() {
    const order = ['oak', 'walnut', 'tile'];
    const nextIdx = (order.indexOf(this.floorFinishMode) + 1) % order.length;
    this.floorFinishMode = order[nextIdx];
    if (this.floorMat) {
      if (this.floorFinishMode === 'tile') {
        this.floorMat.map = this.tileTex;
        this.walnutTarget = 0;
        this.floorMat.color.copy(this.tileTint);
      } else {
        this.floorMat.map = this.woodTex;
        this.walnutTarget = this.floorFinishMode === 'walnut' ? 1 : 0;
      }
      this.floorMat.needsUpdate = true;
    }
    return this.floorFinishMode.toUpperCase();
  }

  _blocked(x, y) {
    if (!this.planModel) return false;
    const nav = this.planModel.navigation;
    const r = nav?.player_radius_m || 0.24;

    if (nav && Array.isArray(nav.colliders) && nav.colliders.length) {
      const b = this.planModel.bounds;
      if (x < b[0] - 0.15 || x > b[2] + 0.15 || y < b[1] - 0.15 || y > b[3] + 0.15) {
        return true;
      }
      for (const c of nav.colliders) {
        if (x >= c[0] - r && x <= c[2] + r && y >= c[1] - r && y <= c[3] + r) {
          return true;
        }
      }
      return false;
    }

    // Legacy trace wall collision fallback
    for (const w of this.planModel.walls) {
      const dx = w.end[0] - w.start[0];
      const dy = w.end[1] - w.start[1];
      const l2 = dx * dx + dy * dy;
      const t = l2 < 1e-9 ? 0 : Math.max(0, Math.min(1, ((x - w.start[0]) * dx + (y - w.start[1]) * dy) / l2));
      const px = w.start[0] + t * dx;
      const py = w.start[1] + t * dy;
      if (Math.hypot(x - px, y - py) < w.thickness * 0.5 + 0.26) return true;
    }
    return false;
  }

  _move(dx, dy) {
    let moved = false;
    const x0 = this.state.x, y0 = this.state.y;
    if (!this._blocked(this.state.x + dx, this.state.y)) {
      this.state.x += dx; moved = true;
    }
    if (!this._blocked(this.state.x, this.state.y + dy)) {
      this.state.y += dy; moved = true;
    }
    this.state.walked += Math.hypot(this.state.x - x0, this.state.y - y0);
    return moved;
  }

  _zoneAt(x, y) {
    if (!this.planModel || !this.planModel.rooms.length) return null;
    for (const r of this.planModel.rooms) {
      const [x0, y0, x1, y1] = r.rect;
      if (x >= x0 - 0.05 && x <= x1 + 0.05 && y >= y0 - 0.05 && y <= y1 + 0.05) return r.name;
    }
    return null;
  }

  _ripple(px, py) {
    this.hudState.rippleT = this.simT;
    this.hudState.rx = px;
    this.hudState.ry = py;
  }

  _bindInputs() {
    this.keys = {};
    this.stick = { x: 0, y: 0, id: null };
    this.drag = null;

    const isFormEl = (el) => el && ['INPUT', 'TEXTAREA', 'SELECT', 'OPTION'].includes(el.tagName);

    window.addEventListener('keydown', (e) => {
      if (isFormEl(e.target) || this.mode !== 'walk') return;
      this.keys[e.code] = true;
    });
    window.addEventListener('keyup', (e) => {
      this.keys[e.code] = false;
    });
    window.addEventListener('blur', () => {
      this.keys = {};
    });

    this.canvas.addEventListener('pointerdown', (e) => {
      if (this.mode !== 'walk') return;
      this.canvas.setPointerCapture(e.pointerId);
      this.drag = { id: e.pointerId, x: e.clientX, y: e.clientY, t: performance.now(), moved: 0 };
    });

    this.canvas.addEventListener('pointermove', (e) => {
      if (this.mode !== 'walk' || !this.drag || e.pointerId !== this.drag.id) return;
      const dx = e.clientX - this.drag.x;
      const dy = e.clientY - this.drag.y;
      this.drag.x = e.clientX;
      this.drag.y = e.clientY;
      this.drag.moved += Math.abs(dx) + Math.abs(dy);
      const k = 0.0042 * (this.camera.fov / 70);
      this.state.yaw += dx * k;
      this.state.pitch = Math.max(-1.1, Math.min(1.1, this.state.pitch + dy * k));
    });

    const ray = new THREE.Raycaster();
    const floorPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    const endDrag = (e) => {
      if (this.mode !== 'walk' || !this.drag || e.pointerId !== this.drag.id) return;
      if (this.drag.moved < 10 && performance.now() - this.drag.t < 350 && this.planModel) {
        const r = this.canvas.getBoundingClientRect();
        ray.setFromCamera(
          new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1),
          this.camera
        );
        const hit = new THREE.Vector3();
        if (ray.ray.intersectPlane(floorPlane, hit)) {
          const tx = hit.x, ty = -hit.z;
          if (Math.hypot(tx - this.state.x, ty - this.state.y) < 28) {
            this.state.target = { x: tx, y: ty };
            this.state.stuck = 0;
            this._ripple(e.clientX - r.left, e.clientY - r.top);
          }
        }
      }
      this.drag = null;
    };
    this.canvas.addEventListener('pointerup', endDrag);
    this.canvas.addEventListener('pointercancel', () => { this.drag = null; });

    const stickEl = this.hud?.stick;
    const knob = this.hud?.knob;
    if (stickEl && knob) {
      const setKnob = (x, y) => { knob.style.transform = `translate(${x * 33}px, ${y * 33}px)`; };
      const stickMove = (e) => {
        const r = stickEl.getBoundingClientRect();
        let x = (e.clientX - r.left - r.width / 2) / (r.width / 2);
        let y = (e.clientY - r.top - r.height / 2) / (r.height / 2);
        const l = Math.hypot(x, y);
        if (l > 1) { x /= l; y /= l; }
        this.stick.x = x; this.stick.y = y;
        setKnob(x, y);
      };
      stickEl.addEventListener('pointerdown', (e) => {
        stickEl.setPointerCapture(e.pointerId);
        this.stick.id = e.pointerId;
        this.state.target = null;
        stickMove(e);
        e.stopPropagation();
      });
      stickEl.addEventListener('pointermove', (e) => { if (e.pointerId === this.stick.id) stickMove(e); });
      const stickEnd = (e) => {
        if (e.pointerId === this.stick.id) {
          this.stick.id = null; this.stick.x = 0; this.stick.y = 0;
          setKnob(0, 0);
        }
      };
      stickEl.addEventListener('pointerup', stickEnd);
      stickEl.addEventListener('pointercancel', stickEnd);
    }
  }

  _drawMap() {
    if (!this.planModel || !this.hud?.mapCanvas) return;
    const mc = this.hud.mapCanvas;
    const mctx = mc.getContext('2d');
    const bgSrc = this.minimapImg && this.minimapImg.complete && this.minimapImg.naturalWidth > 0 ? this.minimapImg : this.minimapCanvas;
    if (!bgSrc) return;

    const bw = bgSrc.naturalWidth || bgSrc.width;
    const bh = bgSrc.naturalHeight || bgSrc.height;
    if (bw < 10 || bh < 10) return;

    const W = 220;
    const H = Math.max(100, Math.round((W * bh) / bw));
    if (mc.width !== W || mc.height !== H) {
      mc.width = W; mc.height = H;
    }
    mctx.clearRect(0, 0, W, H);
    mctx.drawImage(bgSrc, 0, 0, W, H);

    const mm = this.planModel.minimapBounds || [0, 0, this.planModel.planWidthM, this.planModel.planHeightM];
    const mmW = Math.max(0.5, mm[2] - mm[0]);
    const mmH = Math.max(0.5, mm[3] - mm[1]);
    const px = ((this.state.x - mm[0]) / mmW) * W;
    const py = (1 - (this.state.y - mm[1]) / mmH) * H;
    const fx = -Math.sin(this.state.yaw);
    const fy = Math.cos(this.state.yaw);
    const a = Math.atan2(-fy, fx);
    const half = 0.42;
    const R = W * 0.28;

    const g = mctx.createRadialGradient(px, py, 0, px, py, R);
    g.addColorStop(0, 'rgba(37,99,235,.55)');
    g.addColorStop(1, 'rgba(37,99,235,0)');
    mctx.fillStyle = g;
    mctx.beginPath(); mctx.moveTo(px, py); mctx.arc(px, py, R, a - half, a + half); mctx.closePath(); mctx.fill();

    mctx.strokeStyle = 'rgba(37,99,235,.92)';
    mctx.lineWidth = Math.max(1.5, W * 0.008);
    mctx.beginPath();
    mctx.moveTo(px + Math.cos(a - half) * R * 0.8, py + Math.sin(a - half) * R * 0.8);
    mctx.lineTo(px, py);
    mctx.lineTo(px + Math.cos(a + half) * R * 0.8, py + Math.sin(a + half) * R * 0.8);
    mctx.stroke();

    const pulse = 1 + 0.18 * Math.sin(this.simT * 5);
    mctx.fillStyle = 'rgba(37,99,235,.25)';
    mctx.beginPath(); mctx.arc(px, py, W * 0.048 * pulse, 0, 6.3); mctx.fill();
    mctx.fillStyle = '#2563EB';
    mctx.strokeStyle = '#FFFFFF';
    mctx.lineWidth = 2;
    mctx.beginPath(); mctx.arc(px, py, W * 0.028, 0, 6.3); mctx.fill(); mctx.stroke();
  }

  _updateHud() {
    if (this.mode !== 'walk' || !this.planModel) return;
    const nRooms = Math.max(1, this.planModel.rooms.length);
    const z = this._zoneAt(this.state.x, this.state.y);
    if (z && z !== this.hudState.zone) {
      this.hudState.zone = z;
      if (this.hud?.toastName) this.hud.toastName.textContent = z.toUpperCase();
      this.hudState.toastT = this.simT;
      if (!this.hudState.seen.has(z)) {
        this.hudState.seen.add(z);
        this.hudState.chipT = this.simT;
        if (this.hud?.count) this.hud.count.textContent = `${this.hudState.seen.size}/${nRooms}`;
        if (this.hud?.dots) {
          [...this.hud.dots.children].forEach((d, i) => d.classList.toggle('on', i < this.hudState.seen.size));
        }
      }
    }

    const clamp01 = (v) => Math.max(0, Math.min(1, v));
    const smooth = (v) => { v = clamp01(v); return v * v * (3 - 2 * v); };
    const backOut = (v) => { v = clamp01(v); const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(v - 1, 3) + c1 * Math.pow(v - 1, 2); };

    if (this.hud?.toast) {
      const a = this.simT - this.hudState.toastT;
      const sc = a < 0.35 ? backOut(a / 0.35) : (a < 1.9 ? 1 : 1 - smooth((a - 1.9) / 0.3));
      this.hud.toast.style.opacity = a < 2.2 ? Math.min(1, sc * 1.4).toFixed(3) : 0;
      this.hud.toast.style.transform = `translate(-50%, -50%) scale(${Math.max(0, sc).toFixed(3)})`;
    }
    if (this.hud?.chip) {
      const a = this.simT - this.hudState.chipT;
      this.hud.chip.style.transform = `scale(${(1 + 0.16 * Math.sin(Math.PI * clamp01(a / 0.4))).toFixed(3)})`;
    }
    if (this.hud?.ripple) {
      const a = this.simT - this.hudState.rippleT;
      if (a >= 0 && a < 0.6) {
        this.hud.ripple.style.left = this.hudState.rx + 'px';
        this.hud.ripple.style.top = this.hudState.ry + 'px';
        this.hud.ripple.style.opacity = (1 - a / 0.6).toFixed(3);
        this.hud.ripple.style.transform = `scale(${(0.25 + 1.1 * (1 - Math.pow(1 - a / 0.6, 3))).toFixed(3)})`;
      } else {
        this.hud.ripple.style.opacity = 0;
      }
    }
  }

  step(dt) {
    this.simT += dt;
    if (!this.planModel) {
      this.renderer.render(this.scene, this.camera);
      return;
    }

    if (this.floorMat && this.floorFinishMode !== 'tile') {
      this.walnutVal += (this.walnutTarget - this.walnutVal) * Math.min(1, dt * 8);
      this.floorMat.color.lerpColors(this.oakTint, this.walnutTint, this.walnutVal);
    }

    if (this.mode === 'orbit') {
      this.orbit.update();
    } else {
      let f = 0, s = 0;
      if (this.keys.KeyW || this.keys.ArrowUp) f += 1;
      if (this.keys.KeyS || this.keys.ArrowDown) f -= 1;
      if (this.keys.KeyD) s += 1;
      if (this.keys.KeyA) s -= 1;
      if (this.keys.ArrowLeft) this.state.yaw += 1.6 * dt;
      if (this.keys.ArrowRight) this.state.yaw -= 1.6 * dt;
      f += -this.stick.y;
      s += this.stick.x;

      const speed = 2.05;
      if (Math.abs(f) + Math.abs(s) > 0.05) {
        this.state.target = null;
        const fx = -Math.sin(this.state.yaw), fy = Math.cos(this.state.yaw);
        const rx = Math.cos(this.state.yaw), ry = Math.sin(this.state.yaw);
        this._move((fx * f + rx * s) * speed * dt, (fy * f + ry * s) * speed * dt);
      } else if (this.state.target) {
        const dx = this.state.target.x - this.state.x;
        const dy = this.state.target.y - this.state.y;
        const d = Math.hypot(dx, dy);
        if (d < 0.14) {
          this.state.target = null;
        } else {
          const st = Math.min(d, speed * dt);
          if (!this._move((dx / d) * st, (dy / d) * st)) {
            this.state.stuck += dt;
            if (this.state.stuck > 0.45) this.state.target = null;
          }
        }
      }

      const eyeH = Math.min(1.62, (this.planModel.wallHeightM || 2.9) * 0.62);
      this.camera.position.copy(P(this.state.x, this.state.y, eyeH + 0.015 * Math.sin(this.state.walked * 8.6)));
      this.camera.rotation.set(this.state.pitch, this.state.yaw, 0);
      this._updateHud();
      this._drawMap();
    }

    this.renderer.render(this.scene, this.camera);
  }

  exportGLB() {
    return new Promise((resolve, reject) => {
      const exporter = new GLTFExporter();
      exporter.parse(
        this.houseGroup,
        (result) => resolve(new Blob([result], { type: 'model/gltf-binary' })),
        (err) => reject(err),
        { binary: true }
      );
    });
  }
}
