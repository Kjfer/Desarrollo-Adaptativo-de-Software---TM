"""Indicio de IA: rasgos de estilo del código que suelen aparecer en código generado por IA.

Ninguno de estos rasgos prueba nada por sí solo; el módulo los combina y explica cuáles pesaron.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize

MIN_LINEAS = 25

PESOS = {
    "comentarios": 0.18,
    "docstrings": 0.18,
    "tipos": 0.16,
    "nombres": 0.10,
    "defensivo": 0.12,
    "narrativa": 0.12,
    "plantilla": 0.06,
    "desajuste": 0.08,
}

_DOC_ESTRUCTURADO = re.compile(r"(Args:|Arguments:|Returns:|Raises:|Parameters|Parámetros|Retorna|:param|:return)")
_NARRATIVA = re.compile(r"^#\s*(paso\s*\d|step\s*\d|\d+[\.\)]\s|ejemplo de uso|example usage|nota:|note:)", re.I)
_EMOJI = re.compile(r"[\U0001F300-\U0001FAFF✅❌⚠✔✖]")


def _acotar(x: float) -> float:
    return max(0.0, min(1.0, x))


def analizar(codigo: str, construcciones_no_usadas: list[str] | None = None) -> dict:
    """Devuelve {'puntaje': 0-100 o None, 'rasgos': {...}, 'evidencias': [...]}"""
    try:
        arbol = ast.parse(codigo)
    except SyntaxError:
        return {"puntaje": None, "rasgos": {}, "evidencias": ["El archivo no se pudo analizar (error de sintaxis)."]}

    lineas = codigo.splitlines()
    codigo_util = [l for l in lineas if l.strip() and not l.strip().startswith("#")]
    if len(codigo_util) < MIN_LINEAS:
        return {"puntaje": None, "rasgos": {"lineas": len(codigo_util)},
                "evidencias": [f"Evidencia insuficiente: solo {len(codigo_util)} líneas de código (mínimo {MIN_LINEAS})."]}

    comentarios = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(codigo).readline):
            if tok.type == tokenize.COMMENT and lineas[tok.start[0] - 1].strip().startswith("#"):
                comentarios.append(tok.string)
    except (tokenize.TokenError, IndentationError):
        pass

    funciones = [n for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    nf = len(funciones)
    s, ev = {}, []

    # 1. Densidad de comentarios
    ratio = len(comentarios) / len(codigo_util)
    s["comentarios"] = _acotar((ratio - 0.05) / 0.25)
    if s["comentarios"] >= 0.5:
        ev.append(f"Alta densidad de comentarios: {ratio:.0%} respecto de las líneas de código.")

    # 2. Docstrings completos
    if nf:
        con_doc = [f for f in funciones if ast.get_docstring(f)]
        estructurados = [f for f in con_doc if _DOC_ESTRUCTURADO.search(ast.get_docstring(f) or "")]
        s["docstrings"] = 0.5 * len(con_doc) / nf + 0.5 * len(estructurados) / nf
        if s["docstrings"] >= 0.5:
            ev.append(f"{len(con_doc)} de {nf} funciones tienen docstring; {len(estructurados)} con formato "
                      "completo (Args/Returns), algo poco habitual en código escrito a mano.")
    else:
        s["docstrings"] = 0.0

    # 3. Anotaciones de tipo
    total = anotados = 0
    for f in funciones:
        for a in f.args.args + f.args.kwonlyargs:
            if a.arg in ("self", "cls"):
                continue
            total += 1
            anotados += a.annotation is not None
        total += 1
        anotados += f.returns is not None
    s["tipos"] = anotados / total if total else 0.0
    if s["tipos"] >= 0.7 and total >= 4:
        ev.append(f"Anotaciones de tipo en el {s['tipos']:.0%} de parámetros y retornos.")

    # 4. Nombres largos y uniformes
    nombres = {n.id for n in ast.walk(arbol) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    nombres |= {f.name for f in funciones}
    nombres |= {a.arg for f in funciones for a in f.args.args if a.arg not in ("self", "cls")}
    largo = sum(len(n) for n in nombres) / len(nombres) if nombres else 0
    s["nombres"] = _acotar((largo - 5) / 6)
    if s["nombres"] >= 0.6:
        ev.append(f"Identificadores largos y uniformes (promedio de {largo:.1f} caracteres).")

    # 5. Programación defensiva
    defensas = sum(isinstance(n, ast.Try) for n in ast.walk(arbol))
    defensas += sum(
        isinstance(n, ast.Call) and getattr(n.func, "id", "") == "isinstance" for n in ast.walk(arbol)
    )
    defensas += sum(
        isinstance(n, ast.Raise) and n.exc is not None and re.match(r"(ValueError|TypeError)", ast.unparse(n.exc))
        is not None
        for n in ast.walk(arbol)
    )
    s["defensivo"] = _acotar(defensas / max(1, nf) / 0.8)
    if s["defensivo"] >= 0.6:
        ev.append(f"Manejo defensivo extenso: {defensas} elementos defensivos (try, isinstance, "
                  f"raise ValueError/TypeError) en {nf} funciones.")

    # 6. Comentarios narrativos y emojis
    narrativos = sum(bool(_NARRATIVA.match(c)) for c in comentarios)
    emojis = len(_EMOJI.findall(codigo))
    s["narrativa"] = _acotar((narrativos + emojis) / 3)
    if s["narrativa"] >= 0.6:
        ev.append(f"Estilo tutorial: comentarios tipo 'Paso 1' o 'Ejemplo de uso' ({narrativos}) "
                  f"y emojis en el código ({emojis}).")

    # 7. Plantilla de punto de entrada
    tiene_main = any(isinstance(f, ast.FunctionDef) and f.name == "main" for f in funciones)
    tiene_guarda = "__name__" in codigo and "__main__" in codigo
    s["plantilla"] = 1.0 if (tiene_main and tiene_guarda) else 0.0

    # 8. Desajuste con el proyecto
    no_usadas = set(construcciones_no_usadas or [])
    usadas = set()
    for n in ast.walk(arbol):
        if isinstance(n, ast.Import):
            usadas |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            usadas.add(n.module.split(".")[0])
    encontradas = sorted(usadas & no_usadas)
    s["desajuste"] = 1.0 if encontradas else 0.0
    if encontradas:
        ev.append(f"Usa construcciones que el proyecto no suele usar: {', '.join(encontradas)}.")

    pesos = dict(PESOS)
    if not no_usadas:
        pesos.pop("desajuste")
    suma = sum(pesos.values())
    puntaje = 100 * sum(s[k] * w for k, w in pesos.items()) / suma
    return {"puntaje": round(puntaje, 1), "rasgos": {k: round(v, 3) for k, v in s.items()}, "evidencias": ev}
