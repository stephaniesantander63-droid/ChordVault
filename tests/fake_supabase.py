"""Sustituto en memoria del cliente de Supabase, solo para las pruebas automáticas.

Imita la parte del SDK que usan los modelos:

    cliente.table(t).select(cols) / insert(fila) / update(campos) / delete()
                    .eq(col, v) / .in_(col, lista) / .order(col, desc=) / .range(a, b) / .limit(n) / .execute()

y también hace lo que haría PostgreSQL con el esquema de sql/chordvault.sql:
  - llaves primarias autoincrementales,
  - columnas inexistentes -> error (así se detectan errores de escritura en los modelos),
  - columnas obligatorias, restricciones UNIQUE (también los índices únicos con expresión o condición) y CHECK,
  - llaves foráneas con ON DELETE CASCADE y ON DELETE SET NULL.
De este modo las pruebas ejercitan el código real de modelos, servicios y controladores sin
internet ni un proyecto de Supabase.
"""
import copy
import threading
from types import SimpleNamespace
from typing import Any, Callable

from postgrest.exceptions import APIError

# --------------------------------------------------------------------------- esquema (RTT03)
COLUMNAS: dict[str, list[str]] = {
    "usuarios": ["id_usuario", "nombre", "correo", "password_hash", "instrumento", "tema",
                 "aviso_version", "aviso_fecha", "fecha_registro"],
    "lista_canciones": ["id_cancion", "id_usuario", "titulo", "artista", "genero", "tono", "archivo_mp3",
                        "archivo_midi", "archivo_partitura", "duracion_segundos", "tempo_bpm",
                        "estado_conversion", "mensaje_error", "fecha_subida"],
    "secciones": ["id_seccion", "id_cancion", "tipo", "compas_inicio", "compas_fin"],
    "rutinas": ["id_rutina", "id_usuario", "nombre", "descripcion", "fecha_creacion"],
    "rutina_dias": ["id_rutina_dia", "id_rutina", "dia_semana"],
    "bloques_rutina": ["id_bloque", "id_rutina", "nombre", "duracion_minutos", "orden", "completado",
                       "fecha_completado"],
    "sesiones_practica": ["id_sesion", "id_usuario", "id_rutina", "nombre_rutina", "estado", "meta",
                          "notas_personales", "fecha_inicio", "fecha_fin", "duracion_segundos",
                          "bloques_completados", "bloques_totales"],
}
PK: dict[str, str] = {
    "usuarios": "id_usuario", "lista_canciones": "id_cancion", "secciones": "id_seccion",
    "rutinas": "id_rutina", "rutina_dias": "id_rutina_dia", "bloques_rutina": "id_bloque",
    "sesiones_practica": "id_sesion",
}
OBLIGATORIAS: dict[str, list[str]] = {
    "usuarios": ["nombre", "correo", "password_hash", "tema", "aviso_version", "aviso_fecha", "fecha_registro"],
    "lista_canciones": ["id_usuario", "titulo", "artista", "estado_conversion", "fecha_subida"],
    "secciones": ["id_cancion", "tipo", "compas_inicio", "compas_fin"],
    "rutinas": ["id_usuario", "nombre", "fecha_creacion"],
    "rutina_dias": ["id_rutina", "dia_semana"],
    "bloques_rutina": ["id_rutina", "nombre", "duracion_minutos", "orden", "completado"],
    "sesiones_practica": ["id_usuario", "nombre_rutina", "estado"],
}
DEFECTOS: dict[str, dict[str, Any]] = {
    "usuarios": {"tema": "claro"},
    "lista_canciones": {"estado_conversion": "pendiente"},
    "bloques_rutina": {"completado": 0},
}
UNICOS: dict[str, list[tuple[str, ...]]] = {
    "usuarios": [("correo",)],
    "rutina_dias": [("id_rutina", "dia_semana")],
}
# Índices únicos que dependen de una expresión o de una condición (CREATE UNIQUE INDEX ... [WHERE ...]).
# La función entrega la clave de la fila; si entrega None, la fila no participa (como cuando el WHERE es falso).
UNICOS_CALCULADOS: dict[str, list[tuple[str, Callable[[dict[str, Any]], Any]]]] = {
    # un nombre de rutina por usuario sin distinguir mayúsculas: UNIQUE (id_usuario, lower(nombre))
    "rutinas": [("rutinas_usuario_nombre_idx",
                 lambda f: (f.get("id_usuario"), str(f.get("nombre")).casefold()))],
    # una sola sesión en curso por usuario: UNIQUE (id_usuario) WHERE estado = 'en_curso'
    "sesiones_practica": [("una_sesion_en_curso_por_usuario_idx",
                           lambda f: f.get("id_usuario") if f.get("estado") == "en_curso" else None)],
}
# (columna, tabla padre, acción al borrar el padre)
FORANEAS: dict[str, list[tuple[str, str, str]]] = {
    "lista_canciones": [("id_usuario", "usuarios", "CASCADE")],
    "secciones": [("id_cancion", "lista_canciones", "CASCADE")],
    "rutinas": [("id_usuario", "usuarios", "CASCADE")],
    "rutina_dias": [("id_rutina", "rutinas", "CASCADE")],
    "bloques_rutina": [("id_rutina", "rutinas", "CASCADE")],
    "sesiones_practica": [("id_usuario", "usuarios", "CASCADE"), ("id_rutina", "rutinas", "SET NULL")],
}


def _en(valor: Any, permitidos: tuple[Any, ...]) -> bool:
    return valor is None or valor in permitidos


CHECKS: dict[str, list[tuple[str, Callable[[dict[str, Any]], bool]]]] = {
    "usuarios": [
        ("tema", lambda f: _en(f.get("tema"), ("claro", "oscuro"))),
        ("correo_minusculas", lambda f: f.get("correo") == str(f.get("correo")).lower()),
    ],
    "lista_canciones": [
        ("estado", lambda f: _en(f.get("estado_conversion"),
                                  ("pendiente", "convirtiendo_midi", "generando_partitura", "lista", "error",
                                  "sin_audio"))),
    ],
    "secciones": [
        ("tipo", lambda f: _en(f.get("tipo"), ("verso", "precoro", "coro", "puente", "solo", "final"))),
        ("compas_inicio", lambda f: f.get("compas_inicio") is None or f["compas_inicio"] >= 1),
        ("orden_compases", lambda f: None in (f.get("compas_inicio"), f.get("compas_fin"))
                                     or f["compas_fin"] >= f["compas_inicio"]),
    ],
    "rutina_dias": [("dia", lambda f: f.get("dia_semana") is None or 1 <= f["dia_semana"] <= 7)],
    "bloques_rutina": [
        ("duracion", lambda f: f.get("duracion_minutos") is None or 1 <= f["duracion_minutos"] <= 120),
        ("completado", lambda f: _en(f.get("completado"), (0, 1))),
    ],
    "sesiones_practica": [("estado", lambda f: _en(f.get("estado"), ("preparada", "en_curso", "finalizada")))],
}


def _error(codigo: str, mensaje: str) -> APIError:
    return APIError({"message": mensaje, "code": codigo, "hint": None, "details": None})


# --------------------------------------------------------------------------- estado compartido
class Almacen:
    """Estado de la «base de datos» falsa. Se reinicia en cada prueba (ver conftest.py)."""

    def __init__(self) -> None:
        self.candado = threading.RLock()
        self.reiniciar()

    def reiniciar(self) -> None:
        self.tablas: dict[str, list[dict[str, Any]]] = {t: [] for t in COLUMNAS}
        self.contadores: dict[str, int] = {t: 0 for t in COLUMNAS}
        self.tablas_con_fallo: set[str] = set()
        self.consultas: list[tuple[str, str]] = []      # (operación, tabla), para pruebas de aislamiento

    def filas(self, tabla: str) -> list[dict[str, Any]]:
        return self.tablas[tabla]


ALMACEN = Almacen()


# --------------------------------------------------------------------------- consulta
class Consulta:
    def __init__(self, tabla: str) -> None:
        if tabla not in COLUMNAS:
            raise _error("42P01", f'relation "public.{tabla}" does not exist')
        self.tabla = tabla
        self.operacion = "select"
        self.columnas = "*"
        self.carga: Any = None
        self.filtros: list[tuple[str, str, Any]] = []
        self.limite: int | None = None
        self.ordenes: list[tuple[str, bool]] = []
        self.rango: tuple[int, int] | None = None

    # -- construcción
    def select(self, columnas: str = "*") -> "Consulta":
        self.operacion, self.columnas = "select", columnas
        return self

    def insert(self, carga: Any) -> "Consulta":
        self.operacion, self.carga = "insert", carga
        return self

    def update(self, campos: dict[str, Any]) -> "Consulta":
        self.operacion, self.carga = "update", campos
        return self

    def delete(self) -> "Consulta":
        self.operacion = "delete"
        return self

    def eq(self, columna: str, valor: Any) -> "Consulta":
        self.filtros.append(("eq", columna, valor))
        return self

    def in_(self, columna: str, valores: list[Any]) -> "Consulta":
        self.filtros.append(("in", columna, list(valores)))
        return self

    def limit(self, n: int) -> "Consulta":
        self.limite = n
        return self

    def order(self, columna: str, desc: bool = False, **_opciones: Any) -> "Consulta":
        self.ordenes.append((columna, desc))
        return self

    def range(self, desde: int, hasta: int) -> "Consulta":
        """Filas de la posición `desde` a la `hasta`, ambas incluidas (igual que PostgREST)."""
        self.rango = (desde, hasta)
        return self

    # -- ejecución
    def _revisar_columnas(self, nombres: list[str]) -> None:
        for nombre in nombres:
            if nombre not in COLUMNAS[self.tabla]:
                raise _error("42703", f'column {self.tabla}.{nombre} does not exist')

    def _coincide(self, fila: dict[str, Any]) -> bool:
        for tipo, columna, valor in self.filtros:
            if tipo == "eq" and fila.get(columna) != valor:
                return False
            if tipo == "in" and fila.get(columna) not in valor:
                return False
        return True

    def _validar(self, fila: dict[str, Any], ignorar_id: Any = None) -> None:
        for columna in OBLIGATORIAS[self.tabla]:
            if fila.get(columna) is None:
                raise _error("23502", f'null value in column "{columna}" of relation "{self.tabla}" '
                                      f'violates not-null constraint')
        for nombre, regla in CHECKS.get(self.tabla, []):
            if not regla(fila):
                raise _error("23514", f'new row for relation "{self.tabla}" violates check constraint "{nombre}"')
        for unico in UNICOS.get(self.tabla, []):
            clave = tuple(fila.get(c) for c in unico)
            for otra in ALMACEN.filas(self.tabla):
                if otra[PK[self.tabla]] != ignorar_id and tuple(otra.get(c) for c in unico) == clave:
                    raise _error("23505", f'duplicate key value violates unique constraint '
                                          f'"{self.tabla}_{"_".join(unico)}_key"')
        for nombre, clave_de in UNICOS_CALCULADOS.get(self.tabla, []):
            clave = clave_de(fila)
            if clave is None:
                continue
            for otra in ALMACEN.filas(self.tabla):
                if otra[PK[self.tabla]] != ignorar_id and clave_de(otra) == clave:
                    raise _error("23505", f'duplicate key value violates unique constraint "{nombre}"')
        for columna, padre, _accion in FORANEAS.get(self.tabla, []):
            valor = fila.get(columna)
            if valor is not None and not any(p[PK[padre]] == valor for p in ALMACEN.filas(padre)):
                raise _error("23503", f'insert or update on table "{self.tabla}" violates foreign key '
                                      f'constraint on "{columna}"')

    def _borrar_en_cascada(self, tabla: str, borradas: list[dict[str, Any]]) -> None:
        """Aplica ON DELETE CASCADE / SET NULL a las tablas hijas."""
        ids = {f[PK[tabla]] for f in borradas}
        for hija, relaciones in FORANEAS.items():
            for columna, padre, accion in relaciones:
                if padre != tabla:
                    continue
                afectadas = [f for f in ALMACEN.filas(hija) if f.get(columna) in ids]
                if not afectadas:
                    continue
                if accion == "CASCADE":
                    ALMACEN.tablas[hija] = [f for f in ALMACEN.filas(hija) if f.get(columna) not in ids]
                    self._borrar_en_cascada(hija, afectadas)
                elif accion == "SET NULL":
                    for fila in afectadas:
                        fila[columna] = None

    def execute(self) -> SimpleNamespace:
        with ALMACEN.candado:
            if self.tabla in ALMACEN.tablas_con_fallo:
                raise ConnectionError(f"fallo simulado en la tabla {self.tabla}")
            ALMACEN.consultas.append((self.operacion, self.tabla))
            self._revisar_columnas([c for _, c, _ in self.filtros])
            filas = ALMACEN.filas(self.tabla)

            if self.operacion == "insert":
                cargas = self.carga if isinstance(self.carga, list) else [self.carga]
                insertadas = []
                for carga in cargas:
                    self._revisar_columnas(list(carga))
                    nueva = {c: None for c in COLUMNAS[self.tabla]}
                    nueva.update(DEFECTOS.get(self.tabla, {}))
                    nueva.update(copy.deepcopy(carga))
                    ALMACEN.contadores[self.tabla] += 1
                    nueva[PK[self.tabla]] = ALMACEN.contadores[self.tabla]
                    self._validar(nueva)
                    filas.append(nueva)
                    insertadas.append(copy.deepcopy(nueva))
                return SimpleNamespace(data=insertadas)

            if self.operacion == "update":
                self._revisar_columnas(list(self.carga))
                tocadas = [f for f in filas if self._coincide(f)]
                nuevas = []
                for fila in tocadas:
                    candidata = {**fila, **copy.deepcopy(self.carga)}
                    self._validar(candidata, ignorar_id=fila[PK[self.tabla]])
                    nuevas.append(candidata)
                for fila, candidata in zip(tocadas, nuevas):
                    fila.update(candidata)
                return SimpleNamespace(data=copy.deepcopy(tocadas))

            if self.operacion == "delete":
                borradas = [f for f in filas if self._coincide(f)]
                ALMACEN.tablas[self.tabla] = [f for f in filas if not self._coincide(f)]
                self._borrar_en_cascada(self.tabla, borradas)
                return SimpleNamespace(data=copy.deepcopy(borradas))

            resultado = [f for f in filas if self._coincide(f)]
            self._revisar_columnas([c for c, _ in self.ordenes])
            for columna, descendente in reversed(self.ordenes):        # el último criterio primero (orden estable)
                resultado.sort(key=lambda f, c=columna: (f.get(c) is None, f.get(c) if f.get(c) is not None else 0),
                               reverse=descendente)
            if self.rango is not None:
                resultado = resultado[self.rango[0]: self.rango[1] + 1]
            if self.limite is not None:
                resultado = resultado[: self.limite]
            if self.columnas.strip() != "*":
                columnas = [c.strip() for c in self.columnas.split(",")]
                self._revisar_columnas(columnas)
                resultado = [{c: f.get(c) for c in columnas} for f in resultado]
            return SimpleNamespace(data=copy.deepcopy(resultado))


class ClienteFalso:
    def table(self, nombre: str) -> Consulta:
        return Consulta(nombre)


def crear_cliente_falso(url: str, key: str) -> ClienteFalso:
    """Reemplaza a supabase.create_client durante las pruebas."""
    return ClienteFalso()
