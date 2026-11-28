import asyncio
import os
import sys
from google import genai
from google.genai import types
from mcp import ClientSession
from mcp.client.stdio import (stdio_client, StdioServerParameters)

# Evita que model_copy falle al intentar clonar las tareas asíncronas de la sesión MCP
ClientSession.__deepcopy__ = lambda self, memo: self

# Carpeta del proyecto y carpeta donde el agente trabajará con los archivos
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

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[os.path.join(CARPETA_PROYECTO, "mi_servidor_mcp.py")],
        cwd=CARPETA_TRABAJO,
    )

    # CONEXIÓN MCP
    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:
            await session.initialize()  # Inicializar MCP

            # instrucciones del sistema
            instruciones_sistema = (
                "Eres un asistente técnico experto. Usa las herramientas MCP siempre que "
                "el usuario quiera trabajar con archivos o directorios."
            )

            # configuración del chat, se le indica que use las herramientas MCP
            configuracion = types.GenerateContentConfig(
                system_instruction=instruciones_sistema,
                tools=[session],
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
            print("      CHAT MCP + GEMINI")
            print("===================================")
            print("Escribe 'salir' para terminar")

            while True:

                pregunta = input(" Tú: ")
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
