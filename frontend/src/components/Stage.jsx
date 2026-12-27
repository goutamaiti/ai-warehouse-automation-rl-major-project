import { Component, useEffect, useRef } from 'react';

import { WarehouseScene } from '../floor3d/WarehouseScene';

/** The 3D floor, filling the page. Passes the newest frame and choices to the scene. */
export default function Stage({
  layout, frame, frameSeconds, night, selected, view, pick, insets, onSelect, onPick, onView,
}) {
  const holder = useRef(null);
  const scene = useRef(null);
  const handlers = useRef({});
  const arrival = useRef({ last: 0, gap: frameSeconds });
  handlers.current = { onSelect, onPick, onView };

  useEffect(() => {
    const built = new WarehouseScene(holder.current, layout, {
      insets,
      onSelect: (id) => handlers.current.onSelect(id),
      onPick: (picked) => handlers.current.onPick(picked),
      onView: (next) => handlers.current.onView(next),
      reducedMotion: window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    });
    scene.current = built;
    built.start();
    return () => {
      scene.current = null;
      built.dispose();
    };
    // Later insets reach the scene below, without building it again.
  }, [layout]);

  useEffect(() => {
    // Robots glide for as long as frames really take to arrive, which is a
    // little longer than asked for, so they do not stop and start.
    arrival.current = { last: 0, gap: frameSeconds };
  }, [frameSeconds]);

  useEffect(() => {
    if (!frame) return;
    const now = performance.now() / 1000;
    const timing = arrival.current;
    const gap = Math.min(frameSeconds * 2, Math.max(frameSeconds, now - timing.last));
    timing.gap += (gap - timing.gap) * 0.2;
    timing.last = now;
    scene.current.setFrame(frame, timing.gap * 1.04);
  }, [frame, layout, frameSeconds]);

  useEffect(() => scene.current.setNight(night), [night, layout]);
  useEffect(() => scene.current.setHighlight(pick), [pick, layout]);
  useEffect(() => scene.current.setInsets(insets), [insets]);
  useEffect(() => {
    scene.current.select(selected);
    if (scene.current.view !== view || view === 'follow') scene.current.setView(view);
  }, [selected, view, layout]);

  return <div className="stage" ref={holder} />;
}

/** Shown when the browser cannot draw in 3D at all. */
export class StageGuard extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <p className="stage-failed">
        This browser could not start 3D graphics. Turn on hardware acceleration in its settings, or
        open the page in another browser.
      </p>
    );
  }
}
