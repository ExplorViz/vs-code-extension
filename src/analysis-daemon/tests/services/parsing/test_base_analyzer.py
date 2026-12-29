from concurrent.futures import ThreadPoolExecutor

import pytest
import tree_sitter_python
from services.parsing.base_analyzer import BaseLanguageAnalyzer
from services.parsing.languages.java_analyzer import JavaAnalyzer
from services.parsing.languages.python_analyzer import PythonAnalyzer
from services.parsing.languages.typescript_analyzer import (
    TsxAnalyzer,
    TypeScriptAnalyzer,
)
from tree_sitter import Language as TsLanguage


def _metric_values(metrics: dict) -> dict[str, float]:
    return {k: v.current for k, v in metrics.items()}


def test_empty_file_metrics() -> None:
    analyzer = PythonAnalyzer()
    source = b""
    metrics = _metric_values(
        analyzer.compute_initial_metrics(analyzer.parse(source), source)
    )

    assert metrics == {
        "lineCount": 0,
        "sloc": 0,
        "cloc": 0,
        "cyclomaticComplexity": 1,
    }


def test_whitespace_only_file_does_not_count_toward_sloc_or_cloc() -> None:
    analyzer = TypeScriptAnalyzer()
    source = b"   \n\t\n  \t  \n"
    metrics = _metric_values(
        analyzer.compute_initial_metrics(analyzer.parse(source), source)
    )

    assert metrics == {
        "lineCount": 3,
        "sloc": 0,
        "cloc": 0,
        "cyclomaticComplexity": 1,
    }


def test_trailing_newline_does_not_add_extra_line() -> None:
    analyzer = PythonAnalyzer()
    with_nl = b"x = 1\n"
    without_nl = b"x = 1"

    m1 = _metric_values(
        analyzer.compute_initial_metrics(analyzer.parse(with_nl), with_nl)
    )
    m2 = _metric_values(
        analyzer.compute_initial_metrics(analyzer.parse(without_nl), without_nl)
    )

    assert m1["lineCount"] == 1
    assert m1 == m2


def test_blank_lines_inside_block_comment_are_excluded_from_cloc() -> None:
    analyzer = JavaAnalyzer()
    source = b"/*\n * Line 1\n   \n\n * Line 2\n */\nclass Empty {}\n"
    metrics = _metric_values(
        analyzer.compute_initial_metrics(analyzer.parse(source), source)
    )

    assert metrics["lineCount"] == 7
    assert metrics["cloc"] == 4
    assert metrics["sloc"] == 1


def test_mixed_code_and_comment_lines_count_as_sloc() -> None:
    analyzer = JavaAnalyzer()
    source = (
        b"class Mix {\n"
        b"    int a = 1; // trailing line comment\n"
        b"    int /* inline */ b = 2;\n"
        b"    /* c1 */   /* c2 */\n"
        b"    /* closes before code */ int c = 3;\n"
        b"}\n"
    )
    metrics = _metric_values(
        analyzer.compute_initial_metrics(analyzer.parse(source), source)
    )

    assert metrics["lineCount"] == 6
    assert metrics["cloc"] == 1  # only line 4 has comments and whitespace only
    assert metrics["sloc"] == 5


def test_comment_like_tokens_inside_strings_and_regex_count_as_sloc() -> None:
    analyzer = TypeScriptAnalyzer()
    source = (
        b'const url = "https://example.com /* not a comment */";\n'
        b"const tmpl = `\n"
        b"  // still inside template literal\n"
        b"  \n"
        b"`;\n"
        b"const re = /https?:\\/\\//;\n"
    )
    metrics = _metric_values(
        analyzer.compute_initial_metrics(analyzer.parse(source), source)
    )

    assert metrics["lineCount"] == 6
    assert metrics["cloc"] == 0
    assert metrics["sloc"] == 5  # line 4 is whitespace-only -> excluded


def test_multibyte_utf8_characters_preserve_comment_column_alignment() -> None:
    analyzer = TypeScriptAnalyzer()
    source = (
        'const label = "Größe: äöüß 🚀"; // inline comment\n'
        "// Kommentar mit Umlauten: äöüß\n"
    ).encode()
    metrics = _metric_values(
        analyzer.compute_initial_metrics(analyzer.parse(source), source)
    )

    assert metrics["lineCount"] == 2
    assert metrics["sloc"] == 1
    assert metrics["cloc"] == 1


def test_ts_and_tsx_grammars_handle_angle_brackets_distinctly() -> None:
    ts_analyzer = TypeScriptAnalyzer()
    tsx_analyzer = TsxAnalyzer()

    ts_cast = b"const n = <number>value;\n"
    tsx_markup = b"const el = <div className='ok'>hi</div>;\n"

    assert not ts_analyzer.parse(ts_cast).root_node.has_error
    assert not tsx_analyzer.parse(tsx_markup).root_node.has_error


def test_parser_is_thread_local_and_safe_in_parallel() -> None:
    analyzer = PythonAnalyzer()
    source = b"def f(x):\n    if x > 0 and x < 10:\n        return 1\n    return 0\n"

    def worker(_: int) -> tuple[int, dict[str, float]]:
        parser_id = id(analyzer._get_parser())
        tree = analyzer.parse(source)
        return parser_id, _metric_values(analyzer.compute_initial_metrics(tree, source))

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(worker, range(12)))

    expected = {"lineCount": 4, "sloc": 4, "cloc": 0, "cyclomaticComplexity": 3}
    assert all(metrics == expected for _, metrics in results)
    # Every worker thread gets its own Parser instance (not one shared global instance)
    assert len({pid for pid, _ in results}) >= 2


def test_missing_required_query_raises_file_not_found() -> None:
    class BrokenAnalyzer(BaseLanguageAnalyzer):
        @property
        def grammar_key(self) -> str:
            return "nonexistent_language_dir"

        def _load_ts_language(self) -> TsLanguage:
            return TsLanguage(tree_sitter_python.language())

    with pytest.raises(FileNotFoundError):
        BrokenAnalyzer()
