import * as THREE from 'three';

import { CellType as CELL } from '../lib/grid';

/** Everything painted: the floor, the wall sheeting, cartons and signs. Drawn on
 *  canvases so the page needs no image files and works with no internet. */

const FONT = "'Space Grotesk', Inter, system-ui, sans-serif";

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
  const { width, height, grid, directions } = layout;
  const px = Math.min(64, Math.floor(4096 / Math.max(width, height)));
  const [canvas, ctx] = makeCanvas(width * px, height * px);
  const random = seeded(width * 1000 + height);
  const at = (row, col) => grid[row]?.[col];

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
    const long = px * (1 + random() * 3);
    const across = random() > 0.5;
    ctx.strokeStyle = `rgba(35,40,48,${0.04 + random() * 0.07})`;
    ctx.lineWidth = px * 0.07;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.quadraticCurveTo(
      x + (across ? long / 2 : px * 0.2), y + (across ? px * 0.2 : long / 2),
      x + (across ? long : 0), y + (across ? 0 : long)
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
      if (type === CELL.SHELF) {
        // Racking stands in a painted yellow outline.
        ctx.fillStyle = 'rgba(70,78,92,0.55)';
        ctx.fillRect(x, y, px, px);
        ctx.fillStyle = '#e3b71c';
        const line = px * 0.07;
        if (at(row - 1, col) !== CELL.SHELF) ctx.fillRect(x - line, y - line, px + line * 2, line);
        if (at(row + 1, col) !== CELL.SHELF) ctx.fillRect(x - line, y + px, px + line * 2, line);
        if (at(row, col - 1) !== CELL.SHELF) ctx.fillRect(x - line, y - line, line, px + line * 2);
        if (at(row, col + 1) !== CELL.SHELF) ctx.fillRect(x + px, y - line, line, px + line * 2);
      }
      if (type === CELL.STORAGE) {
        // Four corner ticks: a place a robot stops to be loaded.
        ctx.strokeStyle = 'rgba(255,255,255,0.75)';
        ctx.lineWidth = px * 0.045;
        const a = px * 0.18;
        const b = px * 0.32;
        [[a, a, 1, 1], [px - a, a, -1, 1], [a, px - a, 1, -1], [px - a, px - a, -1, -1]].forEach(
          ([cx, cy, sx, sy]) => {
            ctx.beginPath();
            ctx.moveTo(x + cx + sx * (b - a), y + cy);
            ctx.lineTo(x + cx, y + cy);
            ctx.lineTo(x + cx, y + cy + sy * (b - a));
            ctx.stroke();
          }
        );
      }
      if (type === CELL.PACKING || type === CELL.CHARGING) {
        const colour = type === CELL.PACKING ? '#dc2626' : '#7c3aed';
        ctx.save();
        ctx.beginPath();
        ctx.rect(x, y, px, px);
        ctx.clip();
        ctx.fillStyle = '#eef1f4';
        ctx.fillRect(x, y, px, px);
        ctx.strokeStyle = colour;
        ctx.lineWidth = px * 0.12;
        for (let k = -px; k < px * 2; k += px * 0.28) {
          ctx.beginPath(); ctx.moveTo(x + k, y + px); ctx.lineTo(x + k + px, y); ctx.stroke();
        }
        ctx.fillStyle = '#8d949c';
        ctx.fillRect(x + px * 0.14, y + px * 0.14, px * 0.72, px * 0.72);
        ctx.restore();
      }
      const code = directions?.[row]?.[col];
      if (code && (row + col) % 2 === 0) {
        // One-way lanes: the arrow is the rule the route planner follows.
        ctx.save();
        ctx.translate(x + px / 2, y + px / 2);
        ctx.rotate([0, 0, Math.PI, Math.PI / 2, -Math.PI / 2][code]);
        ctx.fillStyle = 'rgba(255,255,255,0.72)';
        ctx.beginPath();
        ctx.moveTo(px * 0.24, 0);
        ctx.lineTo(0, -px * 0.17);
        ctx.lineTo(0, -px * 0.06);
        ctx.lineTo(-px * 0.24, -px * 0.06);
        ctx.lineTo(-px * 0.24, px * 0.06);
        ctx.lineTo(0, px * 0.06);
        ctx.lineTo(0, px * 0.17);
        ctx.fill();
        ctx.restore();
      }
    }
  }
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

export function yardTexture() {
  const [canvas, ctx] = makeCanvas(256, 256);
  const random = seeded(7);
  ctx.fillStyle = '#5d6670';
  ctx.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 2600; i += 1) {
    ctx.fillStyle = random() > 0.5 ? 'rgba(255,255,255,0.07)' : 'rgba(0,0,0,0.10)';
    ctx.fillRect(random() * 256, random() * 256, 2, 2);
  }
  return toTexture(canvas, true);
}

/** Flat lettering for wall signs and the number on a robot's lid. */
export function textTexture(text, { width = 512, height = 128, size = 88, ink = '#fff', paper = null } = {}) {
  const [canvas, ctx] = makeCanvas(width, height);
  if (paper) {
    ctx.fillStyle = paper;
    ctx.fillRect(0, 0, width, height);
  }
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
    ctx.fillStyle = 'rgba(11,18,32,0.88)';
    ctx.beginPath();
    ctx.roundRect(2, 2, w - 4, h - 4, 22);
    ctx.fill();
    ctx.fillStyle = colour;
    ctx.beginPath();
    ctx.roundRect(10, 10, 60, h - 20, 15);
    ctx.fill();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#0b1220';
    ctx.font = `700 42px ${FONT}`;
    ctx.fillText(String(id), 40, h / 2 + 2, 52);
    ctx.textAlign = 'left';
    ctx.fillStyle = '#ffffff';
    ctx.font = `600 27px ${FONT}`;
    ctx.fillText(note, 82, 32, w - 96);
    ctx.fillStyle = 'rgba(255,255,255,0.22)';
    ctx.fillRect(82, 58, w - 102, 14);
    ctx.fillStyle = level > 35 ? '#4ade80' : level > 15 ? '#fbbf24' : '#f87171';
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
