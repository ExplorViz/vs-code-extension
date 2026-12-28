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
            "java": self._build_java,
            "python": self._build_python,
            "typescript": self._build_typescript,
            "tsy": self._build_tsx,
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
    def _build_java() -> BaseLanguageAnalyzer:
        from services.parsing.languages.java_analyzer import JavaAnalyzer

        return JavaAnalyzer()

    @staticmethod
    def _build_python() -> BaseLanguageAnalyzer:
        from services.parsing.languages.python_analyzer import PythonAnalyzer

        return PythonAnalyzer()

    @staticmethod
    def _build_typescript() -> BaseLanguageAnalyzer:
        from services.parsing.languages.typescript_analyzer import TypeScriptAnalyzer

        return TypeScriptAnalyzer()

    @staticmethod
    def _build_tsx() -> BaseLanguageAnalyzer:
        from services.parsing.languages.typescript_analyzer import TsxAnalyzer

        return TsxAnalyzer()
