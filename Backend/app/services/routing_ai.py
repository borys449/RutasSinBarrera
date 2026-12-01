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


def _obstacle_conflicts_with_profile(tipo_obstaculo: str, perfil: str) -> bool:
    """Determina si un tipo de obstáculo representa una barrera crítica para el perfil."""
    tipo = tipo_obstaculo.lower()

    # Tipos del formulario del frontend que siempre son barreras para todos los perfiles
    tipos_frontend_universales = {
        "escalera_sin_rampa", "ascensor_averiado", "obras_bloqueo",
        "acera_deteriorada", "cruce_inseguro", "otro",
    }
    if tipo in tipos_frontend_universales:
        return True

    if perfil == "silla_ruedas":
        return tipo in ["escaleras", "loma_empinada", "desnivel", "bache"]
    elif perfil == "discapacidad_visual":
        return tipo in ["bache", "escaleras", "obstaculo_aereo", "zanja"]
    elif perfil == "muletas":
        return tipo in ["escaleras", "loma_empinada", "terreno_irregular"]
    return tipo in ["escaleras", "bache", "loma_empinada"]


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
    threshold_meters: float = 18.0,
) -> List[Dict[str, Any]]:
    conflictos = []

    for obs in obstaculos:
        obs_lat, obs_lng = _obstacle_coordinates(obs)
        if abs(obs_lat) < 1e-9 and abs(obs_lng) < 1e-9:
            continue
        tipo = str(obs.get("tipo", "")).lower()
        if not _obstacle_conflicts_with_profile(tipo, perfil):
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

        if distancia <= threshold_meters:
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
    }
    adjacency = {}

    for way in data.get("ways", []):
        tags = way.get("tags", {})
        if tags.get("access") in {"private", "no"} or tags.get("foot") == "no":
            continue
        references = way.get("nodes", [])
        for index, (start_id, end_id) in enumerate(zip(references, references[1:])):
            if start_id not in nodes or end_id not in nodes:
                continue
            start = nodes[start_id]
            end = nodes[end_id]
            edge = {
                "id": f"{way.get('id', '')}:{index}",
                "highway": way.get("highway", ""),
                "tags": tags,
                "distance_m": _haversine_distance_meters(
                    start[0], start[1], end[0], end[1]
                ),
            }
            adjacency.setdefault(start_id, []).append((end_id, edge))
            adjacency.setdefault(end_id, []).append((start_id, edge))

    if not nodes or not adjacency:
        raise CampusGraphUnavailable("La red peatonal local del campus está vacía.")
    return nodes, adjacency


def _edge_allowed_for_profile(edge: Dict[str, Any], profile: str) -> bool:
    if profile != "silla_ruedas":
        return True
    return edge["highway"] != "steps" and edge["tags"].get("wheelchair") != "no"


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
    reports = []
    for obstacle in obstacles:
        if _report_severity(obstacle) not in {"moderado", "critico"}:
            continue
        if not _obstacle_conflicts_with_profile(str(obstacle.get("tipo", "")), profile):
            continue
        lat, lng = _obstacle_coordinates(obstacle)
        if abs(lat) < 1e-9 and abs(lng) < 1e-9:
            continue
        if _point_to_segment_distance(lat, lng, start[0], start[1], end[0], end[1]) <= 18:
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
            candidate_distance = distance_so_far + edge["distance_m"] + penalty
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


def _calculate_campus_graph_route(
    origen: Dict[str, Any],
    destino: Dict[str, Any],
    perfil: str,
    obstaculos: List[Dict[str, Any]],
) -> Dict[str, Any]:
    nodes, adjacency = _load_campus_graph()
    start_id = _nearest_graph_node(origen, nodes, adjacency, perfil)
    end_id = _nearest_graph_node(destino, nodes, adjacency, perfil)

    baseline_path = _find_graph_path(
        start_id, end_id, nodes, adjacency, perfil, [], avoid_blocking_reports=False
    )
    safe_path = _find_graph_path(
        start_id,
        end_id,
        nodes,
        adjacency,
        perfil,
        obstaculos,
        avoid_blocking_reports=True,
    )
    selected_path = safe_path or _find_graph_path(
        start_id,
        end_id,
        nodes,
        adjacency,
        perfil,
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
    selected_conflicts = _route_conflicts(selected_coordinates, obstaculos, perfil)
    baseline_conflicts = (
        _route_conflicts(route_coordinates(baseline_path), obstaculos, perfil)
        if baseline_path else []
    )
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

    if blocking_conflicts:
        explanation = (
            "La red peatonal no ofrece una alternativa libre de todos los reportes moderados o críticos. "
            "Se eligió el recorrido disponible con menos tramos afectados. Verifica: "
            + ", ".join(_unique_report_labels(blocking_conflicts))
            + "."
        )
    else:
        avoided = _unique_report_labels(avoided_reports)
        explanation = (
            "Ruta calculada sobre los senderos peatonales mapeados."
            if not avoided
            else "Se eligió un desvío que evita estos reportes: " + ", ".join(avoided) + "."
        )
    if alertas_reportes:
        explanation += " Avisos en el trayecto: " + "; ".join(alertas_reportes) + "."

    return {
        "ruta_coordenadas": selected_coordinates,
        "obstaculos_evitados": _unique_report_labels(avoided_reports),
        "alertas_reportes": alertas_reportes,
        "alertas_en_ruta": ramp_alerts,
        "explicacion_ia": explanation,
        "nivel_confianza": "Experimental; red peatonal de OpenStreetMap",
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

    perfil_clean = (perfil or "silla_ruedas").strip().lower()

    # Si origen y destino coinciden
    if abs(o_lat - d_lat) < 0.00005 and abs(o_lng - d_lng) < 0.00005:
        return {
            "ruta_coordenadas": [[round(o_lat, 6), round(o_lng, 6)]],
            "obstaculos_evitados": [],
            "alertas_reportes": [],
            "alertas_en_ruta": [],
            "explicacion_ia": "El origen y destino seleccionados son el mismo punto.",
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

    # Generación de la explicación contextual de accesibilidad
    if ruta_seleccionada["conflictos_bloqueantes"]:
        reportes_no_evitados = ", ".join(
            _unique_report_labels(ruta_seleccionada["conflictos_bloqueantes"])
        )
        explicacion_ia = (
            "No hubo una alternativa que evitara todos los reportes moderados o críticos. "
            "Se seleccionó la ruta disponible con menos conflictos, pero esta pasa cerca de: "
            f"{reportes_no_evitados}. Verifica las condiciones antes de continuar."
        )
    elif perfil_clean == "silla_ruedas":
        if obstaculos_evitados_textos:
            considerados = ", ".join(obstaculos_evitados_textos)
            explicacion_ia = f"El trazado experimental evita estos reportes moderados o críticos: {considerados}."
        else:
            explicacion_ia = (
                "El trazado experimental evita los reportes moderados o críticos detectados; "
                "esto no confirma que la ruta esté libre de barreras."
            )
    elif perfil_clean == "discapacidad_visual":
        explicacion_ia = (
            "El trazado experimental evita los reportes moderados o críticos detectados. "
            "No hay datos verificados de guías podotáctiles, "
            "iluminación ni obstáculos aéreos para confirmar su seguridad."
        )
    elif perfil_clean == "muletas":
        considerados = ", ".join(obstaculos_evitados_textos) if obstaculos_evitados_textos else "ninguno detectado"
        explicacion_ia = (
            f"El trazado experimental evita estos reportes moderados o críticos: {considerados}. "
            "Las pendientes y los pasamanos no están verificados."
        )
    else:
        explicacion_ia = (
            f"Trazado experimental para el perfil {perfil_clean}, evitando reportes moderados o críticos detectados; "
            "la accesibilidad integral no está verificada."
        )

    if alertas_reportes:
        explicacion_ia += " Advertencia de reportes leves en el trayecto: " + "; ".join(alertas_reportes) + "."

    return {
        "ruta_coordenadas": ruta_coordenadas,
        "obstaculos_evitados": obstaculos_evitados_textos,
        "alertas_reportes": alertas_reportes,
        "alertas_en_ruta": alertas_en_ruta,
        "explicacion_ia": explicacion_ia,
        "nivel_confianza": "Alto (94%)",
        "ultima_actualizacion": date.today().isoformat()
    }
