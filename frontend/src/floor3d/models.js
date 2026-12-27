import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';

import { textTexture } from './textures';

/** Everything that moves, built from simple shapes. One metre is one grid cell,
 *  and every model faces +z. */

const standard = (color, extra = {}) =>
  new THREE.MeshStandardMaterial({ color, roughness: 0.65, metalness: 0.05, ...extra });

function part(parent, geometry, material, x = 0, y = 0, z = 0, shadow = true) {
  const mesh = new THREE.Mesh(geometry, material);
  mesh.position.set(x, y, z);
  mesh.castShadow = shadow;
  mesh.receiveShadow = true;
  parent.add(mesh);
  return mesh;
}

/** Shapes and finishes shared by every copy of a model. */
export function createKit(textures) {
  const box = (w, h, d) => new THREE.BoxGeometry(w, h, d);
  const cylinder = (r, h, n = 16) => new THREE.CylinderGeometry(r, r, h, n);
  return {
    textures,
    geo: {
      hull: new RoundedBoxGeometry(0.66, 0.2, 0.8, 3, 0.07),
      skirt: new RoundedBoxGeometry(0.7, 0.07, 0.84, 2, 0.03),
      strip: new RoundedBoxGeometry(0.675, 0.03, 0.815, 2, 0.014),
      lid: new RoundedBoxGeometry(0.5, 0.03, 0.5, 2, 0.012),
      wheel: cylinder(0.085, 0.07).rotateZ(Math.PI / 2),
      lidar: cylinder(0.075, 0.07, 20),
      lamp: box(0.13, 0.045, 0.02),
      decal: new THREE.PlaneGeometry(0.3, 0.3).rotateX(-Math.PI / 2),
      carton: box(0.42, 0.32, 0.42),
      beam: new THREE.PlaneGeometry(1.1, 2).rotateX(-Math.PI / 2).translate(0, 0, 0.95),
      leg: box(0.1, 0.46, 0.12).translate(0, -0.23, 0),
      arm: box(0.08, 0.4, 0.09).translate(0, -0.18, 0),
      torso: new RoundedBoxGeometry(0.34, 0.44, 0.2, 2, 0.05),
      band: box(0.35, 0.045, 0.21),
      head: new THREE.SphereGeometry(0.105, 16, 12),
      hat: new THREE.SphereGeometry(0.125, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2),
      brim: cylinder(0.15, 0.02, 20),
      truckBody: new RoundedBoxGeometry(0.56, 0.4, 0.56, 2, 0.06),
      post: box(0.04, 0.72, 0.04),
      roof: box(0.52, 0.04, 0.42),
      mast: box(0.05, 1.1, 0.06),
      fork: box(0.07, 0.03, 0.34),
      pallet: box(0.5, 0.07, 0.34),
      load: box(0.44, 0.28, 0.3),
      beacon: cylinder(0.045, 0.07, 12),
      tyre: cylinder(0.12, 0.1).rotateZ(Math.PI / 2),
      bottle: cylinder(0.055, 0.24, 10),
      hit: box(0.95, 0.9, 0.95),
    },
    mat: {
      dark: standard('#171b22', { roughness: 0.5 }),
      rubber: standard('#0d0f12', { roughness: 0.95 }),
      steel: standard('#9aa5b1', { metalness: 0.6, roughness: 0.35 }),
      lidar: standard('#0a0d12', { roughness: 0.15, metalness: 0.4 }),
      headlamp: new THREE.MeshBasicMaterial({ color: '#f4fbff' }),
      carton: standard('#c39a63', { map: textures.carton }),
      pallet: standard('#b08a55'),
      denim: standard('#26364f'),
      vest: standard('#f2600c', { emissive: '#f2600c', emissiveIntensity: 0.12 }),
      reflective: standard('#eef3f7', { emissive: '#ffffff', emissiveIntensity: 0.25 }),
      hat: standard('#f8fafc', { roughness: 0.35 }),
      forklift: standard('#d9480f', { roughness: 0.4 }),
      beacon: new THREE.MeshBasicMaterial({ color: '#ffae00' }),
      beam: new THREE.MeshBasicMaterial({
        color: '#dcefff', map: textures.glow, transparent: true, opacity: 0.35,
        depthWrite: false, blending: THREE.AdditiveBlending,
      }),
      hit: new THREE.MeshBasicMaterial({ visible: false }),
      skin: ['#8d5a3b', '#c68b5f', '#e0ac7e', '#5f3b26'].map((c) => standard(c)),
      product: {
        clothing: standard('#0d9488', { roughness: 0.95 }),
        electronics: standard('#e9eef4', { roughness: 0.3 }),
        books: standard('#a8452f'),
        groceries: standard('#3f9142'),
        tools: standard('#b91c1c', { roughness: 0.35 }),
        water: standard('#6cc3ee', { roughness: 0.1, transparent: true, opacity: 0.85 }),
        accent: standard('#1d4ed8'),
      },
    },
  };
}

/** A package that looks like what is in it. Sits with its base at y = 0. */
export function createProduct(kit, product) {
  const group = new THREE.Group();
  const { geo, mat } = kit;
  const unit = (w, h, d, material, x, y, z) => {
    const mesh = part(group, geo.carton, material, x, y, z);
    mesh.scale.set(w / 0.42, h / 0.32, d / 0.42);
    return mesh;
  };
  if (product === 'clothing') {
    unit(0.42, 0.13, 0.36, mat.product.clothing, 0, 0.065, 0);
    unit(0.38, 0.11, 0.32, mat.product.electronics, 0, 0.185, 0);
  } else if (product === 'electronics') {
    unit(0.44, 0.26, 0.34, mat.product.electronics, 0, 0.13, 0);
    unit(0.445, 0.07, 0.345, mat.product.accent, 0, 0.13, 0);
  } else if (product === 'books') {
    unit(0.38, 0.09, 0.28, mat.product.books, 0, 0.045, 0);
    unit(0.35, 0.08, 0.27, mat.product.accent, 0.01, 0.13, 0.01);
    unit(0.37, 0.09, 0.26, mat.product.clothing, -0.01, 0.215, 0);
  } else if (product === 'groceries') {
    unit(0.46, 0.2, 0.36, mat.product.groceries, 0, 0.1, 0);
    [['books', -0.12], ['electronics', 0.02], ['clothing', 0.14]].forEach(([tint, x]) =>
      unit(0.11, 0.16, 0.14, mat.product[tint], x, 0.25, 0)
    );
  } else if (product === 'tools') {
    unit(0.46, 0.2, 0.24, mat.product.tools, 0, 0.1, 0);
    unit(0.24, 0.03, 0.04, mat.dark, 0, 0.28, 0);
    unit(0.03, 0.08, 0.04, mat.dark, -0.11, 0.24, 0);
    unit(0.03, 0.08, 0.04, mat.dark, 0.11, 0.24, 0);
  } else if (product === 'water') {
    [-0.13, 0, 0.13].forEach((x) =>
      [-0.07, 0.07].forEach((z) => part(group, geo.bottle, mat.product.water, x, 0.12, z))
    );
    unit(0.42, 0.06, 0.29, mat.product.accent, 0, 0.1, 0);
  } else {
    part(group, geo.carton, mat.carton, 0, 0.16, 0);
  }
  return group;
}

export function createRobot(kit, id) {
  const { geo, mat } = kit;
  const root = new THREE.Group();
  const body = new THREE.Group();
  root.add(body);
  // Paint and light strip are this robot's own: both change with its state.
  const paint = standard('#20262f', { roughness: 0.35, metalness: 0.2 });
  const strip = new THREE.MeshBasicMaterial({ color: '#38bdf8' });
  part(body, geo.skirt, mat.dark, 0, 0.09, 0);
  part(body, geo.hull, paint, 0, 0.19, 0);
  part(body, geo.strip, strip, 0, 0.15, 0, false);
  const lift = new THREE.Group();
  body.add(lift);
  part(lift, geo.lid, mat.steel, 0, 0.305, -0.06);
  const decal = new THREE.MeshStandardMaterial({
    map: textTexture(String(id), { width: 128, height: 128, size: 92, ink: '#0b1220' }),
    transparent: true,
  });
  part(lift, geo.decal, decal, 0, 0.323, -0.06, false);
  part(body, geo.lidar, mat.lidar, 0, 0.32, 0.29);
  [-0.21, 0.21].forEach((x) => part(body, geo.lamp, mat.headlamp, x, 0.215, 0.402, false));
  const wheels = [];
  [-0.31, 0.31].forEach((x) =>
    [-0.24, 0.24].forEach((z) => wheels.push(part(body, geo.wheel, mat.rubber, x, 0.085, z)))
  );
  const beam = part(root, geo.beam, mat.beam, 0, 0.03, 0, false);
  beam.receiveShadow = false;
  const hit = new THREE.Mesh(geo.hit, mat.hit);
  hit.position.y = 0.45;
  hit.userData.robotId = id;
  root.add(hit);
  const cargo = new THREE.Group();
  cargo.position.set(0, 0.32, -0.06);
  lift.add(cargo);
  return { root, body, paint, strip, wheels, beam, hit, cargo };
}

export function createWorker(kit, id) {
  const { geo, mat } = kit;
  const root = new THREE.Group();
  const skin = mat.skin[id % mat.skin.length];
  const limbs = [];
  [-0.085, 0.085].forEach((x, i) => {
    const leg = part(root, geo.leg, mat.denim, x, 0.48, 0);
    limbs.push([leg, i ? 1 : -1, 0.55]);
  });
  part(root, geo.torso, mat.vest, 0, 0.7, 0);
  [0.62, 0.76].forEach((y) => part(root, geo.band, mat.reflective, 0, y, 0, false));
  [-0.215, 0.215].forEach((x, i) => {
    const arm = part(root, geo.arm, mat.vest, x, 0.88, 0);
    limbs.push([arm, i ? -1 : 1, 0.45]);
  });
  part(root, geo.head, skin, 0, 1.03, 0);
  part(root, geo.hat, mat.hat, 0, 1.06, 0);
  part(root, geo.brim, mat.hat, 0, 1.065, 0.03);
  return { root, limbs, wheels: [], beacon: null };
}

export function createForklift(kit) {
  const { geo, mat } = kit;
  const root = new THREE.Group();
  part(root, geo.truckBody, mat.forklift, 0, 0.32, -0.14);
  [-0.23, 0.23].forEach((x) =>
    [-0.32, 0.08].forEach((z) => part(root, geo.post, mat.dark, x, 0.84, z))
  );
  part(root, geo.roof, mat.dark, 0, 1.2, -0.12);
  const beacon = part(root, geo.beacon, mat.beacon, 0, 1.26, -0.2, false);
  // The driver, seen through the cage.
  const torso = part(root, geo.torso, mat.vest, 0, 0.7, -0.16);
  torso.scale.setScalar(0.8);
  part(root, geo.head, mat.skin[1], 0, 0.97, -0.16);
  part(root, geo.hat, mat.hat, 0, 0.99, -0.16);
  [-0.14, 0.14].forEach((x) => {
    part(root, geo.mast, mat.steel, x, 0.6, 0.18);
    part(root, geo.fork, mat.steel, x, 0.12, 0.34);
  });
  part(root, geo.pallet, mat.pallet, 0, 0.17, 0.36);
  part(root, geo.load, mat.carton, 0, 0.35, 0.36);
  const wheels = [];
  [-0.27, 0.27].forEach((x) =>
    [-0.32, 0.08].forEach((z) => wheels.push(part(root, geo.tyre, mat.rubber, x, 0.12, z)))
  );
  return { root, limbs: [], wheels, beacon };
}
