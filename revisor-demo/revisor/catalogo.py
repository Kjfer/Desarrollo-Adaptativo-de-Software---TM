"""Catálogo de malas prácticas: une los códigos de cada herramienta con un ID común (MPxx)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Practica:
    id: str
    nombre: str
    severidad: str  # alta | media | baja
    correccion: str


CATALOGO: dict[str, Practica] = {
    p.id: p
    for p in [
        Practica("MP01", "except vacío o genérico que oculta errores", "alta",
                 "Captura la excepción concreta (por ejemplo ValueError) y trátala o vuelve a lanzarla."),
        Practica("MP02", "Contraseña, token o clave escrita en el código", "alta",
                 "Lee el secreto desde una variable de entorno o un gestor de secretos."),
        Practica("MP03", "SQL armado concatenando texto", "alta",
                 "Usa consultas parametrizadas (cursor.execute(sql, parametros))."),
        Practica("MP04", "Uso de eval/exec o de shell=True", "alta",
                 "Evita ejecutar texto como código; usa funciones explícitas o listas de argumentos."),
        Practica("MP05", "Import de un paquete no verificado (posible paquete alucinado)", "alta",
                 "Confirma que el paquete existe y es confiable; agrégalo a la lista de permitidos."),
        Practica("MP06", "Argumento por defecto mutable", "media",
                 "Usa None como valor por defecto y crea la lista o el dict dentro de la función."),
        Practica("MP07", "Función demasiado compleja", "media",
                 "Divide la función en funciones más pequeñas con una sola responsabilidad."),
        Practica("MP08", "Función con demasiadas ramas o sentencias", "media",
                 "Extrae bloques a funciones auxiliares o usa tablas de despacho."),
        Practica("MP09", "Demasiados parámetros", "media",
                 "Agrupa parámetros relacionados en un objeto o dataclass."),
        Practica("MP10", "Bloques de código duplicados", "media",
                 "Extrae el bloque repetido a una función y reutilízala."),
        Practica("MP11", "Código o variable definida y nunca usada", "media",
                 "Elimina el código muerto o úsalo donde corresponde."),
        Practica("MP12", "Import sin uso", "baja", "Elimina el import."),
        Practica("MP13", "Número mágico", "baja", "Reemplaza el número por una constante con nombre."),
        Practica("MP14", "Código comentado que quedó en el archivo", "baja",
                 "Elimínalo; el historial de git ya lo guarda."),
        Practica("MP15", "Variable global modificada desde una función", "media",
                 "Pasa el valor como parámetro y devuélvelo, o encapsúlalo en una clase."),
        Practica("MP16", "Comentario que repite lo que hace la línea", "baja",
                 "Borra el comentario o explica el porqué, no el qué."),
        Practica("MP17", "Manejo de errores que solo imprime y continúa", "media",
                 "Registra el error con logging y decide: reintentar, propagar o devolver un resultado explícito."),
        Practica("MP18", "Marcador sin completar (pass, TODO, NotImplementedError)", "media",
                 "Implementa la funcionalidad o elimina el marcador antes de integrar."),
        Practica("MP20", "Nombre que no sigue PEP 8", "baja",
                 "Usa snake_case para funciones, variables y parámetros."),
        Practica("MP21", "Comparación con None/True/False usando ==", "baja",
                 "Usa 'is None' o evalúa el valor directamente."),
        Practica("MP22", "Nombre no definido", "alta", "Define o importa el nombre antes de usarlo."),
        Practica("MP23", "Otra advertencia de seguridad", "media", "Revisa la advertencia de Bandit indicada."),
        Practica("MP24", "Error de sintaxis: el archivo no se puede ejecutar", "alta",
                 "Corrige la sintaxis; ninguna otra revisión es confiable hasta entonces."),
    ]
}

# Código de herramienta -> ID del catálogo
RUFF_A_MP = {
    "E722": "MP01", "BLE001": "MP01",
    "B006": "MP06",
    "C901": "MP07",
    "PLR0912": "MP08", "PLR0915": "MP08",
    "PLR0913": "MP09",
    "F841": "MP11",
    "F401": "MP12",
    "PLR2004": "MP13",
    "ERA001": "MP14",
    "PLW0603": "MP15",
    "N802": "MP20", "N803": "MP20", "N806": "MP20",
    "E711": "MP21", "E712": "MP21",
    "F821": "MP22",
}

BANDIT_A_MP = {
    "B110": "MP01", "B112": "MP01",
    "B105": "MP02", "B106": "MP02", "B107": "MP02",
    "B608": "MP03",
    "B307": "MP04", "B102": "MP04", "B602": "MP04", "B605": "MP04",
}

PESO_SEVERIDAD = {"alta": 10, "media": 4, "baja": 1}
MAX_REPETICIONES_POR_REGLA = 3
