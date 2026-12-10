import unittest

from app.data.storage import (
    get_all_lugares,
    get_all_obstaculos,
    get_escaleras_base,
    get_obstaculos_para_ruta,
)
from app.routes.rutas import (
    SolicitudAsistenteVoz,
    SolicitudRuta,
    asistir_voz_en_ruta,
    calcular_ruta,
)
from app.services.routing_ai import (
    _is_inside_uleam_campus,
    calcular_ruta_accesible,
    evaluar_progreso_y_corregir_voz,
)


class StairZonePromotionTests(unittest.TestCase):
    def test_base_esc_6_present_and_promoted_from_reports(self):
        escaleras = get_escaleras_base()
        ids = {esc["id"] for esc in escaleras}
        self.assertIn("base_esc_6", ids)

        esc_6 = next(esc for esc in escaleras if esc["id"] == "base_esc_6")
        self.assertAlmostEqual(esc_6["lat"], -0.95366, places=5)
        self.assertAlmostEqual(esc_6["lng"], -80.74576, places=5)
        self.assertEqual(esc_6["tipo"], "escalera_sin_rampa")
        self.assertTrue(esc_6["es_base"])

        obstaculos = get_all_obstaculos()
        self.assertFalse(any(obs.get("id") == "obs_1" for obs in obstaculos))

        ruta_obstaculos = get_obstaculos_para_ruta(min_confianza=90)
        self.assertTrue(any(obs.get("id") == "base_esc_6" for obs in ruta_obstaculos))

    def test_puerta_1_updated_to_real_location(self):
        lugares = get_all_lugares()
        puerta_1 = next(l for l in lugares if l["id"] == "puerta_1")
        self.assertAlmostEqual(puerta_1["lat"], -0.95455, places=5)
        self.assertAlmostEqual(puerta_1["lng"], -80.74606, places=5)
        rampa_p1 = next(l for l in lugares if l["id"] == "rampa_puerta_1")
        self.assertEqual(rampa_p1["tipo"], "rampa")
        self.assertAlmostEqual(rampa_p1["lat"], -0.95436, places=5)
        self.assertAlmostEqual(rampa_p1["lng"], -80.74575, places=5)

    def test_puerta_1_routes_use_ramp_bidirectionally(self):
        lugares = {l["id"]: l for l in get_all_lugares()}
        obstaculos = get_obstaculos_para_ruta(min_confianza=90)
        ramp_pt = (-0.95436, -80.74575)

        for dest_id in ("fac_informatica", "biblioteca_economia", "puerta_4", "uleam_centro"):
            for origen, destino in (
                (lugares["puerta_1"], lugares[dest_id]),
                (lugares[dest_id], lugares["puerta_1"]),
            ):
                res = calcular_ruta_accesible(origen, destino, "silla_ruedas", obstaculos)
                coords = res["ruta_coordenadas"]
                self.assertTrue(
                    any(abs(c[0] - ramp_pt[0]) < 1e-5 and abs(c[1] - ramp_pt[1]) < 1e-5 for c in coords),
                    f"La ruta {origen['id']} -> {destino['id']} no pasó por la rampa de Puerta 1",
                )
                self.assertTrue(
                    any("rampa" in paso.lower() for paso in res["pasos"]),
                    f"Los pasos de {origen['id']} -> {destino['id']} no mencionan la rampa",
                )


class VoiceGuidanceTests(unittest.TestCase):
    def test_calcular_ruta_returns_guia_voz_waypoints(self):
        data = calcular_ruta(
            SolicitudRuta(
                origen_id="puerta_1",
                destino_id="fac_informatica",
                perfil_movilidad="silla_ruedas",
            )
        )
        self.assertTrue(data.exito)
        self.assertNotIn("experimental", data.explicacionIA.lower())
        self.assertNotIn("no representa una ruta", data.explicacionIA.lower())
        self.assertGreaterEqual(len(data.guiaVoz), 2)
        self.assertEqual(data.guiaVoz[0].tipo, "inicio")
        self.assertEqual(data.guiaVoz[-1].tipo, "llegada")
        self.assertTrue(data.guiaVoz[0].textoAudioBase)

    def test_all_campus_routes_stay_strictly_inside_uleam(self):
        lugares = get_all_lugares()
        obstaculos = get_obstaculos_para_ruta(min_confianza=90)
        for origen in lugares:
            for destino in lugares:
                if origen["id"] == destino["id"]:
                    continue
                resultado = calcular_ruta_accesible(
                    origen, destino, "silla_ruedas", obstaculos
                )
                coords = resultado["ruta_coordenadas"]
                self.assertGreaterEqual(len(coords), 2)
                for lat, lng in coords:
                    self.assertTrue(
                        _is_inside_uleam_campus(lat, lng),
                        f"Ruta {origen['id']} -> {destino['id']} salió del campus en ({lat}, {lng})",
                    )

    def test_asistente_voz_detects_on_route_deviation_and_arrival(self):
        ruta_res = calcular_ruta(
            SolicitudRuta(
                origen_id="puerta_1",
                destino_id="fac_informatica",
                perfil_movilidad="silla_ruedas",
            )
        )
        coords = ruta_res.coordenadasRuta

        # 1. En ruta (primer punto)
        en_ruta_data = asistir_voz_en_ruta(
            SolicitudAsistenteVoz(
                posicionActual=coords[min(1, len(coords) - 1)],
                destino_id="fac_informatica",
                perfil_movilidad="silla_ruedas",
                coordenadasRuta=coords,
                ultimoCheckpoint=0,
            )
        )
        self.assertIn(en_ruta_data.estado, {"en_ruta", "proximo_giro", "alerta_barrera"})

        # 2. Desviado (punto claramente alejado del trazado) -> debe corregir o recalcular
        mid = coords[len(coords) // 2]
        desv_data = asistir_voz_en_ruta(
            SolicitudAsistenteVoz(
                posicionActual=[mid[0] + 0.0005, mid[1] + 0.0008],
                destino_id="fac_informatica",
                perfil_movilidad="silla_ruedas",
                coordenadasRuta=coords,
                ultimoCheckpoint=0,
            )
        )
        self.assertIn(desv_data.estado, {"desviado", "recalculado"})
        self.assertEqual(desv_data.tonoAudio, "alerta")
        self.assertGreater(desv_data.distanciaAlTrazadoM, 18.0)
        self.assertIn("desvi", desv_data.correccionIA.lower())

        # 3. Llegada al destino
        llegada_data = asistir_voz_en_ruta(
            SolicitudAsistenteVoz(
                posicionActual=coords[-1],
                destino_id="fac_informatica",
                perfil_movilidad="silla_ruedas",
                coordenadasRuta=coords,
                ultimoCheckpoint=1,
            )
        )
        self.assertEqual(llegada_data.estado, "llegada")
        self.assertEqual(llegada_data.tonoAudio, "exito")

    def test_evaluar_progreso_warns_near_stair_zone(self):
        coords = [[-0.95370, -80.74580], [-0.95360, -80.74570]]
        obstaculos = get_obstaculos_para_ruta(min_confianza=90)
        evaluacion = evaluar_progreso_y_corregir_voz(
            posicion_actual=[-0.95367, -80.74577],
            coordenadas_ruta=coords,
            destino={"nombre": "Destino prueba", "lat": -0.95300, "lng": -80.74500},
            perfil="silla_ruedas",
            obstaculos=obstaculos,
        )
        self.assertEqual(evaluacion["estado"], "alerta_barrera")
        self.assertIsNotNone(evaluacion["barrera_cercana"])
        self.assertIn("Escaleras base ULEAM #6", evaluacion["barrera_cercana"])


if __name__ == "__main__":
    unittest.main()
