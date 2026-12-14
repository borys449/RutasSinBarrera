/**
 * ==========================================================================
 * Rutas Sin Barrera - Capa de Servicio API (api.js)
 * Manejo de contratos REST, peticiones HTTP, estados de carga,
 * manejo de errores y contingencia offline / local mock.
 * ==========================================================================
 */

const ApiService = (function () {
  // Configuración base de la API del Backend (FastAPI / Flask)
  const API_CONFIG = {
    baseUrl: 'https://rutassinbarrera-api.onrender.com/api'
    timeoutMs: 3500,
    isOfflineMode: false
  };
  const AUTH_TOKEN_KEY = 'rsb_auth_token';
  const AUTH_USER_KEY = 'rsb_auth_user';

  function authHeaders() {
    const token = sessionStorage.getItem(AUTH_TOKEN_KEY);
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  function getCurrentUserId() {
    try {
      const user = JSON.parse(sessionStorage.getItem(AUTH_USER_KEY) || 'null');
      return user ? user.id : null;
    } catch (error) {
      return null;
    }
  }

  function getLocalReports() {
    const stored = localStorage.getItem('rsb_reportes_locales');
    if (stored === null) return null;
    try {
      const reports = JSON.parse(stored);
      return Array.isArray(reports) ? reports : null;
    } catch (error) {
      return null;
    }
  }

  function setLocalReports(reports) {
    localStorage.setItem('rsb_reportes_locales', JSON.stringify(reports));
  }

  function markReportOwnership(reports) {
    const userId = getCurrentUserId();
    return reports.map((report) => ({
      ...report,
      esPropietario: userId !== null && report.creador_id === userId
    }));
  }

  function extractErrorMessage(data, status) {
    if (!data) return `Error HTTP ${status}`;
    if (typeof data.detail === 'string' && data.detail.trim()) return data.detail;
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const first = data.detail[0];
      return first?.msg || `Error de validación (${status})`;
    }
    return `Error HTTP ${status}`;
  }

  async function authRequest(path, options = {}) {
    const response = await fetchWithTimeout(`${API_CONFIG.baseUrl}${path}`, {
      ...options,
      headers: {
        'Accept': 'application/json',
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...options.headers
      }
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(extractErrorMessage(data, response.status));
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function saveSession(session) {
    sessionStorage.setItem(AUTH_TOKEN_KEY, session.access_token);
    sessionStorage.setItem(AUTH_USER_KEY, JSON.stringify(session.usuario));
    API_CONFIG.isOfflineMode = false;
    return session.usuario;
  }

  async function registrarUsuario(userData) {
    const session = await authRequest('/auth/registro', {
      method: 'POST',
      body: JSON.stringify(userData)
    });
    return saveSession(session);
  }

  async function iniciarSesion(credentials) {
    const session = await authRequest('/auth/login', {
      method: 'POST',
      body: JSON.stringify(credentials)
    });
    return saveSession(session);
  }

  async function actualizarPerfilMovilidad(perfilMovilidad) {
    const user = await authRequest('/auth/me', {
      method: 'PATCH',
      headers: authHeaders(),
      body: JSON.stringify({ perfil_movilidad: perfilMovilidad })
    });
    sessionStorage.setItem(AUTH_USER_KEY, JSON.stringify(user));
    return user;
  }

  async function obtenerUsuarioActual() {
    if (!sessionStorage.getItem(AUTH_TOKEN_KEY)) return null;
    try {
      const user = await authRequest('/auth/me', { headers: authHeaders() });
      sessionStorage.setItem(AUTH_USER_KEY, JSON.stringify(user));
      API_CONFIG.isOfflineMode = false;
      return user;
    } catch (error) {
      if (error.status === 401) {
        sessionStorage.removeItem(AUTH_TOKEN_KEY);
        sessionStorage.removeItem(AUTH_USER_KEY);
        return null;
      }
      API_CONFIG.isOfflineMode = true;
      const cachedUser = sessionStorage.getItem(AUTH_USER_KEY);
      if (cachedUser) {
        try {
          return JSON.parse(cachedUser);
        } catch (parseError) {
          sessionStorage.removeItem(AUTH_USER_KEY);
        }
      }
      throw error;
    }
  }

  async function cerrarSesion() {
    const token = sessionStorage.getItem(AUTH_TOKEN_KEY);
    try {
      if (token) {
        await authRequest('/auth/logout', {
          method: 'POST',
          headers: authHeaders()
        });
      }
    } finally {
      sessionStorage.removeItem(AUTH_TOKEN_KEY);
      sessionStorage.removeItem(AUTH_USER_KEY);
    }
  }

  /**
   * Pines de referencia del campus. Las ubicaciones de Google Maps/OSM
   * son aproximadas y todavía requieren validación en campo.
   */
  const CAMPUS_MOCK_DATA = {
    lugares: [
      {
        id: "uleam_centro",
        nombre: "Campus Matriz ULEAM (punto de referencia)",
        categoria: "campus",
        descripcion: "Centro aproximado proporcionado por el usuario; no representa un edificio específico.",
        coordenadas: [-0.9527, -80.7452]
      },
      {
        id: "puerta_1",
        nombre: "Puerta 1 - Ingreso principal",
        categoria: "acceso",
        descripcion: "Ubicación verificada en el campus ULEAM.",
        coordenadas: [-0.95455, -80.74606]
      },
      {
        id: "puerta_2",
        nombre: "Puerta 2 ULEAM",
        categoria: "acceso",
        descripcion: "Pin de Google Maps; condiciones de acceso por verificar en sitio.",
        coordenadas: [-0.9530482, -80.7436759]
      },
      {
        id: "puerta_3",
        nombre: "Tercera puerta ULEAM",
        categoria: "acceso",
        descripcion: "Pin de Google Maps; condiciones de acceso por verificar en sitio.",
        coordenadas: [-0.9506268, -80.7461297]
      },
      {
        id: "puerta_4",
        nombre: "Puerta 4",
        categoria: "acceso",
        descripcion: "Pin de OpenStreetMap; confirmar que corresponda a una entrada habilitada y verificar condiciones en sitio.",
        coordenadas: [-0.9548909, -80.7441844]
      },
      {
        id: "fac_informatica",
        nombre: "Facultad de Ciencias Informáticas (FACCI)",
        categoria: "facultad",
        descripcion: "Pin de Google Maps; ubicación del edificio por verificar en sitio.",
        coordenadas: [-0.952382, -80.7447735]
      },
      {
        id: "fac_industrial",
        nombre: "Facultad de Ingeniería Industrial",
        categoria: "facultad",
        descripcion: "Pin de Google Maps; ubicación del edificio por verificar en sitio.",
        coordenadas: [-0.9512028, -80.7460773]
      },
      {
        id: "fac_educacion",
        nombre: "Facultad de Ciencias de la Educación",
        categoria: "facultad",
        descripcion: "Pin de Google Maps; ubicación del edificio por verificar en sitio.",
        coordenadas: [-0.9542543, -80.7461308]
      },
      {
        id: "fac_odontologia",
        nombre: "Facultad de Ciencias de la Salud - Odontología",
        categoria: "facultad",
        descripcion: "Pin de Google Maps; ubicación del edificio por verificar en sitio.",
        coordenadas: [-0.9529857, -80.7434419]
      },
      {
        id: "fac_derecho",
        nombre: "Facultad de Ciencias Sociales, Derecho y Bienestar",
        categoria: "facultad",
        descripcion: "Pin de Google Maps; ubicación del edificio por verificar en sitio.",
        coordenadas: [-0.9530813, -80.7462284]
      },
      {
        id: "fac_turismo",
        nombre: "Facultad de Turismo y Hotelería",
        categoria: "facultad",
        descripcion: "Pin de Google Maps; ubicación del edificio por verificar en sitio.",
        coordenadas: [-0.9537699, -80.7471212]
      },
      {
        id: "fac_medicina",
        nombre: "Facultad de Ciencias Médicas",
        categoria: "facultad",
        descripcion: "Pin de Google Maps; ubicación del edificio por verificar en sitio.",
        coordenadas: [-0.9517139, -80.7439939]
      },
      {
        id: "biblioteca_economia",
        nombre: "Biblioteca de la Facultad de Economía",
        categoria: "biblioteca",
        descripcion: "Pin de Google Maps; confirmar que sea la biblioteca buscada y verificar en sitio.",
        coordenadas: [-0.9540532, -80.74581]
      },
      {
        id: "biblioteca_trabajo_social",
        nombre: "Biblioteca de Trabajo Social",
        categoria: "biblioteca",
        descripcion: "Pin de Google Maps; confirmar que sea la biblioteca buscada y verificar en sitio.",
        coordenadas: [-0.950773, -80.7454928]
      },
      {
        id: "biblioteca_derecho",
        nombre: "Biblioteca de Derecho",
        categoria: "biblioteca",
        descripcion: "Pin de Google Maps; confirmar que sea la biblioteca buscada y verificar en sitio.",
        coordenadas: [-0.9531017, -80.7460541]
      },
      {
        id: "biblioteca_ingenieria",
        nombre: "Biblioteca de Ingeniería",
        categoria: "biblioteca",
        descripcion: "Pin de Google Maps; confirmar que sea la biblioteca buscada y verificar en sitio.",
        coordenadas: [-0.9518982, -80.7463366]
      },
      {
        id: "biblioteca_arquitectura",
        nombre: "Biblioteca de Arquitectura",
        categoria: "biblioteca",
        descripcion: "Pin de Google Maps; confirmar que sea la biblioteca buscada y verificar en sitio.",
        coordenadas: [-0.952776, -80.7462534]
      },
      {
        id: "rampa_puerta_1",
        nombre: "Rampa de acceso Puerta 1",
        categoria: "rampa",
        descripcion: "Rampa accesible verificada que conecta Puerta 1 con Plaza Cultural Centenario.",
        coordenadas: [-0.95436, -80.74575]
      }
    ],

    escaleras_base: [
      {
        id: "base_esc_1",
        titulo: "Escaleras base ULEAM #1",
        tipo: "escalera_sin_rampa",
        severidad: "critico",
        descripcion: "escalera",
        coordenadas: [-0.95344, -80.74664],
        confianza: 100,
        es_base: true
      },
      {
        id: "base_esc_2",
        titulo: "Escaleras base ULEAM #2",
        tipo: "escalera_sin_rampa",
        severidad: "critico",
        descripcion: "escaleras",
        coordenadas: [-0.95389, -80.74567],
        confianza: 100,
        es_base: true
      },
      {
        id: "base_esc_3",
        titulo: "Escaleras base ULEAM #3",
        tipo: "escalera_sin_rampa",
        severidad: "critico",
        descripcion: "escalera esacsac",
        coordenadas: [-0.95217, -80.74618],
        confianza: 100,
        es_base: true
      },
      {
        id: "base_esc_4",
        titulo: "Escaleras base ULEAM #4",
        tipo: "escalera_sin_rampa",
        severidad: "critico",
        descripcion: "escaleras en e",
        coordenadas: [-0.95256, -80.74461],
        confianza: 100,
        es_base: true
      },
      {
        id: "base_esc_5",
        titulo: "Escaleras base ULEAM #5",
        tipo: "escalera_sin_rampa",
        severidad: "critico",
        descripcion: "escaleras",
        coordenadas: [-0.95287, -80.74412],
        confianza: 100,
        es_base: true
      },
      {
        id: "base_esc_6",
        titulo: "Escaleras base ULEAM #6",
        tipo: "escalera_sin_rampa",
        severidad: "critico",
        descripcion: "escaleras",
        coordenadas: [-0.95366, -80.74576],
        confianza: 100,
        es_base: true
      }
    ],

    reportes: []
  };

  /**
   * Helper privado para peticiones con timeout y control de errores.
   */
  async function fetchWithTimeout(resource, options = {}) {
    const { timeout = API_CONFIG.timeoutMs } = options;
    const controller = new AbortController();
    const id = setTimeout(() => controller.abort(), timeout);

    try {
      const response = await fetch(resource, {
        ...options,
        signal: controller.signal
      });
      clearTimeout(id);
      return response;
    } catch (error) {
      clearTimeout(id);
      throw error;
    }
  }

  /**
   * Obtiene la lista de lugares accesibles.
   */
  async function getLugares() {
    try {
      const res = await fetchWithTimeout(`${API_CONFIG.baseUrl}/lugares`, {
        headers: { 'Accept': 'application/json' }
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        const error = new Error(data.detail || `HTTP error ${res.status}`);
        error.status = res.status;
        throw error;
      }
      const data = await res.json();
      API_CONFIG.isOfflineMode = false;
      return data;
    } catch (err) {
      console.warn("Aviso: Servidor API no disponible. Utilizando datos del campus en modo offline.", err.message);
      API_CONFIG.isOfflineMode = true;
      return CAMPUS_MOCK_DATA.lugares;
    }
  }

  /**
   * Solicita al backend una ruta accesible considerando perfil y obstáculos.
   * No genera trazados de demostración cuando el servicio no está disponible.
   */
  async function calcularRuta(origenId, destinoId, perfilId) {
    const payload = {
      origen_id: origenId,
      destino_id: destinoId,
      perfil_movilidad: perfilId
    };

    let response;
    try {
      response = await fetchWithTimeout(`${API_CONFIG.baseUrl}/rutas/calcular`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json'
        },
        body: JSON.stringify(payload)
      });
      API_CONFIG.isOfflineMode = false;
    } catch (err) {
      console.warn("Aviso: No se pudo conectar con el servicio de rutas.", err.message);
      API_CONFIG.isOfflineMode = true;
      throw new Error("No se puede calcular la ruta accesible porque el servicio de rutas no está disponible.");
    }

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || `HTTP error ${response.status}`);
    }

    const data = await response.json();
    return data;
  }

  function calcularDistanciaMetros(lat1, lng1, lat2, lng2) {
    const R = 6371000;
    const toRad = (deg) => (deg * Math.PI) / 180;
    const dLat = toRad(lat2 - lat1);
    const dLng = toRad(lng2 - lng1);
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
    return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }

  function rumboCardinales(lat1, lng1, lat2, lng2) {
    const toRad = (deg) => (deg * Math.PI) / 180;
    const dLng = toRad(lng2 - lng1);
    const y = Math.sin(dLng) * Math.cos(toRad(lat2));
    const x =
      Math.cos(toRad(lat1)) * Math.sin(toRad(lat2)) -
      Math.sin(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.cos(dLng);
    const brg = ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
    const dirs = ['el norte', 'el noreste', 'el este', 'el sureste', 'el sur', 'el suroeste', 'el oeste', 'el noroeste'];
    return dirs[Math.floor((brg + 22.5) / 45) % 8];
  }

  function evaluarAsistenteVozLocal({
    posicionActual,
    coordenadasRuta = [],
    ultimoCheckpoint = 0,
    guiaVoz = []
  }) {
    const [posLat, posLng] = posicionActual;
    if (!coordenadasRuta.length) {
      return {
        exito: true,
        estado: 'en_ruta',
        tonoAudio: 'info',
        correccionIA: 'No hay una ruta activa para evaluar.',
        distanciaAlTrazadoM: 0,
        distanciaRestanteM: 0,
        checkpointActual: ultimoCheckpoint
      };
    }

    const fin = coordenadasRuta[coordenadasRuta.length - 1];
    const distDestino = calcularDistanciaMetros(posLat, posLng, fin[0], fin[1]);
    if (distDestino <= 10) {
      return {
        exito: true,
        estado: 'llegada',
        tonoAudio: 'exito',
        correccionIA: 'Has llegado a tu destino. Guía de voz finalizada.',
        distanciaAlTrazadoM: 0,
        distanciaRestanteM: 0,
        checkpointActual: ultimoCheckpoint
      };
    }

    let puntoCercano = coordenadasRuta[0];
    let minDist = Infinity;
    for (const pt of coordenadasRuta) {
      const d = calcularDistanciaMetros(posLat, posLng, pt[0], pt[1]);
      if (d < minDist) {
        minDist = d;
        puntoCercano = pt;
      }
    }

    if (minDist > 18) {
      const cardinal = rumboCardinales(posLat, posLng, puntoCercano[0], puntoCercano[1]);
      return {
        exito: true,
        estado: 'desviado',
        tonoAudio: 'alerta',
        correccionIA: `Te has desviado ${Math.round(minDist)} metros de la ruta segura. Camina hacia ${cardinal} para retomar el trazado.`,
        distanciaAlTrazadoM: Math.round(minDist),
        distanciaRestanteM: Math.round(distDestino),
        checkpointActual: ultimoCheckpoint
      };
    }

    const siguienteCp = (guiaVoz || []).find((cp) => cp.indice > ultimoCheckpoint);
    return {
      exito: true,
      estado: 'en_ruta',
      tonoAudio: 'info',
      audioPregrabado: siguienteCp?.textoAudioBase || null,
      correccionIA: `Vas por el sendero correcto. Restan aproximadamente ${Math.round(distDestino)} metros hasta el destino.`,
      distanciaAlTrazadoM: Math.round(minDist),
      distanciaRestanteM: Math.round(distDestino),
      checkpointActual: ultimoCheckpoint
    };
  }

  /**
   * Consulta a la IA de voz en vivo para obtener audio base o corrección según donde camina el usuario.
   */
  async function consultarAsistenteVoz({
    posicionActual,
    destinoId,
    destino,
    perfil,
    coordenadasRuta,
    ultimoCheckpoint = 0,
    rumboUsuario = null,
    guiaVoz = []
  }) {
    const payload = {
      posicionActual,
      destino_id: destinoId || null,
      destino: destino || null,
      perfil_movilidad: perfil || 'silla_ruedas',
      coordenadasRuta: coordenadasRuta || [],
      ultimoCheckpoint,
      rumboUsuario
    };

    try {
      const res = await fetchWithTimeout(`${API_CONFIG.baseUrl}/rutas/asistente-voz`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json'
        },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error(`HTTP error ${res.status}`);
      API_CONFIG.isOfflineMode = false;
      return await res.json();
    } catch (err) {
      console.warn("Aviso: Evaluando asistencia de voz en modo local:", err.message);
      return evaluarAsistenteVozLocal({
        posicionActual,
        coordenadasRuta,
        ultimoCheckpoint,
        guiaVoz
      });
    }
  }

  async function getEscalerasBase() {
    try {
      const res = await fetchWithTimeout(`${API_CONFIG.baseUrl}/obstaculos/base`, {
        headers: { 'Accept': 'application/json' }
      });
      if (!res.ok) throw new Error(`HTTP error ${res.status}`);
      return await res.json();
    } catch (err) {
      console.warn("Aviso: Cargando escaleras base desde dataset local.", err.message);
      return CAMPUS_MOCK_DATA.escaleras_base;
    }
  }

  /**
   * Obtiene los reportes comunitarios de obstáculos.
   */
  async function getReportes() {
    try {
      const res = await fetchWithTimeout(`${API_CONFIG.baseUrl}/reportes`, {
        headers: {
          'Accept': 'application/json',
          ...authHeaders()
        }
      });
      if (!res.ok) throw new Error(`HTTP error ${res.status}`);
      const data = await res.json();
      API_CONFIG.isOfflineMode = false;
      return data;
    } catch (err) {
      console.warn("Aviso: Obteniendo reportes desde base local.", err.message);
      API_CONFIG.isOfflineMode = true;
      const locales = getLocalReports();
      return markReportOwnership(
        locales !== null ? locales : CAMPUS_MOCK_DATA.reportes
      );
    }
  }

  /**
   * Envía un nuevo reporte comunitario de obstáculo.
   */
  async function crearReporte(reporteData) {
    if (!sessionStorage.getItem(AUTH_TOKEN_KEY)) {
      throw new Error("Inicia sesión para publicar un reporte comunitario.");
    }
    try {
      const res = await fetchWithTimeout(`${API_CONFIG.baseUrl}/reportes`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
          ...authHeaders()
        },
        body: JSON.stringify(reporteData)
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        const error = new Error(data.detail || `HTTP error ${res.status}`);
        error.status = res.status;
        throw error;
      }
      const data = await res.json();
      API_CONFIG.isOfflineMode = false;
      return data;
    } catch (err) {
      if (err.status) throw err;
      console.warn("Aviso: Guardando reporte localmente por modo offline.", err.message);
      API_CONFIG.isOfflineMode = true;

      const currentUser = JSON.parse(sessionStorage.getItem(AUTH_USER_KEY) || 'null');
      const sevInicial = reporteData.severidad || 'moderado';
      // Crear nuevo reporte mock local
      const nuevoReporte = {
        id: `rep_${Date.now()}`,
        titulo: reporteData.titulo,
        tipo: reporteData.tipo,
        severidad: sevInicial,
        descripcion: reporteData.descripcion,
        coordenadas: reporteData.coordenadas,
        fechaActualizacion: "Hace un momento",
        confirmaciones: 1,
        votosPositivos: 1,
        votosNegativos: 0,
        votosAfectacion: {
          leve: sevInicial === 'leve' ? 1 : 0,
          moderado: sevInicial === 'moderado' ? 1 : 0,
          critico: sevInicial === 'critico' ? 1 : 0
        },
        confianza: 75,
        creador_id: getCurrentUserId(),
        creadorNombre: currentUser ? currentUser.nombre : "Tú (Usuario actual)"
      };

      // Persistir en lista local
      const lista = getLocalReports() || [];
      lista.unshift(nuevoReporte);
      setLocalReports(lista);

      return {
        exito: true,
        mensaje: "Reporte registrado con éxito (Almacenado localmente)",
        reporte: nuevoReporte
      };
    }
  }

  async function actualizarReporte(reporteId, reporteData) {
    if (!sessionStorage.getItem(AUTH_TOKEN_KEY)) {
      throw new Error("Inicia sesión para editar un reporte comunitario.");
    }

    if (reporteId.startsWith('rep_')) {
      return actualizarReporteLocal(reporteId, reporteData);
    }

    const res = await fetchWithTimeout(`${API_CONFIG.baseUrl}/reportes/${encodeURIComponent(reporteId)}`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        ...authHeaders()
      },
      body: JSON.stringify(reporteData)
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || `HTTP error ${res.status}`);
    }
    const data = await res.json();
    API_CONFIG.isOfflineMode = false;
    return data;
  }

  function actualizarReporteLocal(reporteId, reporteData) {
    const userId = getCurrentUserId();
    const reports = getLocalReports() || [];
    const report = reports.find((item) => item.id === reporteId);
    if (!report || userId === null || report.creador_id !== userId) {
      throw new Error("No existe el reporte local o no tienes permiso para editarlo.");
    }
    Object.assign(report, reporteData, {
      fechaActualizacion: "Hace un momento",
      esPropietario: true
    });
    setLocalReports(reports);
    return { exito: true, reporte };
  }

  async function eliminarReporte(reporteId) {
    if (!sessionStorage.getItem(AUTH_TOKEN_KEY)) {
      throw new Error("Inicia sesión para eliminar un reporte comunitario.");
    }

    if (reporteId.startsWith('rep_')) {
      const userId = getCurrentUserId();
      const reports = getLocalReports() || [];
      const report = reports.find((item) => item.id === reporteId);
      if (!report || userId === null || report.creador_id !== userId) {
        throw new Error("No existe el reporte local o no tienes permiso para eliminarlo.");
      }
      setLocalReports(reports.filter((item) => item.id !== reporteId));
      return { exito: true, mensaje: "Reporte eliminado correctamente." };
    }

    const res = await fetchWithTimeout(`${API_CONFIG.baseUrl}/reportes/${encodeURIComponent(reporteId)}`, {
      method: 'DELETE',
      headers: {
        'Accept': 'application/json',
        ...authHeaders()
      }
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || `HTTP error ${res.status}`);
    }
    const data = await res.json();
    API_CONFIG.isOfflineMode = false;
    return data;
  }

  /**
   * Vota a favor (positivo) o en contra (negativo) de un reporte de la comunidad.
   * - La severidad y ubicación del reporte se consideran al calcular rutas.
   * - Si cae a 30% o menos de confiabilidad, se elimina automáticamente.
   */
  async function votarReporte(reporteId, esPositivo) {
    if (!sessionStorage.getItem(AUTH_TOKEN_KEY)) {
      throw new Error("Inicia sesión para votar en los reportes comunitarios.");
    }
    try {
      const res = await fetchWithTimeout(`${API_CONFIG.baseUrl}/reportes/${encodeURIComponent(reporteId)}/votar`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
          ...authHeaders()
        },
        body: JSON.stringify({ es_positivo: Boolean(esPositivo) })
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        const error = new Error(data.detail || `HTTP error ${res.status}`);
        error.status = res.status;
        throw error;
      }
      return await res.json();
    } catch (err) {
      if (err.status) throw err;
      // Manejo local offline
      let lista = getLocalReports() || [];
      const index = lista.findIndex(r => r.id === reporteId);
      if (index !== -1) {
        const item = lista[index];
        let conf = item.confianza || 75;
        let pos = item.votosPositivos || item.confirmaciones || 1;
        let neg = item.votosNegativos || 0;
        if (esPositivo) {
          pos += 1;
          conf = Math.min(99, conf + 5);
        } else {
          neg += 1;
          conf = Math.max(0, conf - 10);
        }
        if (conf <= 30) {
          lista.splice(index, 1);
          setLocalReports(lista);
          return {
            exito: true,
            eliminado: true,
            nuevoNivelConfianza: conf,
            mensaje: "Reporte eliminado automáticamente debido a baja confiabilidad (<= 30%)."
          };
        }
        item.votosPositivos = pos;
        item.votosNegativos = neg;
        item.confirmaciones = pos;
        item.confianza = conf;
        item.consideradoEnRuta = true;
        setLocalReports(lista);
        return {
          exito: true,
          eliminado: false,
          nuevoNivelConfianza: conf,
          mensaje: "Voto registrado localmente.",
          reporte: item
        };
      }
      return { exito: true, eliminado: false, nuevoNivelConfianza: 75 };
    }
  }

  /**
   * Vota por el nivel de afectación (severidad: leve, moderado, critico) para dimensionar su importancia.
   */
  async function votarAfectacionReporte(reporteId, nivelSeveridad) {
    if (!sessionStorage.getItem(AUTH_TOKEN_KEY)) {
      throw new Error("Inicia sesión para votar el nivel de afectación.");
    }
    try {
      const res = await fetchWithTimeout(`${API_CONFIG.baseUrl}/reportes/${encodeURIComponent(reporteId)}/votar-afectacion`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
          ...authHeaders()
        },
        body: JSON.stringify({ severidad: nivelSeveridad })
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        const error = new Error(data.detail || `HTTP error ${res.status}`);
        error.status = res.status;
        throw error;
      }
      return await res.json();
    } catch (err) {
      if (err.status) throw err;
      // Manejo local offline
      let lista = getLocalReports() || [];
      const item = lista.find(r => r.id === reporteId);
      if (item) {
        if (!item.votosAfectacion) {
          item.votosAfectacion = { leve: 0, moderado: 0, critico: 0 };
          item.votosAfectacion[item.severidad || 'moderado'] = 1;
        }
        item.votosAfectacion[nivelSeveridad] = (item.votosAfectacion[nivelSeveridad] || 0) + 1;
        let maxVotos = -1;
        let mejorSev = item.severidad;
        for (const [k, v] of Object.entries(item.votosAfectacion)) {
          if (v > maxVotos) {
            maxVotos = v;
            mejorSev = k;
          }
        }
        item.severidad = mejorSev;
        setLocalReports(lista);
        return {
          exito: true,
          nuevaSeveridad: mejorSev,
          votosAfectacion: item.votosAfectacion,
          reporte: item
        };
      }
      return { exito: true, nuevaSeveridad: nivelSeveridad };
    }
  }

  /**
   * Confirma un reporte de la comunidad para incrementar su confiabilidad.
   */
  async function confirmarReporte(reporteId) {
    return votarReporte(reporteId, true);
  }

  /**
   * Informa el estado actual del modo de conexión.
   */
  function isOffline() {
    return API_CONFIG.isOfflineMode;
  }

  return {
    registrarUsuario,
    iniciarSesion,
    actualizarPerfilMovilidad,
    obtenerUsuarioActual,
    cerrarSesion,
    getLugares,
    getEscalerasBase,
    calcularRuta,
    consultarAsistenteVoz,
    getReportes,
    crearReporte,
    actualizarReporte,
    eliminarReporte,
    confirmarReporte,
    votarReporte,
    votarAfectacionReporte,
    isOffline
  };
})();
