import ast
from pathlib import Path

import javalang

JAVA_EXCLUDED = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "return",
    "new",
}


def extract_python_functions(content: str) -> list[str]:
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return []

    function_names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function_names.append(node.name)

    return function_names


def extract_java_functions(content: str) -> list[str]:
    try:
        tree = javalang.parse.parse(content)
        return [
            method.name
            for _, method in tree.filter(javalang.tree.MethodDeclaration)
            if method.name not in JAVA_EXCLUDED
        ]
    except (javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError, TypeError):
        return []


def extract_functions_from_file(file_path: Path) -> tuple[str, list[str]] | None:
    suffix = file_path.suffix.lower()
    if suffix not in {".py", ".java"}:
        return None

    try:
        content = file_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None

    if suffix == ".py":
        return "Python", extract_python_functions(content)

    return "Java", extract_java_functions(content)
