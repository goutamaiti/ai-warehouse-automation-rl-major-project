import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';

import { textTexture } from './textures';

/** Everything that moves, built from simple shapes at real size. Units are
 *  metres and every model faces +z. */

/** Height of the tray a robot carries products on. */
export const TRAY = 0.238;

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
      chassis: cylinder(0.162, 0.06, 40),
      shell: cylinder(0.168, 0.026, 48),
      bumper: new THREE.CylinderGeometry(0.171, 0.171, 0.055, 40, 1, true, -Math.PI / 2, Math.PI),
      ring: new THREE.TorusGeometry(0.075, 0.007, 8, 40).rotateX(Math.PI / 2),
      lidarFoot: cylinder(0.04, 0.03, 24),
      lidar: cylinder(0.036, 0.045, 24),
      lidarEye: box(0.03, 0.018, 0.012),
      pole: cylinder(0.005, 0.135, 8),
      tray: cylinder(0.165, 0.012, 48),
      wheel: cylinder(0.036, 0.02, 24).rotateZ(Math.PI / 2),
      decal: new THREE.PlaneGeometry(0.2, 0.2).rotateX(-Math.PI / 2),
      carton: box(0.42, 0.32, 0.42),
      leg: box(0.1, 0.46, 0.12).translate(0, -0.23, 0),
      arm: box(0.08, 0.4, 0.09).translate(0, -0.18, 0),
      torso: new RoundedBoxGeometry(0.34, 0.44, 0.2, 2, 0.05),
      band: box(0.35, 0.045, 0.21),
      head: new THREE.SphereGeometry(0.105, 16, 12),
      hat: new THREE.SphereGeometry(0.125, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2),
      brim: cylinder(0.15, 0.02, 20),
      bottle: cylinder(0.055, 0.24, 10),
      hit: box(0.6, 0.5, 0.6),
    },
    mat: {
      dark: standard('#171b22', { roughness: 0.5 }),
      rubber: standard('#0d0f12', { roughness: 0.95 }),
      steel: standard('#9aa5b1', { metalness: 0.6, roughness: 0.35 }),
      shell: standard('#e8ebee', { roughness: 0.4 }),
      bumper: standard('#2a3038', { roughness: 0.55, side: THREE.DoubleSide }),
      lidar: standard('#0a0d12', { roughness: 0.15, metalness: 0.4 }),
      eye: new THREE.MeshBasicMaterial({ color: '#ef4444' }),
      carton: standard('#c39a63', { map: textures.carton }),
      denim: standard('#26364f'),
      vest: standard('#f2600c', { emissive: '#f2600c', emissiveIntensity: 0.12 }),
      reflective: standard('#eef3f7', { emissive: '#ffffff', emissiveIntensity: 0.25 }),
      hat: standard('#f8fafc', { roughness: 0.35 }),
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

/** The iRobot Create 3 with its lidar, at its real size: 34 cm across, 19 cm to
 *  the top of the lidar. Products ride on a tray above it, clear of the lidar's view. */
export function createRobot(kit, id) {
  const { geo, mat } = kit;
  const root = new THREE.Group();
  // The light ring is this robot's own: its colour shows what it is doing.
  const strip = new THREE.MeshBasicMaterial({ color: '#38bdf8' });
  part(root, geo.chassis, mat.dark, 0, 0.045, 0);
  part(root, geo.shell, mat.shell, 0, 0.082, 0);
  const bumper = part(root, geo.bumper, mat.bumper, 0, 0.05, 0);
  bumper.castShadow = false;
  part(root, geo.ring, strip, 0, 0.101, 0, false);
  part(root, geo.lidarFoot, mat.dark, 0, 0.115, 0);
  const lidar = part(root, geo.lidar, mat.lidar, 0, 0.16, 0);
  part(lidar, geo.lidarEye, mat.eye, 0, 0, 0.034, false);
  [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sz]) =>
    part(root, geo.pole, mat.steel, sx * 0.095, 0.165, sz * 0.095)
  );
  part(root, geo.tray, mat.steel, 0, 0.232, 0);
  const decal = new THREE.MeshStandardMaterial({
    map: textTexture(String(id), { width: 128, height: 128, size: 92, ink: '#0b1220' }),
    transparent: true,
  });
  part(root, geo.decal, decal, 0, 0.24, 0, false);
  const wheels = [-0.1165, 0.1165].map((x) => part(root, geo.wheel, mat.rubber, x, 0.036, 0));
  const hit = new THREE.Mesh(geo.hit, mat.hit);
  hit.position.y = 0.25;
  hit.userData.robotId = id;
  root.add(hit);
  const cargo = new THREE.Group();
  cargo.position.y = TRAY;
  cargo.scale.setScalar(0.72);
  root.add(cargo);
  return { root, strip, wheels, lidar, hit, cargo };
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
  // Built at 1.18 m, drawn at 1.7 m.
  root.scale.setScalar(1.44);
  return { root, limbs };
}
