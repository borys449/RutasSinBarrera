import json
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import threading
from datetime import date

MOCK_FILE_PATH = Path(__file__).resolve().parent / "campus_mock.json"
_lock = threading.Lock()

# Puntos base permanentes de escaleras detectadas en el campus ULEAM
BASE_STAIRS_ULEAM: List[Dict[str, Any]] = [
    {
        "id": "base_esc_1",
        "titulo": "Escaleras base ULEAM #1",
        "tipo": "escalera_sin_rampa",
        "severidad": "critico",
        "descripcion": "escalera",
        "mensaje": "Escaleras base ULEAM #1: escalera",
        "lat": -0.95344,
        "lng": -80.74664,
        "coordenadas": [-0.95344, -80.74664],
        "confianza": 100,
        "nivel_confianza": "Verificado (100%)",
        "es_base": True,
        "ultima_actualizacion": "2026-12-10",
        "creador_nombre": "Dataset base ULEAM",
    },
    {
        "id": "base_esc_2",
        "titulo": "Escaleras base ULEAM #2",
        "tipo": "escalera_sin_rampa",
        "severidad": "critico",
        "descripcion": "escaleras",
        "mensaje": "Escaleras base ULEAM #2: escaleras",
        "lat": -0.95389,
        "lng": -80.74567,
        "coordenadas": [-0.95389, -80.74567],
        "confianza": 100,
        "nivel_confianza": "Verificado (100%)",
        "es_base": True,
        "ultima_actualizacion": "2026-12-10",
        "creador_nombre": "Dataset base ULEAM",
    },
    {
        "id": "base_esc_3",
        "titulo": "Escaleras base ULEAM #3",
        "tipo": "escalera_sin_rampa",
        "severidad": "critico",
        "descripcion": "escalera esacsac",
        "mensaje": "Escaleras base ULEAM #3: escalera esacsac",
        "lat": -0.95217,
        "lng": -80.74618,
        "coordenadas": [-0.95217, -80.74618],
        "confianza": 100,
        "nivel_confianza": "Verificado (100%)",
        "es_base": True,
        "ultima_actualizacion": "2026-12-10",
        "creador_nombre": "Dataset base ULEAM",
    },
    {
        "id": "base_esc_4",
        "titulo": "Escaleras base ULEAM #4",
        "tipo": "escalera_sin_rampa",
        "severidad": "critico",
        "descripcion": "escaleras en e",
        "mensaje": "Escaleras base ULEAM #4: escaleras en e",
        "lat": -0.95256,
        "lng": -80.74461,
        "coordenadas": [-0.95256, -80.74461],
        "confianza": 100,
        "nivel_confianza": "Verificado (100%)",
        "es_base": True,
        "ultima_actualizacion": "2026-12-10",
        "creador_nombre": "Dataset base ULEAM",
    },
    {
        "id": "base_esc_5",
        "titulo": "Escaleras base ULEAM #5",
        "tipo": "escalera_sin_rampa",
        "severidad": "critico",
        "descripcion": "escaleras",
        "mensaje": "Escaleras base ULEAM #5: escaleras",
        "lat": -0.95287,
        "lng": -80.74412,
        "coordenadas": [-0.95287, -80.74412],
        "confianza": 100,
        "nivel_confianza": "Verificado (100%)",
        "es_base": True,
        "ultima_actualizacion": "2026-12-10",
        "creador_nombre": "Dataset base ULEAM",
    },
    {
        "id": "base_esc_6",
        "titulo": "Escaleras base ULEAM #6",
        "tipo": "escalera_sin_rampa",
        "severidad": "critico",
        "descripcion": "escaleras",
        "mensaje": "Escaleras base ULEAM #6: escaleras",
        "lat": -0.95366,
        "lng": -80.74576,
        "coordenadas": [-0.95366, -80.74576],
        "confianza": 100,
        "nivel_confianza": "Verificado (100%)",
        "es_base": True,
        "ultima_actualizacion": "2026-12-10",
        "creador_nombre": "Dataset base ULEAM",
    },
]


def load_raw_data() -> Dict[str, Any]:
    with _lock:
        return _load_raw_data_unlocked()


def save_raw_data(data: Dict[str, Any]) -> None:
    with _lock:
        _save_raw_data_unlocked(data)


def _load_raw_data_unlocked() -> Dict[str, Any]:
    if not MOCK_FILE_PATH.exists():
        return {"lugares": [], "obstaculos": []}
    with open(MOCK_FILE_PATH, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {"lugares": [], "obstaculos": []}


def _save_raw_data_unlocked(data: Dict[str, Any]) -> None:
    with open(MOCK_FILE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_all_lugares(tipo: Optional[str] = None) -> List[Dict[str, Any]]:
    data = load_raw_data()
    lugares = data.get("lugares", [])
    if tipo:
        tipo_normalizado = tipo.strip().lower()
        return [l for l in lugares if l.get("tipo", "").lower() == tipo_normalizado]
    return lugares


def get_all_obstaculos() -> List[Dict[str, Any]]:
    data = load_raw_data()
    return data.get("obstaculos", [])


def get_escaleras_base() -> List[Dict[str, Any]]:
    """Devuelve los puntos base permanentes de escaleras del campus ULEAM."""
    data = load_raw_data()
    escaleras = data.get("escaleras_base")
    if isinstance(escaleras, list) and escaleras:
        return escaleras
    return [dict(item) for item in BASE_STAIRS_ULEAM]


def _extraer_confianza(obstaculo: Dict[str, Any]) -> int:
    conf = obstaculo.get("confianza")
    if conf is not None:
        return int(conf)
    digits = "".join(char for char in str(obstaculo.get("nivel_confianza", "")) if char.isdigit())
    return int(digits) if digits else 0


def get_obstaculos_para_ruta(min_confianza: int = 90) -> List[Dict[str, Any]]:
    """Combina escaleras base permanentes con reportes comunitarios validados."""
    base = get_escaleras_base()
    dinamicos = [
        obs for obs in get_all_obstaculos()
        if _extraer_confianza(obs) >= min_confianza
    ]
    return base + dinamicos


def save_new_obstaculo(obstaculo: Dict[str, Any]) -> Dict[str, Any]:
    with _lock:
        data = _load_raw_data_unlocked()
        obstaculos = data.get("obstaculos", [])

        if not obstaculo.get("id"):
            ids_existentes = {item.get("id") for item in obstaculos}
            siguiente_num = 1
            while f"obs_{siguiente_num}" in ids_existentes:
                siguiente_num += 1
            obstaculo["id"] = f"obs_{siguiente_num}"

        severidad_inicial = obstaculo.get("severidad", "moderado").lower()
        if severidad_inicial not in ["leve", "moderado", "critico"]:
            severidad_inicial = "moderado"
        obstaculo["severidad"] = severidad_inicial

        votos_afectacion = obstaculo.get("votos_afectacion")
        if not votos_afectacion or not isinstance(votos_afectacion, dict):
            votos_afectacion = {"leve": 0, "moderado": 0, "critico": 0}
            votos_afectacion[severidad_inicial] = 1
        obstaculo["votos_afectacion"] = votos_afectacion

        obstaculo["votos_positivos"] = int(obstaculo.get("votos_positivos", 1))
        obstaculo["votos_negativos"] = int(obstaculo.get("votos_negativos", 0))
        obstaculo["confirmaciones"] = obstaculo["votos_positivos"]

        confianza = obstaculo.get("confianza")
        if confianza is None:
            digits = "".join(char for char in str(obstaculo.get("nivel_confianza", "")) if char.isdigit())
            confianza = int(digits) if digits else 75
        obstaculo["confianza"] = int(confianza)
        obstaculo["nivel_confianza"] = f"{obstaculo['confianza']}%"

        obstaculos.append(obstaculo)
        data["obstaculos"] = obstaculos
        _save_raw_data_unlocked(data)
        return obstaculo


def votar_veracidad_obstaculo(
    obstaculo_id: str, es_positivo: bool, user_id: Optional[int] = None
) -> Tuple[Optional[Dict[str, Any]], bool]:
    """
    Registra un voto positivo o negativo de veracidad sobre un obstáculo.
    - Voto positivo: incrementa confiabilidad (+5%, max 99%).
    - Voto negativo: decrementa confiabilidad (-10%).
    - Si la confiabilidad resultante es <= 30%, el reporte se elimina automáticamente.
    Retorna (obstaculo, fue_eliminado).
    """
    with _lock:
        data = _load_raw_data_unlocked()
        obstaculos = data.get("obstaculos", [])
        for index, obstaculo in enumerate(obstaculos):
            if obstaculo.get("id") != obstaculo_id:
                continue

            confianza = obstaculo.get("confianza")
            if confianza is None:
                digits = "".join(char for char in str(obstaculo.get("nivel_confianza", "")) if char.isdigit())
                confianza = int(digits) if digits else 75
            else:
                confianza = int(confianza)

            votos_pos = int(obstaculo.get("votos_positivos", obstaculo.get("confirmaciones", 1)))
            votos_neg = int(obstaculo.get("votos_negativos", 0))

            if es_positivo:
                votos_pos += 1
                confianza = min(99, confianza + 5)
            else:
                votos_neg += 1
                confianza = max(0, confianza - 10)

            # Si la confiabilidad llega al 30% o menos, se elimina automáticamente
            if confianza <= 30:
                del obstaculos[index]
                data["obstaculos"] = obstaculos
                _save_raw_data_unlocked(data)
                obstaculo["confianza"] = confianza
                obstaculo["nivel_confianza"] = f"{confianza}%"
                return obstaculo, True

            obstaculo["votos_positivos"] = votos_pos
            obstaculo["votos_negativos"] = votos_neg
            obstaculo["confirmaciones"] = votos_pos
            obstaculo["confianza"] = confianza
            obstaculo["nivel_confianza"] = f"{confianza}%"
            obstaculo["ultima_actualizacion"] = date.today().isoformat()
            obstaculo["fechaActualizacion"] = date.today().isoformat()

            # Asegurar estructura de votos_afectacion si no existía
            if "votos_afectacion" not in obstaculo or not isinstance(obstaculo["votos_afectacion"], dict):
                sev = obstaculo.get("severidad", "moderado").lower()
                obstaculo["votos_afectacion"] = {"leve": 0, "moderado": 0, "critico": 0}
                if sev in obstaculo["votos_afectacion"]:
                    obstaculo["votos_afectacion"][sev] = 1

            _save_raw_data_unlocked(data)
            return obstaculo, False

        return None, False


def votar_afectacion_obstaculo(
    obstaculo_id: str, nivel_afectacion: str, user_id: Optional[int] = None
) -> Optional[Dict[str, Any]]:
    """
    Registra el voto de un usuario para calificar el nivel de afectación (leve, moderado, critico).
    El nivel activo del reporte se actualiza por consenso/mayoría de votos.
    """
    nivel = nivel_afectacion.strip().lower()
    if nivel not in ["leve", "moderado", "critico"]:
        raise ValueError(f"Nivel de afectación inválido: {nivel_afectacion}")

    with _lock:
        data = _load_raw_data_unlocked()
        for obstaculo in data.get("obstaculos", []):
            if obstaculo.get("id") != obstaculo_id:
                continue

            votos_afectacion = obstaculo.get("votos_afectacion")
            if not isinstance(votos_afectacion, dict):
                votos_afectacion = {"leve": 0, "moderado": 0, "critico": 0}
                sev_actual = obstaculo.get("severidad", "moderado").lower()
                if sev_actual in votos_afectacion:
                    votos_afectacion[sev_actual] = 1

            votos_afectacion[nivel] = int(votos_afectacion.get(nivel, 0)) + 1

            # Calcular nivel ganador por mayoría de votos
            prioridad = {"critico": 3, "moderado": 2, "leve": 1}
            max_votos = max(votos_afectacion.values())
            candidatos = [k for k, v in votos_afectacion.items() if v == max_votos]

            if len(candidatos) == 1:
                nueva_severidad = candidatos[0]
            else:
                actual = obstaculo.get("severidad", "moderado").lower()
                if actual in candidatos:
                    nueva_severidad = actual
                else:
                    nueva_severidad = max(candidatos, key=lambda k: prioridad.get(k, 0))

            obstaculo["severidad"] = nueva_severidad
            obstaculo["votos_afectacion"] = votos_afectacion
            obstaculo["ultima_actualizacion"] = date.today().isoformat()
            obstaculo["fechaActualizacion"] = date.today().isoformat()

            _save_raw_data_unlocked(data)
            return obstaculo

        return None


def increment_obstaculo_confirmation(obstaculo_id: str) -> Optional[Dict[str, Any]]:
    obs, _ = votar_veracidad_obstaculo(obstaculo_id, es_positivo=True)
    return obs


def update_obstaculo(
    obstaculo_id: str, user_id: int, changes: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    with _lock:
        data = _load_raw_data_unlocked()
        for obstaculo in data.get("obstaculos", []):
            if obstaculo.get("id") != obstaculo_id:
                continue
            # Permitir edición si es el creador o si el reporte no tenía creador asignado
            creador = obstaculo.get("creador_id")
            if creador is not None and creador != user_id:
                return None

            if "severidad" in changes:
                sev = changes["severidad"].lower()
                if sev in ["leve", "moderado", "critico"]:
                    changes["severidad"] = sev
                    votos = obstaculo.get("votos_afectacion", {"leve": 0, "moderado": 0, "critico": 0})
                    votos[sev] = max(votos.get(sev, 0), 1)
                    changes["votos_afectacion"] = votos

            obstaculo.update(changes)
            _save_raw_data_unlocked(data)
            return obstaculo
        return None


def delete_obstaculo(obstaculo_id: str, user_id: int) -> bool:
    with _lock:
        data = _load_raw_data_unlocked()
        obstaculos = data.get("obstaculos", [])
        for index, obstaculo in enumerate(obstaculos):
            if obstaculo.get("id") != obstaculo_id:
                continue
            creador = obstaculo.get("creador_id")
            if creador is not None and creador != user_id:
                return False

            del obstaculos[index]
            data["obstaculos"] = obstaculos
            _save_raw_data_unlocked(data)
            return True
        return False
