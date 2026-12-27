import * as THREE from 'three';

import { CellType as CELL } from '../lib/cells';

/** Everything painted: the floor, the wall sheeting, cartons and signs. Drawn on
 *  canvases so the page needs no image files and works with no internet. */

const FONT = "'Source Sans 3 Variable', system-ui, sans-serif";

/** A small seeded generator: the same floor gets the same scuffs and cartons. */
export function seeded(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function makeCanvas(width, height) {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  return [canvas, canvas.getContext('2d')];
}

function toTexture(canvas, repeat) {
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  if (repeat) texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  return texture;
}

/** The concrete slab with every painted marking, one texture for the whole floor. */
export function floorTexture(layout) {
  const { width, height } = layout;
  const { grid, racks, columns, column_size: column, north_doors: north, south_doors: south } = layout.drawing;
  const long = Math.max(width, height);
  const px = Math.min(64, Math.floor((long > 100 ? 8192 : 4096) / long));
  const [canvas, ctx] = makeCanvas(Math.round(width * px), Math.round(height * px));
  const random = seeded(width * 1000 + height);
  const at = (row, col) => grid?.[row]?.[col];

  ctx.fillStyle = '#a9afb5';
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Slab-to-slab variation, then wear: speckle and long tyre scuffs.
  for (let row = 0; row < height; row += 5) {
    for (let col = 0; col < width; col += 5) {
      ctx.fillStyle = `rgba(${random() > 0.5 ? '255,255,255' : '40,48,60'},${random() * 0.07})`;
      ctx.fillRect(col * px, row * px, 5 * px, 5 * px);
    }
  }
  for (let i = 0; i < width * height * 14; i += 1) {
    ctx.fillStyle = random() > 0.5 ? 'rgba(255,255,255,0.10)' : 'rgba(30,38,50,0.10)';
    const size = 1 + random() * 2;
    ctx.fillRect(random() * canvas.width, random() * canvas.height, size, size);
  }
  ctx.lineCap = 'round';
  for (let i = 0; i < width * 2; i += 1) {
    const x = random() * canvas.width;
    const y = random() * canvas.height;
    const scuff = px * (1 + random() * 3);
    const across = random() > 0.5;
    ctx.strokeStyle = `rgba(35,40,48,${0.04 + random() * 0.07})`;
    ctx.lineWidth = px * 0.07;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.quadraticCurveTo(
      x + (across ? scuff / 2 : px * 0.2), y + (across ? px * 0.2 : scuff / 2),
      x + (across ? scuff : 0), y + (across ? 0 : scuff)
    );
    ctx.stroke();
  }
  ctx.strokeStyle = 'rgba(50,58,70,0.45)';
  ctx.lineWidth = 2;
  for (let col = 0; col <= width; col += 5) {
    ctx.beginPath(); ctx.moveTo(col * px, 0); ctx.lineTo(col * px, canvas.height); ctx.stroke();
  }
  for (let row = 0; row <= height; row += 5) {
    ctx.beginPath(); ctx.moveTo(0, row * px); ctx.lineTo(canvas.width, row * px); ctx.stroke();
  }

  for (let row = 0; row < height; row += 1) {
    for (let col = 0; col < width; col += 1) {
      const type = at(row, col);
      const x = col * px;
      const y = row * px;
      if (type === CELL.RACK) {
        // Racking stands in a painted yellow outline.
        ctx.fillStyle = 'rgba(70,78,92,0.55)';
        ctx.fillRect(x, y, px, px);
        ctx.fillStyle = '#e3b71c';
        const line = px * 0.07;
        if (at(row - 1, col) !== CELL.RACK) ctx.fillRect(x - line, y - line, px + line * 2, line);
        if (at(row + 1, col) !== CELL.RACK) ctx.fillRect(x - line, y + px, px + line * 2, line);
        if (at(row, col - 1) !== CELL.RACK) ctx.fillRect(x - line, y - line, line, px + line * 2);
        if (at(row, col + 1) !== CELL.RACK) ctx.fillRect(x + px, y - line, line, px + line * 2);
      }
    }
  }

  if (racks) {
    ctx.strokeStyle = '#e3b71c';
    ctx.lineWidth = px * 0.1;
    for (const [x0, y0, x1, y1] of racks) {
      ctx.fillStyle = 'rgba(70,78,92,0.55)';
      ctx.fillRect(x0 * px, y0 * px, (x1 - x0) * px, (y1 - y0) * px);
      ctx.strokeRect(x0 * px, y0 * px, (x1 - x0) * px, (y1 - y0) * px);
    }
    for (const [x, y] of columns) ctx.strokeRect((x - column) * px, (y - column) * px, column * 2 * px, column * 2 * px);
    // A lane for goods inside every truck door.
    ctx.strokeStyle = 'rgba(255,255,255,0.7)';
    for (const [doors, from, to] of [[north, 1, 13], [south, width - 13, width - 1]]) {
      for (const y of doors) ctx.strokeRect(from * px, (y - 1.3) * px, (to - from) * px, 2.6 * px);
    }
  }

  // Four corner ticks: a place a robot stops to be loaded.
  ctx.strokeStyle = 'rgba(255,255,255,0.75)';
  ctx.lineWidth = px * 0.045;
  for (const [cx, cy] of layout.picks) {
    // On the drawn floors a robot stops off the middle of its square.
    const [mx, my] = grid ? [Math.floor(cx) + 0.5, Math.floor(cy) + 0.5] : [cx, cy];
    for (const [sx, sy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
      const x = (mx + sx * (grid ? 0.32 : 0.27)) * px;
      const y = (my + sy * (grid ? 0.32 : 0.27)) * px;
      ctx.beginPath();
      ctx.moveTo(x - sx * px * 0.14, y);
      ctx.lineTo(x, y);
      ctx.lineTo(x, y - sy * px * 0.14);
      ctx.stroke();
    }
  }

  const hatched = ([cx, cy], colour, size) => {
    const side = size * px;
    const x = cx * px - side / 2;
    const y = cy * px - side / 2;
    ctx.save();
    ctx.beginPath();
    ctx.rect(x, y, side, side);
    ctx.clip();
    ctx.fillStyle = '#eef1f4';
    ctx.fillRect(x, y, side, side);
    ctx.strokeStyle = colour;
    ctx.lineWidth = side * 0.12;
    for (let k = -side; k < side * 2; k += side * 0.28) {
      ctx.beginPath(); ctx.moveTo(x + k, y + side); ctx.lineTo(x + k + side, y); ctx.stroke();
    }
    ctx.fillStyle = '#8d949c';
    ctx.fillRect(x + side * 0.14, y + side * 0.14, side * 0.72, side * 0.72);
    ctx.restore();
  };
  layout.stations.forEach((place) => hatched(place, '#dc2626', 1));
  layout.docks.forEach((place) => hatched(place, '#7c3aed', grid ? 1 : 0.7));
  return toTexture(canvas);
}

/** Ribbed wall sheeting; one repeat is one metre. */
export function wallTexture() {
  const [canvas, ctx] = makeCanvas(64, 64);
  const shade = ctx.createLinearGradient(0, 0, 64, 0);
  shade.addColorStop(0, '#c3ccd6');
  shade.addColorStop(0.35, '#dfe5eb');
  shade.addColorStop(0.5, '#dfe5eb');
  shade.addColorStop(0.62, '#aab5c1');
  shade.addColorStop(1, '#c3ccd6');
  ctx.fillStyle = shade;
  ctx.fillRect(0, 0, 64, 64);
  return toTexture(canvas, true);
}

/** Carton faces: a seam of tape and a shipping label. Tinted per carton. */
export function cartonTexture() {
  const [canvas, ctx] = makeCanvas(128, 128);
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, 128, 128);
  ctx.fillStyle = 'rgba(120,90,50,0.22)';
  ctx.fillRect(0, 54, 128, 20);
  ctx.strokeStyle = 'rgba(60,40,20,0.35)';
  ctx.lineWidth = 3;
  ctx.strokeRect(1.5, 1.5, 125, 125);
  ctx.fillStyle = 'rgba(255,255,255,0.95)';
  ctx.fillRect(76, 82, 40, 30);
  ctx.fillStyle = 'rgba(30,30,30,0.75)';
  for (let i = 0; i < 9; i += 1) ctx.fillRect(80 + i * 4, 87, i % 3 ? 1.5 : 2.5, 14);
  return toTexture(canvas);
}

export function beltTexture() {
  const [canvas, ctx] = makeCanvas(32, 64);
  ctx.fillStyle = '#2b313a';
  ctx.fillRect(0, 0, 32, 64);
  ctx.fillStyle = '#4a5462';
  ctx.fillRect(0, 0, 32, 8);
  return toTexture(canvas, true);
}

/** Flat lettering, for the number on a robot's lid. */
export function textTexture(text, { width, height, size, ink }) {
  const [canvas, ctx] = makeCanvas(width, height);
  ctx.fillStyle = ink;
  ctx.font = `700 ${size}px ${FONT}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, width / 2, height / 2 + size * 0.04, width * 0.94);
  return toTexture(canvas);
}

/** A soft round glow, for lamps, chargers and headlights. */
export function glowTexture() {
  const [canvas, ctx] = makeCanvas(128, 128);
  const glow = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  glow.addColorStop(0, 'rgba(255,255,255,1)');
  glow.addColorStop(0.35, 'rgba(255,255,255,0.45)');
  glow.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 128, 128);
  return toTexture(canvas);
}

/**
 * A label that always faces the camera, redrawn only when what it says changes.
 * A robot's shows through the racking, so a robot in an aisle is never lost.
 */
export class Plate {
  constructor(width, height, worldHeight, { throughRacking = true } = {}) {
    [this.canvas, this.ctx] = makeCanvas(width, height);
    this.texture = toTexture(this.canvas);
    this.sprite = new THREE.Sprite(
      new THREE.SpriteMaterial({ map: this.texture, depthTest: !throughRacking, transparent: true, fog: false, toneMapped: false })
    );
    this.sprite.renderOrder = 10;
    this.aspect = width / height;
    this.worldHeight = worldHeight;
    this.key = null;
    this.scaleTo(1);
  }

  scaleTo(factor) {
    this.sprite.scale.set(this.worldHeight * this.aspect * factor, this.worldHeight * factor, 1);
  }

  draw(key, paint) {
    if (key === this.key) return;
    this.key = key;
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    paint(this.ctx, this.canvas.width, this.canvas.height);
    this.texture.needsUpdate = true;
  }
}

export function robotPlate(plate, { id, battery, colour, note }) {
  const level = Math.round(battery);
  plate.draw(`${id}|${level}|${colour}|${note}`, (ctx, w, h) => {
    ctx.fillStyle = 'rgba(255,255,255,0.95)';
    ctx.beginPath();
    ctx.roundRect(2, 2, w - 4, h - 4, 12);
    ctx.fill();
    ctx.strokeStyle = 'rgba(23,33,43,0.55)';
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = colour;
    ctx.beginPath();
    ctx.roundRect(10, 10, 60, h - 20, 7);
    ctx.fill();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#0b1220';
    ctx.font = `700 42px ${FONT}`;
    ctx.fillText(String(id), 40, h / 2 + 2, 52);
    ctx.textAlign = 'left';
    ctx.fillStyle = '#17212b';
    ctx.font = `600 29px ${FONT}`;
    ctx.fillText(note, 82, 32, w - 96);
    ctx.fillStyle = 'rgba(23,33,43,0.18)';
    ctx.fillRect(82, 58, w - 102, 14);
    ctx.fillStyle = level > 35 ? '#2f9e55' : level > 15 ? '#d99a0b' : '#d6382b';
    ctx.fillRect(82, 58, ((w - 102) * Math.max(0, Math.min(100, level))) / 100, 14);
  });
}

export function signPlate(plate, { title, detail, colour }) {
  plate.draw(`${title}|${detail}|${colour}`, (ctx, w, h) => {
    ctx.fillStyle = colour;
    ctx.beginPath();
    ctx.roundRect(2, 2, w - 4, h - 4, 14);
    ctx.fill();
    ctx.fillStyle = '#ffffff';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = `700 34px ${FONT}`;
    ctx.fillText(title, w / 2, detail ? h * 0.34 : h / 2 + 2, w - 20);
    if (detail) {
      ctx.font = `500 27px ${FONT}`;
      ctx.fillText(detail, w / 2, h * 0.72, w - 20);
    }
  });
}
