import threading
from collections.abc import Callable
from pathlib import Path

from models.landscape.enums import Language

from services.parsing.base_analyzer import BaseLanguageAnalyzer


class AnalyzerFactory:
    def __init__(self) -> None:
        self._instances: dict[str, BaseLanguageAnalyzer | None] = {}
        self._lock = threading.Lock()
        self._builders: dict[str, Callable[[], BaseLanguageAnalyzer]] = {
            "c": self._build_c,
            "cpp": self._build_cpp,
            "csharp": self._build_csharp,
            "go": self._build_go,
            "java": self._build_java,
            "javascript": self._build_javascript,
            "kotlin": self._build_kotlin,
            "php": self._build_php,
            "python": self._build_python,
            "rust": self._build_rust,
            "swift": self._build_swift,
            "typescript": self._build_typescript,
            "tsx": self._build_tsx,
        }

    def get_analyzer(
        self,
        language: Language,
        file_path: Path,
    ) -> BaseLanguageAnalyzer | None:
        key = self._resolve_grammar_key(language, file_path.suffix.lower())
        if key is None or key not in self._builders:
            return None

        if key in self._instances:
            return self._instances[key]

        with self._lock:
            if key not in self._instances:
                try:
                    self._instances[key] = self._builders[key]()
                except ImportError:
                    self._instances[key] = None
            return self._instances[key]

    @staticmethod
    def _resolve_grammar_key(language: Language, suffix: str) -> str | None:
        if language == Language.TYPESCRIPT:
            return "tsx" if suffix == ".tsx" else "typescript"
        if language in (Language.PLAINTEXT, Language.LANGUAGE_UNSPECIFIED):
            return None
        return language.value.lower()

    @staticmethod
    def _build_c() -> BaseLanguageAnalyzer:
        from services.parsing.languages.c_analyzer import CAnalyzer

        return CAnalyzer()

    @staticmethod
    def _build_cpp() -> BaseLanguageAnalyzer:
        from services.parsing.languages.cpp_analyzer import CppAnalyzer

        return CppAnalyzer()

    @staticmethod
    def _build_csharp() -> BaseLanguageAnalyzer:
        from services.parsing.languages.csharp_analyzer import CSharpAnalyzer

        return CSharpAnalyzer()

    @staticmethod
    def _build_go() -> BaseLanguageAnalyzer:
        from services.parsing.languages.go_analyzer import GoAnalyzer

        return GoAnalyzer()

    @staticmethod
    def _build_java() -> BaseLanguageAnalyzer:
        from services.parsing.languages.java_analyzer import JavaAnalyzer

        return JavaAnalyzer()

    @staticmethod
    def _build_javascript() -> BaseLanguageAnalyzer:
        from services.parsing.languages.javascript_analyzer import JavaScriptAnalyzer

        return JavaScriptAnalyzer()

    @staticmethod
    def _build_kotlin() -> BaseLanguageAnalyzer:
        from services.parsing.languages.kotlin_analyzer import KotlinAnalyzer

        return KotlinAnalyzer()

    @staticmethod
    def _build_php() -> BaseLanguageAnalyzer:
        from services.parsing.languages.php_analyzer import PhpAnalyzer

        return PhpAnalyzer()

    @staticmethod
    def _build_python() -> BaseLanguageAnalyzer:
        from services.parsing.languages.python_analyzer import PythonAnalyzer

        return PythonAnalyzer()

    @staticmethod
    def _build_rust() -> BaseLanguageAnalyzer:
        from services.parsing.languages.rust_analyzer import RustAnalyzer

        return RustAnalyzer()

    @staticmethod
    def _build_swift() -> BaseLanguageAnalyzer:
        from services.parsing.languages.swift_analyzer import SwiftAnalyzer

        return SwiftAnalyzer()

    @staticmethod
    def _build_typescript() -> BaseLanguageAnalyzer:
        from services.parsing.languages.typescript_analyzer import TypeScriptAnalyzer

        return TypeScriptAnalyzer()

    @staticmethod
    def _build_tsx() -> BaseLanguageAnalyzer:
        from services.parsing.languages.typescript_analyzer import TsxAnalyzer

        return TsxAnalyzer()
