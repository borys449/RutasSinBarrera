import math
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict, List, Optional, Any
from app.data.storage import get_all_lugares, get_obstaculos_para_ruta
from app.services.routing_ai import (
    calcular_ruta_accesible,
    evaluar_progreso_y_corregir_voz,
)

router = APIRouter(prefix="/api/rutas", tags=["Rutas"])


class PuntoCoordenada(BaseModel):
    id: Optional[str] = None
    lat: float
    lng: float
    nombre: Optional[str] = None


class SolicitudRuta(BaseModel):
    origen_id: Optional[str] = None
    destino_id: Optional[str] = None
    perfil_movilidad: Optional[str] = None
    origen: Optional[PuntoCoordenada] = None
    destino: Optional[PuntoCoordenada] = None
    perfil: Optional[str] = None


class PuntoGuiaVoz(BaseModel):
    indice: int
    tipo: str
    coordenadas: List[float]
    distanciaDesdeInicioM: float
    distanciaTramoM: float
    rumboGrados: float
    textoAudioBase: str


class RespuestaRutaFrontend(BaseModel):
    exito: bool
    origen: str
    destino: str
    perfil: str
    coordenadasRuta: List[List[float]]
    explicacionIA: str
    distancia: str
    tiempoEstimado: str
    barrerasEvitadas: int
    alertasReportes: List[str]
    pasos: List[str]
    guiaVoz: List[PuntoGuiaVoz] = []


class SolicitudAsistenteVoz(BaseModel):
    posicionActual: List[float]
    destino_id: Optional[str] = None
    destino: Optional[PuntoCoordenada] = None
    perfil_movilidad: Optional[str] = None
    perfil: Optional[str] = None
    coordenadasRuta: List[List[float]] = []
    ultimoCheckpoint: int = 0
    rumboUsuario: Optional[float] = None


class RespuestaAsistenteVoz(BaseModel):
    exito: bool = True
    estado: str
    tonoAudio: str
    audioPregrabado: Optional[str] = None
    correccionIA: str
    distanciaAlTrazadoM: float
    distanciaRestanteM: float
    checkpointActual: int
    barreraCercana: Optional[str] = None
    rutaRecalculada: Optional[List[List[float]]] = None
    nuevosPasos: Optional[List[str]] = None
    nuevaGuiaVoz: Optional[List[PuntoGuiaVoz]] = None


@router.post("/calcular", response_model=RespuestaRutaFrontend)
def calcular_ruta(solicitud: SolicitudRuta):
    """
    Calcula una ruta peatonal accesible entre dos puntos en el campus ULEAM,
    considerando el perfil del usuario y los obstáculos reportados.
    """
    lugares = get_all_lugares()
    origen = _resolver_punto(solicitud.origen_id, solicitud.origen, lugares, "origen")
    destino = _resolver_punto(solicitud.destino_id, solicitud.destino, lugares, "destino")

    perfil = (solicitud.perfil_movilidad or solicitud.perfil or "silla_ruedas").strip().lower()
    perfiles_motor = {
        "silla_ruedas": "silla_ruedas",
        "baja_vision": "baja_vision",
        "discapacidad_visual": "baja_vision",
        "baston_andador": "baston_andador",
        "adulto_mayor": "adulto_mayor",
        "muletas": "baston_andador",
        "estandar": "estandar",
    }
    if perfil not in perfiles_motor:
        raise HTTPException(
            status_code=400,
            detail=f"Perfil no válido: {perfil}"
        )

    perfil_canonico = perfiles_motor[perfil]
    obstaculos = get_obstaculos_para_ruta(min_confianza=90)
    try:
        resultado = calcular_ruta_accesible(
            origen=origen,
            destino=destino,
            perfil=perfil_canonico,
            obstaculos=obstaculos,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    coordenadas = resultado["ruta_coordenadas"]
    distancia_m = sum(
        _distancia_metros(inicio, fin)
        for inicio, fin in zip(coordenadas, coordenadas[1:])
    )
    velocidad_m_min = float(resultado.get("velocidad_m_min", 60.0))
    minutos = max(1, math.ceil(distancia_m / velocidad_m_min))
    nombre_origen = origen.get("nombre") or origen.get("id") or "Origen"
    nombre_destino = destino.get("nombre") or destino.get("id") or "Destino"
    pasos = resultado.get("pasos") or [
        f"Inicio: {nombre_origen}.",
        "Sigue el trazado recomendado en el mapa y verifica las condiciones del camino en sitio.",
        f"Destino: {nombre_destino}.",
    ]

    return RespuestaRutaFrontend(
        exito=True,
        origen=nombre_origen,
        destino=nombre_destino,
        perfil=perfil,
        coordenadasRuta=coordenadas,
        explicacionIA=resultado["explicacion_ia"],
        distancia=f"{round(distancia_m)} m",
        tiempoEstimado=f"{minutos} min aprox.",
        barrerasEvitadas=len(resultado["obstaculos_evitados"]),
        alertasReportes=resultado["alertas_reportes"],
        pasos=pasos,
        guiaVoz=resultado.get("guia_voz", []),
    )


@router.post("/asistente-voz", response_model=RespuestaAsistenteVoz)
def asistir_voz_en_ruta(solicitud: SolicitudAsistenteVoz):
    """
    Asistente de voz guiado por IA en tiempo real:
    Combina el guion de audio base del trazado con correcciones dinámicas
    según la ubicación actual del caminante y las escaleras/barreras cercanas.
    """
    if len(solicitud.posicionActual) < 2:
        raise HTTPException(status_code=422, detail="Se requiere posicionActual [lat, lng].")

    lugares = get_all_lugares()
    if solicitud.destino_id or solicitud.destino:
        destino = _resolver_punto(solicitud.destino_id, solicitud.destino, lugares, "destino")
    elif solicitud.coordenadasRuta:
        ultimo = solicitud.coordenadasRuta[-1]
        destino = {"nombre": "tu destino", "lat": ultimo[0], "lng": ultimo[1]}
    else:
        raise HTTPException(status_code=422, detail="Se requiere un destino o coordenadasRuta.")

    perfil = (solicitud.perfil_movilidad or solicitud.perfil or "silla_ruedas").strip().lower()
    perfiles_motor = {
        "silla_ruedas": "silla_ruedas",
        "baja_vision": "baja_vision",
        "discapacidad_visual": "baja_vision",
        "baston_andador": "baston_andador",
        "adulto_mayor": "adulto_mayor",
        "muletas": "baston_andador",
        "estandar": "estandar",
    }
    perfil_canonico = perfiles_motor.get(perfil, "silla_ruedas")
    obstaculos = get_obstaculos_para_ruta(min_confianza=90)

    evaluacion = evaluar_progreso_y_corregir_voz(
        posicion_actual=solicitud.posicionActual,
        coordenadas_ruta=solicitud.coordenadasRuta,
        destino=destino,
        perfil=perfil_canonico,
        obstaculos=obstaculos,
        ultimo_checkpoint=solicitud.ultimoCheckpoint,
        rumbo_usuario=solicitud.rumboUsuario,
    )

    return RespuestaAsistenteVoz(
        exito=True,
        estado=evaluacion["estado"],
        tonoAudio=evaluacion["tono_audio"],
        audioPregrabado=evaluacion.get("audio_pregrabado"),
        correccionIA=evaluacion["correccion_ia"],
        distanciaAlTrazadoM=evaluacion["distancia_al_trazado_m"],
        distanciaRestanteM=evaluacion["distancia_restante_m"],
        checkpointActual=evaluacion["checkpoint_actual"],
        barreraCercana=evaluacion.get("barrera_cercana"),
        rutaRecalculada=evaluacion.get("ruta_recalculada"),
        nuevosPasos=evaluacion.get("nuevos_pasos"),
        nuevaGuiaVoz=evaluacion.get("nueva_guia_voz"),
    )


def _resolver_punto(
    lugar_id: Optional[str],
    punto: Optional[PuntoCoordenada],
    lugares: List[Dict[str, Any]],
    nombre_campo: str
) -> Dict[str, Any]:
    if lugar_id:
        lugar = next((item for item in lugares if item.get("id") == lugar_id), None)
        if lugar is None:
            raise HTTPException(status_code=404, detail=f"No se encontró el {nombre_campo} '{lugar_id}'")
        return {
            "id": lugar["id"],
            "nombre": lugar.get("nombre"),
            "lat": lugar["lat"],
            "lng": lugar["lng"]
        }

    if punto is None:
        raise HTTPException(status_code=422, detail=f"Se requiere el ID o las coordenadas del {nombre_campo}")
    return punto.model_dump()


def _distancia_metros(punto_a: List[float], punto_b: List[float]) -> float:
    radio_tierra_m = 6_371_000
    lat1, lng1 = map(math.radians, punto_a)
    lat2, lng2 = map(math.radians, punto_b)
    delta_lat = lat2 - lat1
    delta_lng = lng2 - lng1
    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lng / 2) ** 2
    )
    return radio_tierra_m * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
