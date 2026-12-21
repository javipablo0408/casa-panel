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
| Termostatos virtuales | Radiadores, suelo radiante, fancoil y aire acondicionado con sus modos (calefacción, refrigeración, ventilador), una o varias sondas y sus salidas, creados desde el Instalador sin tocar YAML. |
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

En **Instalador › Termostatos** eliges un **tipo de instalación**, un nombre, las salidas y las sondas, y el termostato se crea al instante. Cada tipo ofrece **sus modos** y fija valores de partida pensados para ese caso (todos editables):

> **Por ahora el asistente solo ofrece radiadores y suelo radiante.** Fancoil y aire acondicionado siguen soportados por el backend y sus pruebas, pero están ocultos (`VT_ENABLED` en `casa-panel.js`).

| Tipo | Modos | Tolerancia | Ciclo mínimo | Rango | Consigna calor / frío |
|---|---|---|---|---|---|
| Radiadores | Calefacción | 0,3° | 3 min | 7–30° | 21° |
| Suelo radiante | Calefacción, refrigeración | 0,5° | 10 min | 10–30° | 21° / 24° |
| Fancoil | Calefacción, refrigeración, ventilador | 0,5° | 3 min | 16–30° | 22° / 24° |
| Aire acondicionado | Calefacción, refrigeración | 0,5° | 5 min (protege el compresor) | 16–30° | 21° / 24° |

**Salidas.** Cada modo gobierna un interruptor, enchufe, ventilador o `input_boolean`: una salida de **calefacción**, otra de **refrigeración** (o la misma, para un aire con un único relé) y, en el fancoil, una de **ventilador**. El ventilador acompaña a la válvula en calor y frío y funciona solo en el modo ventilador. Con varias sondas se usa su **media**, ignorando las que no responden.

Es un termostato propio de Casa Panel (no el genérico de HA, que solo admite un modo): una entidad `climate` con los modos que tenga el tipo, una consigna por modo y la lógica de decisión aparte en `engine.py`, probada sin Home Assistant.

**Seguridad de las salidas**
- Nace **apagado**: no activa nada hasta que lo pongas en marcha.
- Sin lectura válida de ninguna sonda, **apaga las salidas** (un calentador sin vigilancia es peor que uno apagado).
- Ciclo mínimo entre cambios para no abrir y cerrar válvulas ni forzar compresores; al arrancar Home Assistant cuenta como «recién cambiado», así que no enciende nada antes de ese tiempo. Apagar por modo o por falta de sondas no espera nunca.
- Al cambiar de modo se apaga la salida del anterior, y calor y frío nunca están activos a la vez.
- Al eliminarlo se apagan sus salidas, para no dejar una calefacción encendida sin termostato.
- Casa Panel solo recuerda y borra lo que él mismo creó (lo guarda en su propio almacén, que el navegador no puede escribir).

**Salidas Modbus y relés de ESP32.** Las bobinas Modbus y los relés de ESPHome llegan a Home Assistant como `switch`, y el termostato los maneja como cualquier otra salida. Está pensado para que sus fallos no engañen:
- Si la salida está **desconectada** (`unavailable`/`unknown`: ESP32 apagado, bus Modbus caído) no se le manda nada, no aparenta que calienta o enfría, y el termostato muestra el aviso en la lista y en su atributo `problem`. Al volver la conexión retoma el control solo.
- Si una orden **no se refleja** en la salida pasados 90 s (escritura Modbus fallida, relé que no responde) también avisa, y la orden se reenvía: la decisión parte siempre del estado real de la salida, no de lo que el termostato cree haber hecho (un ESP32 que reinicia deja el relé apagado y se vuelve a encender solo).
- Las **sondas Modbus sin `device_class`** (lo habitual en YAML) se aceptan si miden en °C, °F o K.

**Límites**
- Maneja salidas de tipo interruptor, ventilador o `input_boolean`. Un aire o fancoil que **ya sea una entidad de clima** (por ejemplo un aire inteligente con su integración) no se puede mandar con él.
- No gestiona velocidades de ventilador ni modo automático.
- Los termostatos creados con la versión 0.5.x (termostato genérico de HA) siguen listándose y se pueden eliminar; los nuevos usan el motor propio.
- Para cambiar uno ya creado: eliminarlo y crearlo de nuevo.

## Cerebro de calefacción y perfiles de máquina (en desarrollo)

El algoritmo de calefacción de la instalación de referencia (demanda por zonas con histéresis aprendida, precalentado, curva de impulsión, arranque según el depósito) está portado a Python una sola vez para **N zonas**, y lo que cambia de una máquina a otra se separa en un **perfil** (un JSON en `custom_components/casa_panel/profiles/`).

| Pieza | Qué es |
|---|---|
| `brain.py` | La lógica, pura (sin Home Assistant). Recibe zonas y estado de la máquina, devuelve qué hacer. |
| `profile.py` | El contrato del perfil: roles (marcha, modo, consigna de impulsión, sondas…), cuáles son opcionales, límites y estado `verified` / `theoretical`. Valida perfiles y mapeos. |
| `profiles/haier_r290.json` | Primera máquina, con los valores de la instalación de referencia. |
| `profiles/generic.json` | Marcha/paro y, si la hay, consigna de impulsión. Conservador y **teórico**. |

- **Los roles opcionales degradan, no rompen:** sin temperatura exterior usa la impulsión fija del perfil; sin depósito se salta esa lógica; sin consigna de impulsión solo manda marcha y paro.
- **Seguridad:** la impulsión que se escribe siempre queda dentro de los límites del perfil y en pasos de la máquina, y una lectura rota (`nan`, `inf`, no disponible) nunca llega a una consigna.
- **Los valores aprendidos** (rampas, overshoot, adelanto de precalentado) **no** van en el perfil: cada casa aprende los suyos.
- **Añadir una máquina:** copia `generic.json`, ajusta roles y límites con la ficha técnica y déjala como `theoretical` hasta comprobarla en una instalación real. Una máquina que no se ha visto no se mapea de memoria.

### Configurar el algoritmo desde el Instalador

**Instalador › Calefacción** tiene cinco subpestañas: **En vivo**, **Máquina**, **Zonas**, **Algoritmo** y **Datos de la casa**. Cada variable del algoritmo se puede indicar por casa, sin helpers de YAML:

- **Máquina:** perfil y entidades de cada rol (marcha, consigna de impulsión, temperaturas, modo…).
- **Zonas:** no se dan de alta aparte. En **Instalador › Termostatos** cada termostato tiene la casilla **Pide calor** (en sus **Ajustes**, bajo «Calefacción central»): al marcarla se crea su zona, con su sonda y su consigna, y se guarda al momento; el botón **Ajuste** lleva a esta pestaña, donde se afinan su curva, datos aprendidos y horario. Las zonas anteriores a esto se reconocen solas por compartir la consigna con un termostato. Cambiar la lista de zonas desarma el control real, como cualquier cambio de configuración de calefacción.
- **Previsión:** lee la previsión por horas de una entidad de tiempo de Home Assistant (Met.no, AEMET…), sin clave ni coste, cada 30 minutos con `weather.get_forecasts`. Muestra la temperatura a +3 h y +6 h, la mínima y la máxima de 12 h, la nubosidad y un índice de sol esperado (altura del sol con la nubosidad prevista; es una estimación, sin orientación de ventanas, y hoy solo se muestra). Con la casilla apagada el cálculo es idéntico al de siempre y se ve al lado cuánto cambiaría la curva de impulsión; encendida, la curva usa una mezcla de la temperatura de ahora y la prevista (peso de 0 a 1) y la temperatura a +3 h entra en el límite de demanda, salvo que hayas enlazado tú esa entidad. Una previsión de más de 3 horas se ignora. No se ha medido ningún ahorro de energía.
- **Precalentado con previsión y sol:** cada zona aprende cuánto tarda en llegar a su consigna (su adelanto de precalentado). Con la casilla encendida, ese adelanto se estira si la previsión dice que va a hacer más frío y se recorta si va a hacer más calor. Si además indicas la fachada con más cristal de la zona y cuánto cristal tiene, el sol directo previsto lo recorta hasta un 25 %. El ajuste total queda entre el 60 % y el 150 % de lo aprendido; esos coeficientes son una elección razonable, no un valor medido. Una zona que aún no ha aprendido su adelanto no se toca. Apagado, el panel enseña qué cambiaría.
- **Ahorro medido:** con un contador de energía acumulada en kWh (se lee en cada ciclo, no se escucha), cada día se anota la energía consumida y los grados-día de calefacción (bajo 18 °C de media). Se compara kWh por grado-día entre los días con la previsión en uso y los días sin ella. No da cifra hasta tener 7 días de cada tipo y la marca como provisional hasta 14. Solo corrige el frío exterior, no la ocupación, el agua caliente, la fotovoltaica ni las tarifas.
- **Algoritmo:** estación (por entidad o fija), curva de impulsión (activada, desactivada o automática) y todos los umbrales: depósito, escritura de la consigna, límites de impulsión, curva y tabla del límite de demanda. Lo que se deja vacío usa el valor del perfil, que se ve en gris. Cada valor propio tiene su botón «Restablecer».
- **Datos de la casa:** entidades opcionales para comparar con una automatización que ya funcione. Si una entidad de la curva está enlazada y disponible, manda sobre el valor de la casa; si no, se usa el valor de la casa.

Los ajustes se validan en el servidor sobre el perfil ya con ellos aplicados: fuera de rango, no numérico (`nan`, texto, booleano), impulsión mínima mayor que la máxima, impulsión fija fuera de sus límites, tabla de demanda no creciente… se rechazan con el motivo. Una casa solo guarda lo que cambia respecto al perfil.

### Modo sombra

En **Instalador › Calefacción** se enlaza la máquina (eligiendo un perfil), las zonas y, si se quiere, los datos de la instalación (estación, aprendizaje, horario, curva). Al activar el **modo sombra** el cerebro lee esas entidades cada 30 s y ante cada cambio, calcula qué haría y lo compara con lo que hace el sistema actual: marcha y paro, impulsión y, si hay con qué calcularla, la curva. La pestaña enseña los contadores (ciclos, % de coincidencia), el último cálculo lado a lado y las últimas diferencias. Los contadores se guardan y sobreviven a un reinicio.

- **En sombra no escribe nada, y no hay forma de que lo haga:** `heating.py` no llama a ningún servicio (la única escritura posible está aislada en `active.py`, ver «Control real de la aerotermia»), hay una prueba que lo comprueba en el código, y otra que ejecuta el modo sombra con las llamadas a servicios y a estados bloqueadas. La configuración solo acepta `off` y `shadow`; el control real no se guarda: se arma a mano.
- **Un ciclo con lecturas que faltan no cuenta:** se enseña qué falta, pero no entra en los porcentajes.
- **Apagar** conserva la configuración si está completa, para volver a encender sin rehacerla.
- **Diferencia deliberada:** si el sensor de curva de tu automatización cae, tu automatización usa 35 °C y el cerebro sigue con su propia curva. Aparecerá como diferencia.

**Qué está verificado:** el cerebro y los perfiles (22 pruebas); el cerebro contra tus plantillas originales ejecutadas con HA 2026.12.2 (500 escenarios aleatorios, 18 000 comparaciones, 0 diferencias, con lecturas no disponibles y casos límite); y el modo sombra completo contra esas mismas plantillas (300 escenarios montados como entidades de un HA de pruebas, leídos por el adaptador, 0 diferencias en marcha, impulsión, demanda, límite y curva).

**Qué no cubre:** el aprendizaje y la autocalibración (aún sin portar); **no se ha probado en una instalación real con la Haier**; y la prueba del adaptador no detecta cambios de umbral muy finos (de eso se encarga la prueba dorada del cerebro).

## Control real de la aerotermia

Es lo único de Casa Panel que **escribe en la máquina**, y está aislado en `active.py`. Se arma a mano desde **Instalador › Calefacción › En vivo**, solo cuando el cerebro lleva el tiempo suficiente en sombra.

- **Qué escribe:** únicamente la consigna de impulsión (`number` o `input_number` del rol «consigna de impulsión»). No arranca ni para la máquina, no cambia su modo y no toca los relés. Una prueba comprueba que ningún otro módulo del cerebro puede llamar a un servicio y que `active.py` solo hace `set_value` sobre un `number`.
- **Evidencia previa:** pide al menos 100 ciclos comparados, un 85 % de coincidencia en marcha y paro y un 70 % de impulsión a menos de 1 °C en al menos 30 ciclos. Sin ella solo se puede armar «sin evidencia suficiente»: lo pide con una casilla de confirmación y queda en el registro.
- **Impedimentos que ni forzando se saltan:** cerebro que no está en sombra, perfil de máquina que no está verificado, consigna o marcha sin enlazar, la consigna no es un `number`, sin lectura de la consigna o último ciclo sin lecturas válidas.
- **Cómo escribe:** un salto máximo por escritura (3 °C por omisión, entre 0,5 y 10), dentro de los límites del perfil y de la propia entidad, al paso de la entidad y respetando el intervalo mínimo entre escrituras del perfil. La primera escritura espera a ese intervalo. Solo escribe con la máquina en marcha, en el modo de la estación (calefacción o refrigeración) y cuando el cerebro también la quiere encendida.
- **Se para solo** y vuelve a sombra si faltan lecturas durante 3 ciclos, si una escritura falla o si la consigna leída no es la escrita durante 3 ciclos (otro sistema escribe en ella). Avisa al móvil si están activados los avisos.
- **Nunca arranca armado:** reiniciar Home Assistant, recargar la integración, cambiar la configuración de calefacción o apagar el cerebro lo desarma. El registro de las últimas escrituras sí se conserva.
- **Un solo gobernante:** si tu instalación ya escribe esa consigna con una automatización, desactívala al armar. El panel avisa cuando hay entidades de esa automatización enlazadas, y si detecta que algo pisa la consigna, se para.

**Qué está verificado:** 18 pruebas de las reglas y de la integración con un Home Assistant de pruebas (escribe con un servicio simulado, no repite dentro del intervalo, respeta los límites, no escribe con la máquina parada ni con el modo equivocado, se para ante lecturas que faltan, una escritura que falla o un conflicto, y nunca sobrevive a un reinicio). **Qué no:** no se ha probado con la Haier real. Los umbrales de evidencia son una elección razonable, no un valor medido.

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
- `tests/test_engine.py`, `tests/test_services.py`, `tests/test_virtual.py` y `tests/test_frontend.py` no necesitan el plugin de HA: `python tests/test_virtual.py` (con `homeassistant` instalado) corre sus pruebas contra un HA/Supervisor simulado. Se ejecutaron con HA 2026.12.2 y pasan (9 de servicios, 35 de termostatos virtuales y comandos, 9 del motor de decisión, 2 del frontend, 22 del cerebro y los perfiles, 2 de la prueba dorada y 21 del modo sombra y los ajustes de la casa: 100 en total).
- Estado de verificación: el frontend se probó en navegador con el simulador y con una instalación real (solo lectura). Las pruebas de `tests/test_casa_panel.py` **aún no se han ejecutado** (necesitan Linux y el plugin oficial, que va por detrás de HA). **La instalación de servicios y la creación de termostatos virtuales no se han probado de punta a punta contra un HA real**: solo contra simuladores, y los datos que envían sí se validaron contra los esquemas reales de los flujos de HA 2026.12.2.

## Limitaciones actuales

- Las entidades se agrupan por **áreas de HA**; asegúrate de tenerlas bien definidas en cada casa.
- Dispositivos con controles muy específicos (p. ej. aerotermia con muchos parámetros) aparecen como entidades genéricas. El siguiente paso previsto son «tarjetas especializadas» opcionales por tipo de dispositivo, activables desde el instalador.
- La configuración es global a la instalación (no por usuario).

### Guardados sobre datos viejos

Cada configuración de calefacción guardada sube un número de versión. El panel lo envía al guardar, y si otra sesión (otro navegador, el móvil) ha guardado mientras tanto, el servidor **rechaza el guardado** en vez de pisar ese cambio. El panel avisa en cuanto detecta que la versión cambió y ofrece «Recargar los valores actuales».

## Aprendizaje térmico propio (sin helpers)

En modo sombra, Casa Panel aprende por su cuenta el overshoot, el adelanto de precalentado y las rampas de subida y
bajada de cada zona. Un ciclo empieza cuando se enciende la demanda de la máquina (rol «Zona de la máquina») y se
cierra cuando se apaga; después mide el pico durante 20 minutos. Lo aprendido se guarda en el almacén de la
integración, así que una casa nueva no necesita crear ningún `input_number` ni automatización.

- Si una zona tiene enlazada una entidad para uno de esos valores, manda la entidad; si no, manda lo aprendido.
- **Importar lo aprendido por mis helpers** (Calefacción › En vivo) copia los valores de tus helpers actuales para no
  empezar de cero.
- El interruptor «Aprendizaje térmico» está en Calefacción › Datos de la casa. Si enlazas la entidad «Aprendizaje térmico activo», manda la entidad.
- La matemática es la de tus automatizaciones y se verifica con `tests/test_learning_golden.py`.

### Autocalibración de la curva e inercia

- **Error de confort:** cada 5 minutos, en invierno y con el horario de la zona en confort, mantiene una media móvil
  (~3 h) de «temperatura - consigna». Las lecturas a más de ±4 °C se descartan. Sin horario enlazado, la zona se
  considera siempre en confort.
- **Autocalibración:** a las 00:07, 06:07, 12:07 y 18:07 (solo en invierno), cada zona ajusta su propia pendiente y
  offset: con frío medio (< -0,4 °C) los sube un paso (0,05 y 0,5), con calor medio (> 0,4 °C) los baja, y dentro de
  ese margen no los toca. Límites del suelo radiante: pendiente 0,3–1,2 y offset -3..+3. Parte de la curva que la zona
  ya tenía. Se activa con «Curva de impulsión activada» y, opcionalmente, «Autocalibración de la curva activada».
- **Inercia:** cuando se sube la consigna en invierno, mide cuántos minutos por grado tarda la zona en alcanzarla
  (media móvil 7/8; se abandona a las 8 h). De momento solo se muestra: el cerebro no la usa.
- Todo se verifica contra tus automatizaciones reales con `tests/test_learning_golden.py`.
- En sombra no se escribe nada: la curva calibrada solo afecta al cálculo que se compara con tu sistema.
- Aún no existe el modo activo.

## Modelo térmico de cada habitación

Cada habitación aprende dos números con el tiempo, sin pedir metros ni aislamientos: cuánto calor gana por cada grado de
diferencia con el agua de la máquina (`a`) y cuánto pierde hacia el exterior (`b`). Una habitación grande o con pérdidas
acaba con valores distintos a una pequeña y aislada. La predicción es de primer orden: `dT/dt = a · (impulsión − T) − b · (T − T exterior)`.

- **Aprendizaje de memoria larga y acotado.** Parte de valores prudentes según el tipo de emisor (suelo radiante, radiadores o sin
  determinar; se deduce del nombre y, cuando hay ciclos medidos, de la inercia, o se elige a mano). Cada tramo de temperatura
  exterior (menos de 0, 0 a 5, 5 a 10, 10 a 15 y 15 o más) acumula sus propios datos y olvida muy despacio, así que lo de enero no
  toca lo de abril. Hace microajustes de un paso pequeño, como mucho una vez por hora, dentro de un pasillo alrededor del valor base.
- **Se corrige solo.** Cada hora predice la temperatura de la hora siguiente y mide cuánto falla. Si un ajuste empeora esa predicción,
  lo deshace (y no lo vuelve a probar en tres días). Si el error sube de forma sostenida —una reforma, un emisor nuevo— el tramo pesa
  menos y vuelve a aprender poco a poco. **No hay botón de reinicio y nunca se borra lo aprendido.**
- **Impulsión mínima por zona.** Con sus dos números y la temperatura exterior calcula la impulsión más baja que lleva la habitación
  a su consigna a tiempo; la máquina usaría la de la habitación más exigente. Siempre se calcula y se enseña junto a la de la curva.
- **Se usa solo si lo activas, por habitación.** «Usar el modelo para la impulsión» (en Calefacción › Modelo) y la casilla de cada
  habitación sustituyen la curva más el refuerzo fijo, solo en invierno y solo donde el modelo predice bien en el tramo exterior de
  ese momento (96 predicciones medidas y error medio por debajo de 0,4 °C). Si deja de fiarse, vuelve sola a la curva y sigue
  aprendiendo. «Usar el modelo para el adelanto de precalentado» hace lo mismo con el adelanto. Todo viene apagado.
- **Arrancar con el historial.** El registro de Home Assistant guarda unos 10 días. «Arrancar con el historial» los reproduce con poco
  peso, solo una vez y solo en habitaciones sin datos propios. **Revisar el historial** cuenta cuántas horas la impulsión estuvo casi
  al máximo con todas las habitaciones cerca de su consigna y, donde hay modelos fiables, qué impulsión habrían pedido frente a la
  usada. Es solo lectura y no es un ahorro medido.
- **Medición.** El ahorro medido con el contador (pestaña Previsión) cuenta como «con» los días en que la previsión o el modelo
  mandaron. El COP no se calcula: el perfil de la Haier no da la potencia térmica.

Los pasos, el pasillo, los umbrales y los valores base de cada emisor son valores de diseño, no medidos en una casa. Un modelo de
dos números es una aproximación, sobre todo en suelo radiante (responde con mucho retraso). Hasta que una habitación predice bien en
un tramo, manda la curva de siempre. Se verifica con `tests/test_model.py` y `tests/test_history.py`, y su paso por el cerebro con
`tests/test_heating.py`.

## Horarios e interruptores propios (sin helpers de Home Assistant)

Una casa nueva no necesita crear ningún `schedule`, `input_boolean` ni `input_number`. En Calefacción › Datos de la casa
y Zonas se configuran dentro del panel:

- **Horario de confort de cada zona** y **horario de la máquina**: franjas por día de la semana (una franja no cruza la
  medianoche: se divide en dos). Calculan el estado «en horario» y los minutos hasta el próximo arranque, como un `schedule`.
- **Interruptores**: aprendizaje térmico, aprendizaje por ocupación y autocalibración de la curva (la curva propia se
  activa en la pestaña Algoritmo).
- **Zona en uso**: sin entidad enlazada, una zona está en uso mientras su horario está en confort; sin horario, siempre.
- Si enlazas una entidad (un `schedule`, un `input_boolean`…), **manda la entidad** sobre el ajuste propio.
- El panel nunca crea entidades en Home Assistant.

## Termostatos de cualquier equipo y su horario

- **Todos los termostatos en una lista:** Instalador › Termostatos empieza con la lista completa de la casa: los `climate` de Home Assistant, los de sonda y consigna, los agrupados y los virtuales. Cada fila indica su origen (según la integración que lo crea: Z-Wave, MQTT, ESPHome, Virtual…), la temperatura y la consigna actuales y si forma parte de un grupo. Desde ahí se cambia su estancia, su visibilidad y su programación horaria sin ir a otra pestaña. Los que están en un grupo salen en el grupo y no sueltos.
- **Cómo está organizada la pestaña Termostatos:** tres subpestañas. **Lista** tiene una fila por termostato (nombre, temperatura y consigna, estancia y unas marcas de estado); el botón **Ajustes** de cada fila abre su visibilidad en el panel del usuario, sus salidas, su horario y si pide calor a la máquina. **Añadir termostato** es un asistente con cuatro caminos: uno que ya está en Home Assistant (sale solo en la lista), una sonda y una consigna, encender y apagar equipos según sondas (un equipo, o varios con una sola temperatura) y juntar varios termostatos en uno. **Salidas y protección** reúne el modo calor o frío global, el margen de histéresis y la protección contra la condensación. Es solo una reorganización de pantalla: la configuración guardada y el cálculo no cambian.
- **Salidas de los termostatos (electroválvulas y relés):** cada termostato `climate` o de sonda y consigna puede manejar uno o varios relés (`switch`, `valve` o `input_boolean`) con la misma regla que las automatizaciones clásicas «EV … Control por modo global». Es global a la casa un **modo** (calor o frío) y un **margen de histéresis** (0,1 a 2 °C, 0,3 por defecto). En calor, el relé se enciende si la temperatura baja de «consigna − margen» y se apaga si sube de «consigna + margen»; en frío, al revés. Dentro de la banda no se toca nada y el relé conserva su estado. Se reevalúa al cambiar la temperatura o la consigna, al cambiar el modo o el margen, al arrancar Home Assistant y cada 5 minutos para corregir un relé desfasado. Sin lectura válida de la temperatura o la consigna no se toca ningún relé. Solo se llama al servicio de un relé cuando su estado real es distinto del que toca, y los que no responden se anotan y no frenan a los demás. Opcionalmente cierra los relés si el termostato está apagado. Un relé solo puede seguir a un termostato activo, y las salidas se pueden pausar sin perder la elección. Se configuran en Instalador › Termostatos con el botón «Salidas» de cada fila, y solo las edita el instalador porque escriben en equipos reales. Nada se activa solo: cada termostato empieza sin salidas.
- **Termostatos por sonda y consigna:** en Instalador › Termostatos, «Detectar termostatos» propone pares de una sonda de temperatura y su consigna (`number`) del mismo dispositivo o prefijo, sin importar la marca (Modbus, ESPHome, PLC…). Los que aceptas salen en Clima y en su estancia con la misma tarjeta que un `climate`. Subir o bajar la consigna escribe esa entidad, solo al pulsar el botón.
- **Programación horaria en cada termostato:** la tarjeta de cada termostato (`climate`, de sonda y consigna, agrupado o virtual) tiene los modos **Confort**, **Eco** y **Auto** y una fila «Programación horaria» que abre una rejilla de 7 días por 24 horas: se pintan en naranja las horas de confort arrastrando, y el resto es eco. Hay atajos para copiar el lunes a lunes–viernes y dejar el fin de semana en eco.
  - **Confort y Eco** escriben esa consigna ya y dejan el horario en pausa. **Auto** retoma el horario y lo aplica al momento.
  - En Auto solo se escribe al cambiar de franja: al arrancar Home Assistant no se escribe nada y un cambio manual dura hasta la siguiente franja.
  - Cualquier usuario del panel puede editar estos horarios; guardar la configuración del Instalador no los pisa.

## COP medido de la máquina

Con dos sensores de la máquina enlazados en **Calefacción › Máquina** —«Potencia térmica entregada» y «Potencia eléctrica consumida», en W o en kW— el cerebro
integra las dos potencias en el tiempo y mide el COP (calor entregado entre electricidad consumida). Para la Haier R290 son
`sensor.haier_r290_potencia_termica` y `sensor.haier_r290_potencia_electrica`; el perfil los pide como opcionales, así que otra máquina sin ellos sigue funcionando.

- **Qué cuenta.** Solo los intervalos en que la máquina consume más de 150 W: con la bomba sola o en reposo no hay COP que medir. El
  desescarche, con potencia térmica negativa, se suma tal cual y baja el COP, como en la realidad. Un hueco de más de 5 minutos entre
  lecturas o un valor imposible cortan la integración en vez de inventarse lo que pasó.
- **Qué se ve** (Calefacción › En vivo): el COP de este instante, el de hoy, el de los últimos 30 días de invierno, el COP por tramo de
  temperatura exterior y los últimos días, con los kWh de calor y eléctricos de cada uno. Un COP fuera de 0 a 10 no se enseña como valor.
- **Con y sin modelo.** Cuando hay al menos 3 días de invierno con el modelo o la previsión mandando y 3 sin ellos, compara el COP medio de cada
  grupo. Es una comparación entre días distintos, no una prueba: el tiempo de cada día cambia el COP por sí solo.
- **Se guarda** en el almacén de la integración (120 días como máximo) y sobrevive a los reinicios. Las dos potencias se leen en cada ciclo; no se
  escuchan, para no recalcular el cerebro con cada cambio de potencia.
- **Qué no hace.** No cambia ninguna decisión ni escribe nada. No se ha probado contra los sensores reales de la Haier: si la unidad de un sensor
  no es W, kW o MW, la pantalla lo dice y no mide.

Se verifica con `tests/test_cop.py` y, dentro del cerebro, con `tests/test_heating.py`.

## Ciclo proporcional en las salidas (opcional)

Por defecto las salidas de un termostato abren y cierran del todo al cruzar la banda de histéresis. En **Instalador › Termostatos ›
Ajustes › Salidas** se puede activar un reparto proporcional: en cada periodo (5 a 60 minutos, 15 por omisión) la salida está
abierta una parte que crece con lo lejos que está la habitación de su consigna, y abierta todo el periodo cuando le falta la banda
(0,3 a 5 °C, 1 por omisión) o más. Una habitación casi en su consigna recibe poco tiempo de válvula abierta. Una válvula no se mueve
por menos de 3 minutos. Es un reparto sencillo por déficit, no un modelo térmico. Lo manda `outputs.py` (`duty`, `phase`) y se prueba
en `tests/test_outputs.py`.

## Termostatos mixtos (suelo radiante, radiadores y fancoil en uno)

Un único termostato con **una temperatura y una consigna** que gobierna varios equipos a la vez, como un comedor con suelo radiante y fancoil.
Se crea en **Instalador › Termostatos › Termostatos mixtos** y sale como una sola tarjeta con, por cada equipo, su interruptor, su modo y,
en el fancoil, su velocidad (Off, Auto, 1, 2, 3).

- **Equipos (hasta 4):** suelo radiante (calefacción y refrigeración), radiadores (calefacción) y fancoil (calefacción, refrigeración y solo
  ventilador). Cada uno lleva su propia válvula o relé, su tolerancia y su ciclo mínimo. Una sola válvula sirve para los dos modos (dos tubos);
  con una por modo es de cuatro tubos. La regla de histéresis es la misma que usan los termostatos virtuales.
- **Velocidad del ventilador, seis formas de conectarlo:**
  1. **Un relé por velocidad.** Solo hay uno activo a la vez: al cambiar suelta el anterior antes de activar el nuevo.
  2. **Un solo relé** encendido o apagado: cualquier velocidad es encendido.
  3. **Selector** (`select` o `input_select`): se indica qué opción es cada velocidad.
  4. **Número** (`number` o `input_number`, por ejemplo un registro Modbus): se indica qué valor es cada velocidad.
  5. **Entidad `fan`**, por porcentaje o por sus modos predefinidos.
  6. **Modos de ventilador de otro `climate`** (`fan_mode`).

  En los selectores, `climate` y modos predefinidos, al elegir la entidad se propone el emparejamiento a partir de sus opciones (solo si hay
  exactamente tantas como velocidades). El instalador lo revisa.
- **Automático:** si el equipo tiene su propio «auto», se le manda ese. Si no, el panel sube una velocidad cada vez que la temperatura se aleja de
  la consigna la «banda» configurada (1 °C por defecto).
- **El ventilador** solo gira con la válvula realmente abierta y se para a la vez que se cierra. En solo ventilador gira sin válvula.
- **Seguridad:** nace con todos los equipos apagados y sin tocar ninguna salida. Al cambiar de modo cierra las válvulas y espera el ciclo mínimo.
  Una salida sin conexión se señala y no se manda nada. Al borrar el termostato, las salidas quedan apagadas.
- **Quién puede qué:** el instalador crea, edita y borra; cualquier usuario del panel enciende, apaga y cambia modo y velocidad.

## Protección contra condensación (suelo radiante)

Refrigerar por el suelo con el agua más fría que el punto de rocío del aire produce condensación: gotas, humedad en el pavimento y moho. Casa Panel lo evita calculando el punto de rocío con la temperatura y la humedad de la estancia (fórmula de Magnus) y bloqueando la refrigeración cuando

> punto de rocío + margen ≥ temperatura fría de referencia

La temperatura fría de referencia es la que lee una **sonda del agua o del suelo** (opcional) o, si no la hay, la **temperatura mínima del agua** que indiques (18 °C por defecto). El margen por defecto es de 2 °C. Con esos valores, 26 °C y 70 % de humedad (punto de rocío 20 °C) bloquean el frío, y 24 °C con 45 % (11 °C) lo permiten.

- **Dónde actúa:** en el suelo radiante de un **termostato mixto**, en un **termostato virtual de suelo radiante** y en las **salidas (relés)** de cualquier termostato cuando el modo global es frío. El fancoil no se protege por defecto (lleva bandeja de condensados), aunque se puede activar. La calefacción nunca se bloquea.
- **Cierra al instante:** el bloqueo ignora el ciclo mínimo del equipo (cerrar una válvula siempre es seguro) y no se vuelve a abrir mientras dure el riesgo.
- **Sin parpadeos:** una vez bloqueado, solo se libera cuando el punto de rocío más el margen queda 0,5 °C por debajo del límite.
- **Falla hacia el lado seguro:** si la sonda de humedad no da lectura (o da un valor imposible), o falta la temperatura, **no se refrigera** y la tarjeta lo explica. En las salidas de un `climate`, la humedad es la que da el propio termostato (`current_humidity`) o la sonda que elijas en «Salidas».
- **Obligatoria al crear:** un suelo que refrigera exige la sonda de humedad. Si el instalador asume el riesgo, puede desactivar la protección en el propio termostato; en las salidas, se desmarca por termostato o para toda la casa (Instalador › Termostatos).
- **Lo que verás:** el atributo `dew` de la entidad (estado, punto de rocío, límite) y un aviso en la tarjeta («refrigeración bloqueada por condensación: punto de rocío 20,1 °C…»).
- **Límites:** las temperaturas se entienden en °C. La aerotermia (modo frío de la máquina) todavía no lleva esta protección: se gobierna desde su propio perfil.

## Parámetros de máquinas (números, selectores y botones)

El panel muestra y controla también `number`, `input_number`, `select`, `input_select`, `button` e `input_button`: los parámetros de una aerotermia, un PLC o cualquier equipo. Los números suben y bajan con su propio paso y límites, los selectores ofrecen sus opciones y los botones piden confirmación antes de pulsarse. Las entidades de diagnóstico o configuración, y los sensores sin datos, siguen ocultos por defecto; en cada estancia el instalador ve un aviso con cuántas quedan ocultas y cómo mostrarlas (Instalador › Dispositivos, buscar la estancia y «Mostrar los N»).


## Vista de máquina (aerotermia y otros equipos)

Cada perfil de máquina puede traer el diseño de su página: secciones con lecturas, salidas y modos activos, controles y diagnóstico. Casa Panel lo pinta con el mismo aspecto para cualquier instalación.

- **Activarla, sin escribir nada:** Instalador › Ajustes › Vistas de máquina › **Detectar equipos**. Casa Panel busca en la casa los equipos que conoce por los nombres de sus entidades (da igual el prefijo que lleven en esa casa), muestra cuántas encuentra de cada uno y se añaden con un botón. También se puede añadir a mano eligiendo el equipo y su prefijo. Una entrada nueva aparece en el menú lateral cuando se encuentran al menos 3 de sus entidades, así que en una casa sin ese equipo no se ve.
- **Qué muestra:** tarjetas con valor y unidad (al pulsarlas se abre el histórico de Home Assistant), píldoras de salidas y modos con su indicador, botones del modo de operación, campos numéricos con los límites de cada entidad, interruptores y el estado de fallos.
- **Controles:** escriben en el equipo al pulsarlos, igual que las luces o las persianas. El modo sombra de la calefacción no escribe nada.
- **Otro equipo, sin escribir código:** en Instalador › Ajustes › Vista de máquina, elige un dispositivo de Home Assistant y pulsa **Generar vista**. Agrupa sus entidades por tipo (temperaturas, electricidad, circuito hidráulico, salidas y estados, control, operación), quita el nombre del dispositivo de las etiquetas y propone un color por tarjeta. Después la ajustas: renombrar, cambiar el color, reordenar, quitar elementos o secciones y cambiar las columnas. **Usar esta vista** la guarda en la casa.
- **Prefijo:** si todas las entidades comparten el nombre del dispositivo, la vista se guarda con ese prefijo y puede reutilizarse en otra casa con otro nombre. Si no comparten nada, usa los identificadores completos y solo vale para esa casa.
- **Qué no se genera:** botones, termostatos (`climate`) y otros dominios no soportados en la vista; el editor dice cuántos quedan fuera. Los termostatos tienen su propio apartado.
- **Exportar e importar:** **Exportar perfil** descarga un archivo `perfil.json` de solo vista (`"panel_only": true`, estado «teórico» hasta que alguien lo verifique en una instalación real). **Importar perfil** lo carga en otra casa. No sirve para el cerebro de calefacción, y el asistente de la máquina no lo ofrece.
- **Perfiles de marca en el repositorio:** un perfil exportado y comprobado en una instalación real se copia a `custom_components/casa_panel/profiles/` y aparece en la lista de equipos de todas las casas tras actualizar. Los perfiles de marca solo deben llevar entidades vistas en una instalación real; no se inventan.
- **Varias máquinas por casa:** hasta 6 vistas, cada una con su perfil, su prefijo y su nombre en el menú (por ejemplo, una aerotermia por planta). Una casa guardada con una sola vista (versión anterior) se lee como una lista de una.
- **Entidades del cerebro de calefacción:** Instalador › Calefacción › Máquina › **Detectar entidades** rellena los roles vacíos (marcha y paro, consigna de impulsión, temperatura exterior…) con las entidades que existen en la casa, partiendo de los ejemplos del perfil. Solo propone una máquina si encuentra el rol de marcha y paro, no pisa lo que ya esté enlazado y avisa de qué falta. Hay que revisarlo y guardar.
- **Color según el valor:** cualquier tarjeta puede cambiar de color con su valor con `ranges`, por ejemplo `[{"to": 40, "tone": "blue"}, {"to": 60, "tone": "accent"}, {"tone": "warm"}]`: azul hasta 40, verde hasta 60 y cálido por encima. Hasta 6 tramos, de menor a mayor, y solo el último puede no llevar `to`. En el editor de la vista, cada tarjeta de lectura tiene «por encima de…» y el color para ese caso. Los perfiles incluidos no traen umbrales, porque eso depende de cada máquina.
- **Perfil completo con cerebro:** un perfil como `haier_r290` añade además `roles`, `limits` y `demand`, y su bloque `panel` se valida al cargarlo (dominios, tipos, tonos, columnas).

## Z-Wave

Instalador › Z-Wave. Funciona con la integración oficial `zwave_js` de Home Assistant: Casa Panel no sustituye nada, la conduce.

- **Instalar Z-Wave JS** (Home Assistant OS o Supervised): un botón abre el asistente oficial, que instala el complemento y genera las claves de seguridad. Casa Panel solo responde a sus pasos: la lista de adaptadores USB sale del propio asistente, así que siempre es una ruta que Home Assistant acepta, y la región de radio por omisión es Europa. Crea siempre una **red nueva**. Si el adaptador ya tiene una red con dispositivos, no se usa aquí: se restaura desde Ajustes › Dispositivos y servicios para no perder sus claves. No guarda ni muestra ninguna clave.
- **Red y nodos:** estado de la conexión, identificador de la red y una lista de nodos con su nombre de Home Assistant, modelo, estado (en línea, dormido, no responde) y seguridad (S2 control de acceso, S2 autenticado, S2 sin autenticar, S0 o ninguna). Un dispositivo a pilas dormido no se marca como fallo.
- **Añadir dispositivo:** con seguridad «Automática» (la mayor que admita el equipo), solo S2, solo S0 o sin seguridad. Si el dispositivo pide claves S2, aparecen marcadas para conceder; si pide PIN, se escriben los 5 primeros dígitos de la clave DSK. Al terminar se puede renombrar, y el dispositivo ya aparece en Dispositivos para asignarle estancia y tipo. Un dispositivo añadido con seguridad reducida se avisa.
  Si el controlador ya tenía un emparejamiento a medias (por ejemplo, tras recargar la página), Home Assistant no vuelve a avisar de que empezó: el panel lo detecta a los 3 s, lo cierra en el controlador y lo repite una sola vez.
- **Quitar y eliminar:** cada nodo tiene **Quitar** (desemparejarlo con el propio dispositivo, lo recomendado; el botón general de arriba hace lo mismo sin nombrar ninguno) y **Eliminar** (borrarlo de la red sin el dispositivo). Eliminar solo funciona si el controlador lo da por caído, como un nodo que no responde o que quedó a medias tras un emparejamiento fallido; si no, el panel lo explica y propone Quitar o restablecer el dispositivo de fábrica. Si el dispositivo sigue funcionando, queda unido a la red anterior hasta que se restablece.
- Todo usa la API websocket de la propia integración `zwave_js` y solo está disponible para administradores. Salir de la pestaña con un emparejamiento abierto lo cancela.

## Puesta en marcha, avisos y estancias por nombre

- **Puesta en marcha:** Instalador › Resumen lista lo que falta antes de entregar la casa: estancias, dispositivos visibles sin estancia, entidades sin conexión, baterías bajas (sensores con clase «battery» al 20 % o menos, o con aviso de batería baja), termostatos sin horario, vistas de máquina que no encuentran sus entidades, estado de la calefacción en sombra (pocos ciclos o poca coincidencia cuentan como pendiente; no se da por buena una calefacción con menos de 50 ciclos) y si hay avisos configurados. Lo opcional no cuenta como pendiente. **Exportar informe** descarga una página con el resultado, lista para imprimir o guardar como PDF y entregar al cliente.
- **Estancias por nombre:** en Instalador › Dispositivos, los dispositivos visibles sin estancia cuyo nombre menciona una estancia existente («Luz salón») se proponen para esa estancia. Se aceptan de uno en uno o todas a la vez, y hay que guardar. Compara palabras enteras sin acentos ni mayúsculas, gana la estancia más específica («Baño principal» antes que «Baño») y, si el nombre menciona dos estancias distintas, no propone nada.
- **Avisos automáticos:** Instalador › Avisos. Una notificación al móvil (o a cualquier servicio `notify.*` de la casa; cada móvil con la app de Home Assistant tiene el suyo, `notify.mobile_app_…`) cuando:
  - **Fallo de la máquina:** un elemento de fallo de una vista de máquina marca un código distinto de 0 durante un minuto.
  - **Dispositivo sin conexión:** un termostato, la marcha de una máquina o una entidad del cerebro de calefacción lleva sin conexión el tiempo indicado (15 minutos por omisión). No vigila el resto de dispositivos, para no avisar por cada sensor Zigbee que parpadee.
  - **Calefacción no coincide:** el cerebro en sombra no coincide con la instalación (marcha/paro o impulsión a más de 1 °C) durante el tiempo indicado (60 minutos por omisión).
  - **El control real se paró solo:** el control real de la calefacción vuelve a sombra por falta de lecturas, una escritura fallida o un conflicto con otro sistema. Avisa al momento; una parada manual, un reinicio o un cambio de configuración no avisan.
  Un problema no repite aviso antes de las horas indicadas (12 por omisión) y, al resolverse, manda un único «resuelto». Tras reiniciar Home Assistant se empieza de cero. **Enviar aviso de prueba** usa lo elegido en pantalla sin necesidad de guardar. Este módulo solo lee estados y llama al dominio `notify`: nunca escribe en un dispositivo, y hay una prueba que lo comprueba.

## Licencia

MIT, ver [LICENSE](LICENSE).
