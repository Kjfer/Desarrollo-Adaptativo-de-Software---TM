"""Módulo B: detección de malas prácticas.

Orquesta Ruff, Bandit, Pylint (duplicación), Vulture y Radon, más las reglas AIP propias,
y unifica todo en un único formato de hallazgo.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from importlib import resources
from pathlib import Path

from revisor import reglas_aip
from revisor.catalogo import (
    BANDIT_A_MP,
    CATALOGO,
    MAX_REPETICIONES_POR_REGLA,
    PESO_SEVERIDAD,
    RUFF_A_MP,
)
from revisor.config import Perfil


@dataclass
class Hallazgo:
    archivo: str
    linea: int
    mp: str
    origen: str  # herramienta:código
    severidad: str
    practica: str
    mensaje: str
    correccion: str


@dataclass
class ResultadoArchivo:
    archivo: str
    lineas_codigo: int
    hallazgos: list[Hallazgo] = field(default_factory=list)
    complejidad_max: int = 0
    funcion_mas_compleja: str = ""
    mantenibilidad: float = 100.0
    puntaje: int = 100

    def a_dict(self) -> dict:
        d = asdict(self)
        d["hallazgos"] = [asdict(h) for h in self.hallazgos]
        return d


def recolectar_archivos(ruta: str, perfil: Perfil) -> list[Path]:
    base = Path(ruta)
    if base.is_file():
        return [base] if base.suffix == ".py" else []
    archivos = []
    for p in sorted(base.rglob("*.py")):
        partes = set(p.relative_to(base).parts[:-1])
        if any(x.startswith(".") for x in partes) or partes & set(perfil.excluir):
            continue
        archivos.append(p)
    return archivos


def modulos_locales(archivos: list[Path]) -> set[str]:
    locales = set()
    for p in archivos:
        locales.add(p.stem)
        for padre in p.parents:
            if (padre / "__init__.py").exists():
                locales.add(padre.name)
        for hermano in p.parent.glob("*.py"):
            locales.add(hermano.stem)
    return locales


def _hallazgo(archivo: str, linea: int, mp: str, origen: str, mensaje: str) -> Hallazgo:
    practica = CATALOGO[mp]
    return Hallazgo(archivo, linea, mp, origen, practica.severidad, practica.nombre, mensaje,
                    practica.correccion)


def _ejecutar(cmd: list[str]) -> str:
    proceso = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return proceso.stdout


def _ruff(archivos: list[Path]) -> list[Hallazgo]:
    config = resources.files("revisor") / "ruff_reglas.toml"
    salida = _ejecutar([sys.executable, "-m", "ruff", "check", "--output-format", "json",
                        "--config", str(config), "--exit-zero", "--no-cache", *map(str, archivos)])
    hallazgos = []
    for item in json.loads(salida or "[]"):
        mp = RUFF_A_MP.get(item["code"])
        if item["code"] in (None, "invalid-syntax") and (
                item["code"] == "invalid-syntax" or "syntax" in item["message"].lower()):
            mp = "MP24"
        if mp:
            hallazgos.append(_hallazgo(item["filename"], item["location"]["row"], mp,
                                       f"ruff:{item['code'] or 'sintaxis'}", item["message"]))
    return hallazgos


def _bandit(archivos: list[Path]) -> list[Hallazgo]:
    salida = _ejecutar([sys.executable, "-m", "bandit", "-f", "json", "-q", *map(str, archivos)])
    try:
        datos = json.loads(salida)
    except json.JSONDecodeError:
        return []
    hallazgos = []
    for item in datos.get("results", []):
        mp = BANDIT_A_MP.get(item["test_id"])
        if not mp:
            if item["test_id"] == "B101" or item["issue_severity"] == "LOW":
                continue
            mp = "MP23"
        hallazgos.append(_hallazgo(item["filename"], item["line_number"], mp,
                                   f"bandit:{item['test_id']}", item["issue_text"]))
    return hallazgos


def _pylint_duplicados(archivos: list[Path]) -> list[Hallazgo]:
    if len(archivos) < 1:
        return []
    salida = _ejecutar([sys.executable, "-m", "pylint", "--disable=all", "--enable=duplicate-code",
                        "--min-similarity-lines=5", "--output-format=json", "--score=n",
                        *map(str, archivos)])
    try:
        datos = json.loads(salida or "[]")
    except json.JSONDecodeError:
        return []
    hallazgos = []
    for item in datos:
        if item.get("symbol") != "duplicate-code":
            continue
        primera = item["message"].splitlines()
        resumen = " ".join(l.strip() for l in primera[:3])
        archivo = item.get("path") or item.get("module", "")
        hallazgos.append(_hallazgo(archivo, item.get("line", 1), "MP10", "pylint:R0801", resumen))
    return hallazgos


def _vulture(archivos: list[Path]) -> list[Hallazgo]:
    try:
        from vulture import Vulture
    except ImportError:  # pragma: no cover
        return []
    import contextlib
    import io
    v = Vulture()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        v.scavenge([str(a) for a in archivos])  # vulture imprime los errores de sintaxis; se silencian
    hallazgos = []
    for item in v.get_unused_code(min_confidence=60):
        if item.typ not in {"function", "method", "class", "property"}:
            continue
        hallazgos.append(_hallazgo(str(item.filename), item.first_lineno, "MP11", "vulture",
                                   f"{item.typ} '{item.name}' sin uso ({item.confidence}% de confianza)"))
    return hallazgos


def _metricas_radon(codigo: str) -> tuple[int, str, float]:
    try:
        from radon.complexity import cc_visit
        from radon.metrics import mi_visit
        bloques = cc_visit(codigo)
        mayor = max(bloques, key=lambda b: b.complexity, default=None)
        mi = mi_visit(codigo, multi=True)
        return (mayor.complexity if mayor else 0, mayor.name if mayor else "", round(mi, 1))
    except Exception:  # noqa: BLE001 - radon falla con código inválido; no es crítico
        return 0, "", 100.0


def calcular_puntaje(hallazgos: list[Hallazgo]) -> int:
    conteo: dict[str, int] = {}
    descuento = 0
    for h in hallazgos:
        conteo[h.mp] = conteo.get(h.mp, 0) + 1
        if conteo[h.mp] <= MAX_REPETICIONES_POR_REGLA:
            descuento += PESO_SEVERIDAD[h.severidad]
    return max(0, 100 - descuento)


def _clave(ruta: str) -> str:
    return str(Path(ruta).resolve())


def analizar(archivos: list[Path], perfil: Perfil, rapido: bool = False) -> list[ResultadoArchivo]:
    if not archivos:
        return []
    locales = modulos_locales(archivos)
    todos = _ruff(archivos) + _bandit(archivos) + _vulture(archivos)
    if not rapido:
        todos += _pylint_duplicados(archivos)
    for archivo in archivos:
        codigo = archivo.read_text(encoding="utf-8", errors="replace")
        for h in reglas_aip.analizar(codigo, perfil.permitidas, locales):
            todos.append(_hallazgo(str(archivo), h.linea, h.mp, f"propia:{h.regla}", h.mensaje))

    todos = [h for h in todos if h.mp not in perfil.ignorar]
    resultados = []
    por_archivo: dict[str, list[Hallazgo]] = {}
    for h in todos:
        por_archivo.setdefault(_clave(h.archivo), []).append(h)
    for archivo in archivos:
        codigo = archivo.read_text(encoding="utf-8", errors="replace")
        lineas = [l for l in codigo.splitlines() if l.strip() and not l.strip().startswith("#")]
        propios = sorted(por_archivo.get(_clave(str(archivo)), []), key=lambda h: (h.linea, h.mp))
        # Quitar duplicados exactos (misma línea y misma práctica desde dos herramientas)
        vistos, unicos = set(), []
        for h in propios:
            clave = (h.linea, h.mp)
            if clave not in vistos:
                vistos.add(clave)
                h.archivo = str(archivo)
                unicos.append(h)
        cc, fn, mi = _metricas_radon(codigo)
        resultados.append(ResultadoArchivo(
            archivo=str(archivo), lineas_codigo=len(lineas), hallazgos=unicos,
            complejidad_max=cc, funcion_mas_compleja=fn, mantenibilidad=mi,
            puntaje=calcular_puntaje(unicos),
        ))
    return resultados
