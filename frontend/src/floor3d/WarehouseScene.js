import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';

import { CellType as CELL } from '../lib/cells';
import { BELT_HEIGHT, WALL_HEIGHT, buildWarehouse, createTextures } from './building';
import { createForklift, createKit, createProduct, createRobot, createWorker } from './models';
import { Plate, robotPlate, signPlate } from './textures';

/**
 * The live floor in 3D.
 *
 * It is a picture of the simulator's frames and decides nothing: a robot is
 * drawn moving from the cell in the last frame to the cell in this one, and an
 * event (a pickup, a delivery) plays only because the simulator reported it.
 *
 * Plain three.js rather than React components, because it redraws sixty times a
 * second while React hears from the simulator a few times a second.
 */

/** What each robot is doing, from the frame alone, with one colour each. */
export const ROBOT_STATES = {
  idle: { label: 'Free', colour: '#e2e8f0' },
  collecting: { label: 'Collecting', colour: '#38bdf8' },
  carrying: { label: 'Carrying', colour: '#facc15' },
  charging: { label: 'Charging', colour: '#a78bfa' },
  flat: { label: 'Out of charge', colour: '#94a3b8' },
};

export function robotState(robot, layout) {
  if (!robot.alive) return 'flat';
  const [row, col] = robot.position;
  if (layout.grid[row][col] === CELL.CHARGING && robot.battery < 99.5) return 'charging';
  if (robot.carrying) return 'carrying';
  return robot.task ? 'collecting' : 'idle';
}

const PICKUP_GREEN = '#22c55e';
const FLOAT_HEIGHT = 0.75;
const TRAIL_LENGTH = 24;

const ease = (t) => t * t * (3 - 2 * t);
const turnTowards = (from, to, share) =>
  from + Math.atan2(Math.sin(to - from), Math.cos(to - from)) * share;

export class WarehouseScene {
  constructor(container, layout, { insets, onSelect, onPickCell, onView, reducedMotion = false }) {
    this.container = container;
    this.layout = layout;
    this.insets = insets;
    this.onSelect = onSelect;
    this.onPickCell = onPickCell;
    this.onView = onView;
    this.reducedMotion = reducedMotion;
    this.time = 0;
    this.tickLength = 0.25;
    this.movers = new Map();
    this.orders = new Map();
    this.effects = [];
    this.trail = [];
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
    this.controls.minDistance = 3;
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
    this.selectRing = flat(0.56, 0.64, '#ffffff', 0.95);
    this.targetRing = flat(0.3, 0.46, '#ffffff', 0.9);
    this.cellRing = flat(0.4, 0.5, '#2563eb', 1);
    [this.selectRing, this.targetRing, this.cellRing].forEach((ring) => {
      ring.visible = false;
      ring.position.y = 0.035;
      this.scene.add(ring);
    });
    this.trailMesh = new THREE.InstancedMesh(
      new THREE.CircleGeometry(0.09, 16).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: '#ffffff', transparent: true, opacity: 0.7, depthWrite: false }),
      TRAIL_LENGTH
    );
    this.trailMesh.count = 0;
    this.trailMesh.frustumCulled = false;
    this.scene.add(this.trailMesh);
    this.orderGeometry = {
      ring: new THREE.RingGeometry(0.33, 0.44, 32).rotateX(-Math.PI / 2),
      column: new THREE.CylinderGeometry(0.3, 0.36, 2.4, 24, 1, true).translate(0, 1.2, 0),
    };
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
    const row = Math.round(ground.z + (this.layout.height - 1) / 2);
    const col = Math.round(ground.x + (this.layout.width - 1) / 2);
    this.onPickCell?.(this.layout.grid[row]?.[col] === CELL.STORAGE ? [row, col] : null);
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
    this.kit.mat.beam.opacity = night ? 0.6 : 0.07;
    this.renderer.toneMappingExposure = night ? 1.05 : 0.95;
  }

  /** The cell chosen for an order, ringed on the floor. */
  setHighlight(cell) {
    this.cellRing.visible = Boolean(cell);
    if (cell) this.cellRing.position.set(this.building.toX(cell[1]), 0.036, this.building.toZ(cell[0]));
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
    this.trail = [];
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
          position: new THREE.Vector3(x + 1.6, 6.2, z + 5.4), target: new THREE.Vector3(x, 0.2, z), elapsed: 0, chase: mover,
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
    this.products = new Map((frame.requests ?? []).map((r) => [r.id, r]));
    const seen = new Set();

    for (const robot of frame.robots ?? []) {
      const key = `robot-${robot.id}`;
      seen.add(key);
      const mover = this.movers.get(key) ?? this.addMover(key, robot.position, createRobot(this.kit, robot.id), robot);
      this.send(mover, robot.position);
      this.dressRobot(mover, robot);
    }
    for (const obstacle of frame.obstacles ?? []) {
      const key = `traffic-${obstacle.id}`;
      seen.add(key);
      // One in three is a forklift. To the simulator they are all the same.
      const mover = this.movers.get(key) ?? this.addMover(
        key, obstacle.position,
        obstacle.id % 3 === 2 ? createForklift(this.kit) : createWorker(this.kit, obstacle.id)
      );
      this.send(mover, obstacle.position);
    }
    for (const [key, mover] of this.movers) {
      if (seen.has(key)) continue;
      this.scene.remove(mover.model.root);
      if (mover.plate) this.scene.remove(mover.plate.sprite);
      this.movers.delete(key);
    }
    this.placeOrders(frame);
    this.countParcels(frame);
    for (const [robotId, event] of frame.events ?? []) {
      if (event === 'delivery') this.playDelivery(this.movers.get(`robot-${robotId}`));
    }
  }

  addMover(key, [row, col], model, robot = null) {
    const position = new THREE.Vector3(this.building.toX(col), 0, this.building.toZ(row));
    model.root.position.copy(position);
    this.scene.add(model.root);
    const mover = {
      key, model, robot, from: position.clone(), to: position.clone(), elapsed: 1, heading: 0, facing: 0, walked: 0, speed: 0,
    };
    if (robot) {
      mover.plate = new Plate(256, 88, 0.42);
      this.scene.add(mover.plate.sprite);
    }
    this.movers.set(key, mover);
    return mover;
  }

  send(mover, [row, col]) {
    const x = this.building.toX(col);
    const z = this.building.toZ(row);
    mover.from.copy(mover.model.root.position);
    mover.to.set(x, 0, z);
    mover.elapsed = 0;
    const dx = x - mover.from.x;
    const dz = z - mover.from.z;
    mover.speed = Math.hypot(dx, dz);
    if (mover.speed > 0.05) mover.heading = Math.atan2(dx, dz);
    // Several steps at once: a jump, not a dash through the racking.
    if (mover.speed > 2.1) {
      mover.model.root.position.copy(mover.to);
      mover.from.copy(mover.to);
      mover.speed = 0;
      mover.facing = mover.heading;
    }
  }

  dressRobot(mover, robot) {
    mover.robot = robot;
    const state = robotState(robot, this.layout);
    const { colour, label } = ROBOT_STATES[state];
    const low = robot.alive && robot.battery_state === 'critical' && state !== 'charging';
    mover.state = state;
    mover.model.strip.color.set(low ? '#ef4444' : colour);
    mover.model.paint.color.set(
      state === 'flat' ? '#8b95a1' : robot.carrying ? '#f5c211' : '#20262f'
    );
    mover.model.beam.visible = state !== 'flat';
    robotPlate(mover.plate, { id: robot.id, battery: robot.battery, colour: low ? '#f87171' : colour, note: low ? 'Low battery' : label });

    const order = robot.carrying ? this.products.get(robot.task?.id) : null;
    const cargo = robot.carrying ? `${order?.id}` : null;
    if (cargo !== mover.cargo) {
      mover.cargo = cargo;
      mover.model.cargo.clear();
      if (cargo) {
        mover.product = order?.product;
        mover.model.cargo.add(createProduct(this.kit, order?.product));
        mover.loading = 0;
      }
    }
    if (robot.id === this.selected) {
      const last = this.trail.at(-1);
      if (!last || last[0] !== robot.position[0] || last[1] !== robot.position[1]) {
        this.trail = [...this.trail, robot.position].slice(-TRAIL_LENGTH);
      }
    }
  }

  /** Products waiting at a pick point float over it in a green light. */
  placeOrders(frame) {
    const carried = new Set((frame.robots ?? []).filter((r) => r.carrying).map((r) => r.id));
    const waiting = (frame.requests ?? []).filter(
      (r) => r.status === 'waiting' || (r.status === 'assigned' && !carried.has(r.robot_id))
    );
    const ids = new Set(waiting.map((r) => r.id));
    for (const [id, marker] of this.orders) {
      if (ids.has(id)) continue;
      this.scene.remove(marker.group);
      marker.materials.forEach((m) => m.dispose());
      this.orders.delete(id);
    }
    for (const order of waiting) {
      if (this.orders.has(order.id)) continue;
      const urgent = order.priority === 'urgent';
      const group = new THREE.Group();
      group.position.set(this.building.toX(order.pickup[1]), 0, this.building.toZ(order.pickup[0]));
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
      group.add(ring, column, item);
      this.scene.add(group);
      this.orders.set(order.id, { group, item, ring, urgent, materials: [ringMaterial, columnMaterial] });
    }
  }

  countParcels(frame) {
    const counts = {};
    for (const request of frame.requests ?? []) {
      if (request.status !== 'delivered') continue;
      const key = request.dropoff.join(',');
      counts[key] = (counts[key] ?? 0) + 1;
    }
    for (const [key, station] of this.building.stations) {
      signPlate(station.plate, { title: `Packing ${station.number}`, detail: `${counts[key] ?? 0} delivered`, colour: '#c81e1e' });
    }
  }

  /** The parcel rises off the robot and rides the belt out through the wall. */
  playDelivery(mover) {
    if (!mover) return;
    const x = mover.to.x;
    const z = mover.to.z;
    const station = [...this.building.stations.values()].find((s) => Math.hypot(s.x - x, s.z - z) < 0.2);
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
          x + station.out.dx * ride, 0.34 + ease(rise) * (BELT_HEIGHT - 0.34), z + station.out.dz * ride
        );
        parcel.visible = ride < station.out.d + 0.2;
        note.sprite.position.set(x, 2.3 + age * 0.35, z);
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
      mover.facing = turnTowards(mover.facing, mover.heading, 1 - Math.exp(-dt * Math.max(9, 3 / this.tickLength)));
      model.root.rotation.y = mover.facing;
      model.wheels.forEach((wheel) => { wheel.rotation.x = mover.walked / 0.1; });
      if (model.limbs) {
        const stride = step > 0 ? 1 : 0;
        mover.stride = (mover.stride ?? 0) + (stride - (mover.stride ?? 0)) * Math.min(1, dt * 10);
        model.limbs.forEach(([limb, side, reach]) => {
          limb.rotation.x = Math.sin(mover.walked * 6) * side * reach * mover.stride;
        });
      }
      if (model.beacon) model.beacon.visible = this.reducedMotion || Math.sin(this.time * 9) > -0.2;
      if (!mover.robot) continue;
      if (mover.loading !== undefined && mover.loading < 1) {
        // The product drops from where it floated onto the lid.
        mover.loading = Math.min(1, mover.loading + dt / 0.35);
        model.cargo.position.y = 0.32 + (FLOAT_HEIGHT - 0.32) * (1 - ease(mover.loading));
      }
      const { sprite } = mover.plate;
      const distance = this.camera.position.distanceTo(model.root.position);
      const factor = THREE.MathUtils.clamp(distance / 17, 0.55, 2.6);
      mover.plate.scaleTo(factor);
      sprite.position.copy(model.root.position);
      sprite.position.y = 0.95 + 0.25 * factor + (mover.robot.carrying ? 0.12 : 0);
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
    const charging = new Set(
      [...this.movers.values()].filter((m) => m.state === 'charging').map((m) => m.robot.position.join(','))
    );
    for (const [key, { ring, glow }] of this.building.chargers) {
      const on = charging.has(key);
      ring.material.opacity = on ? 0.6 + pulse * 0.4 : 0.55;
      glow.material.opacity = on ? 0.45 + pulse * 0.45 : this.night ? 0.25 : 0;
    }
    if (moving && !this.reducedMotion) this.building.belt.offset.y -= dt * 0.9;
    for (const { plate } of this.building.stations.values()) {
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
    this.selectRing.visible = Boolean(mover) && this.view !== 'ride';
    const task = mover?.robot.task;
    this.targetRing.visible = Boolean(task);
    this.trailMesh.count = 0;
    if (!mover) return;
    const tint = ROBOT_STATES[mover.state].colour;
    this.selectRing.position.x = mover.model.root.position.x;
    this.selectRing.position.z = mover.model.root.position.z;
    if (task) {
      const [row, col] = task.status === 'picked_up' ? task.dropoff : task.pickup;
      this.targetRing.position.set(this.building.toX(col), 0.04, this.building.toZ(row));
      this.targetRing.scale.setScalar(1 + pulse * 0.35);
      this.targetRing.material.color.set(tint);
    }
    const dummy = new THREE.Object3D();
    this.trail.slice(0, -1).forEach(([row, col], i, all) => {
      dummy.position.set(this.building.toX(col), 0.032, this.building.toZ(row));
      dummy.scale.setScalar(0.35 + (0.65 * (i + 1)) / all.length);
      dummy.updateMatrix();
      this.trailMesh.setMatrixAt(i, dummy.matrix);
      this.trailMesh.count = i + 1;
    });
    this.trailMesh.instanceMatrix.needsUpdate = true;
  }

  moveCamera(dt) {
    const mover = this.movers.get(`robot-${this.selected}`);
    if (this.view === 'ride' && mover) {
      const { x, z } = mover.model.root.position;
      const [sin, cos] = [Math.sin(mover.facing), Math.cos(mover.facing)];
      this.camera.position.set(x - sin * 1.15, 1.22, z - cos * 1.15);
      this.camera.lookAt(x + sin * 3, 0.25, z + cos * 3);
      this.controls.target.set(x, 0.2, z);
      return;
    }
    if (this.view === 'follow' && mover) {
      const shift = mover.model.root.position.clone().setY(0.2).sub(this.chased ?? mover.model.root.position.clone().setY(0.2));
      if (this.flight) {
        this.flight.position.add(shift);
        this.flight.target.add(shift);
      } else {
        this.camera.position.add(shift);
        this.controls.target.add(shift);
      }
      this.chased = mover.model.root.position.clone().setY(0.2);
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
