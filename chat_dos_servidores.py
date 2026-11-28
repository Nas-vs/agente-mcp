import asyncio
import os
import sys
from google import genai
from google.genai import types
from mcp import ClientSession
from mcp.client.stdio import (stdio_client, StdioServerParameters)

# Evita que model_copy falle al intentar clonar las tareas asíncronas de la sesión MCP
ClientSession.__deepcopy__ = lambda self, memo: self

# Carpeta del proyecto y carpeta donde ambos servidores trabajarán con los archivos.
# Los dos servidores arrancan en la MISMA carpeta para que las rutas relativas
# signifiquen lo mismo en el servidor de archivos y en el de Excel.
CARPETA_PROYECTO = os.path.dirname(os.path.abspath(__file__))
CARPETA_TRABAJO = os.path.join(CARPETA_PROYECTO, "archivos_prueba")


def cargar_env():
    """Carga variables (como GEMINI_API_KEY) desde el archivo .env, que no se sube a GitHub."""
    ruta_env = os.path.join(CARPETA_PROYECTO, ".env")
    if os.path.isfile(ruta_env):
        with open(ruta_env, encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if linea and not linea.startswith("#") and "=" in linea:
                    clave, valor = linea.split("=", 1)
                    os.environ.setdefault(clave.strip(), valor.strip().strip('"'))


def mostrar_herramientas_usadas(chat, desde: int):
    """Muestra qué herramientas MCP llamó el modelo en el último turno (evidencia del tool calling).
    Las llamadas quedan guardadas en el historial del chat a partir de la posición 'desde'."""
    for contenido in chat.get_history()[desde:]:
        for parte in contenido.parts or []:
            if parte.function_call:
                args = ", ".join(f"{k}={v!r}" for k, v in (parte.function_call.args or {}).items())
                print(f"  [herramienta] {parte.function_call.name}({args})")


# FUNCIÓN PRINCIPAL
async def generate():

    # La API Key se lee del archivo .env o de la variable de entorno GEMINI_API_KEY
    # (no se deja escrita en el código)
    cargar_env()
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("Falta GEMINI_API_KEY: créala en el archivo .env o como variable de entorno.")
        return

    client = genai.Client(api_key=api_key)

    # Un StdioServerParameters por cada servidor
    params_archivos = StdioServerParameters(
        command=sys.executable,
        args=[os.path.join(CARPETA_PROYECTO, "mi_servidor_mcp.py")],
        cwd=CARPETA_TRABAJO,
    )
    params_excel = StdioServerParameters(
        command=sys.executable,
        args=[os.path.join(CARPETA_PROYECTO, "servidor_excel_mcp.py")],
        cwd=CARPETA_TRABAJO,
    )

    # CONEXIÓN MCP: una sesión por servidor
    async with stdio_client(params_archivos) as (read_a, write_a), \
               stdio_client(params_excel) as (read_e, write_e):

        async with ClientSession(read_a, write_a) as session_archivos, \
                   ClientSession(read_e, write_e) as session_excel:

            await session_archivos.initialize()
            await session_excel.initialize()

            # Mostrar qué herramientas aporta cada servidor
            herramientas_archivos = await session_archivos.list_tools()
            herramientas_excel = await session_excel.list_tools()

            # instrucciones del sistema
            instruciones_sistema = (
                "Eres un asistente técnico experto que trabaja con archivos de texto y con Excel. "
                "Tienes dos grupos de herramientas MCP:\n"
                "1) Herramientas de ARCHIVOS (servidor FileServer): listar archivos, leer archivos "
                "de texto, crear archivos .txt, agregar contenido, ver y cambiar el directorio actual.\n"
                "2) Herramientas de EXCEL (servidor ExcelServer): crear archivos .xlsx, listar sus "
                "hojas, leer su contenido, escribir en una celda, agregar filas y crear hojas.\n"
                "Usa siempre estas herramientas cuando el usuario quiera trabajar con archivos, "
                "carpetas o Excel, y combínalas cuando haga falta (por ejemplo, leer varios .txt y "
                "luego pasar su información a una tabla de Excel con una fila de encabezados y una "
                "fila por cada archivo). Si cambias de directorio con la herramienta de archivos, "
                "usa rutas absolutas en las herramientas de Excel, porque cada servidor tiene su "
                "propio directorio de trabajo. Si una herramienta devuelve un error, explícalo al "
                "usuario y corrige la llamada."
            )

            # configuración del chat: se le pasan las DOS sesiones MCP
            configuracion = types.GenerateContentConfig(
                system_instruction=instruciones_sistema,
                tools=[session_archivos, session_excel],
                thinking_config=types.ThinkingConfig(
                    thinking_level="low",
                    include_thoughts=False
                ),
                temperature=0.8,
            )
            # modelo a usar
            modelo = "gemini-3.1-flash-lite"
            chat = client.aio.chats.create(model=modelo, config=configuracion)

            print("===================================")
            print("   CHAT MCP + GEMINI (2 servidores)")
            print("===================================")
            print("Herramientas de archivos:", ", ".join(t.name for t in herramientas_archivos.tools))
            print("Herramientas de Excel:   ", ", ".join(t.name for t in herramientas_excel.tools))
            print("Carpeta de trabajo:      ", CARPETA_TRABAJO)
            print("Escribe 'salir' para terminar")

            while True:

                pregunta = input("\n Tú: ")
                if pregunta.lower() in ["salir", "exit"]:
                    break
                print("\n Pensando...\n")

                try:
                    inicio_turno = len(chat.get_history())
                    response = await chat.send_message(
                        pregunta
                    )
                    mostrar_herramientas_usadas(chat, inicio_turno)
                    print()
                    print(response.text)

                except Exception as e:

                    print("\n Error:")
                    print(str(e))


if __name__ == "__main__":
    asyncio.run(generate())
