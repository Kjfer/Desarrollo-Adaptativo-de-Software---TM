"""Interfaz de línea de comandos del revisor."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from revisor import aprendizaje, autoria, calidad, reporte
from revisor.config import PLANTILLA, cargar_perfil


def _analizar(ruta: str, perfil_ruta: str | None):
    perfil = cargar_perfil(perfil_ruta)
    archivos = calidad.recolectar_archivos(ruta, perfil)
    if not archivos:
        raise SystemExit(f"No se encontraron archivos .py en '{ruta}'.")
    resultados = calidad.analizar(archivos, perfil)
    modelo = aprendizaje.modelo_activo()
    indicios = {}
    for r in resultados:
        dudosos = [h.mensaje.split("'")[1] for h in r.hallazgos if h.mp == "MP05" and "'" in h.mensaje]
        indicios[r.archivo] = autoria.evaluar(r.archivo, perfil, r.funcion_mas_compleja, dudosos, modelo)
    aprendizaje.guardar_casos(list(indicios.values()))
    return resultados, indicios


def cmd_revisar(a) -> int:
    resultados, indicios = _analizar(a.ruta, a.perfil)
    print(reporte.texto(resultados, indicios))
    return 0


def cmd_reporte(a) -> int:
    resultados, indicios = _analizar(a.ruta, a.perfil)
    destino = reporte.html_reporte(resultados, indicios, a.carpeta)
    print(reporte.resumen_tabla(resultados, indicios))
    print(f"\nReporte HTML: {destino}")
    print(f"Nota: {reporte.AVISO}")
    return 0


def cmd_validar(a) -> int:
    print(aprendizaje.validar(a.caso, a.veredicto, a.evidencia, a.notas, a.revisor))
    return 0


def cmd_recalibrar(a) -> int:
    print(aprendizaje.recalibrar(a.minimo, a.aprobar))
    return 0


def cmd_init(a) -> int:
    destino = Path("perfil.toml")
    if destino.exists() and not a.forzar:
        print("perfil.toml ya existe (usa --forzar para sobrescribirlo).")
        return 1
    destino.write_text(PLANTILLA, encoding="utf-8")
    print("Creado perfil.toml. Edita la lista de paquetes permitidos antes de revisar.")
    return 0


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="revisor",
        description="Prototipo académico: malas prácticas e indicio de autoría por IA en archivos y carpetas Python.",
        epilog="Ejemplos: revisor revisar mi_script.py | revisor revisar src/ | revisor reporte src/",
    )
    sub = p.add_subparsers(dest="comando", required=True)

    i = sub.add_parser("init", help="Crea un perfil.toml de ejemplo en la carpeta actual")
    i.add_argument("--forzar", action="store_true")
    i.set_defaults(func=cmd_init)

    r = sub.add_parser("revisar", help="Revisa un archivo o una carpeta y muestra el resultado en la terminal")
    r.add_argument("ruta", help="Archivo .py o carpeta")
    r.add_argument("--perfil", help="Ruta a perfil.toml (por defecto, el de la carpeta actual)")
    r.set_defaults(func=cmd_revisar)

    h = sub.add_parser("reporte", help="Revisa un archivo o una carpeta y genera un reporte HTML")
    h.add_argument("ruta", help="Archivo .py o carpeta")
    h.add_argument("--perfil")
    h.add_argument("--carpeta", default="reporte", help="Carpeta donde se guarda el reporte (por defecto: reporte)")
    h.set_defaults(func=cmd_reporte)

    v = sub.add_parser("validar", help="Registra el veredicto de una revisión humana")
    v.add_argument("caso", help="ID del caso, por ejemplo REP-1A2B3C")
    v.add_argument("--veredicto", required=True, choices=aprendizaje.VEREDICTOS)
    v.add_argument("--evidencia", required=True, choices=aprendizaje.EVIDENCIAS)
    v.add_argument("--notas", default="")
    v.add_argument("--revisor", default="anonimo")
    v.set_defaults(func=cmd_validar)

    c = sub.add_parser("recalibrar", help="Propone (y con --aprobar activa) una nueva versión del detector")
    c.add_argument("--minimo", type=int, default=100, help="Casos validados mínimos (100 en la propuesta)")
    c.add_argument("--aprobar", action="store_true", help="Activa la versión candidata si mejora")
    c.set_defaults(func=cmd_recalibrar)
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    args = construir_parser().parse_args(argv)
    return args.func(args)
