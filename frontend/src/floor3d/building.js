import * as THREE from 'three';

import { CellType as CELL } from '../lib/cells';
import {
  Plate, beltTexture, cartonTexture, floorTexture, glowTexture, seeded, wallTexture,
} from './textures';

/** The parts of the warehouse that stay put, built once from the layout. */

const RACK_LEVELS = [0.14, 0.62, 1.1];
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
    glow: glowTexture(),
  };
}

const paint = (color, extra = {}) =>
  new THREE.MeshStandardMaterial({ color, roughness: 0.6, metalness: 0.05, ...extra });

const CARTONS = ['#c79f68', '#b98c54', '#d3b07c', '#c79f68', '#a97b46', '#e6dccb', '#4f7fb8', '#5b9a78'];

/** The nearest wall to a point, as a unit step: which way its conveyor runs out. */
function wayOut(layout, x, y) {
  return [
    { d: x - 0.5, dx: -1, dz: 0 },
    { d: layout.width - 0.5 - x, dx: 1, dz: 0 },
    { d: y - 0.5, dx: 0, dz: -1 },
    { d: layout.height - 0.5 - y, dx: 0, dz: 1 },
  ].reduce((best, side) => (side.d < best.d ? side : best));
}

/** Pallet racking of the real building, to size: 96 in beams, 60 in between levels.
 *  ``upper`` holds everything above the first level. It shows only at eye level,
 *  because from above it would hide the aisles. */
const PALLET_BAYS = 18;
const LEVEL = 1.524;
const LEVELS = 6;
const PALLETS = ['#c79f68', '#d3b07c', '#e6dccb', '#b98c54', '#dfe6ec', '#9db7a5', '#8fa9c9'];

function palletRacking(layout, { root, upper, toX, toZ, random, textures }) {
  const unit = new THREE.BoxGeometry(1, 1, 1);
  const { racks, columns, column_size: column } = layout.drawing;
  const batches = () => ({
    post: new Batch(unit, paint('#1f4f9e', { roughness: 0.45 })),
    beam: new Batch(unit, paint('#ec6a13', { roughness: 0.45 })),
    wood: new Batch(unit, paint('#a98253', { roughness: 0.9 })),
    goods: new Batch(unit, paint('#ffffff', { map: textures.carton, roughness: 0.85 })),
  });
  const [low, high] = [batches(), batches()];
  for (const [x0, y0, x1, y1] of racks) {
    const long = (x1 - x0) / PALLET_BAYS;
    // A row against the edge of the slice is one pallet deep, the others are two.
    const deep = y1 - y0 > 2 ? [y0 + 0.61, y1 - 0.61] : [(y0 + y1) / 2];
    for (const y of deep) {
      for (let bay = 0; bay <= PALLET_BAYS; bay += 1) {
        for (const side of [-0.53, 0.53]) {
          low.post.add(toX(x0 + bay * long), LEVEL / 2, toZ(y + side), 0.076, LEVEL, 0.076);
          high.post.add(toX(x0 + bay * long), LEVEL * (LEVELS / 2 + 0.4), toZ(y + side), 0.076, LEVEL * (LEVELS - 1.2), 0.076);
        }
      }
      for (let level = 0; level < LEVELS; level += 1) {
        const { beam, wood, goods } = level ? high : low;
        const base = level * LEVEL;
        if (level) {
          for (const side of [-0.53, 0.53]) beam.add(toX((x0 + x1) / 2), base - 0.06, toZ(y + side), x1 - x0, 0.12, 0.05);
        }
        for (let bay = 0; bay < PALLET_BAYS; bay += 1) {
          for (const place of [0.27, 0.73]) {
            const x = toX(x0 + (bay + place) * long);
            wood.add(x, base + 0.07, toZ(y), 1.016, 0.13, 1.219);
            if (random() < 0.08) continue;
            const tall = 0.75 + random() * 0.4;
            goods.add(x, base + 0.14 + tall / 2, toZ(y), 0.98, tall, 1.17, 0, PALLETS[Math.floor(random() * PALLETS.length)]);
          }
        }
      }
    }
  }
  const tops = new Batch(unit, paint('#e3b71c'));
  for (const [x, y] of columns) {
    tops.add(toX(x), 1.1, toZ(y), column, 2.2, column);
    high.post.add(toX(x), 6, toZ(y), column, 8, column);
  }
  tops.addTo(root);
  Object.values(low).forEach((batch) => batch.addTo(root));
  Object.values(high).forEach((batch) => batch.addTo(upper, { cast: false }));
}

export function buildWarehouse(layout, textures) {
  const { width, height } = layout;
  const { grid, racks } = layout.drawing;
  // The real building ends in truck doors; its long sides are where the slice is cut.
  const real = Boolean(racks);
  const wallHeight = real ? 4.5 : WALL_HEIGHT;
  const root = new THREE.Group();
  const upper = new THREE.Group();
  upper.visible = false;
  root.add(upper);
  const unit = new THREE.BoxGeometry(1, 1, 1);
  const random = seeded(width * 31 + height);
  // From metres on the floor plan to the scene, which is centred on the floor.
  const toX = (x) => x - width / 2;
  const toZ = (y) => y - height / 2;
  const at = (row, col) => grid?.[row]?.[col];

  // ------------------------------------------------------- ground and slab
  // Outside there is only the page, darkened where the building casts a shadow.
  const yard = new THREE.Mesh(
    new THREE.PlaneGeometry(width * 5, width * 5).rotateX(-Math.PI / 2),
    new THREE.ShadowMaterial({ opacity: 0.16 })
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
  if (real) palletRacking(layout, { root, upper, toX, toZ, random, textures });
  for (let row = 0; grid && row < height; row += 1) {
    for (let col = 0; col < width; col += 1) {
      const x = toX(col + 0.5);
      const z = toZ(row + 0.5);
      const edge = row === 0 || col === 0 || row === height - 1 || col === width - 1;
      if (at(row, col) === CELL.WALL && !edge) inner.add(x, 0.8, z, 1, 1.6, 1);
      if (at(row, col) !== CELL.RACK) continue;
      for (const [dr, dc] of [[0, 0], [0, 1], [1, 0], [1, 1]]) {
        const key = `${row + dr},${col + dc}`;
        if (corners.has(key)) continue;
        corners.add(key);
        uprights.add(x - 0.5 + dc, 0.68, z - 0.5 + dr, 0.07, 1.36, 0.07);
      }
      for (const y of RACK_LEVELS) {
        decks.add(x, y, z, 0.96, 0.025, 0.96);
        if (at(row - 1, col) !== CELL.RACK) beams.add(x, y - 0.02, z - 0.5, 0.94, 0.08, 0.04);
        if (at(row + 1, col) !== CELL.RACK) beams.add(x, y - 0.02, z + 0.5, 0.94, 0.08, 0.04);
        if (at(row, col - 1) !== CELL.RACK) beams.add(x - 0.5, y - 0.02, z, 0.04, 0.08, 0.94);
        if (at(row, col + 1) !== CELL.RACK) beams.add(x + 0.5, y - 0.02, z, 0.04, 0.08, 0.94);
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
  const thick = real ? 0.2 : 0.5;
  const halfX = width / 2 - thick;
  const halfZ = height / 2 - thick;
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
    wall.scale.set(side.length, wallHeight, 0.24);
    wall.position.set(0, wallHeight / 2, -0.12);
    // No shadow of its own: it would come and go as the wall is cut away.
    wall.receiveShadow = true;
    const band = new THREE.Mesh(unit, paint('#1f4f9e'));
    band.scale.set(side.length, 0.34, 0.26);
    band.position.set(0, 0.17, -0.12);
    const cap = new THREE.Mesh(unit, paint('#3c4653'));
    cap.scale.set(side.length + 0.24, 0.1, 0.34);
    cap.position.set(0, wallHeight, -0.12);
    if (!real || side.dx) group.add(wall, band, cap);
    root.add(group);
    kerb.add(
      side.dx * (halfX + 0.12), 0.09, side.dz * (halfZ + 0.12),
      side.dx ? 0.24 : side.length, 0.18, side.dz ? 0.24 : side.length
    );
    return { ...side, group };
  });
  kerb.addTo(root);
  const sideFacing = (dx, dz) => sides.find((s) => s.dx === dx && s.dz === dz);

  // The far wall carries roller doors. The real building has its own, where they are.
  const slats = textures.wall.clone();
  slats.rotation = Math.PI / 2;
  slats.repeat.set(9, 1);
  const shutter = paint('#7f93ab', { map: slats, roughness: 0.5 });
  const frameMaterial = paint('#e3b71c');
  const addDoor = (group, along, wide, tall) => {
    const frame = new THREE.Mesh(unit, frameMaterial);
    frame.scale.set(wide + 0.3, tall + 0.15, 0.05);
    frame.position.set(along, tall / 2 + 0.07, 0.01);
    const door = new THREE.Mesh(unit, shutter);
    door.scale.set(wide, tall, 0.06);
    door.position.set(along, tall / 2, 0.02);
    group.add(frame, door);
  };
  if (real) {
    const { north_doors: north, south_doors: south, door_width: wide } = layout.drawing;
    north.forEach((y) => addDoor(sideFacing(-1, 0).group, -toZ(y), wide, 2.9));
    south.forEach((y) => addDoor(sideFacing(1, 0).group, toZ(y), wide, 2.9));
  } else {
    for (let x = 6; x < width / 2 - 2; x += 6) {
      for (const along of [-x, x]) addDoor(sideFacing(0, -1).group, along, 2.2, 2);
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
  const stations = [];
  // A parked lorry, ``along`` metres to one side of the middle of its wall.
  const park = (side, along, colour) => {
    const local = (batch, lx, ly, lz, ...rest) => batch.push([lx + along, ly, lz, ...rest]);
    side.userData.lorry ??= { box: [], tyre: [] };
    const { box, tyre } = side.userData.lorry;
    // A real trailer is 53 ft long. The drawn floors have short ones.
    const long = real ? 16.15 : 5;
    const back = -0.6 - long / 2;
    const cab = -long - 1.5;
    local(box, 0, 1.35, back, 2.1, 1.9, long, 0, '#f3f6f9');
    local(box, 0, 1.35, back, 2.12, 0.3, long - 0.4, 0, colour);
    local(box, 0, 0.36, back - 0.3, 1.7, 0.16, long + 0.8, 0, '#2b313a');
    local(box, 0, 1, cab, 2, 1.4, 1.5, 0, '#e2e8f0');
    local(box, 0, 1.3, cab - 0.6, 1.8, 0.6, 0.4, 0, '#1c2733');
    for (const lx of [-0.85, 0.85]) for (const lz of [-1.6, -2.6, cab + 0.1]) local(tyre, lx, 0.32, lz);
  };
  const LORRIES = ['#1f4f9e', '#0d9488', '#b45309', '#6d28d9'];
  layout.stations.forEach(([sx, sy], index) => {
    const x = toX(sx);
    const z = toZ(sy);
    const out = real ? { d: width - 0.2 - sx, dx: 1, dz: 0 } : wayOut(layout, sx, sy);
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
    stations.push({ number: index + 1, x, z, out, plate });

    // A lorry waits outside every other hatch, for the parcels the belt takes out.
    if (index % 2 === 0) {
      const along = out.dz ? -out.dz * x : out.dx * z;
      park(sideFacing(out.dx, out.dz).group, along, LORRIES[(index / 2) % 4]);
    }
  });
  if (real) {
    layout.drawing.north_doors.forEach((y, i) => {
      if (i % 3 === 0) park(sideFacing(-1, 0).group, -toZ(y), LORRIES[(i / 3) % 4]);
    });
  }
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

  // ----------------------------------------------------------------- docks
  // A Roomba-style dock against the wall: a low plate to park on, a back piece
  // with the contacts, and a light that shows when it is charging.
  const docks = [];
  const housing = new Batch(unit, paint('#1b2027', { roughness: 0.45 }));
  const plates = new Batch(unit, paint('#3a424d', { metalness: 0.3 }));
  layout.docks.forEach(([dx, dy]) => {
    const x = toX(dx);
    const z = toZ(dy);
    // In the real building the docks back onto the ends of the racking.
    const out = real ? { dx: -1, dz: 0 } : wayOut(layout, dx, dy);
    const across = (narrow, wide) => (out.dx ? [narrow, wide] : [wide, narrow]);
    const [bx, bz] = across(0.12, 0.3);
    housing.add(x + out.dx * 0.27, 0.075, z + out.dz * 0.27, bx, 0.15, bz);
    const [px, pz] = across(0.42, 0.34);
    plates.add(x, 0.006, z, px, 0.012, pz);
    const light = new THREE.Mesh(
      new THREE.BoxGeometry(...(out.dx ? [0.02, 0.02, 0.16] : [0.16, 0.02, 0.02])),
      new THREE.MeshBasicMaterial({ color: '#55606e' })
    );
    light.position.set(x + out.dx * 0.27, 0.158, z + out.dz * 0.27);
    const glow = new THREE.Mesh(
      new THREE.PlaneGeometry(1.1, 1.1).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({
        color: '#8b5cf6', map: textures.glow, transparent: true, opacity: 0,
        depthWrite: false, blending: THREE.AdditiveBlending,
      })
    );
    glow.position.set(x, 0.02, z);
    root.add(light, glow);
    docks.push({ x, z, light, glow });
  });
  housing.addTo(root);
  plates.addTo(root);

  return { root, upper, wallHeight, sides, stations, docks, toX, toZ, belt: beltMaterial.map };
}
