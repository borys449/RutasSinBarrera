"""
Servicio de Enrutamiento Inteligente y Accesible para Campus ULEAM.
Genera trayectorias seguras, identifica obstáculos a evitar y redacta la explicación de IA
adaptada al perfil de accesibilidad del usuario.
"""

from datetime import date
from functools import lru_cache
import heapq
import json
import logging
import math
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError

logger = logging.getLogger(__name__)
GRAPH_DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "campus_footways.json"


class CampusGraphUnavailable(RuntimeError):
    """La red peatonal local no puede conectar los puntos seleccionados."""


def _haversine_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcula la distancia aproximada en metros entre dos coordenadas geográficas."""
    R = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c


def _point_to_segment_distance(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> float:
    """Distancia mínima aproximada en metros de un punto (lat, lng) a un segmento (lat1, lng1) - (lat2, lng2)."""
    dx = x2 - x1
    dy = y2 - y1
    if dx == 0 and dy == 0:
        return _haversine_distance_meters(px, py, x1, y1)

    # Proyección t sobre el segmento
    t = ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return _haversine_distance_meters(px, py, proj_x, proj_y)


PROFILE_ALIAS = {
    "silla_ruedas": "silla_ruedas",
    "baja_vision": "baja_vision",
    "discapacidad_visual": "baja_vision",
    "baston_andador": "baston_andador",
    "muletas": "baston_andador",
    "adulto_mayor": "adulto_mayor",
    "estandar": "estandar",
}

PROFILE_CONFIG: Dict[str, Dict[str, Any]] = {
    "silla_ruedas": {
        "label": "Silla de ruedas",
        "blocked_types": {
            "escalera_sin_rampa", "escaleras", "ascensor_averiado",
            "loma_empinada", "desnivel", "bache", "acera_deteriorada",
            "obras_bloqueo", "cruce_inseguro", "otro",
        },
        "threshold_m": 20.0,
        "speed_m_min": 48.0,
        "summary": "Prioriza senderos sin escaleras, sin pendientes fuertes y pavimento continuo.",
    },
    "baja_vision": {
        "label": "Baja visión / Ceguera",
        "blocked_types": {
            "bache", "zanja", "obstaculo_aereo", "acera_deteriorada",
            "obras_bloqueo", "cruce_inseguro", "escalera_sin_rampa",
            "escaleras", "otro",
        },
        "threshold_m": 18.0,
        "speed_m_min": 50.0,
        "summary": "Prioriza aceras continuas, iluminación, pavimento táctil y cruces semaforizados.",
    },
    "baston_andador": {
        "label": "Bastón / Andador",
        "blocked_types": {
            "escalera_sin_rampa", "escaleras", "ascensor_averiado",
            "acera_deteriorada", "obras_bloqueo", "bache",
            "terreno_irregular", "loma_empinada",
        },
        "threshold_m": 16.0,
        "speed_m_min": 45.0,
        "summary": "Equilibra recorridos cortos con superficies firmes y evitando escaleras sin apoyo.",
    },
    "adulto_mayor": {
        "label": "Adulto mayor",
        "blocked_types": {
            "escalera_sin_rampa", "escaleras", "loma_empinada",
            "cruce_inseguro", "acera_deteriorada", "obras_bloqueo",
            "ascensor_averiado",
        },
        "threshold_m": 18.0,
        "speed_m_min": 40.0,
        "summary": "Evita escaleras, pendientes marcadas y cruces inseguros con ritmo pausado.",
    },
    "estandar": {
        "label": "Movilidad general",
        "blocked_types": {"obras_bloqueo", "ascensor_averiado"},
        "threshold_m": 12.0,
        "speed_m_min": 75.0,
        "summary": "Prioriza el trayecto peatonal más directo (incluyendo escaleras transitables).",
    },
}


def _normalize_profile(perfil: str) -> str:
    return PROFILE_ALIAS.get((perfil or "silla_ruedas").strip().lower(), "silla_ruedas")


def _obstacle_conflicts_with_profile(tipo_obstaculo: str, perfil: str) -> bool:
    """Determina si un tipo de obstáculo representa una barrera crítica para el perfil."""
    tipo = tipo_obstaculo.strip().lower()
    canon = _normalize_profile(perfil)
    return tipo in PROFILE_CONFIG[canon]["blocked_types"]


def _obstacle_coordinates(obs: Dict[str, Any]) -> Tuple[float, float]:
    lat = obs.get("lat")
    lng = obs.get("lng")
    coords = obs.get("coordenadas")
    if lat is not None and lng is not None:
        return float(lat), float(lng)
    if isinstance(coords, list) and len(coords) >= 2:
        return float(coords[0]), float(coords[1])
    return 0.0, 0.0


def _report_severity(obs: Dict[str, Any]) -> str:
    severity = str(obs.get("severidad", "moderado")).strip().lower()
    severity = severity.replace("í", "i")
    if severity in {"critico", "critica", "severo", "severa", "alto", "alta", "high"}:
        return "critico"
    if severity in {"moderado", "moderada", "medio", "media", "medium"}:
        return "moderado"
    if severity in {"leve", "bajo", "baja", "low"}:
        return "leve"
    return "moderado"


def _report_label(obs: Dict[str, Any]) -> str:
    return str(
        obs.get("titulo")
        or obs.get("mensaje")
        or obs.get("descripcion")
        or obs.get("tipo", "reporte")
    ).strip()


def _route_conflicts(
    route_coordinates: List[List[float]],
    obstaculos: List[Dict[str, Any]],
    perfil: str,
    threshold_meters: Optional[float] = None,
) -> List[Dict[str, Any]]:
    canon = _normalize_profile(perfil)
    umbral = threshold_meters if threshold_meters is not None else float(PROFILE_CONFIG[canon]["threshold_m"])
    conflictos = []

    for obs in obstaculos:
        obs_lat, obs_lng = _obstacle_coordinates(obs)
        if abs(obs_lat) < 1e-9 and abs(obs_lng) < 1e-9:
            continue
        tipo = str(obs.get("tipo", "")).lower()
        if not _obstacle_conflicts_with_profile(tipo, canon):
            continue

        distancia = float("inf")
        for inicio, fin in zip(route_coordinates, route_coordinates[1:]):
            distancia = min(
                distancia,
                _point_to_segment_distance(
                    obs_lat,
                    obs_lng,
                    inicio[0],
                    inicio[1],
                    fin[0],
                    fin[1],
                ),
            )

        if distancia <= umbral:
            conflictos.append(obs)

    return conflictos


def _detour_waypoints(
    route_coordinates: List[List[float]],
    report: Dict[str, Any],
    offset_meters: float = 35.0,
) -> List[Tuple[float, float]]:
    report_lat, report_lng = _obstacle_coordinates(report)
    meters_per_degree_lat = 111_320.0
    meters_per_degree_lng = meters_per_degree_lat * math.cos(math.radians(report_lat))
    if abs(meters_per_degree_lng) < 1e-6:
        return []

    report_x = report_lng * meters_per_degree_lng
    report_y = report_lat * meters_per_degree_lat
    nearest_distance = float("inf")
    nearest_direction = None

    for start, end in zip(route_coordinates, route_coordinates[1:]):
        start_x = start[1] * meters_per_degree_lng
        start_y = start[0] * meters_per_degree_lat
        end_x = end[1] * meters_per_degree_lng
        end_y = end[0] * meters_per_degree_lat
        delta_x = end_x - start_x
        delta_y = end_y - start_y
        segment_length_squared = delta_x * delta_x + delta_y * delta_y
        if segment_length_squared == 0:
            continue

        projection = (
            (report_x - start_x) * delta_x + (report_y - start_y) * delta_y
        ) / segment_length_squared
        projection = max(0.0, min(1.0, projection))
        projected_x = start_x + projection * delta_x
        projected_y = start_y + projection * delta_y
        distance = math.hypot(report_x - projected_x, report_y - projected_y)
        if distance < nearest_distance:
            nearest_distance = distance
            nearest_direction = (delta_x, delta_y)

    if nearest_direction is None:
        return []

    direction_x, direction_y = nearest_direction
    length = math.hypot(direction_x, direction_y)
    perpendicular_x = -direction_y / length * offset_meters
    perpendicular_y = direction_x / length * offset_meters
    return [
        (
            report_lat + delta_y / meters_per_degree_lat,
            report_lng + delta_x / meters_per_degree_lng,
        )
        for delta_x, delta_y in (
            (perpendicular_x, perpendicular_y),
            (-perpendicular_x, -perpendicular_y),
        )
    ]


def _evaluate_routes(
    route_candidates: List[Dict[str, Any]],
    obstacles: List[Dict[str, Any]],
    profile: str,
) -> List[Dict[str, Any]]:
    evaluated = []
    for route in route_candidates:
        coordinates = route.get("geometry", {}).get("coordinates", [])
        route_coordinates = [
            [round(float(coord[1]), 6), round(float(coord[0]), 6)]
            for coord in coordinates
        ]
        if len(route_coordinates) < 2:
            continue

        conflicts = _route_conflicts(route_coordinates, obstacles, profile)
        blocking_conflicts = [
            obs for obs in conflicts
            if _report_severity(obs) in {"moderado", "critico"}
        ]
        mild_alerts = [
            obs for obs in conflicts
            if _report_severity(obs) == "leve"
        ]
        evaluated.append({
            "coordenadas": route_coordinates,
            "conflictos": conflicts,
            "conflictos_bloqueantes": blocking_conflicts,
            "alertas_leves": mild_alerts,
            "distancia": float(route.get("distance", 0)),
        })
    return evaluated


def _route_geometry_key(route: Dict[str, Any]) -> Tuple[Tuple[float, float], ...]:
    return tuple(tuple(point) for point in route["coordenadas"])


def _unique_report_labels(reports: List[Dict[str, Any]]) -> List[str]:
    labels = []
    for report in reports:
        label = _report_label(report)
        if label and label not in labels:
            labels.append(label)
    return labels


ULEAM_CAMPUS_BOUNDS = {
    "lat_min": -0.95490,
    "lat_max": -0.95055,
    "lng_min": -80.74730,
    "lng_max": -80.74338,
}
EXTERNAL_ROAD_HIGHWAYS = {"primary", "secondary", "tertiary", "residential"}
PUERTA_1_RAMP_ID = "rampa_puerta_1"
PUERTA_1_RAMP_COORDS = (-0.95436, -80.74575)


def _is_inside_uleam_campus(lat: float, lng: float) -> bool:
    return (
        ULEAM_CAMPUS_BOUNDS["lat_min"] <= lat <= ULEAM_CAMPUS_BOUNDS["lat_max"]
        and ULEAM_CAMPUS_BOUNDS["lng_min"] <= lng <= ULEAM_CAMPUS_BOUNDS["lng_max"]
    )


def _add_bidirectional_campus_edge(
    nodes: Dict[str, Tuple[float, float]],
    adjacency: Dict[str, List[Tuple[str, Dict[str, Any]]]],
    edge_id: str,
    start_id: str,
    end_id: str,
    highway: str,
    tags: Dict[str, Any],
) -> None:
    if start_id not in nodes or end_id not in nodes:
        return
    start = nodes[start_id]
    end = nodes[end_id]
    edge = {
        "id": edge_id,
        "highway": highway,
        "tags": tags,
        "distance_m": _haversine_distance_meters(start[0], start[1], end[0], end[1]),
    }
    adjacency.setdefault(start_id, []).append((end_id, edge))
    adjacency.setdefault(end_id, []).append((start_id, edge))


@lru_cache(maxsize=1)
def _load_campus_graph():
    try:
        with GRAPH_DATA_FILE.open("r", encoding="utf-8") as graph_file:
            data = json.load(graph_file)
    except (OSError, ValueError) as exc:
        raise CampusGraphUnavailable("No se pudo cargar la red peatonal local del campus.") from exc

    nodes = {
        str(node_id): (float(coords[0]), float(coords[1]))
        for node_id, coords in data.get("nodes", {}).items()
        if _is_inside_uleam_campus(float(coords[0]), float(coords[1]))
    }
    adjacency = {}

    for way in data.get("ways", []):
        tags = way.get("tags", {})
        highway = way.get("highway", "")
        if highway in EXTERNAL_ROAD_HIGHWAYS:
            continue
        if tags.get("name") == "Acceso a la Universidad":
            continue
        if tags.get("access") in {"private", "no"} or tags.get("foot") == "no":
            continue
        references = way.get("nodes", [])
        for index, (start_id, end_id) in enumerate(zip(references, references[1:])):
            # Hacer que el paso junto a Puerta 1 pase por la rampa verificada
            if {start_id, end_id} in (
                {"12398819463", "12398849815"},
                {"7335243970", "12176068912"},
            ):
                continue
            _add_bidirectional_campus_edge(
                nodes,
                adjacency,
                f"{way.get('id', '')}:{index}",
                start_id,
                end_id,
                highway,
                tags,
            )

    # Conectar la rampa verificada de Puerta 1 con la acera y Plaza Cultural Centenario
    nodes[PUERTA_1_RAMP_ID] = PUERTA_1_RAMP_COORDS
    ramp_tags = {
        "highway": "footway",
        "ramp": "yes",
        "ramp:wheelchair": "yes",
        "wheelchair": "yes",
        "surface": "paving_stones",
        "name": "Rampa de acceso Puerta 1",
    }
    for target_id in (
        "12398849815",
        "12398819463",
        "7335243970",
        "12176068912",
        "7965254195",
        "12176088071",
    ):
        _add_bidirectional_campus_edge(
            nodes,
            adjacency,
            f"rampa_puerta_1:{target_id}",
            PUERTA_1_RAMP_ID,
            target_id,
            "footway",
            ramp_tags,
        )

    # Enlace peatonal corto junto a Biblioteca de Economía
    _add_bidirectional_campus_edge(
        nodes,
        adjacency,
        "enlace_biblioteca_economia",
        "7335243968",
        "12398849811",
        "footway",
        {"highway": "footway", "surface": "paving_stones"},
    )

    if not nodes or not adjacency:
        raise CampusGraphUnavailable("La red peatonal local del campus está vacía.")
    return nodes, adjacency


def _edge_allowed_for_profile(edge: Dict[str, Any], profile: str) -> bool:
    canon = _normalize_profile(profile)
    tags = edge.get("tags", {})
    highway = edge.get("highway", "")

    if canon == "silla_ruedas":
        if highway == "steps" and tags.get("ramp:wheelchair") != "yes":
            return False
        if tags.get("wheelchair") == "no" or tags.get("ramp:wheelchair") == "no":
            return False
        if tags.get("surface") == "dirt":
            return False
    elif canon == "adulto_mayor":
        if highway == "steps" and tags.get("handrail") != "yes":
            return False
        if tags.get("surface") == "dirt":
            return False
    elif canon == "baston_andador":
        if tags.get("surface") == "dirt":
            return False
    return True


def _edge_cost_for_profile(edge: Dict[str, Any], profile: str) -> float:
    """Calcula el costo ponderado de un tramo según las necesidades del perfil."""
    canon = _normalize_profile(profile)
    base = float(edge["distance_m"])
    tags = edge.get("tags", {})
    highway = edge.get("highway", "")
    surface = tags.get("surface", "")
    crossing = tags.get("crossing", "")
    incline = tags.get("incline", "")
    footway = tags.get("footway", "")
    factor = 1.0

    if canon == "silla_ruedas":
        if incline in {"up", "down"} and tags.get("ramp") != "yes":
            factor *= 1.85
        if surface == "paving_stones":
            factor *= 1.35
        if crossing in {"unmarked", "uncontrolled"}:
            factor *= 1.6
        if highway in {"primary", "secondary", "tertiary"} and tags.get("sidewalk") != "both":
            factor *= 2.2
        if tags.get("ramp") == "yes" or footway == "sidewalk":
            factor *= 0.9
    elif canon == "baja_vision":
        if tags.get("tactile_paving") == "yes" or tags.get("traffic_signals:sound") == "yes":
            factor *= 0.65
        if footway == "sidewalk" or highway == "pedestrian":
            factor *= 0.82
        if highway == "steps":
            factor *= 3.2
        if crossing in {"unmarked", "uncontrolled"}:
            factor *= 3.6
        elif crossing == "traffic_signals":
            factor *= 0.78
        if tags.get("lit") == "no":
            factor *= 1.65
        if highway in {"primary", "secondary", "tertiary", "residential", "service"} and not footway and tags.get("sidewalk") != "both":
            factor *= 2.6
    elif canon == "baston_andador":
        if highway == "steps":
            factor *= 2.4 if tags.get("handrail") == "yes" else 4.8
        if surface == "paving_stones" or incline in {"up", "down"}:
            factor *= 1.4
        if highway in {"primary", "secondary"}:
            factor *= 2.0
        if highway in {"footway", "pedestrian"}:
            factor *= 0.95
    elif canon == "adulto_mayor":
        if highway == "steps":
            factor *= 3.8
        if incline in {"up", "down"}:
            factor *= 2.2
        if crossing in {"unmarked", "uncontrolled"}:
            factor *= 2.8
        elif crossing in {"marked", "traffic_signals"}:
            factor *= 0.85
        if highway in {"primary", "secondary", "tertiary"}:
            factor *= 2.4
        if tags.get("lit") == "no":
            factor *= 1.45
    elif canon == "estandar":
        if highway == "steps":
            factor *= 0.92

    if tags.get("ramp:wheelchair") == "yes":
        factor *= 0.65 if canon != "estandar" else 0.85

    return base * factor


def _nearest_graph_node(
    point: Dict[str, Any],
    nodes: Dict[str, Tuple[float, float]],
    adjacency: Dict[str, List[Tuple[str, Dict[str, Any]]]],
    profile: str,
    max_snap_distance_m: float = 100.0,
) -> str:
    eligible_nodes = {
        node_id
        for node_id, neighbors in adjacency.items()
        if any(_edge_allowed_for_profile(edge, profile) for _, edge in neighbors)
    }
    if not eligible_nodes:
        raise CampusGraphUnavailable("No hay senderos compatibles con el perfil seleccionado.")

    origin = (float(point["lat"]), float(point["lng"]))
    nearest = min(
        eligible_nodes,
        key=lambda node_id: _haversine_distance_meters(
            origin[0], origin[1], nodes[node_id][0], nodes[node_id][1]
        ),
    )
    distance = _haversine_distance_meters(
        origin[0], origin[1], nodes[nearest][0], nodes[nearest][1]
    )
    if distance > max_snap_distance_m:
        raise CampusGraphUnavailable(
            "El origen o destino está demasiado lejos de los senderos peatonales mapeados."
        )
    return nearest


def _reports_near_edge(
    start: Tuple[float, float],
    end: Tuple[float, float],
    obstacles: List[Dict[str, Any]],
    profile: str,
) -> List[Dict[str, Any]]:
    canon = _normalize_profile(profile)
    umbral = float(PROFILE_CONFIG[canon]["threshold_m"])
    reports = []
    for obstacle in obstacles:
        if _report_severity(obstacle) not in {"moderado", "critico"}:
            continue
        if not _obstacle_conflicts_with_profile(str(obstacle.get("tipo", "")), canon):
            continue
        lat, lng = _obstacle_coordinates(obstacle)
        if abs(lat) < 1e-9 and abs(lng) < 1e-9:
            continue
        if _point_to_segment_distance(lat, lng, start[0], start[1], end[0], end[1]) <= umbral:
            reports.append(obstacle)
    return reports


def _find_graph_path(
    start_id: str,
    end_id: str,
    nodes: Dict[str, Tuple[float, float]],
    adjacency: Dict[str, List[Tuple[str, Dict[str, Any]]]],
    profile: str,
    obstacles: List[Dict[str, Any]],
    avoid_blocking_reports: bool,
) -> Optional[List[str]]:
    queue = [(0.0, start_id)]
    distances = {start_id: 0.0}
    previous = {}
    checked_edges = {}

    while queue:
        distance_so_far, node_id = heapq.heappop(queue)
        if distance_so_far != distances.get(node_id):
            continue
        if node_id == end_id:
            break

        for neighbor_id, edge in adjacency.get(node_id, []):
            if not _edge_allowed_for_profile(edge, profile):
                continue
            if edge["id"] not in checked_edges:
                checked_edges[edge["id"]] = _reports_near_edge(
                    nodes[node_id],
                    nodes[neighbor_id],
                    obstacles,
                    profile,
                )
            blocking_reports = checked_edges[edge["id"]]
            if avoid_blocking_reports and blocking_reports:
                continue

            penalty = len(blocking_reports) * 100_000 if blocking_reports else 0
            candidate_distance = distance_so_far + _edge_cost_for_profile(edge, profile) + penalty
            if candidate_distance >= distances.get(neighbor_id, float("inf")):
                continue
            distances[neighbor_id] = candidate_distance
            previous[neighbor_id] = node_id
            heapq.heappush(queue, (candidate_distance, neighbor_id))

    if end_id not in distances:
        return None

    path = [end_id]
    while path[-1] != start_id:
        path.append(previous[path[-1]])
    path.reverse()
    return path


def _bearing_degrees(p1: List[float], p2: List[float]) -> float:
    lat1, lon1 = map(math.radians, p1)
    lat2, lon2 = map(math.radians, p2)
    dlon = lon2 - lon1
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _cardinal_label(bearing: float) -> str:
    dirs = ["el norte", "el noreste", "el este", "el sureste", "el sur", "el suroeste", "el oeste", "el noroeste"]
    return dirs[int((bearing + 22.5) // 45) % 8]


def _relative_direction_label(reference_bearing: float, target_bearing: float) -> str:
    diff = (target_bearing - reference_bearing + 540.0) % 360.0 - 180.0
    if abs(diff) <= 30.0:
        return "al frente"
    if 30.0 < diff <= 135.0:
        return "a tu derecha"
    if -135.0 <= diff < -30.0:
        return "a tu izquierda"
    return "detrás de ti"


def _project_point_onto_route(
    lat: float,
    lng: float,
    coordinates: List[List[float]],
) -> Tuple[float, int, List[float], float, float]:
    """Proyecta una coordenada sobre la polilínea de ruta y calcula distancias acumuladas."""
    if not coordinates:
        return 0.0, 0, [lat, lng], 0.0, 0.0
    if len(coordinates) == 1:
        dist = _haversine_distance_meters(lat, lng, coordinates[0][0], coordinates[0][1])
        return dist, 0, list(coordinates[0]), 0.0, 0.0

    meters_per_lat = 111_320.0
    meters_per_lng = max(1e-6, meters_per_lat * math.cos(math.radians(lat)))
    px = lng * meters_per_lng
    py = lat * meters_per_lat

    best_dist = float("inf")
    best_seg = 0
    best_proj = list(coordinates[0])
    best_along = 0.0
    total_m = 0.0

    for idx, (a, b) in enumerate(zip(coordinates, coordinates[1:])):
        seg_m = _haversine_distance_meters(a[0], a[1], b[0], b[1])
        ax, ay = a[1] * meters_per_lng, a[0] * meters_per_lat
        bx, by = b[1] * meters_per_lng, b[0] * meters_per_lat
        dx, dy = bx - ax, by - ay
        len_sq = dx * dx + dy * dy
        if len_sq == 0:
            t = 0.0
            proj_lat, proj_lng = a[0], a[1]
        else:
            t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len_sq))
            proj_lat = a[0] + t * (b[0] - a[0])
            proj_lng = a[1] + t * (b[1] - a[1])

        dist = _haversine_distance_meters(lat, lng, proj_lat, proj_lng)
        if dist < best_dist:
            best_dist = dist
            best_seg = idx
            best_proj = [round(proj_lat, 6), round(proj_lng, 6)]
            best_along = total_m + t * seg_m
        total_m += seg_m

    return best_dist, best_seg, best_proj, best_along, total_m


def _nearby_blocking_obstacles(
    lat: float,
    lng: float,
    obstaculos: List[Dict[str, Any]],
    perfil: str,
    radius_m: float = 22.0,
) -> List[Tuple[float, Dict[str, Any]]]:
    canon = _normalize_profile(perfil)
    cercanos: List[Tuple[float, Dict[str, Any]]] = []
    for obs in obstaculos or []:
        if _report_severity(obs) not in {"moderado", "critico"}:
            continue
        if not _obstacle_conflicts_with_profile(str(obs.get("tipo", "")), canon):
            continue
        obs_lat, obs_lng = _obstacle_coordinates(obs)
        if abs(obs_lat) < 1e-9 and abs(obs_lng) < 1e-9:
            continue
        dist = _haversine_distance_meters(lat, lng, obs_lat, obs_lng)
        if dist <= radius_m:
            cercanos.append((dist, obs))
    cercanos.sort(key=lambda item: item[0])
    return cercanos


def _build_voice_guidance_waypoints(
    origen: Dict[str, Any],
    destino: Dict[str, Any],
    coordinates: List[List[float]],
    perfil: str,
    obstaculos: Optional[List[Dict[str, Any]]] = None,
    avoided_labels: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Genera guion estructurado de audio base y puntos de control para guía de voz IA."""
    canon = _normalize_profile(perfil)
    nombre_origen = origen.get("nombre") or origen.get("id") or "tu punto de partida"
    nombre_destino = destino.get("nombre") or destino.get("id") or "tu destino"

    if not coordinates:
        return []
    if len(coordinates) == 1:
        return [{
            "indice": 0,
            "tipo": "llegada",
            "coordenadas": coordinates[0],
            "distanciaDesdeInicioM": 0.0,
            "distanciaTramoM": 0.0,
            "rumboGrados": 0.0,
            "textoAudioBase": f"Ya te encuentras en {nombre_destino}.",
        }]

    waypoints: List[Dict[str, Any]] = []
    total_dist = 0.0
    seg_accum = 0.0
    prev_bearing: Optional[float] = None
    first_bearing = _bearing_degrees(coordinates[0], coordinates[1])
    turn_events: List[Tuple[int, str, List[float], float, float]] = []

    for idx, (a, b) in enumerate(zip(coordinates, coordinates[1:])):
        seg_d = _haversine_distance_meters(a[0], a[1], b[0], b[1])
        if seg_d < 1.5:
            total_dist += seg_d
            continue
        brg = _bearing_degrees(a, b)
        if prev_bearing is None:
            prev_bearing = brg
            seg_accum += seg_d
            total_dist += seg_d
            continue

        diff = (brg - prev_bearing + 540.0) % 360.0 - 180.0
        if abs(diff) >= 35.0 and seg_accum >= 12.0:
            tipo_giro = "giro_derecha" if diff > 0 else "giro_izquierda"
            turn_events.append((idx, tipo_giro, a, total_dist, brg))
            seg_accum = seg_d
            prev_bearing = brg
        else:
            seg_accum += seg_d
            prev_bearing = brg
        total_dist += seg_d

    first_leg_dist = turn_events[0][3] if turn_events else total_dist
    inicio_extra = ""
    if avoided_labels:
        inicio_extra = f" Se evitará: {', '.join(avoided_labels[:2])}."

    waypoints.append({
        "indice": 0,
        "tipo": "inicio",
        "coordenadas": coordinates[0],
        "distanciaDesdeInicioM": 0.0,
        "distanciaTramoM": round(max(5.0, first_leg_dist), 1),
        "rumboGrados": round(first_bearing, 1),
        "textoAudioBase": (
            f"Iniciando guía accesible desde {nombre_origen} hacia {nombre_destino} "
            f"para perfil {PROFILE_CONFIG[canon]['label']}. "
            f"Avanza {max(5, round(first_leg_dist))} metros hacia {_cardinal_label(first_bearing)}.{inicio_extra}"
        ),
    })

    for pos, (_, tipo_giro, coord, dist_inicio, brg) in enumerate(turn_events):
        next_dist = turn_events[pos + 1][3] if pos + 1 < len(turn_events) else total_dist
        tramo_dist = max(5.0, next_dist - dist_inicio)
        accion = "gira a la derecha" if tipo_giro == "giro_derecha" else "gira a la izquierda"
        waypoints.append({
            "indice": len(waypoints),
            "tipo": tipo_giro,
            "coordenadas": coord,
            "distanciaDesdeInicioM": round(dist_inicio, 1),
            "distanciaTramoM": round(tramo_dist, 1),
            "rumboGrados": round(brg, 1),
            "textoAudioBase": (
                f"Ahora {accion} hacia {_cardinal_label(brg)} y continúa "
                f"aproximadamente {max(5, round(tramo_dist))} metros."
            ),
        })

    # Insertar aviso preventivo si la ruta pasa cerca de una zona de escalera u obstáculo
    if obstaculos:
        checked_titles = set()
        for obs in obstaculos:
            if not _obstacle_conflicts_with_profile(str(obs.get("tipo", "")), canon):
                continue
            obs_lat, obs_lng = _obstacle_coordinates(obs)
            if abs(obs_lat) < 1e-9 and abs(obs_lng) < 1e-9:
                continue
            dist_route, _, proj, dist_along, _ = _project_point_onto_route(obs_lat, obs_lng, coordinates)
            if 5.0 <= dist_route <= 24.0:
                label = _report_label(obs)
                if label in checked_titles:
                    continue
                checked_titles.add(label)
                waypoints.append({
                    "indice": len(waypoints),
                    "tipo": "precaucion",
                    "coordenadas": proj,
                    "distanciaDesdeInicioM": round(dist_along, 1),
                    "distanciaTramoM": round(dist_route, 1),
                    "rumboGrados": round(first_bearing, 1),
                    "textoAudioBase": (
                        f"Precaución en este tramo: {label} se encuentra a {max(3, round(dist_route))} metros de la ruta. "
                        "Mantente sobre el sendero trazado."
                    ),
                })

    if _route_uses_puerta1_ramp(coordinates):
        _, _, proj_ramp, dist_ramp, _ = _project_point_onto_route(
            PUERTA_1_RAMP_COORDS[0], PUERTA_1_RAMP_COORDS[1], coordinates
        )
        waypoints.append({
            "indice": len(waypoints),
            "tipo": "avance",
            "coordenadas": proj_ramp,
            "distanciaDesdeInicioM": round(dist_ramp, 1),
            "distanciaTramoM": 0.0,
            "rumboGrados": round(first_bearing, 1),
            "textoAudioBase": "Usa la rampa de acceso habilitada de Puerta 1.",
        })

    waypoints.sort(key=lambda item: item["distanciaDesdeInicioM"])
    for idx, wp in enumerate(waypoints):
        wp["indice"] = idx

    waypoints.append({
        "indice": len(waypoints),
        "tipo": "llegada",
        "coordenadas": coordinates[-1],
        "distanciaDesdeInicioM": round(total_dist, 1),
        "distanciaTramoM": 0.0,
        "rumboGrados": 0.0,
        "textoAudioBase": f"Has llegado a tu destino: {nombre_destino}.",
    })
    return waypoints


def _route_uses_puerta1_ramp(coordinates: List[List[float]]) -> bool:
    return any(
        _haversine_distance_meters(c[0], c[1], PUERTA_1_RAMP_COORDS[0], PUERTA_1_RAMP_COORDS[1]) <= 6.0
        for c in coordinates
    )


def _build_profile_steps(
    origen: Dict[str, Any],
    destino: Dict[str, Any],
    coordinates: List[List[float]],
    perfil: str,
    avoided_labels: List[str],
) -> List[str]:
    canon = _normalize_profile(perfil)
    nombre_origen = origen.get("nombre") or origen.get("id") or "Origen"
    nombre_destino = destino.get("nombre") or destino.get("id") or "Destino"
    pasos = [f"Inicio en {nombre_origen} ({PROFILE_CONFIG[canon]['label']})."]

    if len(coordinates) >= 2:
        tramos: List[Tuple[str, float]] = []
        acum_dist = 0.0
        prev_bearing: Optional[float] = None
        turn_hint = ""

        for a, b in zip(coordinates, coordinates[1:]):
            seg_d = _haversine_distance_meters(a[0], a[1], b[0], b[1])
            if seg_d < 1.5:
                continue
            brg = _bearing_degrees(a, b)
            if prev_bearing is None:
                prev_bearing = brg
                turn_hint = f"Avanza hacia {_cardinal_label(brg)}"
                acum_dist += seg_d
                continue

            diff = (brg - prev_bearing + 540.0) % 360.0 - 180.0
            if abs(diff) >= 35.0 and acum_dist >= 12.0:
                tramos.append((turn_hint, acum_dist))
                giro = "Gira a la derecha" if diff > 0 else "Gira a la izquierda"
                turn_hint = f"{giro} (hacia {_cardinal_label(brg)})"
                acum_dist = seg_d
                prev_bearing = brg
            else:
                acum_dist += seg_d
                prev_bearing = brg

        if acum_dist > 0 and turn_hint:
            tramos.append((turn_hint, acum_dist))

        for desc, dist in tramos[:6]:
            pasos.append(f"{desc} durante aproximadamente {max(5, round(dist))} m.")

    if _route_uses_puerta1_ramp(coordinates):
        pasos.append("Usa la rampa de acceso habilitada de Puerta 1.")
    if avoided_labels:
        pasos.append(f"Desvío aplicado para evitar: {', '.join(avoided_labels)}.")

    notas_perfil = {
        "silla_ruedas": "Trayecto libre de escaleras registradas; verifica inclinaciones puntuales y rampas de acceso.",
        "baja_vision": "Prioriza bordes de acera continuos y cruces señalizados; atento a desniveles no mapeados.",
        "baston_andador": "Trayecto firme y acortado; considera pausas breves en áreas sombreadas o bancas del campus.",
        "adulto_mayor": "Ritmo pausado recomendado; evita escaleras y cruces complejos siempre que sea posible.",
        "estandar": "Ruta directa habilitada (incluye escaleras peatonales si acortan el recorrido).",
    }
    pasos.append(notas_perfil.get(canon, ""))
    pasos.append(f"Llegada a {nombre_destino}.")
    return [p for p in pasos if p]


def _build_profile_explanation(
    perfil: str,
    blocking_conflicts: List[Dict[str, Any]],
    avoided_labels: List[str],
    alertas_reportes: List[str],
) -> str:
    canon = _normalize_profile(perfil)
    cfg = PROFILE_CONFIG[canon]
    if blocking_conflicts:
        explanation = (
            f"Perfil {cfg['label']}: no hubo una alternativa libre de todos los obstáculos críticos. "
            "Se eligió el recorrido disponible con menos tramos afectados. Verifica: "
            + ", ".join(_unique_report_labels(blocking_conflicts))
            + "."
        )
    elif avoided_labels:
        explanation = (
            f"Perfil {cfg['label']}: {cfg['summary']} "
            f"Se aplicó desvío automático para evitar: {', '.join(avoided_labels)}."
        )
    else:
        explanation = (
            f"Perfil {cfg['label']}: {cfg['summary']} "
            "No se detectaron barreras bloqueantes activas en este trazado."
        )
    if alertas_reportes:
        explanation += " Avisos en el trayecto: " + "; ".join(alertas_reportes) + "."
    return explanation


def _calculate_campus_graph_route(
    origen: Dict[str, Any],
    destino: Dict[str, Any],
    perfil: str,
    obstaculos: List[Dict[str, Any]],
) -> Dict[str, Any]:
    canon = _normalize_profile(perfil)
    nodes, adjacency = _load_campus_graph()
    start_id = _nearest_graph_node(origen, nodes, adjacency, canon)
    end_id = _nearest_graph_node(destino, nodes, adjacency, canon)

    baseline_path = _find_graph_path(
        start_id, end_id, nodes, adjacency, "estandar", [], avoid_blocking_reports=False
    )
    profile_baseline_path = (
        _find_graph_path(
            start_id, end_id, nodes, adjacency, canon, [], avoid_blocking_reports=False
        )
        if canon != "estandar"
        else None
    )
    safe_path = _find_graph_path(
        start_id,
        end_id,
        nodes,
        adjacency,
        canon,
        obstaculos,
        avoid_blocking_reports=True,
    )
    selected_path = safe_path or _find_graph_path(
        start_id,
        end_id,
        nodes,
        adjacency,
        canon,
        obstaculos,
        avoid_blocking_reports=False,
    )
    if selected_path is None:
        raise CampusGraphUnavailable("No hay conexión peatonal entre los puntos seleccionados.")

    def route_coordinates(path: List[str]) -> List[List[float]]:
        coordinates = [
            [round(float(origen["lat"]), 6), round(float(origen["lng"]), 6)]
        ]
        for node_id in path:
            point = [round(nodes[node_id][0], 6), round(nodes[node_id][1], 6)]
            if point != coordinates[-1]:
                coordinates.append(point)
        destination = [round(float(destino["lat"]), 6), round(float(destino["lng"]), 6)]
        if destination != coordinates[-1]:
            coordinates.append(destination)
        return coordinates

    selected_coordinates = route_coordinates(selected_path)
    selected_conflicts = _route_conflicts(selected_coordinates, obstaculos, canon)
    baseline_conflicts = (
        _route_conflicts(route_coordinates(baseline_path), obstaculos, canon)
        if baseline_path else []
    )
    if profile_baseline_path:
        for obs in _route_conflicts(route_coordinates(profile_baseline_path), obstaculos, canon):
            if obs not in baseline_conflicts:
                baseline_conflicts.append(obs)
    blocking_conflicts = [
        obstacle for obstacle in selected_conflicts
        if _report_severity(obstacle) in {"moderado", "critico"}
    ]
    mild_alerts = [
        obstacle for obstacle in selected_conflicts
        if _report_severity(obstacle) == "leve"
    ]
    avoided_reports = [
        obstacle for obstacle in baseline_conflicts
        if _report_severity(obstacle) in {"moderado", "critico"}
        and obstacle not in selected_conflicts
    ]
    alertas_reportes = [
        f"{'Crítico' if _report_severity(obstacle) == 'critico' else 'Moderado'}: {_report_label(obstacle)}"
        for obstacle in blocking_conflicts
        if _report_label(obstacle)
    ]
    alertas_reportes.extend(
        f"Leve: {_report_label(obstacle)}"
        for obstacle in mild_alerts
        if _report_label(obstacle)
    )
    ramp_alerts = [
        {
            "lat": _obstacle_coordinates(obstacle)[0],
            "lng": _obstacle_coordinates(obstacle)[1],
            "tipo": "rampa",
            "mensaje": obstacle.get("mensaje", "Rampa habilitada"),
        }
        for obstacle in obstaculos
        if str(obstacle.get("tipo", "")).lower() == "rampa"
    ]

    avoided_labels = _unique_report_labels(avoided_reports)
    explanation = _build_profile_explanation(
        canon, blocking_conflicts, avoided_labels, alertas_reportes
    )
    pasos = _build_profile_steps(
        origen, destino, selected_coordinates, canon, avoided_labels
    )
    guia_voz = _build_voice_guidance_waypoints(
        origen, destino, selected_coordinates, canon, obstaculos, avoided_labels
    )

    return {
        "ruta_coordenadas": selected_coordinates,
        "obstaculos_evitados": avoided_labels,
        "alertas_reportes": alertas_reportes,
        "alertas_en_ruta": ramp_alerts,
        "explicacion_ia": explanation,
        "pasos": pasos,
        "guia_voz": guia_voz,
        "velocidad_m_min": PROFILE_CONFIG[canon]["speed_m_min"],
        "nivel_confianza": "Alto (96%); red peatonal interna ULEAM",
        "ultima_actualizacion": date.today().isoformat(),
    }


def _fetch_pedestrian_route(
    o_lat: float,
    o_lng: float,
    d_lat: float,
    d_lng: float,
    waypoints: Optional[List[Tuple[float, float]]] = None,
    timeout_seconds: int = 8,
) -> List[Dict[str, Any]]:
    """Obtiene alternativas reales de red peatonal desde OpenStreetMap."""
    base_url = "https://routing.openstreetmap.de/routed-foot/route/v1/driving"
    route_points = [(o_lat, o_lng), *(waypoints or []), (d_lat, d_lng)]
    coordinates = ";".join(f"{lng},{lat}" for lat, lng in route_points)
    query = urlencode({
        "alternatives": "true",
        "geometries": "geojson",
        "overview": "full",
        "steps": "false",
    })
    url = f"{base_url}/{coordinates}?{query}"
    request = Request(url, headers={"User-Agent": "RutasSinBarreras/1.0"})

    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            "No se pudo consultar el servicio de rutas peatonales de OpenStreetMap."
        ) from exc

    if payload.get("code") != "Ok" or not payload.get("routes"):
        raise RuntimeError(
            "No existe una ruta peatonal conectada entre los puntos seleccionados."
        )
    return payload["routes"]


def calcular_ruta_accesible(
    origen: Dict[str, Any],
    destino: Dict[str, Any],
    perfil: str,
    obstaculos: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Calcula coordenadas accesibles entre origen y destino, detecta barreras y
    genera una explicación inteligente basada en el perfil.
    """
    o_lat = float(origen.get("lat", -0.9524))
    o_lng = float(origen.get("lng", -80.7455))
    d_lat = float(destino.get("lat", -0.9532))
    d_lng = float(destino.get("lng", -80.7448))

    perfil_clean = _normalize_profile(perfil)

    # Si origen y destino coinciden
    if abs(o_lat - d_lat) < 0.00005 and abs(o_lng - d_lng) < 0.00005:
        coords = [[round(o_lat, 6), round(o_lng, 6)]]
        return {
            "ruta_coordenadas": coords,
            "obstaculos_evitados": [],
            "alertas_reportes": [],
            "alertas_en_ruta": [],
            "explicacion_ia": "El origen y destino seleccionados son el mismo punto.",
            "pasos": ["Ya te encuentras en el punto de destino."],
            "guia_voz": _build_voice_guidance_waypoints(origen, destino, coords, perfil_clean),
            "velocidad_m_min": PROFILE_CONFIG[perfil_clean]["speed_m_min"],
            "nivel_confianza": "Alto (99%)",
            "ultima_actualizacion": date.today().isoformat()
        }

    try:
        return _calculate_campus_graph_route(
            origen,
            destino,
            perfil_clean,
            obstaculos,
        )
    except CampusGraphUnavailable as exc:
        logger.warning(
            "No se pudo usar la red local del campus; se consultará el servicio peatonal externo: %s",
            exc,
        )

    rutas_alternativas = _fetch_pedestrian_route(o_lat, o_lng, d_lat, d_lng)
    rutas_evaluadas = _evaluate_routes(rutas_alternativas, obstaculos, perfil_clean)

    if not rutas_evaluadas:
        raise RuntimeError("El servicio no devolvió una geometría peatonal válida.")

    reportes_intentados = set()
    for _ in range(3):
        mejor_ruta_actual = min(
            rutas_evaluadas,
            key=lambda ruta: (len(ruta["conflictos_bloqueantes"]), ruta["distancia"]),
        )
        if not mejor_ruta_actual["conflictos_bloqueantes"]:
            break

        reporte_a_evitar = next(
            (
                obs for obs in mejor_ruta_actual["conflictos_bloqueantes"]
                if (
                    round(_obstacle_coordinates(obs)[0], 6),
                    round(_obstacle_coordinates(obs)[1], 6),
                    _report_label(obs),
                ) not in reportes_intentados
            ),
            None,
        )
        if reporte_a_evitar is None:
            break

        report_lat, report_lng = _obstacle_coordinates(reporte_a_evitar)
        report_key = (round(report_lat, 6), round(report_lng, 6), _report_label(reporte_a_evitar))
        reportes_intentados.add(report_key)
        waypoints = _detour_waypoints(
            mejor_ruta_actual["coordenadas"],
            reporte_a_evitar,
        )
        nuevas_alternativas = []
        for waypoint in waypoints:
            try:
                nuevas_alternativas.extend(
                    _fetch_pedestrian_route(
                        o_lat,
                        o_lng,
                        d_lat,
                        d_lng,
                        waypoints=[waypoint],
                        timeout_seconds=4,
                    )
                )
            except RuntimeError as exc:
                logger.warning("No se pudo consultar una alternativa de desvío: %s", exc)

        nuevas_rutas_evaluadas = _evaluate_routes(
            nuevas_alternativas,
            obstaculos,
            perfil_clean,
        )
        rutas_conocidas = {_route_geometry_key(route) for route in rutas_evaluadas}
        for route in nuevas_rutas_evaluadas:
            route_key = _route_geometry_key(route)
            if route_key not in rutas_conocidas:
                rutas_evaluadas.append(route)
                rutas_conocidas.add(route_key)

    rutas_sin_barreras_bloqueantes = [
        ruta for ruta in rutas_evaluadas
        if not ruta["conflictos_bloqueantes"]
    ]
    opciones_ruta = rutas_sin_barreras_bloqueantes or rutas_evaluadas
    ruta_seleccionada = min(
        opciones_ruta,
        key=lambda ruta: (len(ruta["conflictos_bloqueantes"]), ruta["distancia"]),
    )
    ruta_coordenadas = ruta_seleccionada["coordenadas"]
    conflictos_bloqueantes_otras_rutas = [
        obs
        for ruta in rutas_evaluadas
        if ruta is not ruta_seleccionada
        for obs in ruta["conflictos_bloqueantes"]
    ]
    conflictos_bloqueantes_evitados = [
        obs for obs in conflictos_bloqueantes_otras_rutas
        if obs not in ruta_seleccionada["conflictos"]
    ]
    obstaculos_evitados_textos = _unique_report_labels(conflictos_bloqueantes_evitados)
    alertas_reportes = [
        f"{'Crítico' if _report_severity(obs) == 'critico' else 'Moderado'}: {_report_label(obs)}"
        for obs in ruta_seleccionada["conflictos_bloqueantes"]
        if _report_label(obs)
    ]
    alertas_reportes.extend(
        f"Leve: {_report_label(obs)}"
        for obs in ruta_seleccionada["alertas_leves"]
        if _report_label(obs)
    )

    alertas_en_ruta = []
    for obs in obstaculos:
        obs_lat, obs_lng = _obstacle_coordinates(obs)
        tipo = str(obs.get("tipo", "")).lower()
        if tipo == "rampa":
            alertas_en_ruta.append({
                "lat": obs_lat,
                "lng": obs_lng,
                "tipo": "rampa",
                "mensaje": obs.get("mensaje", "Rampa habilitada"),
            })

    explicacion_ia = _build_profile_explanation(
        perfil_clean,
        ruta_seleccionada["conflictos_bloqueantes"],
        obstaculos_evitados_textos,
        alertas_reportes,
    )
    pasos = _build_profile_steps(
        origen, destino, ruta_coordenadas, perfil_clean, obstaculos_evitados_textos
    )
    guia_voz = _build_voice_guidance_waypoints(
        origen, destino, ruta_coordenadas, perfil_clean, obstaculos, obstaculos_evitados_textos
    )

    return {
        "ruta_coordenadas": ruta_coordenadas,
        "obstaculos_evitados": obstaculos_evitados_textos,
        "alertas_reportes": alertas_reportes,
        "alertas_en_ruta": alertas_en_ruta,
        "explicacion_ia": explicacion_ia,
        "pasos": pasos,
        "guia_voz": guia_voz,
        "velocidad_m_min": PROFILE_CONFIG[perfil_clean]["speed_m_min"],
        "nivel_confianza": "Alto (94%)",
        "ultima_actualizacion": date.today().isoformat()
    }


def evaluar_progreso_y_corregir_voz(
    posicion_actual: List[float],
    coordenadas_ruta: List[List[float]],
    destino: Dict[str, Any],
    perfil: str,
    obstaculos: List[Dict[str, Any]],
    ultimo_checkpoint: int = 0,
    rumbo_usuario: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Evalúa la posición actual del caminante frente a la ruta trazada:
    - Si sigue en ruta, entrega el audio base del tramo o anuncia el próximo giro.
    - Si se acerca a una barrera (ej. escalera sin rampa), emite alerta direccional inmediata.
    - Si se desvía > 18 m, corrige e intenta recalcular un desvío accesible en vivo.
    """
    canon = _normalize_profile(perfil)
    pos_lat = float(posicion_actual[0])
    pos_lng = float(posicion_actual[1])
    dest_lat = float(destino.get("lat", coordenadas_ruta[-1][0] if coordenadas_ruta else pos_lat))
    dest_lng = float(destino.get("lng", coordenadas_ruta[-1][1] if coordenadas_ruta else pos_lng))
    nombre_destino = destino.get("nombre") or destino.get("id") or "tu destino"

    dist_directa_destino = _haversine_distance_meters(pos_lat, pos_lng, dest_lat, dest_lng)
    if dist_directa_destino <= 10.0:
        return {
            "estado": "llegada",
            "tono_audio": "exito",
            "audio_pregrabado": f"Has llegado a tu destino: {nombre_destino}.",
            "correccion_ia": f"Has llegado a {nombre_destino}. Guía de voz finalizada.",
            "distancia_al_trazado_m": 0.0,
            "distancia_restante_m": 0.0,
            "checkpoint_actual": max(0, ultimo_checkpoint),
            "barrera_cercana": None,
            "ruta_recalculada": None,
            "nuevos_pasos": None,
            "nueva_guia_voz": None,
        }

    dist_ruta, seg_idx, punto_proyectado, dist_along, total_ruta = _project_point_onto_route(
        pos_lat, pos_lng, coordenadas_ruta
    )
    distancia_restante = max(0.0, round(total_ruta - dist_along, 1)) if coordenadas_ruta else round(dist_directa_destino, 1)

    # Determinar rumbo de referencia para dar indicaciones relativas (izquierda/derecha/frente)
    ref_bearing = rumbo_usuario
    if ref_bearing is None and coordenadas_ruta and len(coordenadas_ruta) >= 2:
        s_idx = min(seg_idx, len(coordenadas_ruta) - 2)
        ref_bearing = _bearing_degrees(coordenadas_ruta[s_idx], coordenadas_ruta[s_idx + 1])

    cercanos = _nearby_blocking_obstacles(pos_lat, pos_lng, obstaculos, canon, radius_m=22.0)
    barrera_cercana_txt = None
    aviso_barrera = ""
    if cercanos:
        dist_barrera, obs_cercana = cercanos[0]
        obs_lat, obs_lng = _obstacle_coordinates(obs_cercana)
        label_barrera = _report_label(obs_cercana)
        barrera_cercana_txt = f"{label_barrera} ({max(1, round(dist_barrera))} m)"
        if ref_bearing is not None:
            lado = _relative_direction_label(ref_bearing, _bearing_degrees([pos_lat, pos_lng], [obs_lat, obs_lng]))
            aviso_barrera = f"Precaución: {label_barrera} a {max(1, round(dist_barrera))} metros {lado}. "
        else:
            aviso_barrera = f"Precaución: {label_barrera} a {max(1, round(dist_barrera))} metros de tu posición. "

    # Si se desvió más de 18 metros del trazado, la IA corrige y recalcula
    if not coordenadas_ruta or dist_ruta > 18.0:
        recalculado = None
        try:
            recalculado = calcular_ruta_accesible(
                origen={"nombre": "Tu ubicación actual", "lat": pos_lat, "lng": pos_lng},
                destino={"id": destino.get("id"), "nombre": nombre_destino, "lat": dest_lat, "lng": dest_lng},
                perfil=canon,
                obstaculos=obstaculos,
            )
        except Exception as exc:
            logger.info("Recálculo en vivo no disponible, usando corrección geométrica: %s", exc)

        if recalculado and len(recalculado.get("ruta_coordenadas", [])) >= 2:
            nueva_ruta = recalculado["ruta_coordenadas"]
            nueva_guia = recalculado.get("guia_voz", [])
            nueva_dist = sum(
                _haversine_distance_meters(a[0], a[1], b[0], b[1])
                for a, b in zip(nueva_ruta, nueva_ruta[1:])
            )
            brg_nueva = _bearing_degrees(nueva_ruta[0], nueva_ruta[1])
            instruccion_inicio = (
                f"Te desviaste {round(dist_ruta)} metros del trazado. "
                f"{aviso_barrera}"
                f"He recalculado la ruta accesible: avanza hacia {_cardinal_label(brg_nueva)}; "
                f"restan {max(5, round(nueva_dist))} metros hasta {nombre_destino}."
            )
            return {
                "estado": "recalculado",
                "tono_audio": "alerta",
                "audio_pregrabado": nueva_guia[0]["textoAudioBase"] if nueva_guia else None,
                "correccion_ia": instruccion_inicio,
                "distancia_al_trazado_m": round(dist_ruta, 1),
                "distancia_restante_m": round(nueva_dist, 1),
                "checkpoint_actual": 0,
                "barrera_cercana": barrera_cercana_txt,
                "ruta_recalculada": nueva_ruta,
                "nuevos_pasos": recalculado.get("pasos"),
                "nueva_guia_voz": nueva_guia,
            }

        brg_retorno = _bearing_degrees([pos_lat, pos_lng], punto_proyectado)
        dir_retorno = (
            _relative_direction_label(ref_bearing, brg_retorno)
            if ref_bearing is not None
            else f"hacia {_cardinal_label(brg_retorno)}"
        )
        return {
            "estado": "desviado",
            "tono_audio": "alerta",
            "audio_pregrabado": None,
            "correccion_ia": (
                f"Te has desviado {round(dist_ruta)} metros de la ruta segura. "
                f"{aviso_barrera}"
                f"Gira {dir_retorno} (rumbo a {_cardinal_label(brg_retorno)}) y avanza {max(4, round(dist_ruta))} metros para retomar el sendero."
            ),
            "distancia_al_trazado_m": round(dist_ruta, 1),
            "distancia_restante_m": round(distancia_restante, 1),
            "checkpoint_actual": max(0, ultimo_checkpoint),
            "barrera_cercana": barrera_cercana_txt,
            "ruta_recalculada": None,
            "nuevos_pasos": None,
            "nueva_guia_voz": None,
        }

    # En ruta: construir/evaluar checkpoints para saber si se acerca un giro o barrera
    checkpoints = _build_voice_guidance_waypoints(
        {"nombre": "Inicio"},
        {"nombre": nombre_destino},
        coordenadas_ruta,
        canon,
        obstaculos,
    )

    if aviso_barrera:
        return {
            "estado": "alerta_barrera",
            "tono_audio": "alerta",
            "audio_pregrabado": None,
            "correccion_ia": f"{aviso_barrera}Continúa sobre tu trazado actual para rodear el obstáculo con seguridad.",
            "distancia_al_trazado_m": round(dist_ruta, 1),
            "distancia_restante_m": round(distancia_restante, 1),
            "checkpoint_actual": max(0, ultimo_checkpoint),
            "barrera_cercana": barrera_cercana_txt,
            "ruta_recalculada": None,
            "nuevos_pasos": None,
            "nueva_guia_voz": None,
        }

    siguiente_cp = next(
        (cp for cp in checkpoints if cp["distanciaDesdeInicioM"] >= dist_along - 4.0 and cp["indice"] > 0),
        checkpoints[-1] if checkpoints else None,
    )

    if siguiente_cp:
        dist_a_cp = _haversine_distance_meters(
            pos_lat, pos_lng, siguiente_cp["coordenadas"][0], siguiente_cp["coordenadas"][1]
        )
        if dist_a_cp <= 16.0 and siguiente_cp["indice"] > ultimo_checkpoint:
            return {
                "estado": "proximo_giro",
                "tono_audio": "giro" if "giro" in siguiente_cp["tipo"] else "info",
                "audio_pregrabado": siguiente_cp["textoAudioBase"],
                "correccion_ia": (
                    f"En {max(2, round(dist_a_cp))} metros: {siguiente_cp['textoAudioBase']}"
                    if dist_a_cp > 4.0
                    else siguiente_cp["textoAudioBase"]
                ),
                "distancia_al_trazado_m": round(dist_ruta, 1),
                "distancia_restante_m": round(distancia_restante, 1),
                "checkpoint_actual": siguiente_cp["indice"],
                "barrera_cercana": None,
                "ruta_recalculada": None,
                "nuevos_pasos": None,
                "nueva_guia_voz": None,
            }

        return {
            "estado": "en_ruta",
            "tono_audio": "info",
            "audio_pregrabado": siguiente_cp["textoAudioBase"],
            "correccion_ia": (
                f"Vas en ruta correcta. Continúa {max(5, round(dist_a_cp))} metros; "
                f"faltan {max(5, round(distancia_restante))} metros para llegar a {nombre_destino}."
            ),
            "distancia_al_trazado_m": round(dist_ruta, 1),
            "distancia_restante_m": round(distancia_restante, 1),
            "checkpoint_actual": max(0, ultimo_checkpoint),
            "barrera_cercana": None,
            "ruta_recalculada": None,
            "nuevos_pasos": None,
            "nueva_guia_voz": None,
        }

    return {
        "estado": "en_ruta",
        "tono_audio": "info",
        "audio_pregrabado": None,
        "correccion_ia": f"Continúa por el trazado; restan {max(5, round(distancia_restante))} metros.",
        "distancia_al_trazado_m": round(dist_ruta, 1),
        "distancia_restante_m": round(distancia_restante, 1),
        "checkpoint_actual": max(0, ultimo_checkpoint),
        "barrera_cercana": None,
        "ruta_recalculada": None,
        "nuevos_pasos": None,
        "nueva_guia_voz": None,
    }
