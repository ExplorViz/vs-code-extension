from pathlib import Path

from models.landscape.enums import Language
from models.landscape.models import MetricValue

MAX_METRIC_FILE_BYTES = 5 * 1024 * 1024  # 5 MB guard for generated/log files

C_STYLE_LANGUAGES = frozenset(
    {
        Language.C,
        Language.CPP,
        Language.CSHARP,
        Language.GO,
        Language.JAVA,
        Language.JAVASCRIPT,
        Language.KOTLIN,
        Language.PHP,
        Language.RUST,
        Language.SWIFT,
        Language.TYPESCRIPT,
    }
)

BACKTICK_LANGUAGES = frozenset(
    {
        Language.GO,
        Language.JAVASCRIPT,
        Language.TYPESCRIPT,
    }
)


def collect_building_metrics(
    file_path: Path,
    language: Language,
) -> dict[str, MetricValue]:
    try:
        size_bytes = file_path.stat().st_size
    except OSError:
        return {}

    metrics: dict[str, MetricValue] = {
        "size": MetricValue(current=size_bytes),
    }

    if language == Language.LANGUAGE_UNSPECIFIED or size_bytes > MAX_METRIC_FILE_BYTES:
        return metrics

    try:
        content = file_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return metrics

    lines = content.splitlines()
    line_count = len(lines)

    if language == Language.PYTHON:
        sloc, cloc = _count_python_lines(lines)
    elif language in C_STYLE_LANGUAGES:
        sloc, cloc = _count_c_style_lines(lines, language)
    else:
        sloc = sum(1 for line in lines if line.strip())
        cloc = 0

    metrics["lineCount"] = MetricValue(current=line_count)
    metrics["sloc"] = MetricValue(current=sloc)
    metrics["cloc"] = MetricValue(current=cloc)
    return metrics


def _count_c_style_lines(lines: list[str], language: Language) -> tuple[int, int]:
    sloc = 0
    cloc = 0
    in_block_comment = False
    in_backtick_string = False

    allow_hash_comment = language == Language.PHP
    allow_backtick = language in BACKTICK_LANGUAGES
    # Skip single-quote string tracking in Rust so lifetimes like `'a` are not treated as strings.
    single_line_quotes = {'"'} if language == Language.RUST else {'"', "'"}

    for line in lines:
        has_code = False
        has_comment = False
        i = 0
        n = len(line)

        while i < n:
            if in_block_comment:
                has_comment = True
                end = line.find("*/", i)
                if end == -1:
                    break
                in_block_comment = False
                i = end + 2
                continue

            if in_backtick_string:
                has_code = True
                ch = line[i]
                if ch == "\\" and language != Language.GO:
                    i += 2
                    continue
                if ch == "`":
                    in_backtick_string = False
                i += 1
                continue

            ch = line[i]
            if ch.isspace():
                i += 1
                continue

            if line.startswith("//", i) or (allow_hash_comment and ch == "#"):
                has_comment = True
                break

            if line.startswith("/*", i):
                has_comment = True
                in_block_comment = True
                i += 2
                continue

            if allow_backtick and ch == "`":
                has_code = True
                in_backtick_string = True
                i += 1
                continue

            if ch in single_line_quotes:
                has_code = True
                quote = ch
                i += 1
                while i < n:
                    if line[i] == "\\":
                        i += 2
                        continue
                    if line[i] == quote:
                        i += 1
                        break
                    i += 1
                continue

            has_code = True
            i += 1

        if has_code:
            sloc += 1
        elif has_comment:
            cloc += 1

    return sloc, cloc


def _count_python_lines(lines: list[str]) -> tuple[int, int]:
    sloc = 0
    cloc = 0
    in_multiline_delim: str | None = None
    multiline_is_comment = False

    for line in lines:
        has_code = False
        has_comment = False
        i = 0
        n = len(line)

        while i < n:
            if in_multiline_delim is not None:
                if multiline_is_comment:
                    has_comment = True
                else:
                    has_code = True
                end = line.find(in_multiline_delim, i)
                if end == -1:
                    break
                in_multiline_delim = None
                i = end + 3
                continue

            ch = line[i]
            if ch.isspace():
                i += 1
                continue

            if ch == "#":
                has_comment = True
                break

            if line.startswith('"""', i) or line.startswith("'''", i):
                delim = line[i : i + 3]
                # Treat standalone triple-quoted strings (docstrings) as comments,
                # but assigned triple-quoted strings (e.g. x = """...""") as code.
                multiline_is_comment = not has_code
                if multiline_is_comment:
                    has_comment = True
                else:
                    has_code = True
                in_multiline_delim = delim
                i += 3
                continue

            if ch in ('"', "'"):
                has_code = True
                quote = ch
                i += 1
                while i < n:
                    if line[i] == "\\":
                        i += 2
                        continue
                    if line[i] == quote:
                        i += 1
                        break
                    i += 1
                continue

            has_code = True
            i += 1

        if has_code:
            sloc += 1
        elif has_comment:
            cloc += 1

    return sloc, cloc
