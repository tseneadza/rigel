import { useEffect, useRef, useState } from "react";
import RigelOrb from "./RigelOrb.jsx";
import { beginWindowDrag, dragWindowTo, endWindowDrag } from "../nativeWindow.js";
import { subscribeInEffect } from "../voice.js";
import {
  GLOBE_FRONT, ORB_CLICK, ORB_READY, ORB_SIZE, ORB_STATE, globeBounds, nearestCorner, onOrb, placeOrb, saveCorner,
} from "../globeOrb.js";

const DIAMETER_PX = 90;
const CLICK_SLOP_PX = 4; // a press that moves less than this is a click
const SETTLE_MS = 120;   // after the globe window stops moving or resizing

/** The whole content of the small window over the globe (see globeOrb.js). */
export default function GlobeOrb() {
  const [{ state, caption }, setShown] = useState({ state: "idle", caption: "" });
  const [front, setFront] = useState(false);
  const windowsRef = useRef(null); // { orb, globe }
  const pressRef = useRef(null);

  useEffect(() => subscribeInEffect((cb) => onOrb(ORB_STATE, cb), setShown), []);

  useEffect(() => {
    let stopped = false;
    let timer = null;
    const unlisten = [];
    (async () => {
      const [{ getCurrentWindow, Window }, { emit }] = await Promise.all([
        import("@tauri-apps/api/window"),
        import("@tauri-apps/api/event"),
      ]);
      const orb = getCurrentWindow();
      const globe = await Window.getByLabel("gods-eye");
      if (!globe || stopped) return;
      windowsRef.current = { orb, globe };
      const show = (inFront) => {
        if (stopped) return;
        setFront(inFront);
        orb.setIgnoreCursorEvents(!inFront).catch(() => {});
        emit(GLOBE_FRONT, inFront).catch(() => {});
      };
      const settle = () => {
        clearTimeout(timer);
        timer = setTimeout(() => placeOrb(orb, globe).catch(() => {}), SETTLE_MS);
      };
      unlisten.push(
        await globe.onFocusChanged(({ payload }) => show(payload)),
        await globe.onMoved(settle),
        await globe.onResized(settle)
      );
      if (stopped) return unlisten.forEach((off) => off());
      show(await globe.isFocused());
      settle();
      await emit(ORB_READY);
    })().catch((err) => console.error("Rigel's orb couldn't follow the globe:", err));
    return () => {
      stopped = true;
      clearTimeout(timer);
      unlisten.forEach((off) => off());
    };
  }, []);

  async function handlePress(phase, x, y) {
    if (phase === "start") {
      pressRef.current = { x, y, moved: false };
      beginWindowDrag(x, y);
      return;
    }
    const press = pressRef.current;
    if (!press) return;
    if (Math.hypot(x - press.x, y - press.y) >= CLICK_SLOP_PX) press.moved = true;
    if (press.moved) dragWindowTo(x, y);
    if (phase !== "end") return;
    pressRef.current = null;
    await endWindowDrag();
    if (!press.moved) {
      const { emit } = await import("@tauri-apps/api/event");
      await emit(ORB_CLICK);
      return;
    }
    const { orb, globe } = windowsRef.current ?? {};
    if (!orb) return;
    const [at, bounds] = await Promise.all([orb.outerPosition(), globeBounds(globe)]);
    const half = (ORB_SIZE * bounds.scale) / 2;
    saveCorner(nearestCorner({ x: at.x + half, y: at.y + half }, bounds));
    await placeOrb(orb, globe);
  }

  return (
    <div className="globe-orb" data-front={front}>
      <RigelOrb state={state} caption={caption} diameterPx={DIAMETER_PX} isMinimized onMinimizedDrag={handlePress} />
    </div>
  );
}
