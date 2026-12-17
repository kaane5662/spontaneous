"use client";

import { useEffect, useRef } from "react";
import L from "leaflet";
import type { PlaceSummary, PresenceUser } from "@/types/spontaneous";

interface MapOverlayProps {
  centerLat: number;
  centerLon: number;
  places: PlaceSummary[];
  presenceUsers: PresenceUser[];
  selectedPlaceId: number | null;
  hoveredPlaceId: number | null;
  onSelectPlace: (place: PlaceSummary) => void;
}

export default function MapOverlay({
  centerLat,
  centerLon,
  places,
  presenceUsers,
  selectedPlaceId,
  hoveredPlaceId,
  onSelectPlace,
}: MapOverlayProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [centerLat, centerLon],
      zoom: 14,
      zoomControl: true,
    });

    L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png?key=cb1_5rkm_1_9bdaba542abbfc4608b758f5", {
      attribution: "&copy; OpenStreetMap &copy; CARTO",
      maxZoom: 19,
    }).addTo(map);

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, [centerLat, centerLon]);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();

    // User location marker
    const userIcon = L.divIcon({
      className: "",
      html: `<div style="width:18px;height:18px;border-radius:9999px;background:#FFFFFF;border:4px solid #FF3EA5;box-shadow:0 0 14px #FF3EA5;"></div>`,
      iconSize: [18, 18],
      iconAnchor: [9, 9],
    });
    L.marker([centerLat, centerLon], { icon: userIcon })
      .bindPopup("<strong>Your discovery location</strong>")
      .addTo(group);

    // Place markers synchronized with cards
    for (const place of places) {
      const active = place.id === selectedPlaceId || place.id === hoveredPlaceId;
      const size = active ? 22 : 14;
      const bg = active ? "#FF3EA5" : "#FFD1E8";
      const border = active ? "#FFFFFF" : "#FF3EA5";
      const icon = L.divIcon({
        className: "",
        html: `<div style="width:${size}px;height:${size}px;border-radius:9999px;background:${bg};border:2px solid ${border};box-shadow:0 2px 10px rgba(0,0,0,0.5);transition:all 150ms;"></div>`,
        iconSize: [size, size],
        iconAnchor: [size / 2, size / 2],
      });

      const marker = L.marker([place.latitude, place.longitude], {
        icon,
        zIndexOffset: active ? 500 : 10,
      });

      marker.bindPopup(
        `<div style="min-width:160px">
          <div style="font-weight:600;color:#fff">${place.name}</div>
          <div style="font-size:12px;color:#FFD1E8;margin-top:2px">${place.category}${
            place.compatibility_percent !== null ? ` · ${place.compatibility_percent}% match` : ""
          }</div>
        </div>`,
      );
      marker.on("click", () => onSelectPlace(place));
      marker.addTo(group);

      if (place.id === selectedPlaceId) {
        map.panTo([place.latitude, place.longitude], { animate: true });
      }
    }

    // Approximate H3 cell-level markers for participating social users
    for (const u of presenceUsers) {
      L.circle([u.approx_lat, u.approx_lon], {
        radius: 260,
        color: "#FF3EA5",
        weight: 1.5,
        fillColor: "#FF3EA5",
        fillOpacity: 0.16,
      })
        .bindPopup(
          `<div>
            <div style="font-weight:600;color:#FFD1E8">${u.display_name}</div>
            <div style="font-size:11px;color:#9CA3AF">Approximate cell (${u.h3_index})</div>
            ${u.status_note ? `<div style="font-size:12px;margin-top:4px">${u.status_note}</div>` : ""}
          </div>`,
        )
        .addTo(group);
    }
  }, [centerLat, centerLon, places, presenceUsers, selectedPlaceId, hoveredPlaceId, onSelectPlace]);

  return (
    <div className="relative h-[420px] w-full overflow-hidden rounded-2xl border border-brand-muted/25 bg-brand-surface lg:h-[640px]">
      <div ref={containerRef} className="h-full w-full" />
      <div className="pointer-events-none absolute bottom-3 left-3 z-[400] flex flex-wrap gap-2 rounded-xl bg-brand-bg/90 px-3 py-1.5 text-[11px] text-brand-secondary backdrop-blur">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-white ring-2 ring-brand-primary" />
          You
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-brand-secondary ring-1 ring-brand-primary" />
          Places
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-brand-primary/40 ring-1 ring-brand-primary" />
          Nearby users (approx. cell)
        </span>
      </div>
    </div>
  );
}
