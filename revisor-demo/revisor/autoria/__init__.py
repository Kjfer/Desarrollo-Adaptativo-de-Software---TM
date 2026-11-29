"""Módulo A: indicio de autoría por IA.

En este prototipo el indicio se calcula solo con rasgos de estilo del código (estilometría).
Nunca es un veredicto: indica qué archivos conviene revisar con su autor.
"""

from __future__ import annotations

import ast
import hashlib
import math
from pathlib import Path

from revisor.autoria import estilometria
from revisor.config import Perfil


def id_caso(ruta: str, codigo: str) -> str:
    return "REP-" + hashlib.sha1((Path(ruta).name + codigo).encode()).hexdigest()[:6].upper()


def _nivel(puntaje: float, medio: float, alto: float) -> str:
    if puntaje >= alto:
        return "alto"
    if puntaje >= medio:
        return "medio"
    return "bajo"


def _preguntas(codigo: str, complejidad_fn: str, paquetes_dudosos: list[str]) -> list[str]:
    try:
        arbol = ast.parse(codigo)
    except SyntaxError:
        return []
    funciones = [n for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if not funciones:
        return ["Explica el flujo general del script y qué pasaría si la entrada viene vacía."]
    larga = max(funciones, key=lambda f: (f.end_lineno or f.lineno) - f.lineno)
    principal = complejidad_fn or larga.name
    preguntas = [f"Explica paso a paso qué hace `{principal}` y por qué está organizada de esa forma."]
    con_try = next((f for f in funciones if any(isinstance(n, ast.Try) for n in ast.walk(f))), None)
    if con_try:
        preguntas.append(f"En `{con_try.name}`, ¿qué errores esperas en el bloque try/except y por qué se "
                         "manejan así y no de otra forma?")
    else:
        preguntas.append(f"¿Con qué casos de prueba verificaste `{larga.name}`? ¿Qué caso borde podría fallar?")
    if paquetes_dudosos:
        preguntas.append(f"¿De dónde sale el paquete `{paquetes_dudosos[0]}` y cómo verificaste que existe y es confiable?")
    else:
        otra = next((f for f in funciones if f.name not in (principal, getattr(con_try, "name", ""))), larga)
        preguntas.append(f"Si mañana cambia el requisito de `{otra.name}`, ¿qué partes del código tendrías que modificar?")
    return preguntas


def calibrar(modelo: dict, a1: float) -> float:
    """Aplica la versión recalibrada del detector (regresión logística sobre el puntaje de estilo)."""
    z = modelo["sesgo"] + modelo["peso"] * a1 / 100
    return 100 / (1 + math.exp(-z))


def evaluar(ruta: str, perfil: Perfil, complejidad_fn: str = "", paquetes_dudosos: list[str] | None = None,
            modelo: dict | None = None) -> dict:
    codigo = Path(ruta).read_text(encoding="utf-8", errors="replace")
    a1 = estilometria.analizar(codigo, perfil.construcciones_no_usadas)
    a1p = a1["puntaje"]
    version = "v1.0 (inicial)"
    medio, alto = perfil.umbral_medio, perfil.umbral_alto

    if a1p is None:
        puntaje, nivel = None, "insuficiente"
    else:
        if modelo:
            puntaje = float(round(calibrar(modelo, a1p)))
            medio, alto = modelo["umbral_medio"], modelo["umbral_alto"]
            version = modelo["version"]
        else:
            puntaje = float(round(a1p))
        nivel = _nivel(puntaje, medio, alto)

    return {
        "caso": id_caso(ruta, codigo),
        "archivo": ruta,
        "puntaje": puntaje,
        "nivel": nivel,
        "estilo": a1p,
        "rasgos": a1["rasgos"],
        "evidencias": a1["evidencias"],
        "preguntas": _preguntas(codigo, complejidad_fn, paquetes_dudosos or []) if nivel in ("alto", "medio") else [],
        "version_detector": version,
        "umbrales": {"medio": medio, "alto": alto},
    }
