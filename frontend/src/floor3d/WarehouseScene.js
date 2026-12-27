import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';

import { CellType as CELL } from '../lib/cells';
import { BELT_HEIGHT, WALL_HEIGHT, buildWarehouse, createTextures } from './building';
import { TRAY, createKit, createProduct, createRobot, createWorker } from './models';
import { Plate, robotPlate, signPlate } from './textures';

/**
 * The live floor in 3D.
 *
 * It is a picture of the simulator's frames and decides nothing. Robots and
 * people have positions in metres and robots have a heading; between two frames
 * they are drawn part of the way from one to the next. An event (a pickup, a
 * delivery) plays only because the simulator reported it.
 *
 * Plain three.js rather than React components, because it redraws sixty times a
 * second while React hears from the simulator less often.
 */

/** What each robot is doing, with one colour each. */
export const ROBOT_STATES = {
  ready: { label: 'Ready', colour: '#e2e8f0' },
  collecting: { label: 'Collecting', colour: '#38bdf8' },
  carrying: { label: 'Carrying', colour: '#facc15' },
  returning: { label: 'To its dock', colour: '#e2e8f0' },
  charging: { label: 'Charging', colour: '#a78bfa' },
  off: { label: 'Out of charge', colour: '#94a3b8' },
};

export function robotState(robot) {
  switch (robot.state) {
    case 'docked': return robot.battery < 99.5 ? 'charging' : 'ready';
    case 'to_dock': return 'returning';
    case 'to_pick': case 'loading': return 'collecting';
    case 'to_station': case 'unloading': return 'carrying';
    default: return 'off';
  }
}

const PICKUP_GREEN = '#22c55e';
const FLOAT_HEIGHT = 0.62;
/** The selected robot's track: one mark every so many metres, up to so many. */
const TRACK_STEP = 0.12;
const TRACK_LENGTH = 160;
const ROUTE_STEP = 0.22;
const ROUTE_LENGTH = 420;
const SCAN_HEIGHT = 0.16;

const ease = (t) => t * t * (3 - 2 * t);
const turnTowards = (from, to, share) =>
  from + Math.atan2(Math.sin(to - from), Math.cos(to - from)) * share;

export class WarehouseScene {
  constructor(container, layout, { insets, onSelect, onPick, onView, reducedMotion = false }) {
    this.container = container;
    this.layout = layout;
    this.insets = insets;
    this.onSelect = onSelect;
    this.onPick = onPick;
    this.onView = onView;
    this.reducedMotion = reducedMotion;
    this.time = 0;
    this.tickLength = 0.25;
    this.movers = new Map();
    this.orders = new Map();
    this.effects = [];
    this.track = [];
    this.selected = null;
    this.view = 'overview';
    this.keys = new Set();

    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    const canvas = this.renderer.domElement;
    canvas.tabIndex = 0;
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', '3D view of the live warehouse floor');
    container.appendChild(canvas);

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color();
    this.camera = new THREE.PerspectiveCamera(42, 1, 0.1, 300);
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = !reducedMotion;
    this.controls.dampingFactor = 0.08;
    this.controls.maxPolarAngle = Math.PI * 0.47;
    this.controls.minDistance = 0.8;
    // Dragging takes the camera off its preset, but keeps following a robot.
    // A click alone does not, so it waits for the camera to really turn.
    let dragging = false;
    this.controls.addEventListener('start', () => { dragging = true; });
    this.controls.addEventListener('end', () => { dragging = false; });
    this.controls.addEventListener('change', () => dragging && this.leavePreset());
    canvas.addEventListener('wheel', () => this.leavePreset(), { passive: true });

    this.textures = createTextures();
    this.kit = createKit(this.textures);
    this.building = buildWarehouse(layout, this.textures);
    this.scene.add(this.building.root);
    this.addLights();
    this.addMarkers();
    this.setNight(false);
    this.listen(canvas);

    this.resizer = new ResizeObserver(() => this.resize());
    this.resizer.observe(container);
    this.resize();
    this.setView('overview', true);
  }

  // ------------------------------------------------------------------ setup
  addLights() {
    const { width, height } = this.layout;
    this.sky = new THREE.HemisphereLight('#eaf3ff', '#7b746a', 1.6);
    this.sun = new THREE.DirectionalLight('#fff3dd', 2.6);
    this.sun.position.set(width * 0.3, 32, height * 0.55);
    this.sun.castShadow = true;
    const reach = Math.hypot(width, height) / 2 + 2;
    Object.assign(this.sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 1, far: 100 });
    this.sun.shadow.mapSize.set(width > 30 ? 4096 : 2048, width > 30 ? 4096 : 2048);
    this.sun.shadow.bias = -0.0004;
    this.sun.shadow.normalBias = 0.03;
    this.scene.add(this.sky, this.sun);
    // Roof lamps: off by day, pools of warm light by night.
    this.lamps = [];
    for (const fx of [-0.33, 0, 0.33]) {
      for (const fz of [-0.25, 0.25]) {
        const lamp = new THREE.PointLight('#ffdca8', 0, Math.max(width, height) * 0.6, 1.4);
        lamp.position.set(fx * width, 6, fz * height);
        this.lamps.push(lamp);
        this.scene.add(lamp);
      }
    }
  }

  addMarkers() {
    const flat = (inner, outer, color, opacity) =>
      new THREE.Mesh(
        new THREE.RingGeometry(inner, outer, 48).rotateX(-Math.PI / 2),
        new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false })
      );
    this.selectRing = flat(0.21, 0.245, '#ffffff', 0.95);
    this.targetRing = flat(0.2, 0.27, '#ffffff', 0.9);
    this.cellRing = flat(0.24, 0.3, '#2563eb', 1);
    [this.selectRing, this.targetRing, this.cellRing].forEach((ring) => {
      ring.visible = false;
      ring.position.y = 0.02;
      this.scene.add(ring);
    });
    const dots = (radius, color, opacity, count) => {
      const mesh = new THREE.InstancedMesh(
        new THREE.CircleGeometry(radius, 12).rotateX(-Math.PI / 2),
        new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false }),
        count
      );
      mesh.count = 0;
      mesh.frustumCulled = false;
      mesh.position.y = 0.014;
      this.scene.add(mesh);
      return mesh;
    };
    this.trackMesh = dots(0.03, '#ffffff', 0.85, TRACK_LENGTH);
    this.routeMesh = dots(0.035, '#1d4ed8', 0.9, ROUTE_LENGTH);
    this.addScan();
    this.orderGeometry = {
      ring: new THREE.RingGeometry(0.33, 0.44, 32).rotateX(-Math.PI / 2),
      column: new THREE.CylinderGeometry(0.3, 0.36, 2.4, 24, 1, true).translate(0, 1.2, 0),
    };
  }

  /** The selected robot's lidar scan: the area it can see, and every hit. */
  addScan() {
    this.scanShape = new THREE.BufferGeometry();
    this.scanHits = new THREE.BufferGeometry();
    this.scanGroup = new THREE.Group();
    const area = new THREE.Mesh(this.scanShape, new THREE.MeshBasicMaterial({
      color: '#22d3ee', transparent: true, opacity: 0.2, side: THREE.DoubleSide, depthWrite: false,
    }));
    const hits = new THREE.Points(this.scanHits, new THREE.PointsMaterial({
      color: '#e11d48', size: 0.07, sizeAttenuation: true,
    }));
    area.frustumCulled = hits.frustumCulled = false;
    this.scanGroup.position.y = SCAN_HEIGHT;
    this.scanGroup.add(area, hits);
    this.scanGroup.visible = false;
    this.scene.add(this.scanGroup);
  }

  /** ``look`` is what one robot sees: ranges by angle from its nose, and its route. */
  drawLook(look) {
    this.look = look?.robot === this.selected ? look : null;
    this.scanGroup.visible = Boolean(this.look);
    if (!this.look) return;
    const { ranges, vision } = this.look;
    const limit = this.layout.robot.lidar_range_m;
    const step = (Math.PI * 2) / ranges.length;
    const half = vision === 360 ? ranges.length / 2 : Math.round(ranges.length * (vision / 720));
    const rim = [];
    const hits = [];
    for (let k = -half; k <= half; k += 1) {
      const range = ranges[(k + ranges.length) % ranges.length];
      // The model faces +z, and headings grow from +x towards +z.
      const point = [-Math.sin(k * step) * range, 0, Math.cos(k * step) * range];
      rim.push(point);
      if (range < limit * 0.98) hits.push(...point);
    }
    const triangles = [];
    for (let i = 1; i < rim.length; i += 1) triangles.push(0, 0, 0, ...rim[i - 1], ...rim[i]);
    this.scanShape.setAttribute('position', new THREE.Float32BufferAttribute(triangles, 3));
    this.scanHits.setAttribute('position', new THREE.Float32BufferAttribute(hits, 3));
    this.drawDots(this.routeMesh, this.along(this.look.route));
  }

  /** Points a fixed step apart along a route given by its bends. */
  along(bends) {
    const points = [];
    let left = ROUTE_STEP;
    for (let i = 1; i < bends.length; i += 1) {
      const [ax, ay] = bends[i - 1];
      const [bx, by] = bends[i];
      const long = Math.hypot(bx - ax, by - ay);
      let gone = left;
      for (; gone < long; gone += ROUTE_STEP) {
        points.push([ax + ((bx - ax) * gone) / long, ay + ((by - ay) * gone) / long]);
      }
      left = gone - long;
    }
    return points;
  }

  drawDots(mesh, points) {
    const place = new THREE.Matrix4();
    mesh.count = Math.min(points.length, mesh.instanceMatrix.count);
    for (let i = 0; i < mesh.count; i += 1) {
      const [x, y] = points[i];
      mesh.setMatrixAt(i, place.makeTranslation(this.building.toX(x), 0, this.building.toZ(y)));
    }
    mesh.instanceMatrix.needsUpdate = true;
  }

  listen(canvas) {
    this.stopListening = new AbortController();
    const { signal } = this.stopListening;
    let down = null;
    canvas.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; }, { signal });
    canvas.addEventListener('pointerup', (e) => {
      if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 5) this.click(e);
      down = null;
    }, { signal });
    canvas.addEventListener('keydown', (e) => {
      const key = e.key.toLowerCase();
      if (!['w', 'a', 's', 'd', 'arrowup', 'arrowdown', 'arrowleft', 'arrowright'].includes(key)) return;
      e.preventDefault();
      this.keys.add(key);
    }, { signal });
    canvas.addEventListener('keyup', (e) => this.keys.delete(e.key.toLowerCase()), { signal });
    canvas.addEventListener('blur', () => this.keys.clear(), { signal });
  }

  click(event) {
    const box = this.renderer.domElement.getBoundingClientRect();
    const point = new THREE.Vector2(
      ((event.clientX - box.left) / box.width) * 2 - 1,
      -((event.clientY - box.top) / box.height) * 2 + 1
    );
    const ray = new THREE.Raycaster();
    ray.setFromCamera(point, this.camera);
    const boxes = [...this.movers.values()].filter((m) => m.robot).map((m) => m.model.hit);
    const hit = ray.intersectObjects(boxes, false)[0];
    if (hit) {
      this.onSelect?.(hit.object.userData.robotId);
      return;
    }
    const ground = ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), new THREE.Vector3());
    if (!ground) return;
    const row = Math.floor(ground.z + this.layout.height / 2);
    const col = Math.floor(ground.x + this.layout.width / 2);
    const pick = this.layout.grid[row]?.[col] === CELL.PICK
      ? this.layout.picks.findIndex(({ cell }) => cell[0] === row && cell[1] === col) : -1;
    this.onPick?.(pick < 0 ? null : pick);
  }

  resize() {
    const { clientWidth: w, clientHeight: h } = this.container;
    if (!w || !h) return;
    this.renderer.setSize(w, h);
    // The camera frames the part of the page that no panel covers, and the
    // picture carries on underneath them.
    const { left, right, top, bottom } = this.insets;
    const wide = Math.max(80, w - left - right);
    const tall = Math.max(80, h - top - bottom);
    this.camera.aspect = wide / tall;
    this.camera.setViewOffset(wide, tall, -left, -top, w, h);
    // Until someone moves the camera, the whole floor stays in shot.
    if (this.view === 'overview' || this.view === 'top') this.setView(this.view, true);
  }

  setInsets(insets) {
    this.insets = insets;
    this.resize();
  }

  // ------------------------------------------------------------------ inputs
  setNight(night) {
    this.night = night;
    this.scene.background.set(night ? '#0a1222' : '#eef1f4');
    this.sky.intensity = night ? 0.45 : 1.6;
    this.sky.color.set(night ? '#7f9fd6' : '#eaf3ff');
    this.sun.intensity = night ? 0.5 : 2.6;
    this.sun.color.set(night ? '#8fb0ff' : '#fff3dd');
    this.lamps.forEach((lamp) => { lamp.intensity = 16; lamp.visible = night; });
    this.renderer.toneMappingExposure = night ? 1.05 : 0.95;
  }

  /** The pick point chosen for an order, ringed on the floor. */
  setHighlight(pick) {
    this.cellRing.visible = pick !== null;
    if (pick === null) return;
    const [x, y] = this.layout.picks[pick].at;
    this.cellRing.position.set(this.building.toX(x), 0.022, this.building.toZ(y));
  }

  leavePreset() {
    this.flight = null;
    if (this.view !== 'overview' && this.view !== 'top') return;
    this.view = 'free';
    this.onView?.('free');
  }

  select(id) {
    if (id === this.selected) return;
    this.selected = id;
    this.track = [];
    this.drawDots(this.trackMesh, []);
    this.drawDots(this.routeMesh, []);
    this.drawLook(null);
    if (id === null && (this.view === 'follow' || this.view === 'ride')) this.setView('overview');
  }

  setView(view, instantly = false) {
    this.view = view;
    this.controls.enabled = view !== 'ride';
    this.camera.fov = view === 'ride' ? 70 : 42;
    this.camera.updateProjectionMatrix();
    if (view === 'overview' || view === 'top') {
      const home = this.fitFloor(view === 'top' ? 1.52 : 0.92, view === 'top' ? 0 : 0.2);
      this.flight = { ...home, elapsed: 0 };
      this.controls.maxDistance = home.position.distanceTo(home.target) * 1.6;
    } else {
      this.flight = null;
      const mover = this.movers.get(`robot-${this.selected}`);
      if (view === 'follow' && mover) {
        const { x, z } = mover.model.root.position;
        this.flight = {
          position: new THREE.Vector3(x + 0.1, 4.2, z + 1.1), target: new THREE.Vector3(x, 0.15, z), elapsed: 0, chase: mover,
        };
      }
    }
    if (this.flight) {
      this.flight.fromPosition = this.camera.position.clone();
      this.flight.fromTarget = this.controls.target.clone();
      if (instantly || this.reducedMotion) this.flight.elapsed = 10;
    }
    this.onView?.(view);
  }

  /** The closest camera, at this tilt and turn, that shows every corner of the
   *  building clear of the panels. */
  fitFloor(tilt, turn) {
    const { width, height } = this.layout;
    const direction = new THREE.Vector3(
      Math.sin(turn) * Math.cos(tilt), Math.sin(tilt), Math.cos(turn) * Math.cos(tilt)
    );
    const corners = [-1, 1].flatMap((x) => [-1, 1].flatMap((z) => [0, WALL_HEIGHT].map((y) => new THREE.Vector3((x * width) / 2, y, (z * height) / 2))));
    const probe = this.camera.clone();
    probe.clearViewOffset();
    const target = new THREE.Vector3();
    // Far enough back that every corner starts out in front of the camera.
    let distance = Math.hypot(width, height) / 2 + 2;
    for (; distance < 200; distance *= 1.03) {
      // Centre the floor between the panels, then see whether it fits.
      target.set(0, 0, 0);
      let low = 0;
      let high = 0;
      let wide = 0;
      for (let pass = 0; pass < 4; pass += 1) {
        probe.position.copy(direction).multiplyScalar(distance).add(target);
        probe.lookAt(target);
        probe.updateMatrixWorld();
        const seen = corners.map((corner) => corner.clone().project(probe));
        low = Math.min(...seen.map((c) => c.y));
        high = Math.max(...seen.map((c) => c.y));
        wide = Math.max(...seen.map((c) => Math.abs(c.x)));
        target.z -= ((low + high) / 2) * distance * 0.4;
      }
      if (high - low < 1.9 && wide < 0.97) break;
    }
    return { position: direction.multiplyScalar(distance).add(target), target };
  }

  /** Take the simulator's newest frame. */
  setFrame(frame, tickLength) {
    this.tickLength = tickLength;
    this.products = new Map(frame.orders.map((order) => [order.id, order]));
    for (const robot of frame.robots) {
      const key = `robot-${robot.id}`;
      const mover = this.movers.get(key) ?? this.addMover(key, robot.x, robot.y, createRobot(this.kit, robot.id), robot);
      this.send(mover, robot.x, robot.y, Math.PI / 2 - robot.heading);
      this.dressRobot(mover, robot);
    }
    frame.people.forEach(([x, y, walking], i) => {
      const key = `person-${i}`;
      const mover = this.movers.get(key) ?? this.addMover(key, x, y, createWorker(this.kit, i));
      mover.walking = walking;
      this.send(mover, x, y);
    });
    this.placeOrders(frame);
    this.countParcels(frame);
    this.drawLook(frame.look);
    for (const [robotId, event] of frame.events) {
      if (event === 'delivery') this.playDelivery(this.movers.get(`robot-${robotId}`));
    }
  }

  addMover(key, x, y, model, robot = null) {
    const position = new THREE.Vector3(this.building.toX(x), 0, this.building.toZ(y));
    model.root.position.copy(position);
    this.scene.add(model.root);
    const turn = robot ? Math.PI / 2 - robot.heading : 0;
    const mover = {
      key, model, robot, from: position.clone(), to: position.clone(), elapsed: 1,
      turnFrom: turn, turnTo: turn, facing: turn, walked: 0,
    };
    if (robot) {
      mover.plate = new Plate(256, 88, 0.42);
      this.scene.add(mover.plate.sprite);
    }
    this.movers.set(key, mover);
    return mover;
  }

  /** Where something is now. Robots report their heading; people face the way they walk. */
  send(mover, x, y, turn = null) {
    mover.from.copy(mover.model.root.position);
    mover.to.set(this.building.toX(x), 0, this.building.toZ(y));
    mover.elapsed = 0;
    mover.turnFrom = mover.facing;
    const gone = mover.from.distanceTo(mover.to);
    if (turn !== null) mover.turnTo = turn;
    else if (gone > 0.02) mover.turnTo = Math.atan2(mover.to.x - mover.from.x, mover.to.z - mover.from.z);
    // Time was skipped: a jump, not a dash through the racking.
    if (gone > 4) {
      mover.model.root.position.copy(mover.to);
      mover.from.copy(mover.to);
      mover.turnFrom = mover.turnTo;
      if (mover.robot?.id === this.selected) this.track = [];
    }
  }

  dressRobot(mover, robot) {
    mover.robot = robot;
    const state = robotState(robot);
    const { colour, label } = ROBOT_STATES[state];
    const low = robot.battery < 15 && state !== 'charging' && state !== 'off';
    mover.state = state;
    mover.model.strip.color.set(low ? '#ef4444' : colour);
    robotPlate(mover.plate, { id: robot.id, battery: robot.battery, colour: low ? '#f87171' : colour, note: low ? 'Low battery' : label });

    const order = robot.load_kg > 0 ? this.products.get(robot.order) : null;
    const cargo = order ? order.id : null;
    if (cargo !== (mover.cargo ?? null)) {
      mover.cargo = cargo;
      mover.model.cargo.clear();
      if (order) {
        mover.product = order.product;
        mover.model.cargo.add(createProduct(this.kit, order.product));
        mover.loading = 0;
      }
    }
    if (robot.id === this.selected) {
      const last = this.track.at(-1);
      if (!last || Math.hypot(last[0] - robot.x, last[1] - robot.y) >= TRACK_STEP) {
        this.track = [...this.track, [robot.x, robot.y]].slice(-TRACK_LENGTH);
        this.drawDots(this.trackMesh, this.track);
      }
    }
  }

  /** Products waiting at a pick point float over it in a green light. */
  placeOrders(frame) {
    const waiting = frame.orders.filter(({ status }) => status === 'waiting' || status === 'assigned');
    const ids = new Set(waiting.map((r) => r.id));
    for (const [id, marker] of this.orders) {
      if (ids.has(id)) continue;
      this.scene.remove(marker.group);
      marker.materials.forEach((m) => m.dispose());
      this.orders.delete(id);
    }
    for (const order of waiting) {
      if (this.orders.has(order.id)) continue;
      const { urgent } = order;
      const group = new THREE.Group();
      const [x, y] = this.layout.picks[order.pickup].at;
      group.position.set(this.building.toX(x), 0, this.building.toZ(y));
      const ringMaterial = new THREE.MeshBasicMaterial({ color: PICKUP_GREEN, transparent: true, opacity: 0.95 });
      const columnMaterial = new THREE.MeshBasicMaterial({
        color: PICKUP_GREEN, transparent: true, opacity: urgent ? 0.42 : 0.2, side: THREE.DoubleSide, depthWrite: false,
      });
      const ring = new THREE.Mesh(this.orderGeometry.ring, ringMaterial);
      ring.position.y = 0.03;
      const column = new THREE.Mesh(this.orderGeometry.column, columnMaterial);
      column.scale.y = urgent ? 1.6 : 1;
      const item = createProduct(this.kit, order.product);
      item.position.y = FLOAT_HEIGHT;
      item.scale.setScalar(0.8);
      group.add(ring, column, item);
      this.scene.add(group);
      this.orders.set(order.id, { group, item, ring, urgent, materials: [ringMaterial, columnMaterial] });
    }
  }

  countParcels(frame) {
    this.building.stations.forEach((station, i) => {
      signPlate(station.plate, { title: `Packing ${station.number}`, detail: `${frame.station_counts[i]} delivered`, colour: '#c81e1e' });
    });
  }

  /** The parcel rises off the robot and rides the belt out through the wall. */
  playDelivery(mover) {
    if (!mover) return;
    const x = mover.to.x;
    const z = mover.to.z;
    const station = this.building.stations.find((s) => Math.hypot(s.x - x, s.z - z) < 1.2);
    if (!station) return;
    const parcel = createProduct(this.kit, mover.product);
    this.scene.add(parcel);
    const note = new Plate(256, 72, 0.3);
    signPlate(note, { title: 'Delivered', colour: '#15803d' });
    this.scene.add(note.sprite);
    // One note per station: a second delivery replaces the first one's.
    this.effects.forEach((effect) => { if (effect.station === station) effect.note.sprite.visible = false; });
    this.effects.push({
      age: 0,
      station,
      note,
      update: (age) => {
        const rise = Math.min(1, age / 0.6);
        const ride = Math.max(0, age - 0.6) * 1.1;
        parcel.position.set(
          station.x + station.out.dx * ride, TRAY + ease(rise) * (BELT_HEIGHT - TRAY), station.z + station.out.dz * ride
        );
        parcel.visible = ride < station.out.d + 0.2;
        note.sprite.position.set(station.x, 2.3 + age * 0.35, station.z);
        note.sprite.material.opacity = Math.min(1, Math.max(0, 2.2 - age));
        return age > 2.2 && !parcel.visible;
      },
      remove: () => {
        this.scene.remove(parcel, note.sprite);
        note.texture.dispose();
        note.sprite.material.dispose();
      },
    });
    while (this.effects.length > 24) this.effects.shift().remove();
  }

  // ----------------------------------------------------------------- drawing
  advance(dt) {
    this.time += dt;
    const pulse = this.reducedMotion ? 0.5 : 0.5 + 0.5 * Math.sin(this.time * 4);
    let moving = false;

    for (const mover of this.movers.values()) {
      const { model } = mover;
      const share = Math.min(1, (mover.elapsed += dt) / this.tickLength);
      const before = model.root.position.clone();
      model.root.position.lerpVectors(mover.from, mover.to, share);
      const step = before.distanceTo(model.root.position);
      moving ||= step > 0;
      mover.walked += step;
      // Robots turn exactly as reported; people turn a little faster than they step.
      mover.facing = turnTowards(mover.turnFrom, mover.turnTo, mover.robot ? share : Math.min(1, share * 2));
      model.root.rotation.y = mover.facing;
      if (model.limbs) {
        mover.stride = (mover.stride ?? 0) + ((mover.walking ? 1 : 0) - (mover.stride ?? 0)) * Math.min(1, dt * 10);
        model.limbs.forEach(([limb, side, reach]) => {
          limb.rotation.x = Math.sin(mover.walked * 4.2) * side * reach * mover.stride;
        });
      } else {
        model.wheels.forEach((wheel) => { wheel.rotation.x = mover.walked / 0.036; });
        if (mover.state !== 'off' && !this.reducedMotion) model.lidar.rotation.y += dt * 12;
      }
      if (!mover.robot) continue;
      if (mover.loading !== undefined && mover.loading < 1) {
        // The product drops from where it floated onto the lid.
        mover.loading = Math.min(1, mover.loading + dt / 0.35);
        model.cargo.position.y = TRAY + (FLOAT_HEIGHT - TRAY) * (1 - ease(mover.loading));
      }
      const { sprite } = mover.plate;
      const distance = this.camera.position.distanceTo(model.root.position);
      const factor = THREE.MathUtils.clamp(distance / 17, 0.22, 2.6);
      mover.plate.scaleTo(factor);
      sprite.position.copy(model.root.position);
      sprite.position.y = 0.42 + 0.25 * factor + (mover.robot.load_kg > 0 ? 0.2 : 0);
      // Riding along, only nearby labels: the rest pile up on the horizon.
      sprite.visible = this.view !== 'ride' || (mover.robot.id !== this.selected && distance < 11);
    }

    for (const marker of this.orders.values()) {
      if (!this.reducedMotion) {
        marker.item.rotation.y = this.time * 1.2;
        marker.item.position.y = FLOAT_HEIGHT + Math.sin(this.time * 2.4 + marker.group.position.x) * 0.06;
      }
      marker.ring.scale.setScalar(marker.urgent ? 1 + pulse * 0.25 : 1);
    }
    const charging = [...this.movers.values()].filter((m) => m.state === 'charging');
    for (const { x, z, light, glow } of this.building.docks) {
      const on = charging.some(({ to }) => Math.hypot(to.x - x, to.z - z) < 0.2);
      light.material.color.set(on ? '#a78bfa' : '#55606e');
      glow.material.opacity = on ? 0.35 + pulse * 0.35 : 0;
    }
    if (moving && !this.reducedMotion) this.building.belt.offset.y -= dt * 0.9;
    for (const { plate } of this.building.stations) {
      plate.scaleTo(THREE.MathUtils.clamp(this.camera.position.distanceTo(plate.sprite.position) / 24, 0.7, 2));
    }
    this.effects = this.effects.filter((effect) => {
      if (!effect.update((effect.age += dt))) return true;
      effect.remove();
      return false;
    });
    this.markSelected(pulse);
    this.moveCamera(dt);
    for (const { dx, dz, group } of this.building.sides) {
      const reach = dx ? this.layout.width / 2 : this.layout.height / 2;
      group.visible = this.camera.position.x * dx + this.camera.position.z * dz < reach;
    }
  }

  markSelected(pulse) {
    const mover = this.movers.get(`robot-${this.selected}`);
    const order = mover && this.products.get(mover.robot.order);
    this.selectRing.visible = Boolean(mover) && this.view !== 'ride';
    this.targetRing.visible = Boolean(order);
    if (!mover) return;
    const { position } = mover.model.root;
    this.selectRing.position.x = position.x;
    this.selectRing.position.z = position.z;
    this.scanGroup.position.x = position.x;
    this.scanGroup.position.z = position.z;
    this.scanGroup.rotation.y = mover.facing;
    if (!order) return;
    const target = order.status === 'carried'
      ? this.building.stations[order.station]
      : this.orders.get(order.id)?.group.position;
    this.targetRing.visible = Boolean(target);
    if (!target) return;
    this.targetRing.position.set(target.x, 0.024, target.z);
    this.targetRing.scale.setScalar(1 + pulse * 0.35);
    this.targetRing.material.color.set(ROBOT_STATES[mover.state].colour);
  }

  moveCamera(dt) {
    const mover = this.movers.get(`robot-${this.selected}`);
    if (this.view === 'ride' && mover) {
      const { x, z } = mover.model.root.position;
      const [sin, cos] = [Math.sin(mover.facing), Math.cos(mover.facing)];
      this.camera.position.set(x - sin * 0.62, 0.62, z - cos * 0.62);
      this.camera.lookAt(x + sin * 2, 0.1, z + cos * 2);
      this.controls.target.set(x, 0.2, z);
      return;
    }
    if (this.view === 'follow' && mover) {
      const shift = mover.model.root.position.clone().setY(0.15).sub(this.chased ?? mover.model.root.position.clone().setY(0.15));
      if (this.flight) {
        this.flight.position.add(shift);
        this.flight.target.add(shift);
      } else {
        this.camera.position.add(shift);
        this.controls.target.add(shift);
      }
      this.chased = mover.model.root.position.clone().setY(0.15);
    } else {
      this.chased = null;
    }
    if (this.flight) {
      this.flight.elapsed += dt;
      const share = ease(Math.min(1, this.flight.elapsed / 0.9));
      this.camera.position.lerpVectors(this.flight.fromPosition, this.flight.position, share);
      this.controls.target.lerpVectors(this.flight.fromTarget, this.flight.target, share);
      if (share >= 1) this.flight = null;
    }
    if (this.keys.size) {
      const ahead = this.controls.target.clone().sub(this.camera.position).setY(0).normalize();
      const side = new THREE.Vector3(-ahead.z, 0, ahead.x);
      const push = new THREE.Vector3();
      if (this.keys.has('w') || this.keys.has('arrowup')) push.add(ahead);
      if (this.keys.has('s') || this.keys.has('arrowdown')) push.sub(ahead);
      if (this.keys.has('d') || this.keys.has('arrowright')) push.add(side);
      if (this.keys.has('a') || this.keys.has('arrowleft')) push.sub(side);
      push.multiplyScalar(dt * Math.max(6, this.camera.position.y * 0.9));
      this.camera.position.add(push);
      this.controls.target.add(push);
    }
    this.controls.update(dt);
  }

  render() {
    this.renderer.render(this.scene, this.camera);
  }

  /** A slow computer gets fewer pixels first, then no shadows. */
  watchSpeed(dt) {
    this.slow = (this.slow ?? 0) * 0.97 + dt * 0.03;
    this.sinceChange = (this.sinceChange ?? 0) + 1;
    if (this.sinceChange < 120 || this.slow < 0.045) return;
    this.sinceChange = 0;
    if (this.renderer.getPixelRatio() > 1) this.renderer.setPixelRatio(1);
    else if (this.sun.castShadow) this.sun.castShadow = false;
    this.resize();
  }

  start() {
    let last = performance.now();
    this.renderer.setAnimationLoop(() => {
      const now = performance.now();
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      this.watchSpeed(dt);
      this.advance(dt);
      this.render();
    });
  }

  dispose() {
    this.renderer.setAnimationLoop(null);
    this.stopListening.abort();
    this.resizer.disconnect();
    this.controls.dispose();
    this.scene.traverse((object) => {
      object.geometry?.dispose();
      for (const material of [object.material].flat().filter(Boolean)) {
        material.map?.dispose();
        material.dispose();
      }
    });
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}
