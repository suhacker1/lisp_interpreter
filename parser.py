"""
Strongly inspired by Peter Novig's lispy.py, especially in choosing the Scheme dialect, but makes major modifications 
such as incorporating an explicit stack (for nesting depth), an explicit grammar for numbers (for robustness), 
tokenizing via generators (instead of a port object), stricter escaping (via an explicit table). etc. 

GRAMMAR SOURCE FOR REFERENCE:
expression := atom | list | quoted
list       := "(" expression* ")"
quoted     := ( "'" | "`" | "," | ",@" ) expression
atom       := boolean | number | string | symbol

HOW TO VERIFY: 
python3 -i parser.py
>> parse("(+ 1 2)")
['+', 1, 2]
>> parse("(first (list 1 (+ 2 3) 9))")
['first', ['list', 1, ['+', 2, 3], 9]]
"""

import io
import re
import cmath
from dataclasses import dataclass

class Symbol(str):
    pass

@dataclass(frozen=True)
class String:
    value: str

    def __str__(self):
        return self.value

# From Scheme formalisms
_UNSIGNED = r"(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
INTEGER = re.compile(r"[+-]?\d+")
REAL = re.compile(rf"[+-]?{_UNSIGNED}")
COMPLEX = re.compile(rf"(?:[+-]?{_UNSIGNED})?[+-](?:{_UNSIGNED})?i")

QUOTES = {
    "'": Symbol("quote"),
    "`": Symbol("quasiquote"),
    ",": Symbol("unquote"),
    ",@": Symbol("unquote-splicing"),
}

TOKEN = re.compile(r"""\s*(,@|[('`,)]|"(?:[\\].|[^\\"])*"|(?P<bad>".*)|;.*|[^\s('"`,;)]+)""") # from lispy.py

EOF = object() # make EOF a unique sentinel so no other symbol can be mistaken for it

ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", '"': '"', "\\": "\\"}
ESCAPE = re.compile(r"\\(.)")

LITERALS = {"#t": True, "#f": False}

def tokenize(file):
    # lazily yield one token at a time via a generator
    for line in file: # needs expansion to handle multi-line strings
        for match in TOKEN.finditer(line):
            if match["bad"]:
                raise SyntaxError(f"UNTERMINATED STRING: {match['bad'].strip()}")
            token = match[1]
            if not token.startswith(";"):
                yield token

def add_value(stack, value):
    # stack helper function for read(); adds a completed value onto the innermost open list
    while True:
        items, is_quote = stack[-1]
        items.append(value)
        if not is_quote:
            return
        stack.pop()
        value = items

def close_list(stack):
    # stack helper function for read(); handles `)` by popping an innermost open list off the stack
    if len(stack) == 1 or stack[-1][1]:
        raise SyntaxError("UNEXPECTED `)`")
    items, _ = stack.pop()
    return items


def finite(value, token):
    if cmath.isinf(value):
        raise SyntaxError(f"TOO LARGE NUMBER DETECTED: {token[:30]}")
    return value

def to_int(token):
    try:
        return int(token)
    except ValueError:
        raise SyntaxError(f"TOO LONG INTEGER DETECTED: {len(token)} characters") from None

def decode_escape(match):
    char = match[1]
    if char not in ESCAPES:
        raise SyntaxError(f"UNKNOWN STRING ESCAPE: \\{char}")
    return ESCAPES[char]

def unescape(text):
    return ESCAPE.sub(decode_escape, text)

NUMBERS = [
    (INTEGER, to_int),
    (REAL, lambda token: finite(float(token), token)),
    (COMPLEX, lambda token: finite(complex(token[:-1] + "j"), token)),
]

def atom(token):
    if token in LITERALS:
        return LITERALS[token]
    if token[0] == '"':
        return String(unescape(token[1:-1]))
    for pattern, convert in NUMBERS:
        if pattern.fullmatch(token):
            return convert(token)
    return Symbol(token)


def read(tokens):
    # this just reads one expression from a token stream
    result = []
    stack = [(result, False)]

    while not result:
        token = next(tokens, EOF)
        if token is EOF:
            if len(stack) == 1:
                return EOF
            raise SyntaxError("UNEXPECTED EOF")
        elif token == "(":
            stack.append(([], False))
        elif token in QUOTES:
            stack.append(([QUOTES[token]], True))
        elif token == ")":
            add_value(stack, close_list(stack))
        else:
            add_value(stack, atom(token))

    return result[0]

def parse(program):
    tokens = tokenize(io.StringIO(program))
    tree = read(tokens)
    if tree is EOF:
        raise SyntaxError("EOF")
    extra = next(tokens, EOF)
    if extra is not EOF:
        raise SyntaxError(f"UNEXPECTED {extra} AFTER END OF EXPRESSION")
    return tree

def parse_all(program):
    tokens = tokenize(io.StringIO(program))
    return list(iter(lambda: read(tokens), EOF))