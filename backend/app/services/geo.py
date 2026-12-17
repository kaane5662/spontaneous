from __future__ import annotations

import math
from typing import Iterable

import h3

EARTH_RADIUS_METERS = 6_371_000.0


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in meters between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_METERS * c


def latlng_to_h3(lat: float, lon: float, resolution: int) -> str:
    return h3.latlng_to_cell(lat, lon, resolution)


def get_disk_cells(lat: float, lon: float, resolution: int, depth: int) -> list[str]:
    center = h3.latlng_to_cell(lat, lon, resolution)
    return list(h3.grid_disk(center, max(0, depth)))


def get_cells_for_radius(lat: float, lon: float, resolution: int, radius_meters: float, default_depth: int) -> list[str]:
    """Return H3 cells covering a requested radius, using at least default_depth."""
    center = h3.latlng_to_cell(lat, lon, resolution)
    _, _, cell_radius = get_cell_search_circle(center)
    if radius_meters <= 0 or cell_radius <= 0:
        return list(h3.grid_disk(center, max(0, default_depth)))
    # Approximate ring depth needed to cover radius_meters
    approx_rings = max(default_depth, math.ceil(radius_meters / (cell_radius * 1.5)))
    approx_rings = min(approx_rings, 6)
    return list(h3.grid_disk(center, approx_rings))


def get_cell_search_circle(h3_index: str) -> tuple[float, float, float]:
    """Calculate the circumcircle (center_lat, center_lon, radius_meters) from an H3 cell's center and boundary."""
    center_lat, center_lon = h3.cell_to_latlng(h3_index)
    boundary = h3.cell_to_boundary(h3_index)
    max_distance = 0.0
    for vertex_lat, vertex_lon in boundary:
        dist = haversine_meters(center_lat, center_lon, vertex_lat, vertex_lon)
        if dist > max_distance:
            max_distance = dist
    # Add a small 5% buffer to account for spherical projection and boundary overlap
    return center_lat, center_lon, round(max_distance * 1.05, 2)


def get_cell_children(h3_index: str, target_resolution: int) -> list[str]:
    return list(h3.cell_to_children(h3_index, target_resolution))


def get_cell_resolution(h3_index: str) -> int:
    return int(h3.get_resolution(h3_index))


def get_cell_center(h3_index: str) -> tuple[float, float]:
    lat, lon = h3.cell_to_latlng(h3_index)
    return float(lat), float(lon)


def get_cell_boundary(h3_index: str) -> list[tuple[float, float]]:
    return [(float(lat), float(lon)) for lat, lon in h3.cell_to_boundary(h3_index)]


def expand_parent_cells_to_resolution(cells: Iterable[str], target_resolution: int) -> list[str]:
    """Expand any coarser H3 cells down to target_resolution if needed."""
    result: set[str] = set()
    for cell in cells:
        res = h3.get_resolution(cell)
        if res == target_resolution:
            result.add(cell)
        elif res < target_resolution:
            result.update(h3.cell_to_children(cell, target_resolution))
        else:
            result.add(h3.cell_to_parent(cell, target_resolution))
    return list(result)
