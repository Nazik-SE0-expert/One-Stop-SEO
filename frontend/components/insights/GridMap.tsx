"use client";

import "leaflet/dist/leaflet.css";
import { useEffect, useRef } from "react";
import type { Map as LMap, LayerGroup } from "leaflet";

export type MapPoint = { lat: number; lng: number; rank: number | null | undefined; label?: string; error?: string };

/** Rank colour: 1-3 green, 4-10 amber, 11-20 orange, not found red, not scanned grey. */
export function rankColor(rank: number | null | undefined, scanned = true) {
  if (!scanned) return "#64748b";
  if (!rank) return "#dc2626";
  return rank <= 3 ? "#16a34a" : rank <= 10 ? "#ca8a04" : "#ea580c";
}

/** Leaflet map with numbered rank pins. Leaflet is loaded in the browser only (it touches window). */
export default function GridMap({ center, points, scanned, selected, onSelect, height = 460 }: {
  center: { lat: number; lng: number }; points: MapPoint[]; scanned: boolean; selected?: number | null;
  onSelect?: (i: number) => void; height?: number;
}) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<LMap | null>(null);
  const layer = useRef<LayerGroup | null>(null);
  const onSel = useRef(onSelect);
  useEffect(() => { onSel.current = onSelect; });

  useEffect(() => {
    let cancelled = false;
    import("leaflet").then((L) => {
      if (cancelled || !el.current) return;
      if (!map.current) {
        map.current = L.map(el.current, { scrollWheelZoom: false }).setView([center.lat, center.lng], 13);
        L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
          maxZoom: 19, attribution: "&copy; OpenStreetMap contributors",
        }).addTo(map.current);
        layer.current = L.layerGroup().addTo(map.current);
      }
      const lg = layer.current!;
      lg.clearLayers();
      points.forEach((p, i) => {
        const color = rankColor(p.rank, scanned);
        const text = !scanned ? "" : p.error ? "!" : p.rank ? String(p.rank) : "20+";
        const ring = selected === i ? "box-shadow:0 0 0 3px #2563eb;" : "box-shadow:0 1px 4px rgba(0,0,0,.35);";
        const icon = L.divIcon({
          className: "", iconSize: [30, 30], iconAnchor: [15, 15],
          html: `<div style="width:30px;height:30px;border-radius:50%;background:${color};color:#fff;font:600 12px/30px system-ui;text-align:center;border:2px solid #fff;${ring}cursor:pointer">${text}</div>`,
        });
        L.marker([p.lat, p.lng], { icon, title: p.label ?? "" }).on("click", () => onSel.current?.(i)).addTo(lg);
      });
      if (points.length) map.current.fitBounds(L.latLngBounds(points.map((p) => [p.lat, p.lng])), { padding: [30, 30] });
      else map.current.setView([center.lat, center.lng], 13);
    });
    return () => { cancelled = true; };
  }, [center.lat, center.lng, points, scanned, selected]);

  useEffect(() => () => { map.current?.remove(); map.current = null; }, []);
  return <div ref={el} style={{ height }} className="z-0 w-full overflow-hidden rounded-lg border border-slate-200" />;
}
