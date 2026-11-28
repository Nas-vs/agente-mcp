"""
Servidor MCP para trabajar con archivos de Excel (.xlsx) usando openpyxl.

Todas las herramientas devuelven mensajes de texto claros, también en caso de
error (archivo inexistente, hoja inexistente, celda inválida), para que el
modelo pueda explicarle al usuario qué pasó y corregir la llamada.
"""

import os

from mcp.server.mcpserver import MCPServer
from openpyxl import Workbook, load_workbook
from openpyxl.utils.cell import coordinate_from_string
from openpyxl.utils.exceptions import InvalidFileException

mcp = MCPServer("ExcelServer")


# ---------------------------------------------------------------------------
# Funciones auxiliares (no son herramientas MCP)
# ---------------------------------------------------------------------------

def _normalizar_ruta(ruta: str) -> str:
    """Agrega la extensión .xlsx si falta."""
    if not ruta.lower().endswith(".xlsx"):
        ruta += ".xlsx"
    return ruta


def _abrir_libro(ruta: str):
    """Abre un libro existente o devuelve (None, mensaje_de_error)."""
    ruta = _normalizar_ruta(ruta)
    if not os.path.isfile(ruta):
        return None, f"Error: el archivo '{os.path.abspath(ruta)}' no existe."
    try:
        return load_workbook(ruta), None
    except InvalidFileException:
        return None, f"Error: '{ruta}' no es un archivo de Excel válido."
    except Exception as e:
        return None, f"Error al abrir '{ruta}': {e}"


def _obtener_hoja(libro, hoja: str):
    """Devuelve la hoja pedida (o la activa si hoja está vacío)."""
    if not hoja:
        return libro.active, None
    if hoja not in libro.sheetnames:
        disponibles = ", ".join(libro.sheetnames)
        return None, f"Error: la hoja '{hoja}' no existe. Hojas disponibles: {disponibles}."
    return libro[hoja], None


def _convertir_valor(valor: str):
    """Convierte textos numéricos a número para que Excel los trate como tal."""
    texto = valor.strip()
    try:
        return int(texto)
    except ValueError:
        pass
    try:
        return float(texto.replace(",", "."))
    except ValueError:
        return valor


def _guardar(libro, ruta: str):
    """Guarda el libro y devuelve un mensaje de error si falla."""
    try:
        libro.save(_normalizar_ruta(ruta))
        return None
    except PermissionError:
        return (f"Error: no se pudo guardar '{ruta}'. "
                "Revisa que el archivo no esté abierto en Excel.")
    except Exception as e:
        return f"Error al guardar '{ruta}': {e}"


# ---------------------------------------------------------------------------
# Herramientas MCP
# ---------------------------------------------------------------------------

@mcp.tool()
def crear_excel(ruta: str, nombre_hoja: str = "Hoja1", encabezados: list[str] = []) -> str:
    """
    Crea un archivo de Excel (.xlsx) nuevo con una hoja.
    - ruta: nombre o ruta del archivo (se agrega .xlsx si falta).
    - nombre_hoja: nombre de la primera hoja.
    - encabezados: opcional, lista de títulos de columna para la fila 1.
    No sobrescribe archivos existentes.
    """
    ruta = _normalizar_ruta(ruta)
    if os.path.exists(ruta):
        return f"Error: el archivo '{os.path.abspath(ruta)}' ya existe. Usa otro nombre."

    carpeta = os.path.dirname(ruta)
    if carpeta and not os.path.isdir(carpeta):
        return f"Error: la carpeta '{carpeta}' no existe."

    libro = Workbook()
    hoja = libro.active
    hoja.title = nombre_hoja or "Hoja1"
    if encabezados:
        hoja.append(encabezados)

    error = _guardar(libro, ruta)
    if error:
        return error
    return f"Archivo de Excel creado en: {os.path.abspath(ruta)} (hoja '{hoja.title}')"


@mcp.tool()
def listar_hojas(ruta: str) -> list[str]:
    """Lista los nombres de las hojas de un archivo de Excel (.xlsx)."""
    libro, error = _abrir_libro(ruta)
    if error:
        return [error]
    return libro.sheetnames


@mcp.tool()
def leer_excel(ruta: str, hoja: str = "") -> list[list[str]]:
    """
    Lee todo el contenido de una hoja de Excel y lo devuelve como una lista de filas.
    - ruta: archivo .xlsx a leer.
    - hoja: nombre de la hoja; si se deja vacío se usa la hoja activa.
    Las celdas vacías se devuelven como texto vacío.
    """
    libro, error = _abrir_libro(ruta)
    if error:
        return [[error]]
    ws, error = _obtener_hoja(libro, hoja)
    if error:
        return [[error]]

    filas = []
    for fila in ws.iter_rows(values_only=True):
        filas.append(["" if v is None else str(v) for v in fila])
    if not filas or all(all(c == "" for c in f) for f in filas):
        return [["(la hoja está vacía)"]]
    return filas


@mcp.tool()
def escribir_celda(ruta: str, celda: str, valor: str, hoja: str = "") -> str:
    """
    Escribe un valor en una celda concreta de un archivo de Excel existente.
    - celda: referencia tipo Excel, por ejemplo 'A1' o 'C7'.
    - valor: texto a escribir (los números se guardan como número).
    - hoja: nombre de la hoja; si se deja vacío se usa la hoja activa.
    """
    try:
        coordinate_from_string(celda.strip().upper())
    except Exception:
        return f"Error: la celda '{celda}' no es válida. Usa el formato letra+número, por ejemplo 'B3'."

    libro, error = _abrir_libro(ruta)
    if error:
        return error
    ws, error = _obtener_hoja(libro, hoja)
    if error:
        return error

    ws[celda.strip().upper()] = _convertir_valor(valor)
    error = _guardar(libro, ruta)
    if error:
        return error
    return f"Celda {celda.upper()} de la hoja '{ws.title}' actualizada con: {valor}"


@mcp.tool()
def agregar_filas(ruta: str, filas: list[list[str]], hoja: str = "") -> str:
    """
    Agrega una o varias filas al final de una hoja de Excel existente.
    - filas: lista de filas; cada fila es una lista de valores de texto.
      Ejemplo: [["Nombre", "Edad"], ["Ana", "25"]]
    - hoja: nombre de la hoja; si se deja vacío se usa la hoja activa.
    """
    if not filas:
        return "Error: no se recibió ninguna fila para agregar."

    libro, error = _abrir_libro(ruta)
    if error:
        return error
    ws, error = _obtener_hoja(libro, hoja)
    if error:
        return error

    # Si la hoja está recién creada y vacía, empezar en la fila 1 (no en la 2)
    hoja_vacia = ws.max_row == 1 and all(c.value is None for c in ws[1])
    for i, fila in enumerate(filas):
        valores = [_convertir_valor(v) for v in fila]
        if hoja_vacia and i == 0:
            for col, v in enumerate(valores, start=1):
                ws.cell(row=1, column=col, value=v)
        else:
            ws.append(valores)

    error = _guardar(libro, ruta)
    if error:
        return error
    return f"Se agregaron {len(filas)} fila(s) a la hoja '{ws.title}' de {os.path.abspath(_normalizar_ruta(ruta))}"


@mcp.tool()
def crear_hoja(ruta: str, nombre_hoja: str) -> str:
    """Agrega una hoja nueva con el nombre indicado a un archivo de Excel existente."""
    libro, error = _abrir_libro(ruta)
    if error:
        return error
    if nombre_hoja in libro.sheetnames:
        return f"Error: la hoja '{nombre_hoja}' ya existe."

    libro.create_sheet(nombre_hoja)
    error = _guardar(libro, ruta)
    if error:
        return error
    return f"Hoja '{nombre_hoja}' creada. Hojas actuales: {', '.join(libro.sheetnames)}"


@mcp.tool()
def directorio_excel() -> str:
    """Retorna el directorio de trabajo del servidor de Excel (donde se guardan las rutas relativas)."""
    return os.getcwd()


if __name__ == "__main__":
    mcp.run()
