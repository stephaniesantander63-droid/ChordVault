# ChordVault

Aplicación web móvil (se puede agregar a la pantalla de inicio como una app) para músicos: subes una canción en MP3,
ChordVault la convierte en partitura, la reproduce resaltando el compás que suena y te ayuda a organizar tu práctica con
rutinas, un planificador semanal, sesiones con cronómetro, estadísticas e historial.

Proyecto escolar de Ingeniería en TIC'S (Universidad Tecnológica de Tulancingo), construido sobre el proyecto base del
profesor (`supabase_demo`): **web.py 0.76 + Supabase + estructura MVC + plantillas de web.py**.

## Contenido

1. [Qué hace](#1-qué-hace)
2. [Lo que necesitas](#2-lo-que-necesitas)
3. [Instalación paso a paso (Windows + VS Code)](#3-instalación-paso-a-paso-windows--vs-code)
4. [Úsala en el celular](#4-úsala-en-el-celular)
5. [Pruebas automáticas](#5-pruebas-automáticas)
6. [Conecta la carpeta con GitHub](#6-conecta-la-carpeta-con-github)
7. [Cómo está organizado el proyecto](#7-cómo-está-organizado-el-proyecto)
8. [Dónde está cada requerimiento](#8-dónde-está-cada-requerimiento)
9. [Códigos de error](#9-códigos-de-error)
10. [Seguridad y RLS de Supabase](#10-seguridad-y-rls-de-supabase)
11. [Audio: transcriptor ligero y Basic Pitch (opcional)](#11-audio-transcriptor-ligero-y-basic-pitch-opcional)
12. [Diferencias con el proyecto base del profesor](#12-diferencias-con-el-proyecto-base-del-profesor)
13. [Problemas comunes](#13-problemas-comunes)
14. [Librerías de terceros incluidas](#14-librerías-de-terceros-incluidas)

---

## 1. Qué hace

| Módulo | Requerimientos | Qué puedes hacer |
|---|---|---|
| 1. Cuenta, sesión y preferencias | RF01 a RF11 | Leer y aceptar el Aviso de Privacidad, crear tu cuenta, iniciar y cerrar sesión, ver y editar tu cuenta, cambiar la contraseña, eliminar la cuenta y elegir tema claro u oscuro. |
| 2. Carga y conversión de canciones | RF12 a RF18 | Subir un MP3 (hasta 20 MB). La conversión corre en segundo plano (MP3 → MIDI → partitura) y ves su avance; si falla, te dice por qué. |
| 3. Repertorio | RF19 a RF26 | Ver tus canciones, buscar por título o artista, filtrar por artista, género o tono, y ver, editar o borrar cada una. Cada cuenta nueva empieza con un [repertorio de ejemplo](#repertorio-de-ejemplo). |
| 4. Visor de partitura y reproducción | RF27 a RF40 | Ver la partitura, reproducir el audio con el compás actual resaltado y marcar secciones (verso, coro, puente…). |
| 5. Práctica | RF41 a RF55 | Crear rutinas con bloques de estudio, asignarles días de la semana (planificador), iniciar una sesión con cronómetro, marcar bloques, escribir notas y finalizar. |
| 6. Estadísticas e historial | RF56 a RF61 | Ver tiempo total, número de sesiones, promedio por sesión, la gráfica de los últimos 7 días, el historial paginado y el detalle de cada sesión. |

**Para probarla en 2 minutos:** crea una cuenta → sube un MP3 en «Subir canción» → cuando diga «Lista» ábrela en el visor →
en «Práctica» crea una rutina, agrégale bloques y el día de hoy, revisa «Mi semana», inicia la sesión y finalízala →
mira «Estadísticas» y el historial.

**Cómo se ve:** un estilo sobrio, de institución musical y no de juego. Encabezado azul marino, superficies planas con un
filete fino, títulos y nombres de canciones en una tipografía con serifas (Source Serif 4) y el resto de la interfaz en Source Sans 3
(con cifras de ancho fijo, para que los tiempos queden alineados). El naranja no adorna: solo marca dónde estás, es decir, la sección
activa de la navegación, el avance de la canción, la línea que recorre la partitura y el día de hoy. No hay degradados, animaciones
ni colores por tono. En el inicio, una tabla con las tonalidades de tu repertorio enlaza a las canciones ya filtradas. En el celular
la navegación va abajo, y en la computadora, en el encabezado. En las pantallas con contraseña, el **ojito** del campo te deja ver lo
que escribes; la contraseña vuelve a ocultarse sola al enviar el formulario o al salir de la pantalla.

**Barra de reproducción ágil:** mientras suena la canción, el avance y la línea de la partitura se mueven en cada cuadro de la pantalla
(unas 60 veces por segundo) usando solo transformaciones, que el navegador resuelve sin recalcular el diseño de la página. Al arrastrar
la barra, los saltos de audio se agrupan para no saturar al reproductor.

### Repertorio de ejemplo

Cada cuenta nueva empieza con **52 canciones** para poder probar el repertorio, los filtros por tono y el visor desde el primer minuto
(en una cuenta que ya existía, usa el botón **Cargar canciones de ejemplo** de «Mi repertorio»; solo agrega las que faltan y
nunca toca tus canciones):

| Clase | Cuántas | Qué trae | Estado |
|---|---|---|---|
| **Fichas** de éxitos conocidos (Måneskin, rock, pop, balada, reguetón, blues, jazz...) | 43 | Título, artista, género y, **solo cuando se pudo confirmar en una fuente**, el tono y el tempo. Sin audio ni partitura. | «Sin audio» |
| **Piezas que suenan** (Himno a la Alegría, Canon en Re, Fray Santiago, Brilla, brilla, estrellita y cinco composiciones originales de ChordVault en rock, balada, blues, jazz y pop) | 9 | MP3, MIDI y partitura listos para probar el visor y el reproductor. | «Lista» |

**Por qué las fichas no traen audio:** las grabaciones y las partituras de canciones como las de Måneskin tienen derechos de autor y
no se pueden incluir en un proyecto que se sube a GitHub. Lo que sí puedes hacer es abrir la ficha, tocar **Adjuntar mi MP3** y subir tu
propio archivo: la aplicación lo convierte a MIDI y a partitura igual que cualquier canción que subes (`/adjuntar_audio`).
Las piezas que suenan son de dominio público u originales, por eso sí pueden venir incluidas.

- Los tonos de las fichas son de referencia (un mismo tema puede tocarse en otro tono); si alguno no coincide con tu versión, se corrige con **Editar**.
- La partitura es una aproximación (RTT05.4): las notas con puntillo, como las del Himno a la Alegría, se dibujan con un silencio de corchea.
- Para que las cuentas nuevas empiecen vacías, pon `CARGAR_EJEMPLOS=0` en `.env`.
- Los archivos de las piezas están en `mvc/ejemplos/piezas/` y se generan con `python herramientas/generar_ejemplos.py` (solo hace falta si cambias las notas).
- Si ya habías creado las tablas, vuelve a ejecutar `sql/chordvault.sql` en Supabase: sus últimas líneas actualizan `lista_canciones` para aceptar el estado «sin_audio».

---

## 2. Lo que necesitas

- **Windows 10 u 11** (también funciona en macOS y Linux; los comandos cambian solo al activar el entorno virtual).
- **Python 3.14** (el proyecto pide 3.12 o superior; `runtime.txt` dice 3.14.3). Al instalarlo marca *Add python.exe to PATH*.
- **Visual Studio Code** con la extensión *Python*.
- **Git** (para el paso 6).
- Una cuenta gratuita de **Supabase** (<https://supabase.com>) y la de **GitHub** donde está el repositorio.

---

## 3. Instalación paso a paso (Windows + VS Code)

### 3.1 Abre la carpeta del proyecto

En VS Code: **File → Open Folder** y elige `C:\Users\1150070097\OneDrive\Documents\chord_vault`. Abre la terminal con
**Ctrl + `** (debe decir PowerShell).

**Crea la carpeta `.vscode` (2 archivos, opcional pero recomendada).** Con ella la terminal de VS Code lee tu `.env`
(igual que en el proyecto del profesor), **F5** arranca la aplicación y el panel de pruebas encuentra pytest. En el
Explorador de VS Code: clic derecho → *New Folder* → `.vscode`, y dentro crea estos dos archivos:

`.vscode/settings.json`

```json
{
    "python.terminal.useEnvFile": true,
    "python.testing.pytestEnabled": true,
    "python.testing.unittestEnabled": false,
    "python.testing.pytestArgs": ["tests"],
    "files.encoding": "utf8",
    "files.eol": "\n",
    "files.exclude": {
        "**/__pycache__": true,
        "**/.pytest_cache": true
    }
}
```

`.vscode/launch.json`

```json
{
    "version": "0.2.0",
    "configurations": [
        {
            "name": "ChordVault (http://localhost:8081)",
            "type": "debugpy",
            "request": "launch",
            "program": "${workspaceFolder}/app.py",
            "args": ["8081"],
            "cwd": "${workspaceFolder}",
            "console": "integratedTerminal"
        },
        {
            "name": "Probar conexión con Supabase",
            "type": "debugpy",
            "request": "launch",
            "module": "mvc.models.conexion",
            "cwd": "${workspaceFolder}",
            "console": "integratedTerminal"
        },
        {
            "name": "Pruebas automáticas (pytest)",
            "type": "debugpy",
            "request": "launch",
            "module": "pytest",
            "args": ["tests"],
            "cwd": "${workspaceFolder}",
            "console": "integratedTerminal"
        }
    ]
}
```

(La aplicación funciona igual sin esta carpeta; solo es comodidad del editor.)

### 3.2 Crea el proyecto en Supabase

1. Entra a <https://supabase.com>, crea una cuenta y luego **New project** (nombre, contraseña de la base de datos —guárdala— y la región más cercana). Espera a que termine de crearse.
2. Ve a **Project Settings → API** (en proyectos nuevos puede llamarse **API Keys**) y copia:
   - **Project URL** → irá en `SUPABASE_URL`.
   - **anon / public key** (en proyectos nuevos: *publishable key*) → irá en `SUPABASE_KEY`.
3. **No uses la llave `service_role` / *secret*.** Da acceso total a tu base de datos, no se necesita en este proyecto y nunca debe subirse a GitHub. Si la pones en `.env`, la aplicación la rechaza.

### 3.3 Crea las tablas

En Supabase abre **SQL Editor → New query**, pega **todo** el contenido de `sql/chordvault.sql` y presiona **Run**. Debe
decir *Success. No rows returned*. Crea las 7 tablas (`usuarios`, `lista_canciones`, `secciones`, `rutinas`,
`rutina_dias`, `bloques_rutina` y `sesiones_practica`) con sus validaciones, índices y llaves foráneas. Puedes ejecutarlo
más de una vez sin problema.

Si algún día quieres empezar de cero: ejecuta `sql/reiniciar.sql` (**borra todo**) y después `sql/chordvault.sql` otra vez.
También borra a mano el contenido de la carpeta `almacen/`.

### 3.4 Crea el entorno virtual e instala las librerías

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

- Si PowerShell bloquea el script de activación: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y vuelve a activar.
- En macOS/Linux: `source .venv/bin/activate`.
- VS Code puede preguntar si quieres usar el nuevo entorno: acepta (o **Ctrl + Shift + P → Python: Select Interpreter**).
- **OneDrive:** tu carpeta está dentro de OneDrive y `.venv` tiene miles de archivos pequeños, así que OneDrive puede
  volver lenta la instalación. Pausa la sincronización mientras instalas (icono de OneDrive → *Pausar sincronización*)
  o crea el entorno fuera de OneDrive: `python -m venv C:\venvs\chordvault`, actívalo con
  `C:\venvs\chordvault\Scripts\Activate.ps1` y elígelo en *Python: Select Interpreter*.

Las versiones de `requirements.txt` están fijadas. Son las 38 líneas del proyecto base del profesor más 8 que ChordVault
necesita (Werkzeug y MarkupSafe para las contraseñas, numpy, soundfile y mido para el audio, pandas con python-dateutil
y tzdata para las estadísticas). Todas tienen instalador para Windows de 64 bits con Python 3.14.

### 3.5 Escribe tu archivo `.env`

Copia la plantilla y edítala:

```powershell
Copy-Item .env.example .env
code .env
```

Pon al menos tus dos datos de Supabase:

```
SUPABASE_URL=https://xxxxxxxx.supabase.co
SUPABASE_KEY=eyJhbGciOi...
```

| Variable | Para qué sirve | Valor por omisión |
|---|---|---|
| `SUPABASE_URL`, `SUPABASE_KEY` | Conexión a Supabase (solo la llave *anon / publishable*). | — (obligatorias) |
| `SUPABASE_PUBLISHABLE_KEY` | Otro nombre para la misma llave: así la llama el panel de Supabase (*Connect → Flask*). Úsala en lugar de `SUPABASE_KEY`, no las dos. | vacía |
| `SECRET_KEY` | Firma las cookies y los identificadores de las URL (mínimo 32 caracteres). Genera una con `python -c "import secrets; print(secrets.token_urlsafe(48))"`. | Si falta, la app crea una y la guarda en `.secret_key` (tampoco se sube a GitHub). |
| `COOKIE_SEGURA` | Pon `1` solo cuando publiques la app con HTTPS. | `0` |
| `ALMACEN_DIR` | Carpeta donde se guardan MP3, MIDI y partituras. | `almacen` |
| `MAX_MB` | Tamaño máximo del MP3. | `20` |
| `TRANSCRIPTOR` | `auto`, `ligero` o `basic_pitch` (ver [la sección 11](#11-audio-transcriptor-ligero-y-basic-pitch-opcional)). | `auto` |
| `CARGAR_EJEMPLOS` | `1`: cada cuenta nueva empieza con el [repertorio de ejemplo](#repertorio-de-ejemplo). `0`: empieza vacía. | `1` |

El archivo `.env` está en `.gitignore`: **no se sube a GitHub**. Lo que sí se sube es `.env.example`, que solo lleva marcadores.
Si creaste `.vscode/settings.json` (paso 3.1), VS Code también lo lee en su terminal.

### 3.6 Comprueba la conexión

```powershell
python -m mvc.models.conexion
```

Debe mostrar `[OK]` en cada una de las 7 tablas y terminar con *Todo listo: las 7 tablas responden*. Si dice `[FALLA]`, mira
la [sección 13](#13-problemas-comunes).

### 3.7 Arranca la aplicación

```powershell
python app.py 8081
```

Abre <http://localhost:8081>, crea tu cuenta y listo. Para detener el servidor: **Ctrl + C**. (Si omites el número, usa el
puerto 8080.) También puedes presionar **F5** en VS Code y elegir *ChordVault (http://localhost:8081)*.

---

## 4. Úsala en el celular

El servidor ya queda abierto a tu red (escucha en todas las interfaces). Lo único que hay que cambiar es la dirección:
en el celular se escribe la de la computadora, **no** `localhost` (en el celular, `localhost` es el propio celular y por
eso no abre).

1. Conecta el celular **a la misma red Wi-Fi** que tu computadora (no una red de «invitados» ni los datos móviles).
2. Arranca el servidor: `python app.py 8081`. La terminal muestra la línea que necesitas:

   ```text
   ChordVault está en marcha:
     En esta computadora:  http://localhost:8081
     En tu celular (misma red Wi-Fi):  http://192.168.1.70:8081
   ```

   Si prefieres buscarla tú: `ipconfig` → *Dirección IPv4* del adaptador de Wi-Fi.
3. Escribe esa dirección (con tu IP) en el navegador del celular.
4. Si no abre, casi siempre es el Firewall de Windows. La primera vez Windows pregunta si permites que Python reciba
   conexiones: elige **Redes privadas** y *Permitir acceso*. Si le diste *Cancelar*, abre PowerShell **como
   administrador** y ejecuta:

   ```powershell
   New-NetFirewallRule -DisplayName "ChordVault 8081" -Direction Inbound -Protocol TCP -LocalPort 8081 -Action Allow -Profile Private
   ```

   La red Wi-Fi también tiene que estar como **Privada** (Configuración → Red e Internet → Wi-Fi → tu red → *Tipo de
   perfil de red*).

Algunas redes (escuela, cafés, redes de invitados) impiden que los aparatos se vean entre sí. Si en tu caso es así, usa
el celular como punto de acceso (zona Wi-Fi) y conecta la computadora a él, o publica la app con un túnel HTTPS (por
ejemplo Cloudflare Tunnel o ngrok). Un túnel deja la app abierta a cualquiera que tenga el enlace: ciérralo con
**Ctrl + C** al terminar, y si lo usas pon `COOKIE_SEGURA=1`.

La interfaz está pensada primero para pantallas de celular (botones táctiles de 44 px o más, menú inferior, campos de 16 px
para que iPhone no haga zoom, respeta las muescas de pantalla y el tema claro/oscuro).

**Agregarla a la pantalla de inicio:** en Chrome de Android, menú ⋮ → *Agregar a la pantalla principal* o *Instalar app*; en
iPhone (Safari), botón Compartir → *Agregar a inicio*. Con `http://` en tu red local queda como acceso directo; para que el
navegador la instale como app completa (sin barra de direcciones) hay que publicarla con **HTTPS** y poner
`COOKIE_SEGURA=1`. Con `COOKIE_SEGURA=1` y `http://` no podrás iniciar sesión, porque el navegador no envía cookies
«seguras» por una conexión sin cifrar.

---

## 5. Pruebas automáticas

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

Las pruebas **no necesitan internet ni Supabase**: usan una base de datos falsa en memoria (`tests/fake_supabase.py`) que
aplica las mismas llaves foráneas, validaciones y restricciones únicas que `sql/chordvault.sql`, y una carpeta temporal en
lugar de `almacen/`. Ejemplos útiles:

```powershell
python -m pytest tests/test_modulo5_practica.py      # solo un módulo
python -m pytest -k "historial"                      # solo las pruebas cuyo nombre incluya «historial»
python -m pytest -x                                  # se detiene en la primera que falle
```

| Archivo | Qué vigila |
|---|---|
| `tests/test_modulo1_cuenta.py` … `tests/test_modulo6_estadisticas.py` | Cada requerimiento (RF) de su módulo, con sus flujos alternativos y mensajes. |
| `tests/test_conversion.py` | La conversión MP3 → MIDI → partitura con audios sintéticos. |
| `tests/test_transversales.py` | Control de acceso, CSRF, errores con código, cabeceras de seguridad. |
| `tests/test_arranque.py` | Que la aplicación arranque y sus rutas respondan. |
| `tests/test_proyecto.py` | El proyecto completo: `requirements.txt`, `.env.example`, `.gitignore`, secretos, SQL contra la base falsa, estilos, accesibilidad de las pantallas, enlaces rotos y este README. |
| `tests/test_diseno.py` | El estilo formal: el ojito de la contraseña, la tabla de tonalidades del inicio, el recuadro de tono del repertorio y del visor, la paleta (contraste y uso del naranja), las tipografías, el logotipo y que no haya adornos de juego. |
| `tests/ojo_clave.js` | Lo corre `test_diseno.py` con Node (si no lo tienes, esa prueba se salta sola): simula la pantalla para comprobar que el ojito muestra y oculta la contraseña, que se oculta al enviar y que no le recorta espacios. |

**Ver las pantallas con datos de ejemplo, sin Supabase:**

```powershell
python tests/servidor_demo.py 8099
```

Abre <http://localhost:8099> e inicia sesión con `ana@correo.com` / `Clave1234` (canciones convertidas, rutinas y un
historial de sesiones ya creados). No toca tu `almacen/` ni tu base de datos.

---

## 6. Conecta la carpeta con GitHub

Tu repositorio es <https://github.com/stephaniesantander63-droid/ChordVault.git>. La carpeta `chord_vault` todavía **no es un
repositorio de Git** (no tiene `.git`) y el proyecto se entrega **sin commit ni push**: tú decides cuándo subirlo.

**Primera vez que usas Git en esta computadora** (solo una vez):

```powershell
git config --global user.name "Stephanie Ramírez Santander"
git config --global user.email "tu-correo@ejemplo.com"
```

**Vincula la carpeta con el repositorio** (en la terminal de VS Code, dentro de `chord_vault`):

```powershell
git init
git branch -M main
git remote add origin https://github.com/stephaniesantander63-droid/ChordVault.git
git fetch origin
```

Mira lo que respondió `git fetch origin`:

- **No imprimió nada** → el repositorio está vacío. Ve directo a «Primer commit y push».
- **Imprimió `* [new branch] main -> origin/main`** → GitHub ya creó archivos (por ejemplo `README.md`, `.gitignore` o
  `LICENSE`). Para conservar ese historial sin conflictos, ejecuta:

  ```powershell
  git reset origin/main
  git status
  ```

  Verás tus archivos como *modified* (`README.md`, `.gitignore`: se quedan los de ChordVault) y sin seguimiento
  (*Untracked*). Si aparece `deleted: LICENSE` (o cualquier archivo que GitHub creó y tú no tienes) recupéralo con
  `git restore LICENSE`, para no borrarlo del repositorio.
- Si dijo `origin/master` en lugar de `origin/main`, usa `master` donde veas `main` en estos comandos.

**Primer commit y push:**

```powershell
git add .
git status
git commit -m "ChordVault: aplicación web móvil con los 6 módulos"
git push -u origin main
```

- Antes del commit, `git status` **no debe listar** `.env`, `.secret_key`, `.venv`, `logs/` ni `almacen/` (están en
  `.gitignore`). Si aparece alguno, **detente** y avisa.
- Al hacer `push`, Windows abre una ventana del navegador para que inicies sesión en GitHub (ya no se usa contraseña).
- Después, el día a día es: `git add .` → `git commit -m "qué cambiaste"` → `git push`.
- Los avisos *LF will be replaced by CRLF* son normales en Windows y no afectan al proyecto.

**Si algo sale mal con el reset:** clona el repositorio en una carpeta temporal (`git clone
https://github.com/stephaniesantander63-droid/ChordVault.git C:\temp\ChordVault`), mueve la carpeta oculta `.git` de ahí a
`chord_vault`, y sigue en `git status`.

**OneDrive y Git:** si Git se queja de `index.lock` o va muy lento, pausa la sincronización de OneDrive un momento.

---

## 7. Cómo está organizado el proyecto

```
chord_vault/
├── app.py                    # Punto de entrada: rutas (urls), logging y arranque del servidor
├── config.py                 # Lee .env y define las constantes (llaves, límites, zona horaria)
├── .env.example              # Plantilla del .env (sin llaves reales)   ·   .env y .secret_key NO se suben
├── requirements.txt          # Librerías de ejecución (versiones fijas)
├── requirements-dev.txt      # + librerías para las pruebas
├── requirements-audio.txt    # Opcional: Basic Pitch y librosa
├── runtime.txt               # Python 3.14.3
├── pytest.ini
├── herramientas/
│   └── generar_ejemplos.py   # Solo para desarrollar: genera el MP3, el MIDI y la partitura de las piezas de ejemplo
├── sql/
│   ├── chordvault.sql        # Las 7 tablas (se pega en el SQL Editor de Supabase)
│   └── reiniciar.sql         # BORRA las 7 tablas (solo para empezar de cero)
├── static/                   # Lo que descarga el navegador
│   ├── css/style.css         # Todos los estilos; los colores viven en variables (tema claro y oscuro)
│   ├── js/                   # script.js (común), un archivo por pantalla, vendor/ (VexFlow y Chart.js)
│   ├── fonts/                # Las dos tipografías de la app (.woff2) con su licencia; se sirven desde aquí, sin Google Fonts
│   ├── img/                  # Logo e iconos de la app (180, 192 y 512 px)
│   ├── manifest.json         # Datos para agregarla a la pantalla de inicio
│   └── index.html            # Cada carpeta static/ lleva uno en blanco: evita que se liste su contenido
├── mvc/
│   ├── ejemplos/             # Repertorio de ejemplo: fichas.json y piezas/ (MP3, MIDI y partitura de las piezas que suenan)
│   ├── models/               # Acceso a Supabase: conexion.py + model_<tabla>.py (uno por tabla)
│   ├── controllers/          # UN archivo por acción o página (GET y POST)
│   ├── views/                # UNA vista por controlador + template.html (layout) + parciales/
│   └── services/             # Reglas que no son ni modelo, ni vista, ni controlador
├── tests/                    # Pruebas automáticas (pytest)
├── almacen/                  # (se crea sola) MP3, MIDI y partituras de cada usuario; no se sube a GitHub
└── logs/                     # (se crea sola) chordvault.log con el detalle técnico de los errores; no se sube
```

Las convenciones del profesor se respetan: rutas en la tupla `urls` con el nombre de la clase, un controlador por acción,
modelos con métodos en *camelCase* y el SQL equivalente en un comentario, identificadores en la URL con la firma
`id:firma` (HMAC-SHA256), vistas con `$def with(...)` y `template.html` como layout.

`mvc/services/` contiene: `archivos.py` (rutas seguras dentro de `almacen/`), `audio_midi.py` (MP3 → MIDI), `partitura.py`
(MIDI → partitura de VexFlow), `conversion.py` (hilos de conversión), `practica.py` (reglas de rutinas y sesiones),
`estadisticas.py` (cálculos con pandas), `validaciones.py`, `seguridad.py` (firmas, contraseñas, CSRF), `sesion.py`,
`pipeline.py` (control de acceso y cabeceras de seguridad de todas las peticiones), `errores.py`, `formato.py` (fechas y
duraciones), `catalogos.py`, `avisos.py`, `ejemplos.py` (repertorio de ejemplo) y `plantillas.py`.

---

## 8. Dónde está cada requerimiento

| Módulo | Controladores (`mvc/controllers/`) | Modelo (`mvc/models/`) | Servicios y JavaScript |
|---|---|---|---|
| 1. Cuenta (RF01–RF11) | `index.py`, `aviso_privacidad.py`, `registro.py`, `login.py`, `cerrar_sesion.py`, `mi_cuenta.py`, `editar_cuenta.py`, `cambiar_password.py`, `eliminar_cuenta.py`, `cambiar_tema.py` | `model_usuarios.py` | `mvc/services/seguridad.py`, `mvc/services/sesion.py`, `mvc/services/avisos.py` |
| 2. Carga y conversión (RF12–RF18) | `subir_cancion.py`, `adjuntar_audio.py`, `estado_conversion.py` | `model_lista_canciones.py` | `mvc/services/conversion.py`, `mvc/services/audio_midi.py`, `mvc/services/partitura.py`, `mvc/services/ejemplos.py`, `static/js/subir_cancion.js`, `static/js/estado_conversion.js` |
| 3. Repertorio (RF19–RF26) | `repertorio.py`, `cargar_ejemplos.py`, `buscar_cancion.py`, `filtrar_artista.py`, `filtrar_genero.py`, `filtrar_tono.py`, `ver_cancion.py`, `editar_cancion.py`, `borrar_cancion.py` | `model_lista_canciones.py` | `static/js/repertorio.js` |
| 4. Visor (RF27–RF40) | `visor.py`, `archivo_partitura.py`, `archivo_audio.py`, `archivo_midi.py`, `secciones.py`, `crear_seccion.py`, `borrar_seccion.py` | `model_secciones.py` | `static/js/visor.js` (RF28–RF35, RF39 y RF40 los ejecuta el navegador), `static/js/vendor/vexflow.js` |
| 5. Práctica (RF41–RF55) | `crear_rutina.py`, `rutinas.py`, `ver_rutina.py`, `editar_rutina.py`, `borrar_rutina.py`, `agregar_bloque.py`, `borrar_bloque.py`, `asignar_dia.py`, `quitar_dia.py`, `planificador.py`, `guardar_meta.py`, `iniciar_sesion_practica.py`, `sesion_practica.py`, `completar_bloque.py`, `guardar_nota.py`, `finalizar_sesion.py` | `model_rutinas.py`, `model_bloques_rutina.py`, `model_rutina_dias.py`, `model_sesiones_practica.py` | `mvc/services/practica.py`, `static/js/rutina.js`, `static/js/sesion.js` |
| 6. Estadísticas (RF56–RF61) | `estadisticas.py`, `historial.py`, `ver_sesion.py` | `model_sesiones_practica.py` | `mvc/services/estadisticas.py`, `static/js/estadisticas.js`, `static/js/vendor/chart.umd.js` |

---

## 9. Códigos de error

Cuando algo falla por un motivo técnico, la persona ve solo: *«No pudimos completar la operación. Código: E5xx.
Inténtalo de nuevo.»* El detalle (sin contraseñas ni correos) queda en `logs/chordvault.log`. El código es la letra **E**,
el número del módulo y la posición del requerimiento dentro del módulo; por ejemplo RF03 → **E103** y RF56 → **E601**.

| Módulo | Códigos |
|---|---|
| 1. Cuenta | E101 a E111 |
| 2. Carga y conversión | E201 a E207 |
| 3. Repertorio | E301 a E308 |
| 4. Visor | E401 a E414 |
| 5. Práctica | E501 a E515 |
| 6. Estadísticas e historial | E601 a E606 |
| Cualquier otro fallo no previsto | **E999** |

Para buscar uno: abre `logs/chordvault.log` y busca el código (por ejemplo `E601`). El archivo rota solo al llegar a 1 MB.

---

## 10. Seguridad y RLS de Supabase

- **Solo la llave *anon / publishable*.** Vive en `.env`, en el servidor; nunca llega al navegador. La llave `service_role`
  no se usa y la aplicación se niega a arrancar con ella.
- **Cada persona ve solo lo suyo (RNT01 y RNT02).** La aplicación comprueba el dueño de cada canción, rutina y sesión en
  cada petición. Los identificadores van firmados en la URL (`id:firma`); lo ajeno o alterado se trata igual que lo que no
  existe (pantalla «No encontrado»).
- **Contraseñas** con hash y sal (`werkzeug.security`), **cookie de sesión** firmada, `HttpOnly` y `SameSite`, que vence a
  las 8 horas; **token CSRF** en todos los formularios; **CSP** que solo permite scripts del propio sitio (sin código
  en línea y sin CDN).
- **Los archivos** (MP3, MIDI, partituras) no están en `static/`: se entregan solo por rutas protegidas, y las rutas se
  validan para que nunca salgan de `almacen/`.
- **RLS (Row Level Security).** Si una tabla tiene RLS activado y *sin políticas*, la aplicación no ve nada (listas vacías)
  y no puede guardar. Por eso `sql/chordvault.sql` trae dos opciones, igual que en las instrucciones del profesor:
  **Opción A** (activa): `disable row level security`, la rápida para la práctica escolar. **Opción B** (comentada): RLS
  activado con una política abierta para `anon`. Importante: **ninguna de las dos protege los datos a nivel de base de datos**,
  porque la llave `anon` puede leer y escribir en las tablas; la protección real es que la llave solo está en el servidor y
  que la aplicación aplica los permisos de cada usuario. Para tener protección a nivel de base de datos se necesitaría
  Supabase Auth con políticas por usuario (fuera del alcance de este proyecto).

---

## 11. Audio: transcriptor ligero y Basic Pitch (opcional)

Convertir un MP3 en notas puede hacerse de dos maneras (variable `TRANSCRIPTOR` en `.env`):

- **`ligero`** (incluido): un transcriptor propio que solo usa numpy, soundfile y mido. Funciona en Windows sin instalar
  TensorFlow y detecta varias notas a la vez, pero es aproximado.
- **`basic_pitch`**: usa el modelo Basic Pitch de Spotify (más preciso). Se instala aparte:

  ```powershell
  pip install -r requirements-audio.txt
  ```

  Estos paquetes son pesados y pueden no tener versión para tu Python (TensorFlow suele ir atrás de las versiones nuevas).
  **Si `pip` falla, no pasa nada:** con `TRANSCRIPTOR=auto` la aplicación usa Basic Pitch solo si está instalado y, si no,
  el transcriptor ligero.

### Guitarra y piano: separar el instrumento del resto de la canción

ChordVault transcribe **guitarra y piano**. El instrumento se elige al crear la cuenta (y se puede cambiar en
*Mi cuenta → Editar mis datos*): las canciones que conviertas después se transcriben con ese instrumento. Las
canciones que ya estaban convertidas conservan su partitura; para rehacerlas con otro instrumento hay que volver a
adjuntar el audio.

- **Guitarra**: un pentagrama con clave de sol (se lee una octava más arriba de lo que suena), notas de mi 2 a mi 6 y
  hasta 6 notas a la vez.
- **Piano**: pentagrama doble (clave de sol para la mano derecha y de fa para la izquierda; el corte está en el do
  central), notas de do 2 a do 7 y hasta 10 notas a la vez.

Antes de convertir a notas, la aplicación separa el instrumento del resto del audio (voz, batería, ruido) y la
partitura se hace solo con esa señal. Se controla con `AISLAR_INSTRUMENTO` en `.env`:

- **`auto`** (por defecto): usa Demucs si está instalado y, si no, el filtro incluido.
- **`filtro`**: filtro propio con numpy (separa lo armónico de lo percusivo, limita la banda del instrumento y quita el
  ruido constante). No necesita instalar nada.
- **`demucs`**: separación con inteligencia artificial (más limpia; tiene pista de guitarra y de piano). Se instala
  aparte, es pesada y descarga un modelo la primera vez: `pip install -r requirements-separacion.txt`.
- **`no`**: no separa (se usa la mezcla completa).

Si la separación falla, la conversión **no se detiene**: sigue con la mezcla. El filtro no puede separar una voz u otro
instrumento que toquen las mismas notas (una voz sobre el piano, por ejemplo); para eso conviene Demucs.

---

## 12. Diferencias con el proyecto base del profesor

Lo que se **conservó**: web.py 0.76, Supabase con el SDK oficial, `python-dotenv`, estructura MVC con un controlador y una
vista por acción, modelos por tabla, hash `id:firma`, errores numerados, `static/` con `index.html` en blanco,
`.vscode/settings.json` y las 38 dependencias de `requirements.txt`.

Lo que **se agregó o cambió** (conviene comentarlo con el profesor):

1. **`mvc/services/`**: carpeta nueva para reglas de negocio que no son modelo, vista ni controlador (conversión de audio,
   estadísticas, seguridad, validaciones…). Así los controladores se quedan cortos.
2. **Un solo cliente de Supabase** compartido (`mvc/models/conexion.py`) en lugar de crear uno en cada modelo, con la
   comprobación `python -m mvc.models.conexion` para las 7 tablas.
3. **Vistas con un `render` común** (`mvc/services/plantillas.py`), que además entrega a las plantillas funciones de ayuda
   (fechas, iconos, token CSRF), en lugar de crear `web.template.render` en cada controlador.
4. **Un procesador de peticiones** (`mvc/services/pipeline.py`, enlazado en `app.py`) que revisa el acceso, el CSRF y agrega
   las cabeceras de seguridad.
5. **Usuarios propios** (tabla `usuarios` con hash de contraseña) en lugar de Supabase Auth, porque los requerimientos
   piden registrar el Aviso de Privacidad aceptado, el instrumento y el tema.
6. **La clave del hash** (`SECRET_KEY`) está en `.env`, como sugería el profesor, y no en el código.
7. **Dos librerías de JavaScript** (VexFlow y Chart.js), aunque la base pide «JavaScript sin librerías»: son necesarias para
   dibujar la partitura y la gráfica, y se incluyen en `static/js/vendor/` (sin CDN).
8. **Pandas** para las estadísticas de práctica (RTT01).
9. **Pruebas automáticas** en `tests/` (el proyecto base no tiene).

No se incluyó el archivo `LICENSE` del proyecto base: es del profesor.

---

## 13. Problemas comunes

| Síntoma | Causa probable y solución |
|---|---|
| `python` no se reconoce | Python no está en el PATH. Reinstálalo marcando *Add python.exe to PATH* o usa `py -3.14 -m venv .venv`. |
| `Activate.ps1` no se puede cargar | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y vuelve a activar. |
| `ModuleNotFoundError: web` (o `supabase`, `pandas`…) | No está activado el `.venv` (debe verse `(.venv)` en la terminal) o falta `pip install -r requirements.txt`. |
| `pip install` falla con numpy o pandas | Usa Python **de 64 bits** (3.12 o superior; el proyecto usa 3.14) y actualiza pip: `python -m pip install --upgrade pip`. |
| `pip install` dice `No matching distribution found for numpy==2.5.5` (o `more-itertools`, `pandas`…) | Tu Python es **anterior a 3.12**. Revisa con `python --version`; si sale 3.10 o 3.11, instala Python 3.12 o superior (las librerías están fijadas a versiones que ya no soportan las anteriores) y crea el entorno otra vez: `py -3.12 -m venv .venv`. Con 3.12, 3.13 y 3.14 funciona igual. **librosa y basic-pitch no se necesitan**: son opcionales (`requirements-audio.txt`). |
| Entra a la cuenta pero sale «No pudimos mostrar la partitura» | Varias personas usan **el mismo proyecto de Supabase** (mismo `.env`): las canciones viven en la base de datos, pero los archivos (`almacen/`) están solo en la computadora donde se subieron. Las piezas de ejemplo se restauran solas al abrirlas; un MP3 propio hay que **volver a adjuntarlo** (Repertorio → la canción → Adjuntar audio). Lo más limpio es que cada integrante cree su **propio** proyecto de Supabase, ejecute `sql/chordvault.sql` y use su `.env`. El detalle técnico queda en `logs/chordvault.log` (código E401). |
| `Faltan SUPABASE_URL y SUPABASE_KEY` | No existe `.env` en la raíz del proyecto o está mal escrito. Copia `.env.example` y llénalo. |
| `todavía tienen los valores de ejemplo` (o, en `logs/chordvault.log`, `ConnectError: getaddrinfo failed` con códigos E102 / E104) | El `.env` sigue siendo la plantilla (`TU-PROYECTO.supabase.co`) o no hay internet. Pon tu **Project URL** y tu llave en `.env`, guarda y reinicia el servidor (**Ctrl + C** y otra vez `python app.py 8081`): el `.env` solo se lee al arrancar. |
| `SUPABASE_KEY es una llave secreta` | Pusiste la `service_role`. Usa la **anon / publishable key**. |
| `[FALLA] usuarios: la tabla no existe todavía` (en el log: `PGRST205`, «Could not find the table») | Falta ejecutar `sql/chordvault.sql` en el SQL Editor de Supabase. |
| Las listas salen vacías o no se guarda nada (aparece un código E1xx a E6xx) | RLS activado sin políticas, `.env` mal escrito o tablas sin crear. Revisa la [sección 10](#10-seguridad-y-rls-de-supabase) y `logs/chordvault.log`. |
| No puedo iniciar sesión desde el celular ni desde otra computadora | `COOKIE_SEGURA=1` con `http://`. Déjalo en `0` mientras no uses HTTPS. |
| El celular no abre la página | Escribiste `localhost` (en el celular hay que usar la IP que imprime la terminal), no están en la misma red Wi-Fi, o el Firewall bloqueó a Python (permite *Redes privadas*; ver sección 4). |
| `OSError: ... address already in use` | El puerto está ocupado: usa otro (`python app.py 8082`) o cierra el otro servidor. |
| «No pudimos leer el archivo de audio» | El archivo está dañado o no es un MP3 de verdad (renombrar un `.wav` no basta). |
| «No encontramos notas en el audio» | El audio es silencio o ruido sin notas claras. Prueba con una melodía simple. |
| Se rechaza un MP3 grande | El límite es 20 MB (`MAX_MB` en `.env`). |
| Aparece «Código: E999» | Fallo no previsto. El detalle está en `logs/chordvault.log`. |
| `python -m pytest` dice «instalado X, fijado Y» | Las versiones instaladas no son las de `requirements.txt`: ejecuta otra vez `pip install -r requirements.txt` (y `requirements-dev.txt`). |
| Git: `index.lock` o va muy lento | OneDrive está sincronizando la carpeta. Pausa la sincronización un momento. |
| Cambié un estilo y no se ve | El navegador guardó el archivo anterior: recarga con **Ctrl + F5**. |
| No aparece el ojito en el campo de contraseña | El ojito lo muestra `static/js/script.js`: si el navegador no lo cargó (o tiene JavaScript apagado) no aparece, y la contraseña se escribe normal, oculta. Recarga con **Ctrl + F5**. |
| Las letras se ven con otra tipografía | Las fuentes viven en `static/fonts/`; si no cargan, la app usa la del sistema y funciona igual. Revisa que existan los dos `.woff2` y recarga con **Ctrl + F5**. |

---

## 14. Librerías de terceros incluidas

Se sirven desde `static/js/vendor/` (no se descargan de internet) junto con su licencia:

- **VexFlow 4.2.5** (MIT) — dibuja la partitura. `static/js/vendor/LICENSE-vexflow.txt`
- **Chart.js 4.4.9** (MIT) — dibuja la gráfica de minutos por día. `static/js/vendor/LICENSE-chartjs.txt`

Las tipografías se sirven desde `static/fonts/` (tampoco se descargan de internet) y las dos son libres (SIL Open Font License 1.1):

- **Source Serif 4** — los títulos y los nombres de las canciones. `static/fonts/LICENSE-source-serif-4.txt`
- **Source Sans 3** — el texto de las pantallas, con cifras de ancho fijo. `static/fonts/LICENSE-source-sans-3.txt`

Las librerías de Python y sus versiones están en `requirements.txt`.
