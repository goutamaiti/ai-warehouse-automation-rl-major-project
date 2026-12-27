import * as THREE from 'three';

import { CellType as CELL } from '../lib/grid';
import { BRAND } from '../lib/site';
import {
  Plate, beltTexture, cartonTexture, floorTexture, glowTexture, seeded, textTexture, wallTexture, yardTexture,
} from './textures';

/** The parts of the warehouse that stay put, built once from the layout. */

export const RACK_LEVELS = [0.14, 0.62, 1.1];
export const BELT_HEIGHT = 1.02;
const WALL_HEIGHT = 2.7;

/** Collects many copies of one shape and draws them in a single call. */
class Batch {
  constructor(geometry, material) {
    this.geometry = geometry;
    this.material = material;
    this.items = [];
  }

  add(x, y, z, sx = 1, sy = 1, sz = 1, turn = 0, color = null) {
    this.items.push({ x, y, z, sx, sy, sz, turn, color });
  }

  addTo(parent, { cast = true, receive = true } = {}) {
    if (!this.items.length) return;
    const mesh = new THREE.InstancedMesh(this.geometry, this.material, this.items.length);
    const dummy = new THREE.Object3D();
    const tint = new THREE.Color();
    this.items.forEach((item, i) => {
      dummy.position.set(item.x, item.y, item.z);
      dummy.rotation.set(0, item.turn, 0);
      dummy.scale.set(item.sx, item.sy, item.sz);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
      if (item.color) mesh.setColorAt(i, tint.set(item.color));
    });
    mesh.castShadow = cast;
    mesh.receiveShadow = receive;
    parent.add(mesh);
  }
}

export function createTextures() {
  return {
    wall: wallTexture(),
    carton: cartonTexture(),
    belt: beltTexture(),
    yard: yardTexture(),
    glow: glowTexture(),
  };
}

const paint = (color, extra = {}) =>
  new THREE.MeshStandardMaterial({ color, roughness: 0.6, metalness: 0.05, ...extra });

const CARTONS = ['#c79f68', '#b98c54', '#d3b07c', '#c79f68', '#a97b46', '#e6dccb', '#4f7fb8', '#5b9a78'];

/** The nearest wall to a cell, as a unit step: which way its conveyor runs out. */
function wayOut(layout, row, col) {
  return [
    { d: col, dx: -1, dz: 0 },
    { d: layout.width - 1 - col, dx: 1, dz: 0 },
    { d: row, dx: 0, dz: -1 },
    { d: layout.height - 1 - row, dx: 0, dz: 1 },
  ].reduce((best, side) => (side.d < best.d ? side : best));
}

export function buildWarehouse(layout, textures) {
  const { width, height, grid } = layout;
  const root = new THREE.Group();
  const unit = new THREE.BoxGeometry(1, 1, 1);
  const random = seeded(width * 31 + height);
  const toX = (col) => col - (width - 1) / 2;
  const toZ = (row) => row - (height - 1) / 2;
  const at = (row, col) => grid[row]?.[col];

  // ------------------------------------------------------- ground and slab
  textures.yard.repeat.set(30, 30);
  const yard = new THREE.Mesh(
    new THREE.PlaneGeometry(240, 240).rotateX(-Math.PI / 2),
    paint('#ffffff', { map: textures.yard, roughness: 1 })
  );
  yard.position.y = -0.12;
  yard.receiveShadow = true;
  root.add(yard);
  const slab = new THREE.Mesh(
    new THREE.PlaneGeometry(width, height).rotateX(-Math.PI / 2),
    paint('#ffffff', { map: floorTexture(layout), roughness: 0.5, metalness: 0.05 })
  );
  slab.receiveShadow = true;
  root.add(slab);

  // --------------------------------------------------------------- racking
  const uprights = new Batch(unit, paint('#1f4f9e', { roughness: 0.45 }));
  const beams = new Batch(unit, paint('#ec6a13', { roughness: 0.45 }));
  const decks = new Batch(unit, paint('#8b95a1', { roughness: 0.5, metalness: 0.4 }));
  const cartons = new Batch(unit, paint('#ffffff', { map: textures.carton, roughness: 0.85 }));
  const inner = new Batch(unit, new THREE.MeshStandardMaterial({ map: textures.wall, color: '#8794a6' }));
  const corners = new Set();
  for (let row = 0; row < height; row += 1) {
    for (let col = 0; col < width; col += 1) {
      const x = toX(col);
      const z = toZ(row);
      const edge = row === 0 || col === 0 || row === height - 1 || col === width - 1;
      if (at(row, col) === CELL.WALL && !edge) inner.add(x, 0.8, z, 1, 1.6, 1);
      if (at(row, col) !== CELL.SHELF) continue;
      for (const [dr, dc] of [[0, 0], [0, 1], [1, 0], [1, 1]]) {
        const key = `${row + dr},${col + dc}`;
        if (corners.has(key)) continue;
        corners.add(key);
        uprights.add(x - 0.5 + dc, 0.68, z - 0.5 + dr, 0.07, 1.36, 0.07);
      }
      for (const y of RACK_LEVELS) {
        decks.add(x, y, z, 0.96, 0.025, 0.96);
        if (at(row - 1, col) !== CELL.SHELF) beams.add(x, y - 0.02, z - 0.5, 0.94, 0.08, 0.04);
        if (at(row + 1, col) !== CELL.SHELF) beams.add(x, y - 0.02, z + 0.5, 0.94, 0.08, 0.04);
        if (at(row, col - 1) !== CELL.SHELF) beams.add(x - 0.5, y - 0.02, z, 0.04, 0.08, 0.94);
        if (at(row, col + 1) !== CELL.SHELF) beams.add(x + 0.5, y - 0.02, z, 0.04, 0.08, 0.94);
        for (const [ox, oz] of [[-0.23, -0.23], [0.23, -0.23], [-0.23, 0.23], [0.23, 0.23]]) {
          if (random() < 0.13) continue;
          const tall = 0.18 + random() * 0.17;
          const wide = 0.3 + random() * 0.12;
          cartons.add(
            x + ox, y + 0.013 + tall / 2, z + oz, wide, tall, 0.3 + random() * 0.12,
            (random() - 0.5) * 0.16, CARTONS[Math.floor(random() * CARTONS.length)]
          );
        }
      }
    }
  }
  uprights.addTo(root);
  beams.addTo(root, { cast: false });
  decks.addTo(root);
  cartons.addTo(root);
  inner.addTo(root);

  // ----------------------------------------------------------------- walls
  // A wall between the camera and the floor drops to a kerb, like a cutaway.
  const kerb = new Batch(unit, paint('#55606e'));
  const halfX = width / 2 - 0.5;
  const halfZ = height / 2 - 0.5;
  const sides = [
    { dx: 0, dz: -1, length: width, turn: 0 },
    { dx: 0, dz: 1, length: width, turn: Math.PI },
    { dx: -1, dz: 0, length: height, turn: Math.PI / 2 },
    { dx: 1, dz: 0, length: height, turn: -Math.PI / 2 },
  ].map((side) => {
    const group = new THREE.Group();
    group.position.set(side.dx * halfX, 0, side.dz * halfZ);
    group.rotation.y = side.turn;
    const sheet = textures.wall.clone();
    sheet.repeat.set(side.length * 1.5, 1);
    const wall = new THREE.Mesh(unit, paint('#ffffff', { map: sheet, metalness: 0.15 }));
    wall.scale.set(side.length, WALL_HEIGHT, 0.24);
    wall.position.set(0, WALL_HEIGHT / 2, -0.12);
    // No shadow of its own: it would come and go as the wall is cut away.
    wall.receiveShadow = true;
    const band = new THREE.Mesh(unit, paint('#1f4f9e'));
    band.scale.set(side.length, 0.34, 0.26);
    band.position.set(0, 0.17, -0.12);
    const cap = new THREE.Mesh(unit, paint('#3c4653'));
    cap.scale.set(side.length + 0.24, 0.1, 0.34);
    cap.position.set(0, WALL_HEIGHT, -0.12);
    group.add(wall, band, cap);
    root.add(group);
    kerb.add(
      side.dx * (halfX + 0.12), 0.09, side.dz * (halfZ + 0.12),
      side.dx ? 0.24 : side.length, 0.18, side.dz ? 0.24 : side.length
    );
    return { ...side, group };
  });
  kerb.addTo(root);
  const sideFacing = (dx, dz) => sides.find((s) => s.dx === dx && s.dz === dz);

  // The far wall carries the sign and roller doors.
  const back = sideFacing(0, -1).group;
  const sign = new THREE.Mesh(
    new THREE.PlaneGeometry(7, 0.95),
    new THREE.MeshStandardMaterial({
      map: textTexture(`${BRAND} warehouse`, { width: 1024, height: 140, size: 96, paper: '#14325f' }),
      roughness: 0.5,
    })
  );
  sign.position.set(0, 2, 0.02);
  back.add(sign);
  const slats = textures.wall.clone();
  slats.rotation = Math.PI / 2;
  slats.repeat.set(9, 1);
  const shutter = paint('#7f93ab', { map: slats, roughness: 0.5 });
  const frameMaterial = paint('#e3b71c');
  for (let x = 6; x < width / 2 - 2; x += 6) {
    for (const px of [-x, x]) {
      const frame = new THREE.Mesh(unit, frameMaterial);
      frame.scale.set(2.5, 2.15, 0.05);
      frame.position.set(px, 1.07, 0.01);
      const door = new THREE.Mesh(unit, shutter);
      door.scale.set(2.2, 2, 0.06);
      door.position.set(px, 1, 0.02);
      back.add(frame, door);
    }
  }

  // ------------------------------------------------------ packing stations
  textures.belt.repeat.set(1, 6);
  const beltMaterial = paint('#ffffff', { map: textures.belt, roughness: 0.8 });
  const rail = new Batch(unit, paint('#5d6875', { metalness: 0.5, roughness: 0.4 }));
  const gantry = new Batch(unit, paint('#dc2626', { roughness: 0.4 }));
  const hatch = new Batch(unit, paint('#10151d'));
  const lorry = new Batch(unit, paint('#ffffff', { roughness: 0.4 }));
  const tyres = new Batch(new THREE.CylinderGeometry(0.42, 0.42, 0.3, 20).rotateZ(Math.PI / 2), paint('#14171c'));
  const stations = new Map();
  (layout.dropoff_choices ?? []).forEach(([row, col], index) => {
    const x = toX(col);
    const z = toZ(row);
    const out = wayOut(layout, row, col);
    // The gantry stands over the cell, so a robot drives in underneath it.
    for (const sx of [-0.46, 0.46]) for (const sz of [-0.46, 0.46]) gantry.add(x + sx, 0.62, z + sz, 0.06, 1.24, 0.06);
    gantry.add(x, 1.24, z - 0.46, 0.98, 0.07, 0.07);
    gantry.add(x, 1.24, z + 0.46, 0.98, 0.07, 0.07);
    const run = out.d + 0.1;
    const belt = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.05, run), beltMaterial);
    belt.position.set(x + (out.dx * run) / 2, BELT_HEIGHT - 0.04, z + (out.dz * run) / 2);
    belt.rotation.y = out.dx ? Math.PI / 2 : 0;
    belt.castShadow = true;
    root.add(belt);
    for (const side of [-0.26, 0.26]) {
      rail.add(
        x + (out.dx * run) / 2 + (out.dx ? 0 : side), BELT_HEIGHT, z + (out.dz * run) / 2 + (out.dz ? 0 : side),
        out.dx ? run : 0.05, 0.1, out.dz ? run : 0.05
      );
    }
    hatch.add(
      x + out.dx * (out.d - 0.02), BELT_HEIGHT + 0.16, z + out.dz * (out.d - 0.02),
      out.dx ? 0.1 : 0.8, 0.62, out.dz ? 0.1 : 0.8
    );
    const plate = new Plate(256, 96, 0.62, { throughRacking: false });
    plate.sprite.position.set(x, 1.72, z);
    root.add(plate.sprite);
    stations.set(`${row},${col}`, { number: index + 1, x, z, out, plate });

    // A lorry waits outside every other hatch, for the parcels the belt takes out.
    if (index % 2 === 0) {
      const side = sideFacing(out.dx, out.dz).group;
      const alongX = -(out.dz ? out.dz * x : -out.dx * z);
      const local = (batch, lx, ly, lz, ...rest) => batch.push([lx + alongX, ly, lz, ...rest]);
      side.userData.lorry ??= { box: [], tyre: [] };
      const { box, tyre } = side.userData.lorry;
      local(box, 0, 1.35, -3.1, 2.1, 1.9, 5, 0, '#f3f6f9');
      local(box, 0, 1.35, -3.1, 2.12, 0.3, 4.6, 0, ['#1f4f9e', '#0d9488', '#b45309', '#6d28d9'][(index / 2) % 4]);
      local(box, 0, 0.36, -3.4, 1.7, 0.16, 5.8, 0, '#2b313a');
      local(box, 0, 1, -6.5, 2, 1.4, 1.5, 0, '#e2e8f0');
      local(box, 0, 1.3, -7.1, 1.8, 0.6, 0.4, 0, '#1c2733');
      for (const lx of [-0.85, 0.85]) for (const lz of [-1.6, -2.6, -6.4]) local(tyre, lx, 0.32, lz);
    }
  });
  rail.addTo(root);
  gantry.addTo(root);
  hatch.addTo(root, { cast: false });
  sides.forEach(({ group }) => {
    const parked = group.userData.lorry;
    if (!parked) return;
    lorry.items = [];
    tyres.items = [];
    parked.box.forEach((args) => lorry.add(...args));
    parked.tyre.forEach((args) => tyres.add(...args));
    lorry.addTo(group);
    tyres.addTo(group);
  });

  // -------------------------------------------------------------- chargers
  const chargers = new Map();
  const cabinets = new Batch(unit, paint('#ece9f7', { roughness: 0.4 }));
  const ringGeometry = new THREE.RingGeometry(0.36, 0.46, 40).rotateX(-Math.PI / 2);
  layout.zones?.forEach(({ charger: [row, col] }) => {
    const x = toX(col);
    const z = toZ(row);
    const out = wayOut(layout, row, col);
    const ring = new THREE.Mesh(
      ringGeometry,
      new THREE.MeshBasicMaterial({ color: '#8b5cf6', transparent: true, opacity: 0.8 })
    );
    ring.position.set(x, 0.02, z);
    const glow = new THREE.Mesh(
      new THREE.PlaneGeometry(2.2, 2.2).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({
        color: '#8b5cf6', map: textures.glow, transparent: true, opacity: 0,
        depthWrite: false, blending: THREE.AdditiveBlending,
      })
    );
    glow.position.set(x, 0.03, z);
    root.add(ring, glow);
    // The cabinet hangs on the wall cell behind the bay, clear of the robot.
    const cx = x + out.dx * 0.58;
    const cz = z + out.dz * 0.58;
    cabinets.add(cx, 0.55, cz, out.dx ? 0.14 : 0.5, 0.75, out.dz ? 0.14 : 0.5);
    cabinets.add(cx - out.dx * 0.08, 0.72, cz - out.dz * 0.08, out.dx ? 0.02 : 0.3, 0.2, out.dz ? 0.02 : 0.3, 0, '#7c3aed');
    chargers.set(`${row},${col}`, { ring, glow });
  });
  cabinets.addTo(root);

  return { root, sides, stations, chargers, toX, toZ, belt: beltMaterial.map };
}
