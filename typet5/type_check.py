"""
Fallback type_check module for typet5 compatibility.
Provides PythonType, parse_type_str, and normalize_type.
"""

import ast
from typing import Tuple, Any, List


class PythonType:
    def __init__(self, name: str, args: Tuple[Any, ...] = ()):
        self.name = str(name).strip()
        self.args = tuple(args)

    @property
    def head(self) -> List[str]:
        return [self.name]

    def normalized(self) -> "PythonType":
        base = self.name
        if base == "NoneType":
            base = "None"
        elif base in ("int", "str", "bool", "float", "bytes"):
            base = base.lower()
        elif base.lower() in ("list", "dict", "set", "tuple"):
            base = base.capitalize()

        norm_args = tuple(a.normalized() if isinstance(a, PythonType) else a for a in self.args)

        if base == "Optional" and len(norm_args) == 1:
            return PythonType("Union", (norm_args[0], PythonType("None"))).normalized()

        if base == "Union":
            flattened = []
            for a in norm_args:
                if isinstance(a, PythonType) and a.name == "Union":
                    flattened.extend(a.args)
                else:
                    flattened.append(a)
            flattened = sorted(list(set(flattened)), key=lambda x: str(x))
            return PythonType("Union", tuple(flattened))

        return PythonType(base, norm_args)

    def __str__(self) -> str:
        if not self.args:
            return self.name
        return f"{self.name}[{', '.join(str(a) for a in self.args)}]"

    def __repr__(self) -> str:
        return str(self)

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, PythonType):
            return str(self) == str(other)
        return str(self) == str(other)

    def __hash__(self) -> int:
        return hash(str(self))


def _from_ast(node: ast.AST) -> Any:
    if isinstance(node, ast.Name):
        return PythonType(node.id)
    elif isinstance(node, ast.Constant):
        return PythonType(str(node.value))
    elif isinstance(node, ast.Attribute):
        return PythonType(node.attr)
    elif isinstance(node, ast.Subscript):
        base = _from_ast(node.value)
        sl = node.slice
        if isinstance(sl, ast.Tuple):
            args = tuple(_from_ast(elt) for elt in sl.elts)
        else:
            args = (_from_ast(sl),)
        base_name = base.name if isinstance(base, PythonType) else str(base)
        return PythonType(base_name, args)
    elif isinstance(node, ast.Tuple):
        return tuple(_from_ast(elt) for elt in node.elts)
    return PythonType(ast.unparse(node) if hasattr(ast, "unparse") else str(node))


def parse_type_str(s: Any) -> PythonType:
    if not isinstance(s, str):
        return PythonType(str(s))
    s_clean = s.strip()
    try:
        tree = ast.parse(s_clean, mode="eval")
        res = _from_ast(tree.body)
        if isinstance(res, PythonType):
            return res
        return PythonType(str(res))
    except Exception:
        return PythonType(s_clean)


def normalize_type(t: Any) -> PythonType:
    if isinstance(t, PythonType):
        return t.normalized()
    return parse_type_str(t).normalized()
