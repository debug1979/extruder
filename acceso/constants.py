# acceso/constants.py
DOCS_POR_PAIS = {
    "CL": ["RUT", "PAS"],
    "AR": ["DNI", "PAS"],
    "PE": ["DNI", "PAS"],
    "BO": ["CI",  "PAS"],
    "BR": ["CPF", "PAS"],
    "UY": ["CI",  "PAS"],
    "PY": ["CI",  "PAS"],
    "US": ["PAS"],
    "ES": ["DNI", "PAS"],
    "":   ["RUT","DNI","CI","CPF","PAS"],
}

TIPO_MOVIMIENTO_REQUIERE_DOC_INGRESO = {"MP"}
TIPO_MOVIMIENTO_REQUIERE_DOC_SALIDA  = {"VACIO", "CARGADO"}
