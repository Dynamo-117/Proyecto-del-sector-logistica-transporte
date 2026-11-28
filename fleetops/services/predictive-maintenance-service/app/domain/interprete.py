from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Collection, Mapping
from typing import Any, ClassVar

from app.domain.exceptions import ExpresionInvalida

Contexto = Mapping[str, float]
Valor = float | bool

PROFUNDIDAD_MAXIMA = 30


class Expresion(ABC):
    # === PATRON GOF: INTERPRETER (Expresion abstracta) -- inicia aqui ===
    """La Expresion abstracta: cada nodo del arbol sabe interpretarse a si
    mismo contra un contexto (los valores de las variables). El lenguaje de
    reglas de mantenimiento ("km_desde_servicio >= 8000 Y horas > 200") se
    convierte en un arbol de expresiones; interpretar la raiz interpreta todo
    el arbol, nodo por nodo.
    """

    tipo: ClassVar[str]  # "numero" o "logico": lo usa el analizador para validar tipos
    precedencia: ClassVar[int] = 100  # para decidir cuando hay que poner parentesis

    @abstractmethod
    def interpretar(self, contexto: Contexto) -> Valor: ...

    @abstractmethod
    def __str__(self) -> str: ...

    @abstractmethod
    def hijos(self) -> tuple[Expresion, ...]: ...

    def describir(self, contexto: Contexto) -> dict[str, Any]:
        """El arbol con el resultado de cada nodo, para mostrarlo paso a paso."""
        return {
            "nodo": self._etiqueta(),
            "resultado": self.interpretar(contexto),
            "hijos": [hijo.describir(contexto) for hijo in self.hijos()],
        }

    def _etiqueta(self) -> str:
        return type(self).__name__

    # === PATRON GOF: INTERPRETER (Expresion abstracta) -- termina aqui ===


def _envolver(expresion: Expresion, precedencia_padre: int) -> str:
    texto = str(expresion)
    return f"({texto})" if expresion.precedencia < precedencia_padre else texto


class Numero(Expresion):
    # === PATRON GOF: INTERPRETER (Expresion terminal) -- inicia aqui ===
    """Expresion terminal: un numero literal."""

    tipo = "numero"

    def __init__(self, valor: float):
        self._valor = valor

    def interpretar(self, contexto: Contexto) -> Valor:
        return self._valor

    def hijos(self) -> tuple[Expresion, ...]:
        return ()

    def __str__(self) -> str:
        return f"{self._valor:g}"

    def _etiqueta(self) -> str:
        return str(self)


class Variable(Expresion):
    """Expresion terminal: el valor de una variable del contexto (km, horas...)."""

    tipo = "numero"

    def __init__(self, nombre: str):
        self._nombre = nombre

    def interpretar(self, contexto: Contexto) -> Valor:
        return contexto[self._nombre]

    def hijos(self) -> tuple[Expresion, ...]:
        return ()

    def __str__(self) -> str:
        return self._nombre

    def _etiqueta(self) -> str:
        return self._nombre

    # === PATRON GOF: INTERPRETER (Expresion terminal) -- termina aqui ===


class Operacion(Expresion):
    # === PATRON GOF: INTERPRETER (Expresion no terminal) -- inicia aqui ===
    """Expresion no terminal: suma, resta, multiplicacion o division de dos
    expresiones numericas."""

    tipo = "numero"

    _PRECEDENCIA = {"+": 4, "-": 4, "*": 5, "/": 5}

    def __init__(self, operador: str, izquierda: Expresion, derecha: Expresion):
        self._operador = operador
        self._izquierda = izquierda
        self._derecha = derecha
        self.precedencia = self._PRECEDENCIA[operador]

    def interpretar(self, contexto: Contexto) -> Valor:
        a = float(self._izquierda.interpretar(contexto))
        b = float(self._derecha.interpretar(contexto))
        if self._operador == "+":
            return a + b
        if self._operador == "-":
            return a - b
        if self._operador == "*":
            return a * b
        if b == 0:
            raise ExpresionInvalida("Division entre cero al evaluar la regla")
        return a / b

    def hijos(self) -> tuple[Expresion, ...]:
        return (self._izquierda, self._derecha)

    def __str__(self) -> str:
        izq = _envolver(self._izquierda, self.precedencia)
        der = _envolver(self._derecha, self.precedencia + 1)
        return f"{izq} {self._operador} {der}"

    def _etiqueta(self) -> str:
        return self._operador


class Comparacion(Expresion):
    """Expresion no terminal: compara dos expresiones numericas y da un logico."""

    tipo = "logico"
    precedencia = 3

    def __init__(self, operador: str, izquierda: Expresion, derecha: Expresion):
        self._operador = operador
        self._izquierda = izquierda
        self._derecha = derecha

    def interpretar(self, contexto: Contexto) -> Valor:
        a = float(self._izquierda.interpretar(contexto))
        b = float(self._derecha.interpretar(contexto))
        return {
            ">=": a >= b,
            "<=": a <= b,
            ">": a > b,
            "<": a < b,
            "==": a == b,
            "!=": a != b,
        }[self._operador]

    def hijos(self) -> tuple[Expresion, ...]:
        return (self._izquierda, self._derecha)

    def __str__(self) -> str:
        return f"{self._izquierda} {self._operador} {self._derecha}"

    def _etiqueta(self) -> str:
        return self._operador


class Y(Expresion):
    """Expresion no terminal: conjuncion logica."""

    tipo = "logico"
    precedencia = 2

    def __init__(self, izquierda: Expresion, derecha: Expresion):
        self._izquierda = izquierda
        self._derecha = derecha

    def interpretar(self, contexto: Contexto) -> Valor:
        return bool(self._izquierda.interpretar(contexto)) and bool(
            self._derecha.interpretar(contexto)
        )

    def hijos(self) -> tuple[Expresion, ...]:
        return (self._izquierda, self._derecha)

    def __str__(self) -> str:
        return f"{_envolver(self._izquierda, 2)} Y {_envolver(self._derecha, 3)}"

    def _etiqueta(self) -> str:
        return "Y"


class O(Expresion):  # noqa: E742 - es el nombre del conectivo en el lenguaje de reglas
    """Expresion no terminal: disyuncion logica."""

    tipo = "logico"
    precedencia = 1

    def __init__(self, izquierda: Expresion, derecha: Expresion):
        self._izquierda = izquierda
        self._derecha = derecha

    def interpretar(self, contexto: Contexto) -> Valor:
        return bool(self._izquierda.interpretar(contexto)) or bool(
            self._derecha.interpretar(contexto)
        )

    def hijos(self) -> tuple[Expresion, ...]:
        return (self._izquierda, self._derecha)

    def __str__(self) -> str:
        return f"{_envolver(self._izquierda, 1)} O {_envolver(self._derecha, 2)}"

    def _etiqueta(self) -> str:
        return "O"


class No(Expresion):
    """Expresion no terminal: negacion logica."""

    tipo = "logico"
    precedencia = 6

    def __init__(self, expresion: Expresion):
        self._expresion = expresion

    def interpretar(self, contexto: Contexto) -> Valor:
        return not bool(self._expresion.interpretar(contexto))

    def hijos(self) -> tuple[Expresion, ...]:
        return (self._expresion,)

    def __str__(self) -> str:
        return f"NO ({self._expresion})"

    def _etiqueta(self) -> str:
        return "NO"

    # === PATRON GOF: INTERPRETER (Expresion no terminal) -- termina aqui ===


_TOKEN = re.compile(
    r"""\s*(?:
        (?P<numero>\d[\d_]*(?:[.,]\d+)?)
      | (?P<palabra>[A-Za-z_À-ÿ][\wÀ-ÿ]*)
      | (?P<operador>>=|<=|==|!=|&&|\|\||>|<|=|\+|-|\*|/|\(|\)|!)
    )""",
    re.VERBOSE,
)

_COMPARADORES = {">=", "<=", "==", "!=", ">", "<", "="}


class AnalizadorExpresiones:
    # === PATRON GOF: INTERPRETER (Analizador / cliente) -- inicia aqui ===
    """Convierte el texto de una regla en el arbol de expresiones (analisis
    descendente recursivo). Gramatica, de menor a mayor precedencia:

        regla       := conjuncion ( ("O" | "OR" | "||") conjuncion )*
        conjuncion  := negacion   ( ("Y" | "AND" | "&&") negacion )*
        negacion    := ("NO" | "NOT" | "!") negacion | comparacion
        comparacion := suma ( (">=" | "<=" | ">" | "<" | "==" | "!=" | "=") suma )?
        suma        := producto ( ("+" | "-") producto )*
        producto    := valor ( ("*" | "/") valor )*
        valor       := numero | variable | "(" regla_o_suma ")" | "-" valor
    """

    def __init__(self, variables_permitidas: Collection[str]):
        self._variables = frozenset(v.lower() for v in variables_permitidas)
        self._tokens: list[tuple[str, str, int]] = []
        self._pos = 0
        self._profundidad = 0

    def analizar(self, texto: str) -> Expresion:
        self._tokens = self._tokenizar(texto)
        self._pos = 0
        self._profundidad = 0
        if not self._tokens:
            raise ExpresionInvalida("La regla esta vacia")

        expresion = self._disyuncion()
        if self._pos < len(self._tokens):
            _, valor, posicion = self._tokens[self._pos]
            raise ExpresionInvalida(f"Sobra '{valor}' en la posicion {posicion}")
        if expresion.tipo != "logico":
            raise ExpresionInvalida(
                "La regla debe ser una condicion (por ejemplo: km_desde_servicio >= 8000)"
            )
        return expresion

    # --- analisis lexico -------------------------------------------------
    def _tokenizar(self, texto: str) -> list[tuple[str, str, int]]:
        tokens: list[tuple[str, str, int]] = []
        indice = 0
        texto = texto.strip()
        while indice < len(texto):
            if texto[indice].isspace():
                indice += 1
                continue
            coincidencia = _TOKEN.match(texto, indice)
            if coincidencia is None or coincidencia.end() == indice:
                raise ExpresionInvalida(
                    f"Caracter no valido '{texto[indice]}' en la posicion {indice}"
                )
            tipo = coincidencia.lastgroup or ""
            valor = coincidencia.group(tipo)
            posicion = coincidencia.start(tipo)
            tokens.append((tipo, valor, posicion))
            indice = coincidencia.end()
        return tokens

    def _actual(self) -> tuple[str, str, int] | None:
        return self._tokens[self._pos] if self._pos < len(self._tokens) else None

    def _es_palabra(self, *palabras: str) -> bool:
        actual = self._actual()
        return actual is not None and actual[0] == "palabra" and actual[1].upper() in palabras

    def _es_operador(self, *operadores: str) -> bool:
        actual = self._actual()
        return actual is not None and actual[0] == "operador" and actual[1] in operadores

    def _entrar(self) -> None:
        self._profundidad += 1
        if self._profundidad > PROFUNDIDAD_MAXIMA:
            raise ExpresionInvalida("La regla esta demasiado anidada")

    # --- analisis sintactico ---------------------------------------------
    def _disyuncion(self) -> Expresion:
        izquierda = self._conjuncion()
        while self._es_palabra("O", "OR") or self._es_operador("||"):
            self._pos += 1
            izquierda = O(self._exigir_logico(izquierda), self._exigir_logico(self._conjuncion()))
        return izquierda

    def _conjuncion(self) -> Expresion:
        izquierda = self._negacion()
        while self._es_palabra("Y", "AND") or self._es_operador("&&"):
            self._pos += 1
            izquierda = Y(self._exigir_logico(izquierda), self._exigir_logico(self._negacion()))
        return izquierda

    def _negacion(self) -> Expresion:
        if self._es_palabra("NO", "NOT") or self._es_operador("!"):
            self._pos += 1
            self._entrar()
            try:
                return No(self._exigir_logico(self._negacion()))
            finally:
                self._profundidad -= 1
        return self._comparacion()

    def _comparacion(self) -> Expresion:
        izquierda = self._suma()
        if self._es_operador(*_COMPARADORES):
            operador = self._tokens[self._pos][1]
            self._pos += 1
            derecha = self._suma()
            self._exigir_numerico(izquierda)
            self._exigir_numerico(derecha)
            return Comparacion("==" if operador == "=" else operador, izquierda, derecha)
        return izquierda

    def _suma(self) -> Expresion:
        izquierda = self._producto()
        while self._es_operador("+", "-"):
            operador = self._tokens[self._pos][1]
            self._pos += 1
            derecha = self._producto()
            izquierda = Operacion(
                operador, self._exigir_numerico(izquierda), self._exigir_numerico(derecha)
            )
        return izquierda

    def _producto(self) -> Expresion:
        izquierda = self._valor()
        while self._es_operador("*", "/"):
            operador = self._tokens[self._pos][1]
            self._pos += 1
            derecha = self._valor()
            izquierda = Operacion(
                operador, self._exigir_numerico(izquierda), self._exigir_numerico(derecha)
            )
        return izquierda

    def _valor(self) -> Expresion:
        actual = self._actual()
        if actual is None:
            raise ExpresionInvalida("La regla termina antes de tiempo: falta un valor")
        tipo, valor, posicion = actual

        if tipo == "numero":
            self._pos += 1
            return Numero(float(valor.replace("_", "").replace(",", ".")))

        if tipo == "palabra":
            if valor.upper() in {"Y", "AND", "O", "OR", "NO", "NOT"}:
                raise ExpresionInvalida(
                    f"Se esperaba un valor y se encontro '{valor}' en {posicion}"
                )
            nombre = valor.lower()
            if nombre not in self._variables:
                disponibles = ", ".join(sorted(self._variables))
                raise ExpresionInvalida(
                    f"Variable desconocida '{valor}' en la posicion {posicion}. "
                    f"Disponibles: {disponibles}"
                )
            self._pos += 1
            return Variable(nombre)

        if valor == "(":
            self._pos += 1
            self._entrar()
            try:
                interior = self._disyuncion()
            finally:
                self._profundidad -= 1
            if not self._es_operador(")"):
                raise ExpresionInvalida(
                    f"Falta cerrar el parentesis abierto en la posicion {posicion}"
                )
            self._pos += 1
            return interior

        if valor == "-":
            self._pos += 1
            return Operacion("-", Numero(0), self._exigir_numerico(self._valor()))

        raise ExpresionInvalida(
            f"Se esperaba un valor y se encontro '{valor}' en la posicion {posicion}"
        )

    # --- validacion de tipos ----------------------------------------------
    @staticmethod
    def _exigir_numerico(expresion: Expresion) -> Expresion:
        if expresion.tipo != "numero":
            raise ExpresionInvalida(f"'{expresion}' es una condicion, se esperaba un numero")
        return expresion

    @staticmethod
    def _exigir_logico(expresion: Expresion) -> Expresion:
        if expresion.tipo != "logico":
            raise ExpresionInvalida(
                f"'{expresion}' es un numero, se esperaba una condicion (use >, <, >=, <=, ==)"
            )
        return expresion

    # === PATRON GOF: INTERPRETER (Analizador / cliente) -- termina aqui ===
