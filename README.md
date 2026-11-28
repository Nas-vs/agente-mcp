# Guía Práctica Agentes: MCP con API de Google AI Studio

**Autor:**  Nasly Vanesa Valencia, Juan David Arzayus, Diego Toro
**Curso:** Inteligencia Artificial

Agente conversacional construido con **Gemini** (Google AI Studio) y el protocolo **MCP (Model Context Protocol)**. El asistente usa *Tool Calling* para trabajar con archivos y directorios del sistema y, en el reto, con archivos de **Excel** a través de un segundo servidor MCP propio. Todo se pide en lenguaje natural: el usuario nunca le dice qué herramienta usar.

---

## 1. Estructura del proyecto

```
agente-mcp/
├── archivos_prueba/          # Carpeta de trabajo: aquí el agente crea/lee los archivos
├── capturas/                 # Evidencias (capturas de pantalla de las pruebas)
├── env_mcp/                  # Entorno virtual (no se sube al repositorio)
├── mi_servidor_mcp.py        # Parte 2: servidor MCP de archivos (FileServer)
├── chat_ia.py                # Parte 3: chat Gemini conectado a 1 servidor MCP
├── servidor_excel_mcp.py     # Parte 5: servidor MCP de Excel (ExcelServer)
├── chat_dos_servidores.py    # Parte 5: chat Gemini conectado a 2 servidores MCP
├── requirements.txt
└── README.md
```

## 2. Instalación y ejecución (Parte 1)

```bash
# 1. Crear y activar el entorno virtual
python -m venv env_mcp
.\env_mcp\Scripts\activate          # Windows (PowerShell / CMD)
source env_mcp/bin/activate         # Linux / macOS

# 2. Instalar dependencias
pip install --upgrade -r requirements.txt

# 3. Configurar la API Key de Google AI Studio (https://aistudio.google.com/apikey)
#    Crear un archivo .env en la carpeta del proyecto con esta línea:
#    GEMINI_API_KEY=tu_api_key

# 4. Ejecutar
python chat_ia.py                   # Partes 3 y 4
python chat_dos_servidores.py       # Parte 5
```

> La API Key se lee del archivo `.env` (o de la variable de entorno `GEMINI_API_KEY`). El `.env` está en `.gitignore`, así que la clave nunca se sube al repositorio.

Los chats muestran qué herramientas llamó el modelo en cada respuesta (`[herramienta] nombre(args)`), leyendo las llamadas a funciones que quedan guardadas en el historial del chat (`chat.get_history()`).

Ambos chats lanzan los servidores MCP con `archivos_prueba/` como directorio de trabajo, así que los archivos que crea el agente quedan ahí y no se mezclan con el código.

---

## 3. Arquitectura

```
 Usuario ──► chat (Gemini SDK, client.aio.chats) ──► Modelo gemini-3.1-flash-lite
                    │  tools=[session, ...]                │
                    │                                      │ decide qué herramienta llamar
                    ▼                                      ▼
            ClientSession (MCP, stdio) ◄──── function call / resultado
                    │
        ┌───────────┴────────────┐
        ▼                        ▼
  mi_servidor_mcp.py      servidor_excel_mcp.py
   (FileServer)             (ExcelServer, openpyxl)
        │                        │
        ▼                        ▼
   Sistema de archivos     Archivos .xlsx
```

1. El chat abre cada servidor MCP como un **subproceso** y se comunica con él por **stdio** (`StdioServerParameters` + `stdio_client`).
2. `session.initialize()` hace el *handshake* MCP y el cliente obtiene la lista de herramientas: nombre, parámetros (a partir de los *type hints*) y descripción (a partir del *docstring*).
3. Al pasar `tools=[session]` en `GenerateContentConfig`, el SDK de Gemini convierte esas herramientas en *function declarations*. Cuando el modelo responde con una llamada a función, el SDK la ejecuta automáticamente en el servidor MCP (*automatic function calling*), le devuelve el resultado al modelo y repite el ciclo hasta obtener la respuesta final en texto.
4. `client.aio.chats.create(...)` guarda el historial de la conversación, y eso le da **memoria** al agente.

### Herramientas del servidor de archivos (`mi_servidor_mcp.py`)

| Herramienta | Función |
|---|---|
| `listar_archivos(ruta=".")` | Lista el contenido de una carpeta |
| `leer_archivo(ruta)` | Lee un archivo de texto |
| `crear_archivo_txt(nombre, contenido="")` | Crea un `.txt` con contenido inicial |
| `agregar_contenido(ruta, contenido)` | Agrega texto al final de un archivo |
| `directorio_actual()` | Devuelve el directorio de trabajo |
| `obtener_ruta(ruta)` | Devuelve la ruta absoluta |
| `cambiar_directorio(ruta)` | Cambia el directorio de trabajo |

### Herramientas del servidor de Excel (`servidor_excel_mcp.py`)

| Herramienta | Función |
|---|---|
| `crear_excel(ruta, nombre_hoja="Hoja1", encabezados=[])` | Crea un `.xlsx` nuevo (no sobrescribe si ya existe) |
| `listar_hojas(ruta)` | Lista las hojas del libro |
| `leer_excel(ruta, hoja="")` | Devuelve el contenido de una hoja como `list[list[str]]` |
| `escribir_celda(ruta, celda, valor, hoja="")` | Escribe en una celda (`"B3"`) |
| `agregar_filas(ruta, filas, hoja="")` | Agrega filas al final de la hoja (`list[list[str]]`) |
| `crear_hoja(ruta, nombre_hoja)` | Agrega una hoja nueva |
| `directorio_excel()` | Devuelve el directorio de trabajo del servidor de Excel |

**Decisiones de diseño:**
- **Type hints simples** (`str`, `list[str]`, `list[list[str]]`), como pide el reto, para que el esquema JSON que recibe Gemini sea fácil de llenar.
- **Docstrings descriptivos** con ejemplos (`'A1'`, `[["Nombre","Edad"],["Ana","25"]]`), porque son lo único que el modelo lee para decidir qué herramienta usar y cómo llenar sus parámetros.
- **Errores como texto claro**, sin lanzar excepciones: archivo inexistente, hoja inexistente (con la lista de hojas disponibles), celda inválida, archivo ya existente y archivo abierto en Excel (`PermissionError`). Así el modelo puede explicarle el error al usuario o corregir la llamada por su cuenta.
- **Conversión de números:** `"25"` se guarda como número en Excel, para poder ordenar o sumar después.
- La extensión `.xlsx` se agrega sola si el modelo la omite.

---

## 4. Pruebas (Parte 4: un servidor, `chat_ia.py`)

Las instrucciones se escriben en lenguaje natural, sin nombrar herramientas.

| # | Prueba | Instrucción | Herramientas que se espera use el agente | Qué demuestra | Evidencia |
|---|---|---|---|---|---|
| 1 | Archivos | "Crea un archivo y escribe algo en él." | `crear_archivo_txt` | Tool calling: el modelo traduce una orden en lenguaje natural a una acción real | `capturas/p4_1_archivos.png` |
| 2 | Memoria | "Agrégale otra línea a ese archivo." | `agregar_contenido` | Memoria conversacional: sabe a qué archivo se refiere "ese" sin que se repita el nombre | `capturas/p4_2_memoria.png` |
| 3 | Lectura | "Muéstrame qué archivos hay en la carpeta y lee el que acabamos de crear." | `listar_archivos` + `leer_archivo` | Encadena varias herramientas en un mismo turno | `capturas/p4_3_lectura.png` |
| 4 | Contexto | "¿En qué carpeta estás y cuál es la ruta de ese archivo?" | `directorio_actual` + `obtener_ruta` | Usa el contexto acumulado y consulta el estado real del sistema | `capturas/p4_4_contexto.png` |

**Resultados observados** (ejecución con `gemini-3.1-flash-lite`):

1. **Archivos:** el agente eligió por su cuenta `crear_archivo_txt` y creó `archivo_prueba.txt` con un texto de prueba.
2. **Memoria:** sin que se repitiera el nombre, llamó a `agregar_contenido` sobre `archivo_prueba.txt`. Recordó el archivo gracias al historial del chat y usó la ruta absoluta que le había devuelto la herramienta en el turno anterior.
3. **Lectura:** encadenó dos herramientas en un mismo turno (`listar_archivos` y `leer_archivo`) y mostró el contenido con las dos líneas. Quedó una línea en blanco entre ellas porque el modelo empezó el texto con `\n` y la herramienta ya agrega su propio salto de línea.
4. **Contexto:** respondió con `directorio_actual` y `obtener_ruta`: carpeta `archivos_prueba/` y ruta absoluta del archivo.

En una de las ejecuciones la API respondió `503 UNAVAILABLE` (alta demanda del modelo). El `try/except` del chat capturó el error, la conversación siguió funcionando y, al repetir la prueba, todo salió bien.

![Prueba 1](capturas/p4_1_archivos.png)
![Prueba 2](capturas/p4_2_memoria.png)
![Prueba 3](capturas/p4_3_lectura.png)
![Prueba 4](capturas/p4_4_contexto.png)

---

## 5. Reto (Parte 5: dos servidores, `chat_dos_servidores.py`)

### Paso 2: cómo se integran los dos servidores
- Se crea un `StdioServerParameters` por servidor y se abre **una `ClientSession` por servidor**.
- Las dos sesiones se pasan juntas a Gemini: `tools=[session_archivos, session_excel]`. El modelo ve un único catálogo con las 14 herramientas y no necesita saber de qué servidor viene cada una.
- Las instrucciones del sistema describen los dos grupos de herramientas y piden combinarlos (leer `.txt` y luego volcar su contenido en Excel).
- Al iniciar, el chat muestra qué herramientas aporta cada servidor, como comprobación.

### Paso 3: prueba final

| # | Instrucción | Herramientas que se espera use el agente | Evidencia |
|---|---|---|---|
| 1 | "Crea al menos 3 archivos de texto, cada uno con información de una persona o un tema distinto (por ejemplo: nombre, edad y ciudad, o un libro con su autor y su año). Hazlo con contenido diferente en cada uno." | `crear_archivo_txt` ×3 (o más) | `capturas/p5_1_txt.png` |
| 2 | "Ahora lee los archivos de texto que acabas de crear y organiza su contenido en una tabla dentro de un nuevo archivo de Excel." | `leer_archivo` ×3 → `crear_excel` (con encabezados) → `agregar_filas` (y opcionalmente `leer_excel` para verificar) | `capturas/p5_2_excel.png`, `capturas/p5_3_excel_abierto.png` |

La segunda instrucción es la prueba clave del reto: el agente tiene que usar herramientas de **los dos servidores** en un solo turno. Lee con el servidor de archivos, interpreta el texto para sacar columnas como Nombre, Edad y Ciudad, y escribe con el servidor de Excel. Para "a los archivos que acabas de crear" depende de la memoria del chat.

**Resultados observados** (ejecución con `gemini-3.1-flash-lite`):

- **Turno 1:** el agente llamó 3 veces a `crear_archivo_txt` y creó `persona1.txt`, `persona2.txt` y `persona3.txt` (Ana, 25, Madrid; Luis, 30, Barcelona; Carla, 28, Valencia). Por iniciativa propia, ofreció pasar los datos a Excel.
- **Turno 2:** combinó los **dos servidores** en un solo turno. Primero 3 × `leer_archivo` (FileServer) y luego `crear_excel` con encabezados `Nombre, Edad, Ciudad` y hoja *Personas*, y `agregar_filas` con una fila por persona (ExcelServer). Recordó qué archivos había creado en el turno anterior sin que se le dijeran los nombres.
- **Resultado:** `archivos_prueba/personas.xlsx` con la tabla completa. Las edades quedaron guardadas como números.
- **Observación:** el modelo no usó `leer_excel` para verificar lo que escribió. Para una tarea más larga convendría pedírselo en las instrucciones del sistema.

![Archivos txt](capturas/p5_1_txt.png)
![Excel generado](capturas/p5_2_excel.png)
![Excel abierto](capturas/p5_3_excel_abierto.png)

---

## 6. Análisis

**¿Cómo decide el modelo qué herramienta usar?**
No tiene acceso al código de los servidores. Solo recibe el **nombre**, el **docstring** y el **esquema de parámetros** de cada herramienta. Por eso unos nombres descriptivos (`agregar_filas`, `leer_excel`) y unos docstrings con ejemplos influyen directamente en la calidad del agente. Una herramienta mal documentada se usa mal o no se usa.

**Memoria conversacional.**
El objeto `chat` del SDK reenvía el historial completo en cada mensaje, incluidas las llamadas a herramientas y sus resultados. Por eso el agente resuelve referencias como "ese archivo" o "los que acabas de crear". Esta memoria vive solo mientras el programa está abierto: al salir se pierde. Además, el historial crece con cada turno, y con él los tokens consumidos.

**Ventaja de MCP frente a definir funciones directamente.**
Las herramientas viven en procesos independientes, con un protocolo estándar. El mismo `servidor_excel_mcp.py` podría conectarse a otro cliente MCP (por ejemplo, otro LLM o un IDE) sin cambiarlo. Agregar capacidades nuevas es tan simple como sumar otra sesión a la lista `tools`, como se hizo en el reto.

**Problema encontrado: el directorio de trabajo entre dos servidores.**
Cada servidor es un proceso distinto y tiene su propio directorio actual. Si el agente usa `cambiar_directorio` en el servidor de archivos, el de Excel no se entera, y una misma ruta relativa apuntaría a carpetas distintas. Para evitarlo:
1. Los dos servidores arrancan en la misma carpeta (`cwd=archivos_prueba`).
2. Las instrucciones del sistema piden usar rutas absolutas en Excel si se cambia de directorio.
3. El servidor de Excel expone `directorio_excel()` para que el modelo pueda comprobarlo.

**Seguridad y limitaciones.**
- El servidor de archivos no restringe rutas: el modelo podría leer o escribir en cualquier carpeta a la que tenga acceso el usuario, y `crear_archivo_txt` sobrescribe archivos existentes sin preguntar. En un sistema real habría que limitar las operaciones a una carpeta permitida, pedir confirmación antes de sobrescribir y validar las rutas (por ejemplo, contra `../`).
- `leer_archivo` y `listar_archivos` no manejan errores: si el archivo no existe, la excepción sube al cliente. El servidor de Excel sí devuelve mensajes claros, y la diferencia muestra por qué conviene hacerlo.
- Con `temperature=0.8` el modelo es más creativo, pero menos predecible al elegir herramientas. Una temperatura más baja suele dar llamadas más consistentes.
- El modelo puede equivocarse al estructurar los datos, por ejemplo con columnas desordenadas si los `.txt` tienen formatos distintos. Pedirle que verifique con `leer_excel` ayuda a detectarlo.
