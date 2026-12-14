# Casa Panel

Un panel propio dentro de Home Assistant, pensado para dos personas:

- **El usuario** ve su casa en lenguaje claro: resumen, estancias, luces, clima, persianas, accesos y energía. Nada de menús de HA.
- **El instalador** (cualquier usuario *administrador* de HA) tiene una pestaña extra, **Instalador**, para dejar la casa a punto sin tocar ficheros.

Es una **integración de HA** (se instala con HACS), no una web aparte: usa la sesión del usuario, así que no hay tokens ni contraseñas en el código.

Probado contra **Home Assistant 2026.12** (mínimo exigido en `hacs.json`).

## Por qué escala

Un solo código para todas las casas. Lo que cambia entre instalaciones se resuelve solo o se ajusta desde el panel:

| Cambia entre casas | Cómo se resuelve |
|---|---|
| Qué dispositivos hay | **Autodescubrimiento**: lee entidades y áreas de HA. La navegación solo muestra las categorías que existen (una casa sin persianas no ve «Persianas»). |
| Cómo se llaman / dónde están | Usa las **áreas** de HA. El instalador puede renombrar y reasignar estancia por dispositivo. |
| Qué se enseña | El instalador marca/desmarca cada dispositivo. Sensores técnicos y entidades de diagnóstico quedan ocultos por defecto. |
| Sensor de consumo / solar | Se elige en la pestaña Ajustes del Instalador. |
| Tipos de dispositivo y paneles | El instalador crea sus propios **tipos** (con icono) y clasifica los dispositivos; cada tipo aparece como panel en el menú. |
| Termostatos mixtos | **Grupos**: dos o más termostatos se muestran como uno solo (p. ej. los dos radiadores de una estancia). |
| Termostatos virtuales | Un calentador (interruptor/ventilador) controlado por una o varias sondas, creado desde el Instalador sin tocar YAML. |
| Fondo de cada estancia | Una foto por estancia, subida desde el Instalador. |
| Mosquitto, Zigbee2MQTT, Tailscale | Se instalan desde la integración o la pestaña **Servicios** (solo con Supervisor). |
| Copiar una casa a otra | **Descargar JSON / Aplicar JSON** en la pestaña Copia. Lo que no exista allí se ignora. |

Actualizar todas las casas = publicar una versión nueva en GitHub; HACS avisa (o actualiza) en cada instalación. Su configuración se conserva porque vive en el almacenamiento de HA, no en el código.

## Instalación (por casa, ~2 min)

1. En HACS: *Repositorios personalizados* → añade `https://github.com/javipablo0408/casa-panel` (categoría *Integración*) → instalar.
2. Reinicia Home Assistant.
3. *Ajustes › Dispositivos y servicios › Añadir integración › Casa Panel*. En Home Assistant OS ofrece instalar **Mosquitto, Zigbee2MQTT y Tailscale** (casillas marcadas por defecto; solo salen los que falten).
4. Aparece **Casa** en la barra lateral. Entra como administrador → pestaña **Instalador**.

### Instalación de servicios

Necesita Supervisor (Home Assistant OS o Supervised). Se hace en segundo plano y se sigue en **Instalador › Servicios**:

- **Mosquitto**: se instala, arranca y se conecta solo a Home Assistant (acepta el descubrimiento MQTT).
- **Zigbee2MQTT**: se instala y recibe las credenciales MQTT de Mosquitto. Si hay un único adaptador USB-serie se usa solo; si hay varios, eliges; si no hay ninguno, queda instalado sin arrancar hasta que lo elijas en Servicios.
- **Tailscale**: se instala y arranca; el inicio de sesión lo haces tú en el panel de Servicios.
- **Es seguro repetirlo**: lo que ya está instalado no se reinstala ni se reinicia, y nunca se sobrescribe la configuración existente de Zigbee2MQTT.
- En instalaciones sin Supervisor (Docker puro) la pestaña lo indica y no hace nada.

## Termostatos virtuales

En **Instalador › Termostatos** eliges nombre, calentador y sondas, y se crea al instante con las piezas oficiales de HA: el *termostato genérico* y, si hay varias sondas, un auxiliar de *media* («Mín./máx.»). Se elige un **tipo de instalación**, que fija valores de partida pensados para ese caso (todos editables):

| Tipo | Modo | Tolerancia | Ciclo mínimo | Rango | Consigna inicial |
|---|---|---|---|---|---|
| Radiadores | Calefacción | 0,3° | 3 min | 7–30° | 21° |
| Suelo radiante | Calefacción | 0,5° | 10 min | 10–30° | 21° |
| Fancoil | Calefacción o frío | 0,5° | 3 min | 16–30° | 22° / 24° |
| Aire acondicionado | Frío (o calefacción) | 0,5° | 5 min (protege el compresor) | 16–30° | 24° / 21° |

Además: sondas (una o la media de varias), estancia, paso de consigna de 0,5° y consigna inicial (HA crearía el termostato en su mínimo y con paso de 0,1°).

**Límites del termostato genérico de HA** (está congelado y no los admite): un solo modo por termostato (calefacción *o* frío, no automático), el «calentador» ha de ser un interruptor o ventilador (no una entidad de clima), y no gestiona velocidades de ventilador. Un aire acondicionado o fancoil que ya sea una entidad de clima propia no se puede mandar con él.

- Nace **apagado**: no activa el calentador hasta que lo pongas en marcha.
- Casa Panel solo recuerda y borra lo que él mismo creó (lo guarda en su propio almacén, que el navegador no puede escribir); «Eliminar» quita el termostato y su media de sondas.
- Si HA rechaza algo a mitad de camino, no queda ningún auxiliar huérfano.
- Para cambiar un termostato ya creado: eliminarlo y crearlo de nuevo.

## El Instalador

Pestañas: **Resumen** (puesta en marcha y avisos), **Estancias** (crear y poner fondo), **Dispositivos** (filtrar, ocultar, renombrar, asignar estancia en bloque), **Tipos**, **Termostatos** (grupos y termostatos virtuales), **Zigbee** (si hay Zigbee2MQTT: emparejar, renombrar, quitar, estancia), **Servicios**, **Ajustes** y **Copia**. Los termostatos tienen histórico («Ver gráficas») con rangos de 1 hora a 1 mes.

## Qué sabe manejar

Luces (con brillo), clima y termostatos (consigna, modo, estado), persianas y puertas de garaje (abrir/parar/cerrar/posición), cerraduras (con confirmación al abrir), interruptores/enchufes/ventiladores, escenas y scripts, sensores de temperatura/humedad/potencia/energía y sensores de apertura, movimiento, humo, fugas… Cualquier otra entidad se puede añadir a mano desde el instalador.

## Seguridad

La pestaña Instalador solo se muestra a administradores, y **además** el backend rechaza `casa_panel/set_config` a cualquier usuario no administrador. Un usuario normal puede manejar lo que se muestra, pero no cambiar la configuración.

## Desarrollo

```
custom_components/casa_panel/   integración (backend Python + frontend en frontend/casa-panel.js)
dev/index.html                  simulador de HA para ver el panel sin HA (?admin=0, ?dark=1, ?vacio=1, ?z2m=1, ?svc=1|2|nosup, ?serial=2)
tests/                          pruebas del backend contra HA real
```

- Simulador: `python -m http.server 8765` en esta carpeta y abre `http://localhost:8765/dev/index.html`.
- Pruebas del backend: necesitan **Linux** (HA usa `fcntl`) y Python ≥ 3.14. Corren solas en GitHub Actions (`.github/workflows/tests.yml`); en local: `pip install pytest-homeassistant-custom-component && pytest`.
- `tests/test_services.py` y `tests/test_virtual.py` no necesitan el plugin de HA: `python tests/test_virtual.py` (con `homeassistant` instalado) corre sus pruebas contra un HA/Supervisor simulado. Se ejecutaron con HA 2026.12.2 y pasan (9 de servicios, 8 de termostatos virtuales).
- Estado de verificación: el frontend se probó en navegador con el simulador y con una instalación real (solo lectura). Las pruebas de `tests/test_casa_panel.py` **aún no se han ejecutado** (necesitan Linux y el plugin oficial, que va por detrás de HA). **La instalación de servicios y la creación de termostatos virtuales no se han probado de punta a punta contra un HA real**: solo contra simuladores, y los datos que envían sí se validaron contra los esquemas reales de los flujos de HA 2026.12.2.

## Limitaciones actuales

- Las entidades se agrupan por **áreas de HA**; asegúrate de tenerlas bien definidas en cada casa.
- Dispositivos con controles muy específicos (p. ej. aerotermia con muchos parámetros) aparecen como entidades genéricas. El siguiente paso previsto son «tarjetas especializadas» opcionales por tipo de dispositivo, activables desde el instalador.
- La configuración es global a la instalación (no por usuario).
