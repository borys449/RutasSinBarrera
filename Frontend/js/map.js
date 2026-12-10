/**
 * ==========================================================================
 * Rutas Sin Barrera - Módulo de Mapa Interactivo (map.js)
 * Renderizado de capas con Leaflet, marcadores accesibles con SVGs,
 * trazado de rutas recomendadas por IA y geolocalización.
 * ==========================================================================
 */

const MapModule = (function () {
  let map = null;
  let layerLugares = null;
  let layerEscalerasBase = null;
  let layerReportes = null;
  let layerRuta = null;
  let layerGuiaVoz = null;
  let markerUbicacion = null;
  let markerCaminante = null;
  let markerClickTemporal = null;
  let guidanceClickCallback = null;

  // Punto de referencia del campus principal de ULEAM en Manta
  const CAMPUS_CENTER = [-0.9527, -80.7452];
  const DEFAULT_ZOOM = 17;

  /**
   * Genera un icono HTML accesible para Leaflet con SVG integrado.
   */
  function crearIconoAccesible(color, emojiIcono, etiqueta) {
    const html = `
      <div class="custom-map-pin" style="
        background-color: ${color};
        width: 32px;
        height: 32px;
        border-radius: 50% 50% 50% 0;
        transform: rotate(-45deg);
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 3px 6px rgba(0,0,0,0.35);
        border: 2px solid #ffffff;
      " aria-label="${etiqueta}">
        <span style="
          transform: rotate(45deg);
          font-size: 14px;
          display: flex;
          align-items: center;
          justify-content: center;
        ">${emojiIcono}</span>
      </div>
    `;

    return L.divIcon({
      html: html,
      className: 'map-custom-div-icon',
      iconSize: [32, 32],
      iconAnchor: [16, 32],
      popupAnchor: [0, -32]
    });
  }

  /**
   * Inicializa el mapa de Leaflet y sus capas base.
   */
  function init(mapElementId = 'map') {
    if (map !== null) return;

    // Crear mapa
    map = L.map(mapElementId, {
      zoomControl: true,
      minZoom: 15,
      maxZoom: 19
    }).setView(CAMPUS_CENTER, DEFAULT_ZOOM);

    // Capa de losetas (Tiles OpenStreetMap)
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors | RutaSinBarreras',
      maxZoom: 19
    }).addTo(map);

    // Inicializar grupos de capas
    layerLugares = L.layerGroup().addTo(map);
    layerEscalerasBase = L.layerGroup().addTo(map);
    layerReportes = L.layerGroup().addTo(map);
    layerRuta = L.layerGroup().addTo(map);
    layerGuiaVoz = L.layerGroup().addTo(map);

    // Oyente para clics en el mapa
    map.on('click', handleMapClick);

    // Mover controles de zoom a esquina inferior accesible si es necesario
    map.zoomControl.setPosition('topright');
  }

  /**
   * Manejador de clics en el mapa para ubicar obstáculos o puntos.
   */
  function handleMapClick(e) {
    const { lat, lng } = e.latlng;
    
    // Si la pestaña actual es la de reportar obstáculo, fijar coordenadas
    const inputCoord = document.getElementById('reporte-coordenadas');
    const tabReportar = document.getElementById('tab-reportar');

    if (inputCoord && tabReportar && tabReportar.getAttribute('aria-selected') === 'true') {
      inputCoord.value = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
      inputCoord.classList.remove('is-invalid');
      const err = document.getElementById('error-reporte-ubicacion');
      if (err) err.classList.remove('visible');

      // Colocar o mover marcador temporal de reporte
      if (markerClickTemporal) {
        map.removeLayer(markerClickTemporal);
      }
      markerClickTemporal = L.marker([lat, lng], {
        icon: crearIconoAccesible('#ed6c02', '📍', 'Punto de reporte seleccionado'),
        draggable: true
      }).addTo(map);

      markerClickTemporal.on('dragend', function (event) {
        const pos = event.target.getLatLng();
        inputCoord.value = `${pos.lat.toFixed(5)}, ${pos.lng.toFixed(5)}`;
      });

      markerClickTemporal.bindPopup("<b>Ubicación seleccionada para reporte</b><br>Arrastra este marcador para ajustar la posición precisa.").openPopup();
      A11yModule.announce(`Coordenadas fijadas en el mapa: ${lat.toFixed(4)}, ${lng.toFixed(4)}`);
      return;
    }

    if (typeof guidanceClickCallback === 'function') {
      guidanceClickCallback(lat, lng);
    }
  }

  /**
   * Renderiza los puntos de interés y lugares accesibles del campus.
   */
  function renderLugares(lugares, onSelectOrigen, onSelectDestino) {
    if (!layerLugares) return;
    layerLugares.clearLayers();

    lugares.forEach(lugar => {
      let color = '#1976d2';
      let icono = '🏛️';

      if (lugar.categoria === 'campus') {
        color = '#1565c0';
        icono = '🎓';
      } else if (lugar.categoria === 'acceso') {
        color = '#0288d1';
        icono = '🚪';
      } else if (lugar.categoria === 'rampa') {
        color = '#0288d1';
        icono = '♿';
      } else if (lugar.categoria === 'ascensor') {
        color = '#00838f';
        icono = '🛗';
      } else if (lugar.categoria === 'bano') {
        color = '#7e22ce';
        icono = '🚻';
      } else if (lugar.categoria === 'descanso') {
        color = '#2e7d32';
        icono = '🌳';
      } else if (lugar.categoria === 'biblioteca') {
        color = '#6d4c41';
        icono = '📚';
      }

      const marker = L.marker(lugar.coordenadas, {
        icon: crearIconoAccesible(color, icono, lugar.nombre),
        title: lugar.nombre
      });

      // Contenido enriquecido y accesible del popup
      const popupHtml = `
        <div style="min-width: 190px; font-family: inherit;">
          <h4 style="margin: 0 0 4px 0; font-size: 0.95rem; color: #0f172a;">${lugar.nombre}</h4>
          <p style="margin: 0 0 8px 0; font-size: 0.8rem; color: #475569;">${lugar.descripcion}</p>
          <div style="display: flex; gap: 4px; margin-top: 6px;">
            <button type="button" class="btn btn-primary btn-sm btn-popup-origen" data-id="${lugar.id}" style="flex:1; font-size:0.75rem; padding: 4px 6px;">
              Desde aquí
            </button>
            <button type="button" class="btn btn-secondary btn-sm btn-popup-destino" data-id="${lugar.id}" style="flex:1; font-size:0.75rem; padding: 4px 6px;">
              Hasta aquí
            </button>
          </div>
        </div>
      `;

      marker.bindPopup(popupHtml);

      marker.on('popupopen', () => {
        const btnOrig = document.querySelector(`.btn-popup-origen[data-id="${lugar.id}"]`);
        const btnDest = document.querySelector(`.btn-popup-destino[data-id="${lugar.id}"]`);

        if (btnOrig && onSelectOrigen) {
          btnOrig.onclick = () => {
            onSelectOrigen(lugar.id);
            marker.closePopup();
          };
        }
        if (btnDest && onSelectDestino) {
          btnDest.onclick = () => {
            onSelectDestino(lugar.id);
            marker.closePopup();
          };
        }
      });

      layerLugares.addLayer(marker);
    });
  }

  /**
   * Renderiza los puntos base permanentes de escaleras en el campus ULEAM.
   */
  function renderEscalerasBase(escaleras) {
    if (!layerEscalerasBase) return;
    layerEscalerasBase.clearLayers();

    (escaleras || []).forEach(esc => {
      const marker = L.marker(esc.coordenadas, {
        icon: crearIconoAccesible('#991b1b', '🪜', `${esc.titulo} (Escalera base)`),
        title: esc.titulo
      });

      const popupHtml = `
        <div style="min-width: 210px; font-family: inherit;">
          <h4 style="margin: 0 0 4px 0; font-size: 0.95rem; color: #991b1b;">🪜 ${esc.titulo}</h4>
          <span class="badge badge-confidence-high" style="display:inline-block; margin-bottom:6px;">
            Punto base verificado (100%)
          </span>
          <p style="margin: 0 0 6px 0; font-size: 0.8rem; color: #334155;">${esc.descripcion}</p>
          <div style="font-size: 0.72rem; color: #64748b;">
            Evitada automáticamente en rutas para silla de ruedas, adulto mayor, bastón y baja visión.
          </div>
        </div>
      `;

      marker.bindPopup(popupHtml);
      layerEscalerasBase.addLayer(marker);
    });
  }

  /**
   * Renderiza los reportes comunitarios de obstáculos en el mapa.
   */
  function renderReportes(reportes, onVotarVeracidad, onVotarAfectacion) {
    if (!layerReportes) return;
    layerReportes.clearLayers();

    reportes.forEach(rep => {
      let color = '#d32f2f'; // Crítico por defecto
      let icono = '⚠️';

      const sev = (rep.severidad || 'moderado').toLowerCase();
      if (sev === 'moderado') color = '#ed6c02';
      if (sev === 'leve') color = '#22c55e';

      const marker = L.marker(rep.coordenadas, {
        icon: crearIconoAccesible(color, icono, `Obstáculo: ${rep.titulo}`),
        title: rep.titulo
      });

      const votosPos = rep.votosPositivos ?? rep.confirmaciones ?? 1;
      const votosNeg = rep.votosNegativos ?? 0;
      const votosAfect = rep.votosAfectacion || { leve: 0, moderado: 0, critico: 0 };
      const autor = rep.creadorNombre || 'Comunidad ULEAM';

      const popupHtml = `
        <div style="min-width: 230px; font-family: inherit;">
          <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px;">
            <h4 style="margin: 0; font-size: 0.95rem; color: #b91c1c;">⚠️ ${rep.titulo}</h4>
          </div>
          <div style="font-size: 0.72rem; color: #64748b; margin: 2px 0;">
            👤 Reportado por: <strong>${autor}</strong>
          </div>
          <div style="display: flex; gap: 4px; margin: 4px 0; flex-wrap: wrap;">
            <span class="badge badge-obstaculo">
              Afectación: ${sev.toUpperCase()}
            </span>
            <span class="badge badge-confidence-mid">
              ${sev === 'leve' ? '⚠️ Aviso si coincide con la ruta' : '🛣️ Se evita si coincide con la ruta'}
            </span>
          </div>
          <p style="margin: 4px 0 6px 0; font-size: 0.8rem; color: #334155;">${rep.descripcion}</p>
          <div style="font-size: 0.72rem; color: #64748b; margin-bottom: 6px;">
            Confiabilidad: <strong>${rep.confianza}%</strong> (${votosPos} a favor / ${votosNeg} en contra)
          </div>

          <div style="font-size: 0.72rem; font-weight: 700; color: #475569; margin-bottom: 3px;">
            Validar veracidad (¿Es real?):
          </div>
          <div style="display: flex; gap: 4px; margin-bottom: 6px;">
            <button type="button" class="btn btn-vote-pos btn-xs btn-popup-vote-pos" data-id="${rep.id}" style="flex:1;">
              👍 Sí (${votosPos})
            </button>
            <button type="button" class="btn btn-vote-neg btn-xs btn-popup-vote-neg" data-id="${rep.id}" style="flex:1;">
              👎 No (${votosNeg})
            </button>
          </div>

          <div style="font-size: 0.72rem; font-weight: 700; color: #475569; margin-bottom: 3px;">
            Calificar afectación:
          </div>
          <div style="display: flex; gap: 3px;">
            <button type="button" class="btn-sev-chip chip-leve ${sev === 'leve' ? 'active-chip' : ''} btn-popup-sev" data-id="${rep.id}" data-sev="leve">
              🟢 Leve (${votosAfect.leve || 0})
            </button>
            <button type="button" class="btn-sev-chip chip-moderado ${sev === 'moderado' ? 'active-chip' : ''} btn-popup-sev" data-id="${rep.id}" data-sev="moderado">
              🟡 Mod (${votosAfect.moderado || 0})
            </button>
            <button type="button" class="btn-sev-chip chip-critico ${sev === 'critico' ? 'active-chip' : ''} btn-popup-sev" data-id="${rep.id}" data-sev="critico">
              🔴 Crít (${votosAfect.critico || 0})
            </button>
          </div>
        </div>
      `;

      marker.bindPopup(popupHtml);

      marker.on('popupopen', () => {
        // Alertas sensoriales al abrir un obstáculo
        A11yModule.vibrateObstacleAlert();
        
        const btnPos = document.querySelector(`.btn-popup-vote-pos[data-id="${rep.id}"]`);
        if (btnPos && onVotarVeracidad) {
          btnPos.onclick = async () => {
            await onVotarVeracidad(rep.id, true);
            marker.closePopup();
          };
        }

        const btnNeg = document.querySelector(`.btn-popup-vote-neg[data-id="${rep.id}"]`);
        if (btnNeg && onVotarVeracidad) {
          btnNeg.onclick = async () => {
            await onVotarVeracidad(rep.id, false);
            marker.closePopup();
          };
        }

        const btnsSev = document.querySelectorAll(`.btn-popup-sev[data-id="${rep.id}"]`);
        btnsSev.forEach(btn => {
          btn.onclick = async () => {
            const nivel = btn.getAttribute('data-sev');
            if (onVotarAfectacion) {
              await onVotarAfectacion(rep.id, nivel);
              marker.closePopup();
            }
          };
        });
      });

      layerReportes.addLayer(marker);
    });
  }

  /**
   * Traza visualmente en el mapa la polilínea accesible recomendada por la IA.
   */
  function trazarRuta(coordenadas) {
    if (!layerRuta) return;
    layerRuta.clearLayers();

    if (!coordenadas || coordenadas.length === 0) return;

    // Línea base con contraste alto (borde blanco y línea azul marino gruesa)
    const polylineContorno = L.polyline(coordenadas, {
      color: '#ffffff',
      weight: 10,
      opacity: 0.95,
      lineCap: 'round',
      lineJoin: 'round'
    });

    const polylinePrincipal = L.polyline(coordenadas, {
      color: '#0284c7',
      weight: 6,
      opacity: 1,
      dashArray: '8, 8', // Estilo punteado accesible para distinguir tipo de trazo
      lineCap: 'round',
      lineJoin: 'round'
    });

    layerRuta.addLayer(polylineContorno);
    layerRuta.addLayer(polylinePrincipal);

    // Marcador de inicio (Verde) y fin (Azul)
    const markerInicio = L.circleMarker(coordenadas[0], {
      radius: 9,
      fillColor: '#16a34a',
      color: '#ffffff',
      weight: 3,
      fillOpacity: 1
    }).bindPopup("<b>Punto de Partida</b>");

    const markerFin = L.circleMarker(coordenadas[coordenadas.length - 1], {
      radius: 9,
      fillColor: '#2563eb',
      color: '#ffffff',
      weight: 3,
      fillOpacity: 1
    }).bindPopup("<b>Destino Accesible</b>");

    layerRuta.addLayer(markerInicio);
    layerRuta.addLayer(markerFin);

    // Ajustar el zoom para encuadrar la ruta completa
    const bounds = L.latLngBounds(coordenadas);
    map.fitBounds(bounds, { padding: [50, 50] });

    // Mostrar botón de limpiar ruta
    const btnLimpiar = document.getElementById('btn-mapa-limpiar-ruta');
    if (btnLimpiar) btnLimpiar.style.display = 'inline-flex';
  }

  /**
   * Actualiza el marcador en vivo de la persona guiada por IA y permite arrastrarlo en pruebas.
   */
  function actualizarPosicionGuia(lat, lng, estado = 'en_ruta', mensaje = '', onWalkerDrag = null) {
    if (!map || !layerGuiaVoz) return;

    const colorPorEstado = {
      en_ruta: '#0284c7',
      proximo_giro: '#2563eb',
      desviado: '#d97706',
      recalculado: '#7c3aed',
      alerta_barrera: '#dc2626',
      llegada: '#16a34a'
    };
    const iconoPorEstado = {
      en_ruta: '🚶',
      proximo_giro: '↪️',
      desviado: '⚠️',
      recalculado: '🔄',
      alerta_barrera: '🪜',
      llegada: '🏁'
    };

    const color = colorPorEstado[estado] || '#0284c7';
    const icono = iconoPorEstado[estado] || '🚶';
    const divIcon = crearIconoAccesible(color, icono, 'Posición actual en guía de voz');

    if (!markerCaminante) {
      markerCaminante = L.marker([lat, lng], {
        icon: divIcon,
        draggable: typeof onWalkerDrag === 'function',
        zIndexOffset: 1000
      });
      if (typeof onWalkerDrag === 'function') {
        markerCaminante.on('dragend', (ev) => {
          const pos = ev.target.getLatLng();
          onWalkerDrag(pos.lat, pos.lng);
        });
      }
      layerGuiaVoz.addLayer(markerCaminante);
    } else {
      markerCaminante.setLatLng([lat, lng]);
      markerCaminante.setIcon(divIcon);
      if (markerCaminante.dragging) {
        if (typeof onWalkerDrag === 'function') {
          markerCaminante.dragging.enable();
        } else {
          markerCaminante.dragging.disable();
        }
      }
    }

    if (mensaje) {
      markerCaminante.bindPopup(`<b>Guía IA (${estado.replace('_', ' ').toUpperCase()})</b><br>${mensaje}`);
    }
  }

  function limpiarPosicionGuia() {
    if (layerGuiaVoz) {
      layerGuiaVoz.clearLayers();
    }
    markerCaminante = null;
  }

  function setGuidanceClickHandler(callback) {
    guidanceClickCallback = typeof callback === 'function' ? callback : null;
  }

  /**
   * Limpia el trazado de la ruta activa en el mapa.
   */
  function limpiarRuta() {
    if (layerRuta) {
      layerRuta.clearLayers();
    }
    limpiarPosicionGuia();
    guidanceClickCallback = null;
    const btnLimpiar = document.getElementById('btn-mapa-limpiar-ruta');
    if (btnLimpiar) btnLimpiar.style.display = 'none';
    
    A11yModule.announce("Ruta limpiada del mapa.");
  }

  /**
   * Centra la vista en unas coordenadas específicas.
   */
  function centrarEn(lat, lng, zoom = 18) {
    if (map) {
      map.setView([lat, lng], zoom, { animate: true });
    }
  }

  /**
   * Localiza y marca la posición del usuario en el mapa vía Geolocation API.
   */
  function localizarUsuario(onExito, onError) {
    if (!('geolocation' in navigator)) {
      if (onError) onError("La geolocalización no es compatible con tu navegador.");
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const { latitude, longitude } = pos.coords;
        if (markerUbicacion) {
          map.removeLayer(markerUbicacion);
        }

        markerUbicacion = L.circleMarker([latitude, longitude], {
          radius: 10,
          fillColor: '#0284c7',
          color: '#ffffff',
          weight: 3,
          fillOpacity: 1
        }).addTo(map);

        markerUbicacion.bindPopup("<b>Estás aquí</b>").openPopup();
        map.setView([latitude, longitude], 18);

        if (onExito) onExito(latitude, longitude);
        A11yModule.announce("Ubicación actual centrada en el mapa.");
      },
      (err) => {
        console.warn("Error obteniendo ubicación:", err.message);
        // Fallback a coordenadas del campus central para pruebas
        centrarEn(CAMPUS_CENTER[0], CAMPUS_CENTER[1], DEFAULT_ZOOM);
        if (onError) onError("No se pudo obtener la ubicación GPS (permiso denegado o fuera de rango).");
      },
      { timeout: 7000, enableHighAccuracy: true }
    );
  }

  return {
    init,
    renderLugares,
    renderEscalerasBase,
    renderReportes,
    trazarRuta,
    limpiarRuta,
    actualizarPosicionGuia,
    limpiarPosicionGuia,
    setGuidanceClickHandler,
    centrarEn,
    localizarUsuario
  };
})();
