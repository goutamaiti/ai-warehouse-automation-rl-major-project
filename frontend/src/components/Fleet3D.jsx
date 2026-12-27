import { useEffect, useRef } from 'react';

import { WarehouseScene } from '../floor3d/WarehouseScene';

/** Hands the live frames to the 3D scene. Loaded only when the 3D view opens,
 *  because three.js is bigger than the rest of the site. */
export default function Fleet3D({
  layout, frame, tickSeconds, night, selected, view, highlight, onSelect, onPickCell, onView,
}) {
  const holder = useRef(null);
  const scene = useRef(null);
  const handlers = useRef({});
  const arrival = useRef({ last: 0, gap: tickSeconds });
  handlers.current = { onSelect, onPickCell, onView };

  useEffect(() => {
    const built = new WarehouseScene(holder.current, layout, {
      onSelect: (id) => handlers.current.onSelect?.(id),
      onPickCell: (cell) => handlers.current.onPickCell?.(cell),
      onView: (next) => handlers.current.onView?.(next),
      reducedMotion: window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    });
    scene.current = built;
    built.start();
    return () => {
      scene.current = null;
      built.dispose();
    };
  }, [layout]);

  useEffect(() => {
    // Robots glide for as long as frames really take to arrive, which is a
    // little longer than asked for, so they do not stop and start.
    arrival.current = { last: 0, gap: tickSeconds };
  }, [tickSeconds]);

  useEffect(() => {
    if (!frame?.robots || !scene.current) return;
    const now = performance.now() / 1000;
    const timing = arrival.current;
    const gap = Math.min(tickSeconds * 2, Math.max(tickSeconds, now - timing.last));
    timing.gap += (gap - timing.gap) * 0.2;
    timing.last = now;
    scene.current.setFrame(frame, timing.gap * 1.04);
  }, [frame, layout, tickSeconds]);

  useEffect(() => scene.current?.setNight(night), [night, layout]);
  useEffect(() => scene.current?.setHighlight(highlight), [highlight, layout]);
  useEffect(() => {
    if (!scene.current) return;
    scene.current.select(selected);
    if (scene.current.view !== view || view === 'follow') scene.current.setView(view);
  }, [selected, view, layout]);

  return <div className="game-stage" ref={holder} />;
}
