"use client";
import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { useEffect, useRef, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import type { Severity } from "@/lib/types";

export interface MapPoint { id: string; lat: number; lng: number; kind: "generator" | "technician"; severity?: Severity; label: string; popup: ReactNode; highlight?: boolean }

const SEV: Record<Severity, string> = {
  Normal: "bg-paper text-ink border-ink",
  Warning: "bg-accent/40 text-ink border-ink",
  High: "bg-accent text-ink border-ink",
  Critical: "bg-ink text-accent border-accent ring-2 ring-accent",
};
function icon(p: MapPoint) {
  const base = "flex h-8 w-8 items-center justify-center border-2 text-xs font-bold shadow";
  const html = p.kind === "generator"
    ? `<div class="${base} rounded-full ${SEV[p.severity ?? "Normal"]}">G</div>`
    : `<div class="${base} rotate-45 rounded-sm border-paper bg-ink text-paper ${p.highlight ? "ring-2 ring-accent" : ""}"><span class="-rotate-45">T</span></div>`;
  return L.divIcon({ className: "", html, iconSize: [32, 32], iconAnchor: [16, 16], popupAnchor: [0, -16] });
}

/**
 * Leaflet map, driven directly (no react-leaflet).
 *
 * WHY: Next.js 16 (cacheComponents) keeps pages you navigate away from HIDDEN instead of unmounting them: their
 * effects are cleaned up and run again when the page is shown. react-leaflet's MapContainer removes its map on
 * cleanup but does not create a new one when shown again, so its layers were added to a removed map
 * ("Cannot read properties of undefined (reading 'appendChild')"). Here the map is created in an effect and
 * removed in its cleanup, so every time the page becomes visible a fresh map is built.
 */
export default function MapView({ points, lines = [], height = "420px" }: { points: MapPoint[]; lines?: [number, number][][]; height?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const layer = useRef<L.LayerGroup | null>(null);
  const fittedFor = useRef<string | null>(null);

  // the map itself: created when the component is shown, removed when it is hidden or unmounted
  useEffect(() => {
    if (!box.current) return;
    const m = L.map(box.current, { center: [33.68, 73.05], zoom: 11, scrollWheelZoom: true });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "&copy; OpenStreetMap contributors" }).addTo(m);
    map.current = m;
    layer.current = L.layerGroup().addTo(m);
    fittedFor.current = null;
    return () => { m.remove(); map.current = null; layer.current = null; };
  }, []);

  // markers, lines and the zoom to fit them; re-drawn only when what they show changes (not on every live refresh,
  // which would close an open popup)
  const latest = useRef({ points, lines });
  useEffect(() => { latest.current = { points, lines }; });
  const sig = JSON.stringify([points.map((p) => [p.id, p.lat, p.lng, p.severity, p.highlight, p.label]), lines]);
  useEffect(() => {
    const { points, lines } = latest.current;
    const m = map.current, g = layer.current;
    if (!m || !g) return;
    g.clearLayers();
    for (const l of lines) L.polyline(l, { color: "#14213d", weight: 3, dashArray: "6 8" }).addTo(g);
    for (const p of points) L.marker([p.lat, p.lng], { icon: icon(p), title: p.label }).bindPopup(renderToStaticMarkup(<>{p.popup}</>)).addTo(g);
    const key = points.map((p) => p.id).join();
    if (points.length && fittedFor.current !== key) {
      m.fitBounds(L.latLngBounds(points.map((p) => [p.lat, p.lng] as [number, number])), { padding: [40, 40], maxZoom: 14 });
      fittedFor.current = key;
    }
  }, [sig]);

  return <div className="overflow-hidden rounded-lg border border-ink/40" style={{ height }}><div ref={box} style={{ height: "100%", width: "100%" }} /></div>;
}
