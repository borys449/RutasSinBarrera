import unittest
from unittest.mock import patch

from app.services.routing_ai import CampusGraphUnavailable, calcular_ruta_accesible


class RoutingReportSeverityTests(unittest.TestCase):
    def setUp(self):
        self.origen = {"lat": -0.95, "lng": -80.75}
        self.destino = {"lat": -0.95, "lng": -80.74}
        self.ruta_directa = {
            "geometry": {
                "coordinates": [[-80.75, -0.95], [-80.74, -0.95]]
            },
            "distance": 100,
        }
        self.ruta_alternativa = {
            "geometry": {
                "coordinates": [[-80.75, -0.9497], [-80.74, -0.9497]]
            },
            "distance": 120,
        }

    def test_avoids_moderate_report_and_warns_for_mild_report(self):
        reports = [
            {
                "id": "moderate",
                "tipo": "otro",
                "severidad": "medio",
                "confianza": 75,
                "lat": -0.95,
                "lng": -80.745,
                "titulo": "Obra en el paso",
            },
            {
                "id": "mild",
                "tipo": "otro",
                "severidad": "leve",
                "lat": -0.9497,
                "lng": -80.745,
                "titulo": "Acera irregular",
            },
        ]

        with patch(
            "app.services.routing_ai._load_campus_graph",
            side_effect=CampusGraphUnavailable("test fallback"),
        ), patch(
            "app.services.routing_ai._fetch_pedestrian_route",
            return_value=[self.ruta_directa, self.ruta_alternativa],
        ):
            result = calcular_ruta_accesible(
                self.origen, self.destino, "silla_ruedas", reports
            )

        self.assertEqual(result["ruta_coordenadas"][0][0], -0.9497)
        self.assertEqual(result["obstaculos_evitados"], ["Obra en el paso"])
        self.assertEqual(result["alertas_reportes"], ["Leve: Acera irregular"])

    def test_returns_best_available_route_with_warning_if_report_cannot_be_avoided(self):
        reports = [{
            "tipo": "otro",
            "severidad": "severo",
            "lat": -0.95,
            "lng": -80.745,
            "titulo": "Cierre crítico",
        }]

        with patch(
            "app.services.routing_ai._load_campus_graph",
            side_effect=CampusGraphUnavailable("test fallback"),
        ), patch(
            "app.services.routing_ai._fetch_pedestrian_route",
            return_value=[self.ruta_directa],
        ):
            result = calcular_ruta_accesible(
                self.origen, self.destino, "silla_ruedas", reports
            )

        self.assertEqual(len(result["ruta_coordenadas"]), 2)
        self.assertEqual(result["alertas_reportes"], ["Crítico: Cierre crítico"])
        self.assertIn("ruta disponible con menos conflictos", result["explicacion_ia"])

    def test_requests_detour_and_uses_it_when_the_initial_route_crosses_report(self):
        def route_with_detour(_o_lat, _o_lng, _d_lat, _d_lng, waypoints=None, **_kwargs):
            return [self.ruta_alternativa if waypoints else self.ruta_directa]

        reports = [{
            "tipo": "otro",
            "severidad": "critico",
            "lat": -0.95,
            "lng": -80.745,
            "titulo": "Cierre crítico",
        }]

        with patch(
            "app.services.routing_ai._load_campus_graph",
            side_effect=CampusGraphUnavailable("test fallback"),
        ), patch(
            "app.services.routing_ai._fetch_pedestrian_route",
            side_effect=route_with_detour,
        ) as fetch_routes:
            result = calcular_ruta_accesible(
                self.origen, self.destino, "silla_ruedas", reports
            )

        self.assertEqual(result["ruta_coordenadas"][0][0], -0.9497)
        self.assertEqual(result["alertas_reportes"], [])
        self.assertGreater(fetch_routes.call_count, 1)

    @patch("app.services.routing_ai._load_campus_graph")
    def test_local_graph_reroutes_around_blocking_report(self, load_graph):
        start = (-0.95, -80.75)
        blocked_node = (-0.95, -80.745)
        detour_node = (-0.9497, -80.745)
        end = (-0.95, -80.74)
        nodes = {"start": start, "blocked": blocked_node, "detour": detour_node, "end": end}

        def edge(edge_id, first, second):
            return {
                "id": edge_id,
                "highway": "footway",
                "tags": {"highway": "footway"},
                "distance_m": 100,
            }

        start_blocked = edge("start-blocked", "start", "blocked")
        blocked_end = edge("blocked-end", "blocked", "end")
        start_detour = edge("start-detour", "start", "detour")
        detour_end = edge("detour-end", "detour", "end")
        load_graph.return_value = (
            nodes,
            {
                "start": [("blocked", start_blocked), ("detour", start_detour)],
                "blocked": [("start", start_blocked), ("end", blocked_end)],
                "detour": [("start", start_detour), ("end", detour_end)],
                "end": [("blocked", blocked_end), ("detour", detour_end)],
            },
        )
        report = {
            "id": "blocked",
            "tipo": "otro",
            "severidad": "critico",
            "lat": blocked_node[0],
            "lng": blocked_node[1],
            "titulo": "Cierre crítico",
        }

        result = calcular_ruta_accesible(
            {"lat": start[0], "lng": start[1]},
            {"lat": end[0], "lng": end[1]},
            "silla_ruedas",
            [report],
        )

        self.assertIn([round(detour_node[0], 6), round(detour_node[1], 6)], result["ruta_coordenadas"])
        self.assertEqual(result["obstaculos_evitados"], ["Cierre crítico"])
        self.assertEqual(result["alertas_reportes"], [])

    @patch("app.services.routing_ai._load_campus_graph")
    def test_local_graph_returns_least_conflict_route_when_no_detour_exists(self, load_graph):
        start = (-0.95, -80.75)
        middle = (-0.95, -80.745)
        end = (-0.95, -80.74)
        edge_a = {
            "id": "start-middle",
            "highway": "footway",
            "tags": {"highway": "footway"},
            "distance_m": 100,
        }
        edge_b = {
            "id": "middle-end",
            "highway": "footway",
            "tags": {"highway": "footway"},
            "distance_m": 100,
        }
        load_graph.return_value = (
            {"start": start, "middle": middle, "end": end},
            {
                "start": [("middle", edge_a)],
                "middle": [("start", edge_a), ("end", edge_b)],
                "end": [("middle", edge_b)],
            },
        )
        report = {
            "tipo": "otro",
            "severidad": "medio",
            "lat": middle[0],
            "lng": middle[1],
            "titulo": "Paso cerrado",
        }

        result = calcular_ruta_accesible(
            {"lat": start[0], "lng": start[1]},
            {"lat": end[0], "lng": end[1]},
            "silla_ruedas",
            [report],
        )

        self.assertEqual(len(result["ruta_coordenadas"]), 3)
        self.assertEqual(result["alertas_reportes"], ["Moderado: Paso cerrado"])

    def test_campus_graph_detours_around_report_on_baseline_route(self):
        origen = {"lat": -0.9549122, "lng": -80.7460422}
        destino = {"lat": -0.952382, "lng": -80.7447735}
        baseline = calcular_ruta_accesible(origen, destino, "silla_ruedas", [])
        route = baseline["ruta_coordenadas"]
        start, end = route[len(route) // 2 - 1 : len(route) // 2 + 1]
        report = {
            "id": "campus-detour-check",
            "tipo": "obras_bloqueo",
            "severidad": "severo",
            "lat": (start[0] + end[0]) / 2,
            "lng": (start[1] + end[1]) / 2,
            "titulo": "Reporte de prueba",
        }

        result = calcular_ruta_accesible(origen, destino, "silla_ruedas", [report])

        self.assertNotEqual(result["ruta_coordenadas"], route)
        self.assertEqual(result["obstaculos_evitados"], ["Reporte de prueba"])
        self.assertEqual(result["alertas_reportes"], [])


if __name__ == "__main__":
    unittest.main()
