import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from models.landscape.enums import Language
from services.parsing.analyzer_factory import AnalyzerFactory
from services.parsing.languages.c_analyzer import CAnalyzer
from services.parsing.languages.cpp_analyzer import CppAnalyzer
from services.parsing.languages.csharp_analyzer import CSharpAnalyzer
from services.parsing.languages.go_analyzer import GoAnalyzer
from services.parsing.languages.java_analyzer import JavaAnalyzer
from services.parsing.languages.javascript_analyzer import JavaScriptAnalyzer
from services.parsing.languages.kotlin_analyzer import KotlinAnalyzer
from services.parsing.languages.php_analyzer import PhpAnalyzer
from services.parsing.languages.python_analyzer import PythonAnalyzer
from services.parsing.languages.rust_analyzer import RustAnalyzer
from services.parsing.languages.swift_analyzer import SwiftAnalyzer
from services.parsing.languages.typescript_analyzer import (
    TsxAnalyzer,
    TypeScriptAnalyzer,
)


@pytest.mark.parametrize(
    ("language", "filename", "expected_cls", "expected_key"),
    [
        (Language.C, "main.c", CAnalyzer, "c"),
        (Language.C, "header.h", CAnalyzer, "c"),
        (Language.CPP, "main.cpp", CppAnalyzer, "cpp"),
        (Language.CSHARP, "Program.cs", CSharpAnalyzer, "csharp"),
        (Language.GO, "main.go", GoAnalyzer, "go"),
        (Language.JAVA, "Main.java", JavaAnalyzer, "java"),
        (Language.JAVASCRIPT, "index.js", JavaScriptAnalyzer, "javascript"),
        (Language.JAVASCRIPT, "App.jsx", JavaScriptAnalyzer, "javascript"),
        (Language.KOTLIN, "Main.kt", KotlinAnalyzer, "kotlin"),
        (Language.PHP, "index.php", PhpAnalyzer, "php"),
        (Language.PYTHON, "app.py", PythonAnalyzer, "python"),
        (Language.RUST, "lib.rs", RustAnalyzer, "rust"),
        (Language.SWIFT, "App.swift", SwiftAnalyzer, "swift"),
        (Language.TYPESCRIPT, "service.ts", TypeScriptAnalyzer, "typescript"),
        (Language.TYPESCRIPT, "App.tsx", TsxAnalyzer, "tsx"),
        (Language.TYPESCRIPT, "App.TSX", TsxAnalyzer, "tsx"),
    ],
)
def test_factory_dispatches_expected_analyzer(
    language: Language,
    filename: str,
    expected_cls: type,
    expected_key: str,
) -> None:
    factory = AnalyzerFactory()
    analyzer = factory.get_analyzer(language, Path(filename))

    assert isinstance(analyzer, expected_cls)
    assert analyzer.grammar_key == expected_key


@pytest.mark.parametrize(
    ("language", "filename"),
    [
        (Language.PLAINTEXT, "README.md"),
        (Language.PLAINTEXT, "config.json"),
        (Language.LANGUAGE_UNSPECIFIED, "binary.bin"),
    ],
)
def test_factory_returns_none_for_non_code_languages(
    language: Language,
    filename: str,
) -> None:
    factory = AnalyzerFactory()
    assert factory.get_analyzer(language, Path(filename)) is None


def test_factory_caches_singleton_per_grammar_key() -> None:
    factory = AnalyzerFactory()

    ts1 = factory.get_analyzer(Language.TYPESCRIPT, Path("a.ts"))
    ts2 = factory.get_analyzer(Language.TYPESCRIPT, Path("b.ts"))
    tsx = factory.get_analyzer(Language.TYPESCRIPT, Path("App.tsx"))

    assert ts1 is ts2
    assert ts1 is not tsx


def test_factory_lazy_init_is_thread_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    factory = AnalyzerFactory()
    call_count = 0
    count_lock = threading.Lock()
    original_builder = factory._builders["python"]

    def counting_builder():
        nonlocal call_count
        with count_lock:
            call_count += 1
        return original_builder()

    monkeypatch.setitem(factory._builders, "python", counting_builder)

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(
                lambda _: factory.get_analyzer(Language.PYTHON, Path("mod.py")),
                range(16),
            )
        )

    assert call_count == 1
    assert all(r is results[0] for r in results)


def test_factory_degrades_gracefully_on_import_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory = AnalyzerFactory()
    attempts = 0

    def failing_builder():
        nonlocal attempts
        attempts += 1
        raise ImportError("missing grammar package")

    monkeypatch.setitem(factory._builders, "python", failing_builder)

    assert factory.get_analyzer(Language.PYTHON, Path("a.py")) is None
    assert factory.get_analyzer(Language.PYTHON, Path("b.py")) is None
    assert attempts == 1  # cached None so failed imports are not retried
