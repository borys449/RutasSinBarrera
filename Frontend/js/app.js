/**
 * ==========================================================================
 * Rutas Sin Barrera - Controlador Principal de la Aplicación (app.js)
 * Orquestación de módulos, validaciones en tiempo real, gestión de pestañas,
 * componentes de formulario reutilizables y experiencia accesible.
 * ==========================================================================
 */

document.addEventListener('DOMContentLoaded', async () => {
  // Estado local de la aplicación
  let lugaresCache = [];
  let reportesCache = [];
  let ultimaRutaCalculada = null;
  let ultimoDestinoRutaId = null;
  let ultimoPerfilRutaId = 'silla_ruedas';
  let usuarioActual = null;
  let reporteEnEdicion = null;
  let abrirAuth = () => {};

  const guiaVozState = {
    modo: null, // 'audio_base' | 'gps' | 'simulacion' | null
    watchId: null,
    simTimer: null,
    simPoints: [],
    simIdx: 0,
    audioBaseIdx: 0,
    audioBaseActivo: false,
    ultimoCheckpoint: 0,
    lastRoutineVoiceAt: 0,
    evaluando: false,
    posicionActual: null,
    rumbo: null
  };

  // Elementos DOM Principales
  const tabButtons = document.querySelectorAll('.tab-btn');
  const tabPanels = document.querySelectorAll('.tab-panel');
  const selectOrigen = document.getElementById('select-origen');
  const selectDestino = document.getElementById('select-destino');
  const selectPerfil = document.getElementById('select-perfil');
  const formRuta = document.getElementById('form-calcular-ruta');
  const btnCalcularRuta = document.getElementById('btn-calcular-ruta');
  const resultadoRutaContainer = document.getElementById('resultado-ruta-container');
  const textoExplicacionIA = document.getElementById('texto-explicacion-ia');
  const metricaDistancia = document.getElementById('metrica-distancia');
  const metricaTiempo = document.getElementById('metrica-tiempo');
  const metricaBarreras = document.getElementById('metrica-barreras');
  const listaPasosRuta = document.getElementById('lista-pasos-ruta');
  const btnLeerExplicacion = document.getElementById('btn-leer-explicacion-ia');
  const btnLeerPasos = document.getElementById('btn-leer-todos-pasos');
  const guiaVozEstado = document.getElementById('guia-voz-estado');
  const guiaVozMensaje = document.getElementById('guia-voz-mensaje');
  const guiaVozModo = document.getElementById('guia-voz-modo');
  const guiaVozRestante = document.getElementById('guia-voz-restante');
  const btnGuiaAudioBase = document.getElementById('btn-guia-audio-base');
  const btnGuiaGps = document.getElementById('btn-guia-gps');
  const btnGuiaSimular = document.getElementById('btn-guia-simular');
  const btnGuiaDesvio = document.getElementById('btn-guia-desvio');
  const listaLugares = document.getElementById('lista-lugares');
  const filtroCategoria = document.getElementById('filtro-categoria-lugares');
  const inputBuscarLugar = document.getElementById('buscar-lugar');
  const formReportar = document.getElementById('form-reportar-obstaculo');
  const reportLoginNotice = document.getElementById('report-login-required');
  const communityAuthNotice = document.getElementById('community-auth-notice');
  const listaReportesComunidad = document.getElementById('lista-reportes-comunidad');
  const contadorReportes = document.getElementById('contador-reportes');
  const editReportDialog = document.getElementById('edit-report-dialog');
  const formEditReport = document.getElementById('form-edit-report');
  const btnGpsReporte = document.getElementById('btn-gps-reporte');
  const btnMapaMiUbicacion = document.getElementById('btn-mapa-mi-ubicacion');
  const btnMapaLimpiar = document.getElementById('btn-mapa-limpiar-ruta');
  const btnToggleSidebarMobile = document.getElementById('btn-toggle-sidebar-mobile');
  const sidebarDrawer = document.getElementById('sidebar-drawer');
  const connectionBadge = document.getElementById('connection-badge');
  const connectionText = document.getElementById('connection-text');

  // ==========================================================================
  // 1. INICIALIZACIÓN DE LA APLICACIÓN
  // ==========================================================================

  // Inicializar mapa interactivo
  MapModule.init('map');

  // Inicializar pestañas y navegación accesible
  initTabs();
  initKeyboardShortcuts();

  // Cargar datos iniciales
  await cargarDatosIniciales();

  // Configurar oyentes de eventos
  setupAppEvents();
  await setupAuthEvents();

  // ==========================================================================
  // 2. GESTIÓN DE PESTAÑAS (TABS)
  // ==========================================================================

  function initTabs() {
    tabButtons.forEach((btn) => {
      btn.tabIndex = btn.getAttribute('aria-selected') === 'true' ? 0 : -1;
    });

    tabButtons.forEach(btn => {
      btn.addEventListener('click', () => {
        const targetPanelId = btn.getAttribute('aria-controls');
        activarPestana(btn, targetPanelId);
      });

      // Accesibilidad por teclado (Flechas izquierda/derecha)
      btn.addEventListener('keydown', (e) => {
        const tabsArray = Array.from(tabButtons);
        const index = tabsArray.indexOf(btn);
        let nextIndex = null;

        if (e.key === 'ArrowRight') {
          nextIndex = (index + 1) % tabsArray.length;
        } else if (e.key === 'ArrowLeft') {
          nextIndex = (index - 1 + tabsArray.length) % tabsArray.length;
        } else if (e.key === 'Home') {
          nextIndex = 0;
        } else if (e.key === 'End') {
          nextIndex = tabsArray.length - 1;
        }

        if (nextIndex !== null) {
          e.preventDefault();
          const next = tabsArray[nextIndex];
          next.focus();
          activarPestana(next, next.getAttribute('aria-controls'));
        }
      });
    });
  }

  function initKeyboardShortcuts() {
    const dialog = document.getElementById('keyboard-shortcuts-dialog');
    const openButton = document.getElementById('btn-keyboard-shortcuts');
    const closeButton = document.getElementById('btn-keyboard-shortcuts-close');

    openButton.addEventListener('click', () => dialog.showModal());
    closeButton.addEventListener('click', () => dialog.close());
    dialog.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        dialog.close();
      }
    });

    document.addEventListener('keydown', (event) => {
      if (event.defaultPrevented || event.isComposing || event.repeat) return;
      if (document.querySelector('dialog[open]')) return;

      const target = event.target;
      const isTyping = target instanceof Element && (
        target.matches('input, textarea, select, [role="textbox"], [contenteditable="true"]') ||
        target.isContentEditable
      );
      if (isTyping) return;

      if (event.key === '?' && !event.altKey && !event.ctrlKey && !event.metaKey) {
        event.preventDefault();
        dialog.showModal();
        return;
      }

      if (!event.altKey || event.shiftKey || event.ctrlKey || event.metaKey) return;
      const tabIndex = Number(event.key) - 1;
      if (!Number.isInteger(tabIndex) || tabIndex < 0 || tabIndex >= tabButtons.length) return;

      event.preventDefault();
      const tab = tabButtons[tabIndex];
      tab.focus();
      activarPestana(tab, tab.getAttribute('aria-controls'));
    });
  }

  function activarPestana(btnSeleccionado, panelId) {
    tabButtons.forEach(btn => {
      btn.setAttribute('aria-selected', 'false');
      btn.tabIndex = -1;
    });
    btnSeleccionado.setAttribute('aria-selected', 'true');
    btnSeleccionado.tabIndex = 0;

    tabPanels.forEach(panel => {
      panel.classList.remove('active');
    });

    const targetPanel = document.getElementById(panelId);
    if (targetPanel) {
      targetPanel.classList.add('active');
      const nombrePestana = btnSeleccionado.querySelector('span')?.textContent || 'Sección';
      A11yModule.announce(`Sección activa: ${nombrePestana}`);
    }
  }

  // ==========================================================================
  // 3. CARGA DE DATOS INICIALES (LUGARES Y REPORTES)
  // ==========================================================================

  async function cargarDatosIniciales() {
    try {
      // 1. Cargar Lugares
      lugaresCache = await ApiService.getLugares();
      poblarSelectsRuta(lugaresCache);
      renderizarListaLugares(lugaresCache);

      // Renderizar en mapa con callbacks para orígenes/destinos directos
      MapModule.renderLugares(
        lugaresCache,
        (idOrigen) => {
          selectOrigen.value = idOrigen;
          validarCampoRuta(selectOrigen, 'error-origen');
          activarPestana(document.getElementById('tab-rutas'), 'panel-rutas');
          showToast("Punto de origen establecido desde el mapa", "info");
        },
        (idDestino) => {
          selectDestino.value = idDestino;
          validarCampoRuta(selectDestino, 'error-destino');
          activarPestana(document.getElementById('tab-rutas'), 'panel-rutas');
          showToast("Punto de destino establecido desde el mapa", "info");
        }
      );

      // 2. Cargar Escaleras Base y Reportes Comunitarios
      const escalerasBase = await ApiService.getEscalerasBase();
      MapModule.renderEscalerasBase(escalerasBase);
      await refrescarReportes();

      // 3. Actualizar indicador de estado de conexión
      actualizarEstadoConexion();

    } catch (err) {
      console.error("Error cargando datos iniciales:", err);
      showToast("Error al inicializar la base de datos de accesibilidad", "error");
    }
  }

  async function refrescarReportes() {
    reportesCache = await ApiService.getReportes();
    renderizarListaReportes(reportesCache);
    MapModule.renderReportes(reportesCache, handleVotarReporte, handleVotarAfectacion);
  }

  function actualizarEstadoConexion() {
    if (ApiService.isOffline()) {
      connectionBadge.className = 'connection-status offline';
      connectionText.textContent = 'Modo: Local / Demo';
    } else {
      connectionBadge.className = 'connection-status';
      connectionText.textContent = 'API: Conectado';
    }
  }

  function poblarSelectsRuta(lugares) {
    selectOrigen.innerHTML = '<option value="">-- Seleccionar Origen --</option>';
    selectDestino.innerHTML = '<option value="">-- Seleccionar Destino --</option>';

    lugares.forEach(lugar => {
      const optOrigen = document.createElement('option');
      optOrigen.value = lugar.id;
      optOrigen.textContent = `${lugar.nombre} (${lugar.categoria.toUpperCase()})`;
      selectOrigen.appendChild(optOrigen);

      const optDestino = document.createElement('option');
      optDestino.value = lugar.id;
      optDestino.textContent = `${lugar.nombre} (${lugar.categoria.toUpperCase()})`;
      selectDestino.appendChild(optDestino);
    });

    // Seleccionar por defecto dos lugares distintos para facilitar prueba inmediata
    if (lugares.length >= 2) {
      selectOrigen.value = lugares[0].id;
      selectDestino.value = lugares[1].id;
    }
  }

  // ==========================================================================
  // 4. CÁLCULO DE RUTA CON IA Y EXPLICACIÓN ACCESIBLE
  // ==========================================================================

  formRuta.addEventListener('submit', async (e) => {
    e.preventDefault();

    const origenId = selectOrigen.value;
    const destinoId = selectDestino.value;
    const perfilId = selectPerfil.value;

    // Validación
    let esValido = true;

    if (!origenId) {
      marcarInvalido(selectOrigen, 'error-origen', "Por favor selecciona un punto de inicio.");
      esValido = false;
    } else {
      marcarValido(selectOrigen, 'error-origen');
    }

    if (!destinoId) {
      marcarInvalido(selectDestino, 'error-destino', "Por favor selecciona un punto de destino.");
      esValido = false;
    } else if (destinoId === origenId) {
      marcarInvalido(selectDestino, 'error-destino', "El destino debe ser diferente al origen.");
      esValido = false;
    } else {
      marcarValido(selectDestino, 'error-destino');
    }

    if (!esValido) {
      A11yModule.announce("Hay errores en el formulario de cálculo de ruta.");
      return;
    }

    // Estado de carga (Loading State)
    btnCalcularRuta.disabled = true;
    const textoOriginalBoton = btnCalcularRuta.innerHTML;
    btnCalcularRuta.innerHTML = `
      <div class="spinner" style="width: 20px; height: 20px; border-width: 2px;"></div>
      <span>Analizando accesibilidad con IA...</span>
    `;

    try {
      detenerGuiaVoz(true);
      const resultado = await ApiService.calcularRuta(origenId, destinoId, perfilId);
      ultimaRutaCalculada = resultado;
      ultimoDestinoRutaId = destinoId;
      ultimoPerfilRutaId = perfilId;

      // Dibujar ruta en el mapa
      MapModule.trazarRuta(resultado.coordenadasRuta);

      // Mostrar resultados y tarjeta de IA
      textoExplicacionIA.textContent = resultado.explicacionIA;
      metricaDistancia.textContent = resultado.distancia;
      metricaTiempo.textContent = resultado.tiempoEstimado;
      metricaBarreras.textContent = `${resultado.barrerasEvitadas} evitadas`;

      // Renderizar pasos
      renderizarPasosRuta(resultado.pasos);
      reiniciarPanelGuiaVoz(resultado);

      resultadoRutaContainer.style.display = 'flex';
      actualizarEstadoConexion();

      // Alerta accesible y háptica
      A11yModule.vibrateFeedback([120, 80, 120]);
      A11yModule.announce(`Ruta calculada con éxito. Distancia: ${resultado.distancia}. ${resultado.explicacionIA}`);
      showToast(
        resultado.alertasReportes?.length
          ? `Ruta calculada con advertencias: ${resultado.alertasReportes.join('; ')}`
          : "Ruta calculada y trazada en el mapa",
        resultado.alertasReportes?.length ? "warning" : "success"
      );

      // Si la preferencia de voz automática está activa, leer la explicación o el inicio de guía
      if (A11yModule.getPrefs().ttsEnabled) {
        const primerAudio = resultado.guiaVoz?.[0]?.textoAudioBase || resultado.explicacionIA;
        A11yModule.speakGuidance(primerAudio, {
          cueType: 'start',
          priority: 'normal',
          elementToHighlight: textoExplicacionIA
        });
      }

    } catch (err) {
      console.error("Error calculando ruta:", err);
      showToast(err.message || "No se pudo calcular la ruta en este momento", "error");
    } finally {
      btnCalcularRuta.disabled = false;
      btnCalcularRuta.innerHTML = textoOriginalBoton;
    }
  });

  function renderizarPasosRuta(pasos) {
    listaPasosRuta.innerHTML = '';
    (pasos || []).forEach((paso, idx) => {
      const li = document.createElement('li');
      li.className = 'step-item';
      li.innerHTML = `
        <span class="step-num" aria-hidden="true">${idx + 1}</span>
        <span>${escaparHTML(paso)}</span>
      `;
      listaPasosRuta.appendChild(li);
    });
  }

  function reiniciarPanelGuiaVoz(resultado) {
    guiaVozState.ultimoCheckpoint = 0;
    guiaVozState.posicionActual = resultado?.coordenadasRuta?.[0] || null;
    const totalTramos = resultado?.guiaVoz?.length || resultado?.pasos?.length || 0;
    actualizarUIGuiaVoz({
      estadoTexto: 'Lista para iniciar',
      estadoClase: '',
      mensaje: resultado?.guiaVoz?.[0]?.textoAudioBase
        || 'Ruta lista. Usa Audio Base para escuchar el guion o inicia la guía en vivo.',
      modoTexto: `Audio base (${totalTramos} puntos) + IA correctiva`,
      restanteTexto: resultado?.distancia || ''
    });
  }

  function actualizarUIGuiaVoz({ estadoTexto, estadoClase = '', mensaje, modoTexto, restanteTexto }) {
    if (guiaVozEstado && estadoTexto !== undefined) {
      guiaVozEstado.textContent = estadoTexto;
      guiaVozEstado.className = `voice-guide-status ${estadoClase}`.trim();
    }
    if (guiaVozMensaje && mensaje !== undefined) {
      guiaVozMensaje.textContent = mensaje;
    }
    if (guiaVozModo && modoTexto !== undefined) {
      guiaVozModo.textContent = modoTexto;
    }
    if (guiaVozRestante && restanteTexto !== undefined) {
      guiaVozRestante.textContent = restanteTexto;
    }
  }

  function sincronizarBotonesGuiaVoz() {
    if (btnGuiaAudioBase) {
      btnGuiaAudioBase.querySelector('span').textContent =
        guiaVozState.audioBaseActivo ? '⏹️ Detener Audio' : '🔊 Audio Base';
    }
    if (btnGuiaGps) {
      btnGuiaGps.querySelector('span').textContent =
        guiaVozState.modo === 'gps' ? '⏹️ Detener GPS' : '🎙️ Iniciar Guía GPS';
    }
    if (btnGuiaSimular) {
      btnGuiaSimular.querySelector('span').textContent =
        guiaVozState.modo === 'simulacion' ? '⏹️ Detener Simulación' : '🚶 Simular Caminata';
    }
  }

  function detenerGuiaVoz(silencioso = false) {
    if (guiaVozState.watchId !== null && 'geolocation' in navigator) {
      navigator.geolocation.clearWatch(guiaVozState.watchId);
      guiaVozState.watchId = null;
    }
    if (guiaVozState.simTimer) {
      clearInterval(guiaVozState.simTimer);
      guiaVozState.simTimer = null;
    }
    guiaVozState.audioBaseActivo = false;
    guiaVozState.modo = null;
    guiaVozState.evaluando = false;
    MapModule.setGuidanceClickHandler(null);
    if (!silencioso) {
      A11yModule.stopSpeaking();
      MapModule.limpiarPosicionGuia();
      actualizarUIGuiaVoz({
        estadoTexto: 'Detenida',
        estadoClase: '',
        modoTexto: 'Modo: Audio base + IA correctiva'
      });
    }
    sincronizarBotonesGuiaVoz();
  }

  function reproducirSiguienteSegmentoAudioBase() {
    if (!guiaVozState.audioBaseActivo || !ultimaRutaCalculada) return;
    const segmentos = ultimaRutaCalculada.guiaVoz || [];
    if (guiaVozState.audioBaseIdx >= segmentos.length) {
      guiaVozState.audioBaseActivo = false;
      guiaVozState.modo = null;
      sincronizarBotonesGuiaVoz();
      actualizarUIGuiaVoz({
        estadoTexto: 'Audio base finalizado',
        estadoClase: 'estado-exito',
        modoTexto: 'Audio base completado'
      });
      return;
    }

    const seg = segmentos[guiaVozState.audioBaseIdx];
    const cueMap = {
      inicio: 'start',
      giro_derecha: 'giro',
      giro_izquierda: 'giro',
      precaucion: 'alerta',
      llegada: 'exito'
    };
    actualizarUIGuiaVoz({
      estadoTexto: `Audio base ${guiaVozState.audioBaseIdx + 1}/${segmentos.length}`,
      estadoClase: seg.tipo === 'precaucion' ? 'estado-alerta' : '',
      mensaje: seg.textoAudioBase,
      modoTexto: 'Reproduciendo guion base de ruta',
      restanteTexto: `${Math.round(seg.distanciaDesdeInicioM || 0)} m`
    });
    if (Array.isArray(seg.coordenadas) && seg.coordenadas.length >= 2) {
      MapModule.actualizarPosicionGuia(seg.coordenadas[0], seg.coordenadas[1], 'en_ruta', seg.textoAudioBase);
    }

    guiaVozState.audioBaseIdx += 1;
    A11yModule.speakGuidance(seg.textoAudioBase, {
      cueType: cueMap[seg.tipo] || 'info',
      priority: 'high',
      elementToHighlight: guiaVozMensaje,
      onEnd: () => {
        if (guiaVozState.audioBaseActivo) {
          setTimeout(reproducirSiguienteSegmentoAudioBase, 450);
        }
      }
    });
  }

  function toggleAudioBaseRuta() {
    if (!ultimaRutaCalculada) return;
    if (guiaVozState.audioBaseActivo) {
      detenerGuiaVoz(false);
      return;
    }
    detenerGuiaVoz(true);
    const segmentos = ultimaRutaCalculada.guiaVoz || [];
    if (!segmentos.length) {
      A11yModule.speakGuidance(ultimaRutaCalculada.explicacionIA, {
        cueType: 'start',
        priority: 'high',
        elementToHighlight: guiaVozMensaje
      });
      return;
    }
    guiaVozState.modo = 'audio_base';
    guiaVozState.audioBaseActivo = true;
    guiaVozState.audioBaseIdx = 0;
    sincronizarBotonesGuiaVoz();
    reproducirSiguienteSegmentoAudioBase();
  }

  function calcularDistanciaMetrosLocal(p1, p2) {
    const R = 6371000;
    const toRad = (deg) => (deg * Math.PI) / 180;
    const dLat = toRad(p2[0] - p1[0]);
    const dLng = toRad(p2[1] - p1[1]);
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos(toRad(p1[0])) * Math.cos(toRad(p2[0])) * Math.sin(dLng / 2) ** 2;
    return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }

  function calcularRumboGrados(p1, p2) {
    const toRad = (deg) => (deg * Math.PI) / 180;
    const dLng = toRad(p2[1] - p1[1]);
    const y = Math.sin(dLng) * Math.cos(toRad(p2[0]));
    const x =
      Math.cos(toRad(p1[0])) * Math.sin(toRad(p2[0])) -
      Math.sin(toRad(p1[0])) * Math.cos(toRad(p2[0])) * Math.cos(dLng);
    return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
  }

  function interpolarRutaParaSimulacion(coordenadas, pasoMetros = 8) {
    if (!coordenadas || coordenadas.length === 0) return [];
    if (coordenadas.length === 1) return [coordenadas[0]];
    const puntos = [coordenadas[0]];
    for (let i = 0; i < coordenadas.length - 1; i += 1) {
      const a = coordenadas[i];
      const b = coordenadas[i + 1];
      const dist = calcularDistanciaMetrosLocal(a, b);
      const pasos = Math.max(1, Math.ceil(dist / pasoMetros));
      for (let s = 1; s <= pasos; s += 1) {
        const t = s / pasos;
        puntos.push([
          Number((a[0] + (b[0] - a[0]) * t).toFixed(6)),
          Number((a[1] + (b[1] - a[1]) * t).toFixed(6))
        ]);
      }
    }
    return puntos;
  }

  async function evaluarPosicionConIA(lat, lng, rumbo = null, forzarVoz = false) {
    if (!ultimaRutaCalculada || guiaVozState.evaluando) return;
    guiaVozState.evaluando = true;
    guiaVozState.posicionActual = [lat, lng];

    try {
      const res = await ApiService.consultarAsistenteVoz({
        posicionActual: [lat, lng],
        destinoId: ultimoDestinoRutaId,
        perfil: ultimoPerfilRutaId,
        coordenadasRuta: ultimaRutaCalculada.coordenadasRuta,
        ultimoCheckpoint: guiaVozState.ultimoCheckpoint,
        rumboUsuario: rumbo,
        guiaVoz: ultimaRutaCalculada.guiaVoz || []
      });

      guiaVozState.ultimoCheckpoint = res.checkpointActual ?? guiaVozState.ultimoCheckpoint;

      const estadoEtiquetas = {
        en_ruta: { txt: 'En ruta segura', cls: '' },
        proximo_giro: { txt: 'Próximo giro (Audio Base)', cls: '' },
        alerta_barrera: { txt: 'Alerta de barrera IA', cls: 'estado-alerta' },
        desviado: { txt: 'Desvío detectado - IA', cls: 'estado-alerta' },
        recalculado: { txt: 'Ruta recalculada por IA', cls: 'estado-alerta' },
        llegada: { txt: 'Destino alcanzado', cls: 'estado-exito' }
      };
      const meta = estadoEtiquetas[res.estado] || { txt: res.estado, cls: '' };

      // Si la IA recalculó una nueva ruta desde donde camina el usuario, actualizar el mapa y pasos
      if (res.estado === 'recalculado' && Array.isArray(res.rutaRecalculada) && res.rutaRecalculada.length >= 2) {
        ultimaRutaCalculada.coordenadasRuta = res.rutaRecalculada;
        if (Array.isArray(res.nuevosPasos)) {
          ultimaRutaCalculada.pasos = res.nuevosPasos;
          renderizarPasosRuta(res.nuevosPasos);
        }
        if (Array.isArray(res.nuevaGuiaVoz)) {
          ultimaRutaCalculada.guiaVoz = res.nuevaGuiaVoz;
        }
        MapModule.trazarRuta(res.rutaRecalculada);
        guiaVozState.simPoints = interpolarRutaParaSimulacion(res.rutaRecalculada, 8);
        guiaVozState.simIdx = 0;
        guiaVozState.ultimoCheckpoint = 0;
        showToast("La IA recalculó tu ruta accesible desde tu posición actual.", "warning");
      }

      const textoAMostrar =
        (res.estado === 'proximo_giro' && res.audioPregrabado && res.correccionIA)
          ? res.correccionIA
          : (res.correccionIA || res.audioPregrabado || '');

      const onWalkerDrag = guiaVozState.modo === 'simulacion'
        ? (dragLat, dragLng) => {
          if (guiaVozState.simTimer) {
            clearInterval(guiaVozState.simTimer);
            guiaVozState.simTimer = null;
          }
          evaluarPosicionConIA(dragLat, dragLng, guiaVozState.rumbo, true);
        }
        : null;

      MapModule.actualizarPosicionGuia(lat, lng, res.estado, textoAMostrar, onWalkerDrag);
      actualizarUIGuiaVoz({
        estadoTexto: meta.txt,
        estadoClase: meta.cls,
        mensaje: textoAMostrar,
        modoTexto: (res.estado === 'desviado' || res.estado === 'recalculado' || res.estado === 'alerta_barrera')
          ? 'Corrección IA en tiempo real'
          : 'Audio base + monitoreo IA',
        restanteTexto: `Restan ${Math.round(res.distanciaRestanteM || 0)} m`
      });

      const esEventoPrioritario = ['proximo_giro', 'alerta_barrera', 'desviado', 'recalculado', 'llegada'].includes(res.estado);
      const ahora = Date.now();
      if (esEventoPrioritario || forzarVoz || (ahora - guiaVozState.lastRoutineVoiceAt > 14000)) {
        guiaVozState.lastRoutineVoiceAt = ahora;
        A11yModule.speakGuidance(textoAMostrar, {
          cueType: res.tonoAudio || 'info',
          priority: esEventoPrioritario || forzarVoz ? 'high' : 'normal',
          elementToHighlight: guiaVozMensaje
        });
      }

      if (res.estado === 'llegada') {
        if (guiaVozState.watchId !== null && 'geolocation' in navigator) {
          navigator.geolocation.clearWatch(guiaVozState.watchId);
          guiaVozState.watchId = null;
        }
        if (guiaVozState.simTimer) {
          clearInterval(guiaVozState.simTimer);
          guiaVozState.simTimer = null;
        }
        guiaVozState.modo = null;
        sincronizarBotonesGuiaVoz();
        showToast("¡Has llegado a tu destino!", "success");
      }
    } catch (err) {
      console.error("Error evaluando guía de voz IA:", err);
    } finally {
      guiaVozState.evaluando = false;
    }
  }

  function iniciarGuiaGPS() {
    if (!ultimaRutaCalculada) return;
    if (guiaVozState.modo === 'gps') {
      detenerGuiaVoz(false);
      return;
    }
    if (!('geolocation' in navigator)) {
      showToast("Tu navegador no soporta GPS en vivo. Prueba 'Simular Caminata'.", "warning");
      return;
    }

    detenerGuiaVoz(true);
    guiaVozState.modo = 'gps';
    guiaVozState.ultimoCheckpoint = 0;
    guiaVozState.lastRoutineVoiceAt = 0;
    sincronizarBotonesGuiaVoz();

    const primerAudio = ultimaRutaCalculada.guiaVoz?.[0]?.textoAudioBase || ultimaRutaCalculada.explicacionIA;
    actualizarUIGuiaVoz({
      estadoTexto: 'GPS activo',
      estadoClase: '',
      mensaje: primerAudio,
      modoTexto: 'Guía GPS en tiempo real + IA'
    });
    A11yModule.speakGuidance(primerAudio, { cueType: 'start', priority: 'high', elementToHighlight: guiaVozMensaje });

    guiaVozState.watchId = navigator.geolocation.watchPosition(
      (pos) => {
        const { latitude, longitude, heading } = pos.coords;
        const rumbo = Number.isFinite(heading) ? heading : guiaVozState.rumbo;
        guiaVozState.rumbo = rumbo;
        evaluarPosicionConIA(latitude, longitude, rumbo, false);
      },
      (err) => {
        console.warn("Error en GPS continuo:", err.message);
        showToast("No se pudo obtener señal GPS continua. Puedes usar 'Simular Caminata'.", "warning");
        detenerGuiaVoz(false);
      },
      { enableHighAccuracy: true, maximumAge: 3000, timeout: 10000 }
    );
  }

  function iniciarSimulacionCaminata() {
    if (!ultimaRutaCalculada || !ultimaRutaCalculada.coordenadasRuta?.length) return;
    if (guiaVozState.modo === 'simulacion') {
      detenerGuiaVoz(false);
      return;
    }

    detenerGuiaVoz(true);
    guiaVozState.modo = 'simulacion';
    guiaVozState.ultimoCheckpoint = 0;
    guiaVozState.lastRoutineVoiceAt = 0;
    guiaVozState.simPoints = interpolarRutaParaSimulacion(ultimaRutaCalculada.coordenadasRuta, 8);
    guiaVozState.simIdx = 0;
    sincronizarBotonesGuiaVoz();

    MapModule.setGuidanceClickHandler((clickLat, clickLng) => {
      if (guiaVozState.simTimer) {
        clearInterval(guiaVozState.simTimer);
        guiaVozState.simTimer = null;
      }
      evaluarPosicionConIA(clickLat, clickLng, guiaVozState.rumbo, true);
    });

    const inicio = guiaVozState.simPoints[0];
    const primerAudio = ultimaRutaCalculada.guiaVoz?.[0]?.textoAudioBase || ultimaRutaCalculada.explicacionIA;
    MapModule.actualizarPosicionGuia(inicio[0], inicio[1], 'en_ruta', primerAudio, (dLat, dLng) => {
      if (guiaVozState.simTimer) {
        clearInterval(guiaVozState.simTimer);
        guiaVozState.simTimer = null;
      }
      evaluarPosicionConIA(dLat, dLng, guiaVozState.rumbo, true);
    });
    actualizarUIGuiaVoz({
      estadoTexto: 'Simulación activa',
      estadoClase: '',
      mensaje: primerAudio,
      modoTexto: 'Simulación paso a paso + IA'
    });
    A11yModule.speakGuidance(primerAudio, { cueType: 'start', priority: 'high', elementToHighlight: guiaVozMensaje });

    guiaVozState.simIdx = 1;
    guiaVozState.simTimer = setInterval(() => {
      if (guiaVozState.modo !== 'simulacion' || guiaVozState.simIdx >= guiaVozState.simPoints.length) {
        clearInterval(guiaVozState.simTimer);
        guiaVozState.simTimer = null;
        return;
      }
      const prev = guiaVozState.simPoints[Math.max(0, guiaVozState.simIdx - 1)];
      const actual = guiaVozState.simPoints[guiaVozState.simIdx];
      const rumbo = calcularRumboGrados(prev, actual);
      guiaVozState.rumbo = rumbo;
      guiaVozState.simIdx += 1;
      evaluarPosicionConIA(actual[0], actual[1], rumbo, false);
    }, 2600);
  }

  function probarDesvioIA() {
    if (!ultimaRutaCalculada || !ultimaRutaCalculada.coordenadasRuta?.length) return;
    if (guiaVozState.simTimer) {
      clearInterval(guiaVozState.simTimer);
      guiaVozState.simTimer = null;
    }
    if (guiaVozState.audioBaseActivo) {
      guiaVozState.audioBaseActivo = false;
    }
    guiaVozState.modo = 'simulacion';
    sincronizarBotonesGuiaVoz();

    MapModule.setGuidanceClickHandler((clickLat, clickLng) => {
      evaluarPosicionConIA(clickLat, clickLng, guiaVozState.rumbo, true);
    });

    const coords = ultimaRutaCalculada.coordenadasRuta;
    const baseIdx = Math.min(Math.max(1, Math.floor(coords.length / 3)), coords.length - 1);
    const puntoBase = guiaVozState.posicionActual || coords[baseIdx];
    const puntoSig = coords[Math.min(baseIdx + 1, coords.length - 1)] || coords[0];
    const brg = calcularRumboGrados(puntoBase, puntoSig);
    const brgPerpRad = ((brg + 90) * Math.PI) / 180;
    const offsetM = 28;
    const dLat = (Math.cos(brgPerpRad) * offsetM) / 111320;
    const dLng = (Math.sin(brgPerpRad) * offsetM) / (111320 * Math.cos((puntoBase[0] * Math.PI) / 180));
    const desvioLat = Number((puntoBase[0] + dLat).toFixed(6));
    const desvioLng = Number((puntoBase[1] + dLng).toFixed(6));

    MapModule.centrarEn(desvioLat, desvioLng, 18);
    evaluarPosicionConIA(desvioLat, desvioLng, brg, true);
  }

  if (btnGuiaAudioBase) btnGuiaAudioBase.addEventListener('click', toggleAudioBaseRuta);
  if (btnGuiaGps) btnGuiaGps.addEventListener('click', iniciarGuiaGPS);
  if (btnGuiaSimular) btnGuiaSimular.addEventListener('click', iniciarSimulacionCaminata);
  if (btnGuiaDesvio) btnGuiaDesvio.addEventListener('click', probarDesvioIA);

  // Botón para escuchar la explicación de la IA
  btnLeerExplicacion.addEventListener('click', () => {
    if (ultimaRutaCalculada && ultimaRutaCalculada.explicacionIA) {
      A11yModule.speak(ultimaRutaCalculada.explicacionIA, textoExplicacionIA);
    }
  });

  // Botón para leer todos los pasos secuencialmente
  btnLeerPasos.addEventListener('click', () => {
    if (ultimaRutaCalculada && ultimaRutaCalculada.pasos) {
      const textoCompleto = ultimaRutaCalculada.pasos.join(". Siguiente paso: ");
      A11yModule.speak(`Instrucciones de la ruta: ${textoCompleto}`, listaPasosRuta);
    }
  });

  // ==========================================================================
  // 5. LISTADO Y BÚSQUEDA DE LUGARES ACCESIBLES
  // ==========================================================================

  function renderizarListaLugares(lugares) {
    listaLugares.innerHTML = '';

    if (lugares.length === 0) {
      listaLugares.innerHTML = `
        <div style="text-align: center; color: var(--text-muted); padding: 1.5rem;">
          No se encontraron lugares en esta categoría.
        </div>
      `;
      return;
    }

    lugares.forEach(lugar => {
      const card = document.createElement('article');
      card.className = 'item-card';

      let badgeClass = `badge-${lugar.categoria}`;
      let categoriaLabel = lugar.categoria.toUpperCase();

      card.innerHTML = `
        <div class="item-header">
          <h4 class="item-title">${lugar.nombre}</h4>
          <span class="badge ${badgeClass}">${categoriaLabel}</span>
        </div>
        <p style="font-size: 0.8rem; color: var(--text-secondary); margin: 0;">${lugar.descripcion}</p>
        <div style="display: flex; gap: 0.5rem; margin-top: 0.4rem;">
          <button type="button" class="btn btn-secondary btn-sm btn-ver-mapa" data-lat="${lugar.coordenadas[0]}" data-lng="${lugar.coordenadas[1]}" style="flex:1;">
            📍 Ver en Mapa
          </button>
          <button type="button" class="btn btn-primary btn-sm btn-ir-aqui" data-id="${lugar.id}" style="flex:1;">
            🚶 Ruta hasta aquí
          </button>
        </div>
      `;

      // Eventos de botones de la tarjeta
      const btnVer = card.querySelector('.btn-ver-mapa');
      btnVer.onclick = () => {
        MapModule.centrarEn(lugar.coordenadas[0], lugar.coordenadas[1], 18);
        A11yModule.announce(`Centrado en el mapa: ${lugar.nombre}`);
      };

      const btnIr = card.querySelector('.btn-ir-aqui');
      btnIr.onclick = () => {
        selectDestino.value = lugar.id;
        validarCampoRuta(selectDestino, 'error-destino');
        activarPestana(document.getElementById('tab-rutas'), 'panel-rutas');
        showToast(`Destino establecido: ${lugar.nombre}`, "info");
      };

      listaLugares.appendChild(card);
    });
  }

  // Filtros de categoría y búsqueda en tiempo real
  filtroCategoria.addEventListener('change', aplicarFiltroLugares);
  inputBuscarLugar.addEventListener('input', aplicarFiltroLugares);

  function aplicarFiltroLugares() {
    const cat = filtroCategoria.value;
    const query = inputBuscarLugar.value.toLowerCase().trim();

    const filtrados = lugaresCache.filter(l => {
      const coincideCat = (cat === 'todos') || (l.categoria === cat);
      const coincideQuery = (query === '') || l.nombre.toLowerCase().includes(query) || l.descripcion.toLowerCase().includes(query);
      return coincideCat && coincideQuery;
    });

    renderizarListaLugares(filtrados);
  }

  // ==========================================================================
  // 6. GESTIÓN DE REPORTES COMUNITARIOS
  // ==========================================================================

  formReportar.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!usuarioActual) {
      abrirAuth('login');
      showToast("Inicia sesión para publicar reportes comunitarios.", "info");
      return;
    }

    const tituloInput = document.getElementById('reporte-titulo');
    const tipoInput = document.getElementById('reporte-tipo');
    const severidadInput = document.getElementById('reporte-severidad');
    const descInput = document.getElementById('reporte-descripcion');
    const coordInput = document.getElementById('reporte-coordenadas');
    const btnGuardar = document.getElementById('btn-guardar-reporte');

    // Validaciones
    let esValido = true;

    if (tituloInput.value.trim().length < 4) {
      marcarInvalido(tituloInput, 'error-reporte-titulo', "Ingresa un título válido de al menos 4 caracteres.");
      esValido = false;
    } else {
      marcarValido(tituloInput, 'error-reporte-titulo');
    }

    if (descInput.value.trim().length < 6) {
      marcarInvalido(descInput, 'error-reporte-descripcion', "Detalla brevemente la situación del obstáculo.");
      esValido = false;
    } else {
      marcarValido(descInput, 'error-reporte-descripcion');
    }

    if (!coordInput.value.trim()) {
      marcarInvalido(coordInput, 'error-reporte-ubicacion', "Debes hacer clic en el mapa para marcar la coordenada exacta.");
      esValido = false;
    } else {
      marcarValido(coordInput, 'error-reporte-ubicacion');
    }

    if (!esValido) {
      A11yModule.announce("Formulario de reporte incompleto. Por favor revisa los campos en rojo.");
      return;
    }

    // Coordenadas
    const coordsArr = coordInput.value.split(',').map(n => parseFloat(n.trim()));

    const nuevoReporteData = {
      titulo: tituloInput.value.trim(),
      tipo: tipoInput.value,
      severidad: severidadInput.value,
      descripcion: descInput.value.trim(),
      coordenadas: coordsArr
    };

    // Estado de carga
    btnGuardar.disabled = true;
    const txtOriginal = btnGuardar.innerHTML;
    btnGuardar.innerHTML = `
      <div class="spinner" style="width: 20px; height: 20px; border-width: 2px;"></div>
      <span>Guardando reporte comunitario...</span>
    `;

    try {
      await ApiService.crearReporte(nuevoReporteData);

      // Limpiar formulario
      formReportar.reset();
      coordInput.value = '';

      // Recargar lista y mapa
      await refrescarReportes();

      // Feedback háptico y sonoro
      A11yModule.vibrateFeedback([200]);
      showToast("¡Reporte publicado con éxito para la comunidad!", "success");
      A11yModule.announce("Reporte publicado con éxito.");

      // Cambiar a la pestaña de reportes para ver el nuevo elemento
      activarPestana(document.getElementById('tab-reportes'), 'panel-reportes');

    } catch (err) {
      console.error("Error al crear reporte:", err);
      showToast(err.message || "Ocurrió un error al enviar el reporte", "error");
    } finally {
      btnGuardar.disabled = false;
      btnGuardar.innerHTML = txtOriginal;
    }
  });

  document.getElementById('btn-edit-report-close').addEventListener('click', () => {
    editReportDialog.close();
  });
  document.getElementById('btn-edit-report-cancel').addEventListener('click', () => {
    editReportDialog.close();
  });
  editReportDialog.addEventListener('close', () => {
    reporteEnEdicion = null;
  });
  formEditReport.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!usuarioActual || !reporteEnEdicion?.esPropietario) {
      showToast("Solo puedes editar los reportes publicados desde tu cuenta.", "error");
      editReportDialog.close();
      return;
    }

    const btnSave = document.getElementById('btn-edit-report-save');
    btnSave.disabled = true;
    try {
      await ApiService.actualizarReporte(reporteEnEdicion.id, {
        titulo: document.getElementById('edit-reporte-titulo').value.trim(),
        tipo: document.getElementById('edit-reporte-tipo').value,
        severidad: document.getElementById('edit-reporte-severidad').value,
        descripcion: document.getElementById('edit-reporte-descripcion').value.trim()
      });
      editReportDialog.close();
      await refrescarReportes();
      showToast("Reporte actualizado correctamente.", "success");
      A11yModule.announce("Reporte actualizado correctamente.");
    } catch (error) {
      console.error("Error al actualizar reporte:", error);
      showToast(error.message || "No se pudo actualizar el reporte.", "error");
    } finally {
      btnSave.disabled = false;
      reporteEnEdicion = null;
    }
  });

  // Botón para geolocalizar ubicación del reporte
  btnGpsReporte.addEventListener('click', () => {
    MapModule.localizarUsuario(
      (lat, lng) => {
        const coordInput = document.getElementById('reporte-coordenadas');
        coordInput.value = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
        marcarValido(coordInput, 'error-reporte-ubicacion');
        showToast("Ubicación fijada en tus coordenadas actuales", "info");
      },
      (msg) => {
        showToast(msg, "warning");
      }
    );
  });

  function renderizarListaReportes(reportes) {
    listaReportesComunidad.innerHTML = '';
    contadorReportes.textContent = `${reportes.length} Activos`;

    if (reportes.length === 0) {
      listaReportesComunidad.innerHTML = `
        <div style="text-align: center; color: var(--text-muted); padding: 1.5rem;">
          No hay obstáculos reportados actualmente. ¡El campus se reporta despejado!
        </div>
      `;
      return;
    }

    reportes.forEach(rep => {
      const card = document.createElement('article');
      card.className = 'item-card';

      let badgeConfianzaClass = 'badge-confidence-high';
      if (rep.confianza < 80) badgeConfianzaClass = 'badge-confidence-mid';
      if (rep.confianza < 60) badgeConfianzaClass = 'badge-confidence-low';
      const esPropietario = Boolean(rep.esPropietario || (usuarioActual && (rep.creador_id === usuarioActual.id || rep.creadorNombre === usuarioActual.nombre)));
      const reporteId = escaparHTML(rep.id);
      const titulo = escaparHTML(rep.titulo);
      const sevActual = String(rep.severidad || 'moderado').toLowerCase();
      const tipoSeveridad = escaparHTML(sevActual.toUpperCase());
      const fecha = escaparHTML(rep.fechaActualizacion);
      const descripcion = escaparHTML(rep.descripcion);
      const confianza = escaparHTML(rep.confianza);
      const lat = escaparHTML(rep.coordenadas[0]);
      const lng = escaparHTML(rep.coordenadas[1]);
      const creadorNombre = escaparHTML(rep.creadorNombre || 'Comunidad ULEAM');
      const votosPos = rep.votosPositivos ?? rep.confirmaciones ?? 1;
      const votosNeg = rep.votosNegativos ?? 0;
      const votosAfect = rep.votosAfectacion || { leve: 0, moderado: 0, critico: 0 };

      card.innerHTML = `
        <div class="item-header">
          <div style="display: flex; align-items: center; gap: 0.5rem; flex: 1;">
            <h4 class="item-title">⚠️ ${titulo}</h4>
          </div>
          <div style="display: flex; align-items: center; gap: 0.4rem;">
            <span class="badge ${badgeConfianzaClass}">${confianza}% Confiabilidad</span>
            ${esPropietario ? `
              <div class="report-owner-small-btns" aria-label="Acciones de reporte propio">
                <button type="button" class="btn btn-secondary btn-xs btn-editar-reporte" data-id="${reporteId}" title="Editar mi reporte">✏️ Editar</button>
                <button type="button" class="btn btn-danger btn-xs btn-eliminar-reporte" data-id="${reporteId}" title="Eliminar mi reporte">🗑️ Eliminar</button>
              </div>
            ` : ''}
          </div>
        </div>

        <div class="report-author-meta">
          <span>👤 <strong>Reportado por:</strong> ${creadorNombre}</span>
          <span>•</span>
          <span>📅 ${fecha}</span>
        </div>

        <div style="display: flex; gap: 0.4rem; align-items: center; margin: 0.25rem 0; flex-wrap: wrap;">
          <span class="badge badge-obstaculo">Afectación: ${tipoSeveridad}</span>
          <span class="badge badge-confidence-mid" title="La severidad determina si se evita o se muestra como advertencia en la ruta">
            ${sevActual === 'leve' ? '⚠️ Aviso si coincide con la ruta' : '🛣️ Se evita si coincide con la ruta'}
          </span>
        </div>

        <p style="font-size: 0.85rem; color: var(--text-main); margin: 0.35rem 0;">
          <strong>Razón:</strong> ${descripcion}
        </p>

        <div style="font-size: 0.78rem; color: var(--text-muted); margin-bottom: 0.4rem; display: flex; align-items: center; justify-content: space-between;">
          <span>📍 <strong>Ubicación:</strong> ${String(lat).slice(0, 8)}, ${String(lng).slice(0, 9)}</span>
          <button type="button" class="btn btn-secondary btn-xs btn-ubicar-reporte" data-lat="${lat}" data-lng="${lng}">
            📍 Ver en Mapa
          </button>
        </div>

        <div style="margin-top: 0.4rem; border-top: 1px solid var(--border-color); padding-top: 0.4rem;">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.25rem;">
            <span style="font-size: 0.72rem; font-weight: 700; color: var(--text-muted);">
              VALIDACIÓN DE VERACIDAD (¿ES REAL?):
            </span>
          </div>
          <div style="display: flex; gap: 0.5rem;">
            <button type="button" class="btn btn-vote-pos btn-sm btn-votar-positivo" data-id="${reporteId}" style="flex:1;" title="Votar a favor: El reporte es real (+5% confiabilidad)" ${usuarioActual ? '' : 'disabled'}>
              👍 Es real (${votosPos})
            </button>
            <button type="button" class="btn btn-vote-neg btn-sm btn-votar-negativo" data-id="${reporteId}" style="flex:1;" title="Votar en contra: No existe (-10% confiabilidad, se elimina al llegar a 30%)" ${usuarioActual ? '' : 'disabled'}>
              👎 Falso / No está (${votosNeg})
            </button>
          </div>
        </div>

        <div class="report-severity-voting">
          <span style="font-size: 0.72rem; font-weight: 700; color: var(--text-muted); display: block;">
            DIMENSIONAR IMPORTANCIA (VOTAR NIVEL DE AFECTACIÓN):
          </span>
          <div class="severity-chips-container">
            <button type="button" class="btn-sev-chip chip-leve ${sevActual === 'leve' ? 'active-chip' : ''} btn-votar-sev" data-id="${reporteId}" data-sev="leve" title="Votar nivel Leve" ${usuarioActual ? '' : 'disabled'}>
              🟢 Leve (${votosAfect.leve || 0})
            </button>
            <button type="button" class="btn-sev-chip chip-moderado ${sevActual === 'moderado' ? 'active-chip' : ''} btn-votar-sev" data-id="${reporteId}" data-sev="moderado" title="Votar nivel Moderado" ${usuarioActual ? '' : 'disabled'}>
              🟡 Moderado (${votosAfect.moderado || 0})
            </button>
            <button type="button" class="btn-sev-chip chip-critico ${sevActual === 'critico' ? 'active-chip' : ''} btn-votar-sev" data-id="${reporteId}" data-sev="critico" title="Votar nivel Crítico" ${usuarioActual ? '' : 'disabled'}>
              🔴 Crítico (${votosAfect.critico || 0})
            </button>
          </div>
        </div>
      `;

      // Eventos
      const btnUbicar = card.querySelector('.btn-ubicar-reporte');
      btnUbicar.onclick = () => {
        MapModule.centrarEn(rep.coordenadas[0], rep.coordenadas[1], 18);
        A11yModule.announce(`Centrado en obstáculo: ${rep.titulo}`);
      };

      const btnPos = card.querySelector('.btn-votar-positivo');
      if (btnPos) {
        btnPos.onclick = async () => {
          await handleVotarReporte(rep.id, true);
        };
      }

      const btnNeg = card.querySelector('.btn-votar-negativo');
      if (btnNeg) {
        btnNeg.onclick = async () => {
          await handleVotarReporte(rep.id, false);
        };
      }

      const btnsSev = card.querySelectorAll('.btn-votar-sev');
      btnsSev.forEach(btn => {
        btn.onclick = async () => {
          const nivel = btn.getAttribute('data-sev');
          await handleVotarAfectacion(rep.id, nivel);
        };
      });

      const btnEditar = card.querySelector('.btn-editar-reporte');
      if (btnEditar) {
        btnEditar.addEventListener('click', () => abrirEdicionReporte(rep));
      }

      const btnEliminar = card.querySelector('.btn-eliminar-reporte');
      if (btnEliminar) {
        btnEliminar.addEventListener('click', () => handleEliminarReporte(rep));
      }

      listaReportesComunidad.appendChild(card);
    });
  }

  function escaparHTML(value) {
    return String(value ?? '').replace(/[&<>"']/g, (character) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;'
    })[character]);
  }

  function abrirEdicionReporte(reporte) {
    if (!usuarioActual || !reporte.esPropietario) {
      showToast("Solo puedes editar los reportes publicados desde tu cuenta.", "error");
      return;
    }
    reporteEnEdicion = reporte;
    document.getElementById('edit-reporte-titulo').value = reporte.titulo;
    const tipoInput = document.getElementById('edit-reporte-tipo');
    tipoInput.value = Array.from(tipoInput.options).some(option => option.value === reporte.tipo)
      ? reporte.tipo
      : 'otro';
    const severidadInput = document.getElementById('edit-reporte-severidad');
    severidadInput.value = Array.from(severidadInput.options).some(option => option.value === reporte.severidad)
      ? reporte.severidad
      : 'moderado';
    document.getElementById('edit-reporte-descripcion').value = reporte.descripcion;
    editReportDialog.showModal();
  }

  async function handleEliminarReporte(reporte) {
    if (!usuarioActual || !reporte.esPropietario) {
      showToast("Solo puedes eliminar los reportes publicados desde tu cuenta.", "error");
      return;
    }
    if (!window.confirm(`¿Eliminar el reporte "${reporte.titulo}"? Esta acción no se puede deshacer.`)) {
      return;
    }
    try {
      await ApiService.eliminarReporte(reporte.id);
      await refrescarReportes();
      showToast("Reporte eliminado correctamente.", "success");
      A11yModule.announce("Reporte eliminado correctamente.");
    } catch (error) {
      console.error("Error al eliminar reporte:", error);
      showToast(error.message || "No se pudo eliminar el reporte.", "error");
    }
  }

  async function handleVotarReporte(reporteId, esPositivo) {
    if (!usuarioActual) {
      abrirAuth('login');
      showToast("Inicia sesión para votar en los reportes comunitarios.", "info");
      return;
    }

    try {
      const res = await ApiService.votarReporte(reporteId, esPositivo);
      await refrescarReportes();

      if (res.eliminado) {
        A11yModule.vibrateFeedback([150, 100, 150]);
        showToast("⚠️ El reporte fue eliminado automáticamente por baja confiabilidad (<= 30%).", "warning");
        A11yModule.announce("Reporte eliminado automáticamente debido a baja confiabilidad.");
      } else {
        A11yModule.vibrateFeedback([80]);
        if (esPositivo) {
          showToast(
            `Voto registrado a favor (+5%). Confiabilidad: ${res.nuevoNivelConfianza}%. El reporte se considera al calcular rutas.`,
            "success"
          );
        } else {
          showToast(`Voto registrado en contra (-10%). Confiabilidad reducida a: ${res.nuevoNivelConfianza}%`, "info");
        }
        A11yModule.announce(`Voto registrado. Confiabilidad actual: ${res.nuevoNivelConfianza}%.`);
      }
    } catch (err) {
      console.error("Error al votar reporte:", err);
      showToast(err.message || "No se pudo registrar tu voto.", "error");
    }
  }

  async function handleVotarAfectacion(reporteId, severidad) {
    if (!usuarioActual) {
      abrirAuth('login');
      showToast("Inicia sesión para votar el nivel de afectación.", "info");
      return;
    }

    try {
      const res = await ApiService.votarAfectacionReporte(reporteId, severidad);
      await refrescarReportes();
      A11yModule.vibrateFeedback([80]);
      showToast(`¡Voto registrado! Nivel de afectación consensuado: ${String(res.nuevaSeveridad).toUpperCase()}`, "success");
      A11yModule.announce(`Nivel de afectación actualizado a ${res.nuevaSeveridad}.`);
    } catch (err) {
      console.error("Error al votar afectación:", err);
      showToast(err.message || "No se pudo registrar tu calificación de afectación.", "error");
    }
  }

  async function handleConfirmarReporte(reporteId) {
    return handleVotarReporte(reporteId, true);
  }

  // ==========================================================================
  // 7. PREFERENCIAS DEL PERFIL
  // ==========================================================================

  const btnGuardarPerfil = document.getElementById('btn-guardar-perfil');
  const perfilDefectoSelect = document.getElementById('perfil-usuario-defecto');
  const checkVibracion = document.getElementById('check-vibracion');
  const checkVozAuto = document.getElementById('check-voz-automatica');

  const descripcionesPerfil = {
    silla_ruedas: 'Las rutas priorizarán evitar escaleras y buscar recorridos adecuados para silla de ruedas.',
    baston_andador: 'Las rutas usarán el perfil Bastón / Andador para priorizar recorridos acordes a tu movilidad.',
    baja_vision: 'Las rutas usarán el perfil Baja Visión / Ceguera para priorizar indicaciones y recorridos adecuados.',
    adulto_mayor: 'Las rutas usarán el perfil Adulto Mayor para priorizar recorridos acordes a tus preferencias.',
    estandar: 'Las rutas usarán el perfil de movilidad general.'
  };

  function actualizarResumenPerfil(perfil) {
    const resumen = document.getElementById('perfil-movilidad-resumen');
    resumen.textContent = descripcionesPerfil[perfil] || descripcionesPerfil.estandar;
  }

  function aplicarPerfilMovilidad(perfil) {
    const existePerfil = Array.from(perfilDefectoSelect.options)
      .some((option) => option.value === perfil);
    if (!existePerfil) return;

    perfilDefectoSelect.value = perfil;
    selectPerfil.value = perfil;
    localStorage.setItem('rsb_perfil_defecto', perfil);
    actualizarResumenPerfil(perfil);
    if (usuarioActual) {
      const option = Array.from(perfilDefectoSelect.options)
        .find((item) => item.value === perfil);
      document.getElementById('profile-account-mobility').textContent =
        option ? option.textContent : 'Movilidad general';
    }
  }

  perfilDefectoSelect.addEventListener('change', () => {
    actualizarResumenPerfil(perfilDefectoSelect.value);
  });

  btnGuardarPerfil.addEventListener('click', async () => {
    A11yModule.setHapticEnabled(checkVibracion.checked);
    A11yModule.setTtsEnabled(checkVozAuto.checked);

    const perfil = perfilDefectoSelect.value;
    if (usuarioActual) {
      try {
        usuarioActual = await ApiService.actualizarPerfilMovilidad(perfil);
      } catch (error) {
        aplicarPerfilMovilidad(usuarioActual.perfil_movilidad || 'estandar');
        showToast(error.message || 'No se pudo guardar tu perfil en la cuenta.', 'error');
        return;
      }
    }

    aplicarPerfilMovilidad(perfil);
    A11yModule.vibrateFeedback([100]);
    showToast("Preferencias de accesibilidad guardadas", "success");
    A11yModule.announce("Preferencias guardadas.");
  });

  // Cargar perfil por defecto si estaba guardado
  const perfilGuardado = localStorage.getItem('rsb_perfil_defecto');
  if (perfilGuardado) {
    if (perfilDefectoSelect) perfilDefectoSelect.value = perfilGuardado;
    if (selectPerfil) selectPerfil.value = perfilGuardado;
  }
  if (usuarioActual) {
    aplicarPerfilMovilidad(usuarioActual.perfil_movilidad || 'estandar');
  }
  actualizarResumenPerfil(perfilDefectoSelect.value);

  // ==========================================================================
  // 8. CONTROLES DEL MAPA Y MÓVIL
  // ==========================================================================

  function setupAppEvents() {
    // Botón mi ubicación
    btnMapaMiUbicacion.addEventListener('click', () => {
      MapModule.localizarUsuario(null, (msg) => showToast(msg, "warning"));
    });

    // Botón limpiar ruta
    btnMapaLimpiar.addEventListener('click', () => {
      detenerGuiaVoz(true);
      MapModule.limpiarRuta();
      resultadoRutaContainer.style.display = 'none';
      ultimaRutaCalculada = null;
      showToast("Ruta removida del mapa", "info");
    });

    // Drawer en móvil
    btnToggleSidebarMobile.addEventListener('click', () => {
      sidebarDrawer.classList.toggle('open');
      const abierto = sidebarDrawer.classList.contains('open');
      btnToggleSidebarMobile.textContent = abierto ? "Cerrar Panel" : "Abrir Panel";
    });
  }

  // ==========================================================================
  // 9. REGISTRO E INICIO DE SESIÓN
  // ==========================================================================

  async function setupAuthEvents() {
    const dialog = document.getElementById('auth-dialog');
    const btnOpen = document.getElementById('btn-auth-open');
    const btnClose = document.getElementById('btn-auth-close');
    const btnSwitch = document.getElementById('btn-auth-switch');
    const btnLogout = document.getElementById('btn-auth-logout');
    const loginForm = document.getElementById('form-login');
    const registerForm = document.getElementById('form-registro');
    const message = document.getElementById('auth-message');
    const title = document.getElementById('auth-title');
    const switchLabel = document.getElementById('auth-switch-label');
    const userName = document.getElementById('auth-user-name');
    const accountInfo = document.getElementById('profile-account-info');
    const profileSigninNote = document.getElementById('profile-signin-note');

    function renderAuthState() {
      const signedIn = Boolean(usuarioActual);
      userName.textContent = signedIn ? `Hola, ${usuarioActual.nombre}` : '';
      userName.hidden = !signedIn;
      btnOpen.hidden = signedIn;
      btnLogout.hidden = !signedIn;
      formReportar.hidden = !signedIn;
      reportLoginNotice.hidden = signedIn;
      communityAuthNotice.hidden = signedIn;
      accountInfo.hidden = !signedIn;
      profileSigninNote.hidden = signedIn;
      if (signedIn) {
        document.getElementById('profile-account-name').textContent = usuarioActual.nombre;
        document.getElementById('profile-account-email').textContent = usuarioActual.correo;
        const mobilityOption = Array.from(
          document.getElementById('perfil-usuario-defecto').options
        ).find((option) => option.value === usuarioActual.perfil_movilidad);
        document.getElementById('profile-account-mobility').textContent =
          mobilityOption ? mobilityOption.textContent : 'Movilidad general';
      }
      renderizarListaReportes(reportesCache);
      MapModule.renderReportes(reportesCache, handleConfirmarReporte);
    }

    function mostrarMensaje(texto) {
      message.textContent = texto;
      message.hidden = false;
    }

    function abrirDialogoAuth(mode) {
      const isRegister = mode === 'register';
      loginForm.hidden = isRegister;
      registerForm.hidden = !isRegister;
      title.textContent = isRegister ? 'Crear cuenta' : 'Iniciar sesión';
      switchLabel.textContent = isRegister ? '¿Ya tienes cuenta?' : '¿No tienes cuenta?';
      btnSwitch.textContent = isRegister ? 'Inicia sesión' : 'Regístrate';
      message.hidden = true;
      if (!dialog.open) dialog.showModal();
      const firstInput = (isRegister ? registerForm : loginForm).querySelector('input');
      if (firstInput) firstInput.focus();
    }

    abrirAuth = abrirDialogoAuth;
    btnOpen.addEventListener('click', () => abrirDialogoAuth('login'));
    document.getElementById('btn-report-login').addEventListener('click', () => {
      abrirDialogoAuth('login');
    });
    document.getElementById('btn-community-login').addEventListener('click', () => {
      abrirDialogoAuth('login');
    });
    btnClose.addEventListener('click', () => dialog.close());
    btnSwitch.addEventListener('click', () => {
      abrirDialogoAuth(registerForm.hidden ? 'register' : 'login');
    });

    loginForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      message.hidden = true;
      const submit = loginForm.querySelector('button[type="submit"]');
      submit.disabled = true;
      try {
        usuarioActual = await ApiService.iniciarSesion({
          correo: document.getElementById('login-correo').value.trim(),
          password: document.getElementById('login-password').value
        });
        aplicarPerfilMovilidad(usuarioActual.perfil_movilidad || 'estandar');
        renderAuthState();
        await refrescarReportes();
        loginForm.reset();
        dialog.close();
        showToast(`Bienvenido, ${usuarioActual.nombre}.`, 'success');
      } catch (error) {
        mostrarMensaje(error.message || 'No se pudo iniciar sesión.');
      } finally {
        submit.disabled = false;
      }
    });

    registerForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      message.hidden = true;
      const submit = registerForm.querySelector('button[type="submit"]');
      submit.disabled = true;
      try {
        usuarioActual = await ApiService.registrarUsuario({
          nombre: document.getElementById('registro-nombre').value.trim(),
          correo: document.getElementById('registro-correo').value.trim(),
          perfil_movilidad: document.getElementById('registro-perfil-movilidad').value,
          password: document.getElementById('registro-password').value
        });
        aplicarPerfilMovilidad(usuarioActual.perfil_movilidad || 'estandar');
        renderAuthState();
        await refrescarReportes();
        registerForm.reset();
        dialog.close();
        showToast(`Cuenta creada. ¡Bienvenido, ${usuarioActual.nombre}!`, 'success');
      } catch (error) {
        mostrarMensaje(error.message || 'No se pudo crear la cuenta.');
      } finally {
        submit.disabled = false;
      }
    });

    btnLogout.addEventListener('click', async () => {
      try {
        await ApiService.cerrarSesion();
        showToast('Sesión cerrada.', 'info');
      } catch (error) {
        console.warn('La sesión se cerró en este navegador, pero el servidor no respondió.', error);
        showToast('Sesión cerrada en este navegador.', 'info');
      } finally {
        usuarioActual = null;
        await refrescarReportes();
        renderAuthState();
      }
    });

    try {
      usuarioActual = await ApiService.obtenerUsuarioActual();
    } catch (error) {
      console.warn('No se pudo validar la sesión guardada.', error);
    }
    renderAuthState();
  }

  // ==========================================================================
  // 10. HELPERS ACCESIBLES Y VALIDACIONES
  // ==========================================================================

  function marcarInvalido(inputEl, errorId, mensaje) {
    inputEl.classList.add('is-invalid');
    const errEl = document.getElementById(errorId);
    if (errEl) {
      errEl.textContent = mensaje;
      errEl.classList.add('visible');
    }
  }

  function marcarValido(inputEl, errorId) {
    inputEl.classList.remove('is-invalid');
    const errEl = document.getElementById(errorId);
    if (errEl) {
      errEl.classList.remove('visible');
    }
  }

  function validarCampoRuta(selectEl, errorId) {
    if (selectEl.value) {
      marcarValido(selectEl, errorId);
    }
  }

  selectOrigen.addEventListener('change', () => validarCampoRuta(selectOrigen, 'error-origen'));
  selectDestino.addEventListener('change', () => validarCampoRuta(selectDestino, 'error-destino'));

  /**
   * Sistema de Notificaciones Accesibles (Toast)
   */
  function showToast(mensaje, tipo = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;

    const toast = document.createElement('div');
    toast.className = `toast toast-${tipo}`;
    toast.setAttribute('role', 'alert');

    let icono = 'ℹ️';
    if (tipo === 'success') icono = '✅';
    if (tipo === 'error') icono = '❌';
    if (tipo === 'warning') icono = '⚠️';

    const icon = document.createElement('span');
    icon.textContent = icono;
    const text = document.createElement('span');
    text.textContent = mensaje;
    toast.append(icon, text);

    container.appendChild(toast);

    // Auto-eliminar después de 4 segundos
    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(10px)';
      toast.style.transition = 'all 300ms ease';
      setTimeout(() => toast.remove(), 300);
    }, 4000);
  }
});
