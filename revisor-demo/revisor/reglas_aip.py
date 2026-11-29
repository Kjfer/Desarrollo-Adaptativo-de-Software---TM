"""Reglas propias AIP001-AIP004 para defectos típicos del código generado por IA."""

from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
import unicodedata
from dataclasses import dataclass


@dataclass
class HallazgoAIP:
    regla: str
    mp: str
    linea: int
    mensaje: str


# ---------- AIP001: paquete no verificado ----------

def aip001_imports(arbol: ast.AST, permitidas: set[str], locales: set[str]) -> list[HallazgoAIP]:
    hallazgos = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            nombres = [a.name for a in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0 and nodo.module:
            nombres = [nodo.module]
        else:
            continue
        for nombre in nombres:
            raiz = nombre.split(".")[0]
            normal = raiz.lower().replace("-", "_")
            if raiz in sys.stdlib_module_names or normal in permitidas or raiz in locales:
                continue
            hallazgos.append(HallazgoAIP(
                "AIP001", "MP05", nodo.lineno,
                f"'{raiz}' no es de la biblioteca estándar ni está en la lista de permitidos",
            ))
    return hallazgos


# ---------- AIP002: comentario redundante ----------

_VACIAS = {
    "el", "la", "los", "las", "un", "una", "de", "del", "al", "a", "en", "y", "o", "que", "con",
    "por", "para", "se", "lo", "su", "sus", "es", "the", "a", "an", "of", "to", "and", "in",
    "for", "with", "is", "this", "that", "it", "on", "from", "valor", "value", "variable",
}
_ACCIONES = {
    "+=": {"incrementa", "incrementar", "aumenta", "aumentar", "suma", "sumar", "increment", "add"},
    "return": {"retorna", "retornar", "devuelve", "devolver", "regresa", "return", "returns"},
    "print": {"imprime", "imprimir", "muestra", "mostrar", "print", "display"},
    "for": {"itera", "iterar", "recorre", "recorrer", "bucle", "loop", "iterate"},
    "import": {"importa", "importar", "import"},
    "=": {"inicializa", "inicializar", "asigna", "asignar", "crea", "crear", "define", "initialize",
          "set", "create", "guarda", "guardar"},
    "if": {"verifica", "verificar", "comprueba", "comprobar", "check", "si"},
    "append": {"agrega", "agregar", "añade", "añadir", "append"},
    "open": {"abre", "abrir", "open"},
}


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def _partes_identificador(nombre: str) -> set[str]:
    nombre = re.sub(r"([a-z])([A-Z])", r"\1_\2", nombre).lower()
    return {p for p in nombre.split("_") if p}


def aip002_comentarios(codigo: str) -> list[HallazgoAIP]:
    lineas = codigo.splitlines()
    hallazgos = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(codigo).readline))
    except (tokenize.TokenError, IndentationError):
        return hallazgos
    for tok in tokens:
        if tok.type != tokenize.COMMENT:
            continue
        fila = tok.start[0]
        texto_linea = lineas[fila - 1]
        if texto_linea.strip() != tok.string.strip():
            continue  # comentario al final de una línea de código: se ignora
        siguiente = next((l for l in lineas[fila:] if l.strip() and not l.strip().startswith("#")), "")
        if not siguiente:
            continue
        palabras = [
            _sin_tildes(p.lower())
            for p in re.findall(r"[A-Za-zÁÉÍÓÚáéíóúñÑ_]+", tok.string)
        ]
        contenido = [p for p in palabras if p not in _VACIAS and len(p) > 2]
        if not contenido or len(palabras) > 8:
            continue
        ids = set()
        for nombre in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", siguiente):
            ids |= {_sin_tildes(x) for x in _partes_identificador(nombre)}
        coincide = 0
        for palabra in contenido:
            if palabra in ids or palabra.rstrip("s") in ids:
                coincide += 1
                continue
            for simbolo, verbos in _ACCIONES.items():
                if palabra in {_sin_tildes(v) for v in verbos} and simbolo in siguiente:
                    coincide += 1
                    break
        if coincide / len(contenido) >= 0.6:
            hallazgos.append(HallazgoAIP(
                "AIP002", "MP16", fila,
                f"el comentario '{tok.string.strip()[:60]}' repite lo que hace la línea siguiente",
            ))
    return hallazgos


# ---------- AIP003: error enmascarado ----------

def _es_llamada_de_registro(stmt: ast.stmt) -> bool:
    if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)):
        return False
    func = stmt.value.func
    if isinstance(func, ast.Name):
        return func.id == "print"
    if isinstance(func, ast.Attribute):
        return func.attr in {"error", "warning", "info", "debug", "exception", "print"}
    return False


def _es_retorno_vacio(stmt: ast.stmt) -> bool:
    if not isinstance(stmt, ast.Return):
        return False
    valor = stmt.value
    if valor is None:
        return True
    if isinstance(valor, ast.Constant):
        return valor.value in (None, False, "", 0)
    if isinstance(valor, ast.List):
        return not valor.elts
    if isinstance(valor, ast.Dict):
        return not valor.keys
    return False


def aip003_errores(arbol: ast.AST) -> list[HallazgoAIP]:
    hallazgos = []
    for nodo in ast.walk(arbol):
        if not isinstance(nodo, ast.ExceptHandler):
            continue
        cuerpo = nodo.body
        tiene_registro = any(_es_llamada_de_registro(s) for s in cuerpo)
        solo_inocuo = all(
            _es_llamada_de_registro(s) or isinstance(s, (ast.Pass, ast.Continue)) or _es_retorno_vacio(s)
            for s in cuerpo
        )
        if tiene_registro and solo_inocuo:
            hallazgos.append(HallazgoAIP(
                "AIP003", "MP17", nodo.lineno,
                "el except solo informa el error y el programa continúa como si nada",
            ))
    return hallazgos


# ---------- AIP004: marcador sin completar ----------

_MARCADORES = re.compile(
    r"#.*\b(TODO|FIXME|XXX|tu c[oó]digo aqu[ií]|your code here|implement(ar)? (this|esto|aqu[ií]))",
    re.IGNORECASE,
)


def aip004_marcadores(arbol: ast.AST, codigo: str) -> list[HallazgoAIP]:
    hallazgos = []
    for nodo in ast.walk(arbol):
        if not isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        decoradores = {getattr(d, "id", getattr(d, "attr", "")) for d in nodo.decorator_list}
        if "abstractmethod" in decoradores or "overload" in decoradores:
            continue
        cuerpo = [s for s in nodo.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)
                                                and isinstance(s.value.value, str))]
        vacio = len(cuerpo) == 1 and (
            isinstance(cuerpo[0], ast.Pass)
            or (isinstance(cuerpo[0], ast.Expr) and isinstance(cuerpo[0].value, ast.Constant)
                and cuerpo[0].value.value is Ellipsis)
        )
        no_impl = any(
            isinstance(s, ast.Raise) and s.exc is not None and "NotImplementedError" in ast.unparse(s.exc)
            for s in cuerpo
        )
        if vacio or no_impl:
            hallazgos.append(HallazgoAIP(
                "AIP004", "MP18", nodo.lineno, f"la función '{nodo.name}' no está implementada",
            ))
    for i, linea in enumerate(codigo.splitlines(), start=1):
        if _MARCADORES.search(linea):
            hallazgos.append(HallazgoAIP("AIP004", "MP18", i, f"marcador pendiente: {linea.strip()[:60]}"))
    return hallazgos


# ---------- AIP005: secreto escrito en el código ----------
# Bandit detecta nombres en inglés como "password"; esta regla cubre también "api_key", "token"
# o nombres en español como "clave" o "contraseña".

_NOMBRE_SECRETO = re.compile(r"(api_?key|secret|token|passw(or)?d|pwd|clave|contrase[nñ]a)", re.I)


def aip005_secretos(arbol: ast.AST) -> list[HallazgoAIP]:
    hallazgos = []
    for nodo in ast.walk(arbol):
        if not isinstance(nodo, (ast.Assign, ast.AnnAssign)):
            continue
        destinos = nodo.targets if isinstance(nodo, ast.Assign) else [nodo.target]
        valor = nodo.value
        if not (isinstance(valor, ast.Constant) and isinstance(valor.value, str) and len(valor.value) >= 6):
            continue
        for d in destinos:
            nombre = d.id if isinstance(d, ast.Name) else getattr(d, "attr", "")
            if nombre and _NOMBRE_SECRETO.search(nombre) and not valor.value.startswith(("http", "/", "$")):
                hallazgos.append(HallazgoAIP(
                    "AIP005", "MP02", nodo.lineno, f"'{nombre}' contiene un valor secreto escrito en el código",
                ))
    return hallazgos


def analizar(codigo: str, permitidas: set[str], locales: set[str]) -> list[HallazgoAIP]:
    try:
        arbol = ast.parse(codigo)
    except SyntaxError:
        return []
    return (
        aip001_imports(arbol, permitidas, locales)
        + aip002_comentarios(codigo)
        + aip003_errores(arbol)
        + aip004_marcadores(arbol, codigo)
        + aip005_secretos(arbol)
    )
