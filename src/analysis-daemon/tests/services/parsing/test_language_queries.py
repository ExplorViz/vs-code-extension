from pathlib import Path

import pytest
from models.landscape.enums import Language
from services.parsing.analyzer_factory import AnalyzerFactory

LANGUAGE_SAMPLES: list[tuple[Language, str, bytes, dict[str, int]]] = [
    (
        Language.C,
        "sample.c",
        (
            b"/* Header comment\n"
            b"\n"
            b"   second line */\n"
            b"// single line comment\n"
            b"int calc(int x) {\n"
            b"    int sum = 0; // inline comment\n"
            b"    for (int i = 0; i < x; i++) {\n"
            b"        if (i > 0 && i < 10) {\n"
            b"            sum += (i % 2 == 0) ? i : 0;\n"
            b"        }\n"
            b"    }\n"
            b"    switch (sum) {\n"
            b"        case 1:\n"
            b"            return 1;\n"
            b"        default:\n"
            b"            return sum;\n"
            b"    }\n"
            b"}\n"
        ),
        {"lineCount": 18, "sloc": 14, "cloc": 3, "cyclomaticComplexity": 6},
    ),
    (
        Language.CPP,
        "sample.cpp",
        (
            b"// header\n"
            b"int run(int x) {\n"
            b"    auto fn = [](int a) { return a > 0 || a < -5; };\n"
            b"    for (int v : {1, 2, 3}) {\n"
            b"        try {\n"
            b"            if (fn(v)) return v;\n"
            b"        } catch (...) {\n"
            b"            return -1;\n"
            b"        }\n"
            b"    }\n"
            b"    return x;\n"
            b"}\n"
        ),
        {"lineCount": 12, "sloc": 11, "cloc": 1, "cyclomaticComplexity": 6},
    ),
    (
        Language.CSHARP,
        "Sample.cs",
        (
            b"/// XML doc comment\n"
            b"class Calc {\n"
            b"    int Run(int? x) {\n"
            b"        int v = x ?? 0;\n"
            b"        if (v > 0 && v < 10) {\n"
            b"            return v > 5 ? 1 : 0;\n"
            b"        }\n"
            b"        switch (v) {\n"
            b"            case 0:\n"
            b"                return 0;\n"
            b"            default:\n"
            b"                return v;\n"
            b"        }\n"
            b"    }\n"
            b"}\n"
        ),
        {"lineCount": 15, "sloc": 14, "cloc": 1, "cyclomaticComplexity": 6},
    ),
    (
        Language.GO,
        "sample.go",
        (
            b"package main\n"
            b"\n"
            b"// comment\n"
            b"func run(x int) int {\n"
            b"\tfor i := 0; i < x; i++ {\n"
            b"\t\tif i > 0 && i < 5 {\n"
            b"\t\t\treturn i\n"
            b"\t\t}\n"
            b"\t}\n"
            b"\tswitch x {\n"
            b"\tcase 1:\n"
            b"\t\treturn 1\n"
            b"\tdefault:\n"
            b"\t\treturn 0\n"
            b"\t}\n"
            b"}\n"
        ),
        {"lineCount": 16, "sloc": 14, "cloc": 1, "cyclomaticComplexity": 5},
    ),
    (
        Language.JAVA,
        "Sample.java",
        (
            b"/* Block\n"
            b"   comment */\n"
            b"class Sample {\n"
            b"    int run(int[] items, int x) {\n"
            b"        for (int item : items) {\n"
            b"            if (item > 0 && x != 0) {\n"
            b"                return item > 1 ? item : x;\n"
            b"            }\n"
            b"        }\n"
            b"        switch (x) {\n"
            b"            case 1:\n"
            b"                return 1;\n"
            b"            default:\n"
            b"                return 0;\n"
            b"        }\n"
            b"    }\n"
            b"}\n"
        ),
        {"lineCount": 17, "sloc": 15, "cloc": 2, "cyclomaticComplexity": 6},
    ),
    (
        Language.JAVASCRIPT,
        "Badge.jsx",
        (
            b"// JSX component\n"
            b"function Badge({ count }) {\n"
            b"    const n = count ?? 0;\n"
            b"    if (n > 0 && n < 10) {\n"
            b'        return <span>{n > 5 ? "high" : "low"}</span>;\n'
            b"    }\n"
            b"    return null;\n"
            b"}\n"
        ),
        {"lineCount": 8, "sloc": 7, "cloc": 1, "cyclomaticComplexity": 5},
    ),
    (
        Language.KOTLIN,
        "Sample.kt",
        (
            b"// comment\n"
            b"fun run(x: Int?): Int {\n"
            b"    if (x != null && x > 0) {\n"
            b"        return x\n"
            b"    }\n"
            b"    return x ?: 0\n"
            b"}\n"
        ),
        {"lineCount": 7, "sloc": 6, "cloc": 1, "cyclomaticComplexity": 4},
    ),
    (
        Language.PHP,
        "sample.php",
        (
            b"<?php\n"
            b"// comment\n"
            b"function run($x) {\n"
            b"    if ($x > 0 && $x < 10) {\n"
            b"        return 1;\n"
            b"    } elseif ($x === 0) {\n"
            b"        return 0;\n"
            b"    }\n"
            b"    return $x ?? -1;\n"
            b"}\n"
        ),
        {"lineCount": 10, "sloc": 9, "cloc": 1, "cyclomaticComplexity": 5},
    ),
    (
        Language.PYTHON,
        "sample.py",
        (
            b'"""Module docstring.\n'
            b"\n"
            b"Second docstring line.\n"
            b'"""\n'
            b"\n"
            b"# standalone comment\n"
            b"def classify(x: int) -> str:\n"
            b'    """Function docstring."""\n'
            b'    msg = """assigned\n'
            b'    multiline string"""\n'
            b"    if x > 0 and x < 10:  # inline comment\n"
            b"        return msg\n"
            b"    elif x == 0:\n"
            b'        return "zero"\n'
            b'    return "other"\n'
        ),
        {"lineCount": 15, "sloc": 8, "cloc": 5, "cyclomaticComplexity": 4},
    ),
    (
        Language.RUST,
        "sample.rs",
        (
            b"/// doc comment\n"
            b"fn run(x: i32) -> i32 {\n"
            b"    if x > 0 && x < 10 {\n"
            b"        match x {\n"
            b"            1 => 10,\n"
            b"            _ => x,\n"
            b"        }\n"
            b"    } else {\n"
            b"        0\n"
            b"    }\n"
            b"}\n"
        ),
        {"lineCount": 11, "sloc": 10, "cloc": 1, "cyclomaticComplexity": 5},
    ),
    (
        Language.SWIFT,
        "Sample.swift",
        (
            b"// comment\n"
            b"func run(_ x: Int?) -> Int {\n"
            b"    guard let v = x else {\n"
            b"        return x ?? 0\n"
            b"    }\n"
            b"    if v > 0 && v < 10 {\n"
            b"        return v\n"
            b"    }\n"
            b"    return 0\n"
            b"}\n"
        ),
        {"lineCount": 10, "sloc": 9, "cloc": 1, "cyclomaticComplexity": 5},
    ),
    (
        Language.TYPESCRIPT,
        "sample.ts",
        (
            b"// helper\n"
            b"function classify(x: number | null, flag: boolean): string {\n"
            b"    const val = x ?? 0;\n"
            b"    if (val > 0 && flag) {\n"
            b'        return "positive";\n'
            b"    } else if (val < 0) {\n"
            b'        return "negative";\n'
            b"    }\n"
            b'    return "zero";\n'
            b"}\n"
        ),
        {"lineCount": 10, "sloc": 9, "cloc": 1, "cyclomaticComplexity": 5},
    ),
    (
        Language.TYPESCRIPT,
        "Panel.tsx",
        (
            b"// component\n"
            b"const Panel = ({ open, ready }: { open: boolean; ready: boolean }) => {\n"
            b'    return open && ready ? <div className="panel">OK</div> : null;\n'
            b"};\n"
        ),
        {"lineCount": 4, "sloc": 3, "cloc": 1, "cyclomaticComplexity": 3},
    ),
]


@pytest.fixture(scope="module")
def factory() -> AnalyzerFactory:
    return AnalyzerFactory()


@pytest.mark.parametrize(
    ("language", "filename", "source", "expected"),
    LANGUAGE_SAMPLES,
    ids=[f"{lang.value.lower()}-{name}" for lang, name, _, _ in LANGUAGE_SAMPLES],
)
def test_initial_query_metrics_for_language(
    factory: AnalyzerFactory,
    language: Language,
    filename: str,
    source: bytes,
    expected: dict[str, int],
) -> None:
    analyzer = factory.get_analyzer(language, Path(filename))
    assert analyzer is not None

    tree = analyzer.parse(source)
    assert not tree.root_node.has_error, f"Syntax error parsing {filename}"

    metrics = {
        k: v.current for k, v in analyzer.compute_initial_metrics(tree, source).items()
    }
    assert metrics == expected


def test_python_comprehension_and_match_branches(factory: AnalyzerFactory) -> None:
    analyzer = factory.get_analyzer(Language.PYTHON, Path("extra.py"))
    assert analyzer is not None

    source = (
        b"def filter_items(xs, mode):\n"
        b"    evens = [x for x in xs if x % 2 == 0]\n"
        b"    match mode:\n"
        b'        case "a":\n'
        b"            return evens\n"
        b"        case _:\n"
        b"            return []\n"
    )
    metrics = {
        k: v.current
        for k, v in analyzer.compute_initial_metrics(
            analyzer.parse(source), source
        ).items()
    }
    # 1 func + 1 if_clause + 2 case_clause = 4
    assert metrics["cyclomaticComplexity"] == 4
    assert metrics["sloc"] == 7
    assert metrics["cloc"] == 0
