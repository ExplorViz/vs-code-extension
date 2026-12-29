import threading
from abc import ABC, abstractmethod
from pathlib import Path

from models.landscape.file_detailed_data import FileDetailedDto
from models.landscape.models import MetricValue
from tree_sitter import Language as TsLanguage
from tree_sitter import Node, Parser, Query, QueryCursor, Tree

QUERIES_ROOT = Path(__file__).resolve().parent / "queries"


class BaseLanguageAnalyzer(ABC):
    """Singleton per Tree-sitter grammer. Safe to call parse() from multiple threads."""

    def __init__(self) -> None:
        self._ts_language: TsLanguage = self._load_ts_language()
        self._thread_local = threading.local()
        self._initial_query: Query | None = self._load_query(
            "initial.scm", required=True
        )
        self._detailed_query: Query | None = self._load_query(
            "detailed.scm", required=False
        )

    @property
    @abstractmethod
    def grammar_key(self) -> str:
        """Unique identifier such as 'java' or 'typescript'."""

    @property
    def query_dir(self) -> str:
        """Folder name under services/parsing/queries/ (defaults to grammar_key)."""
        return self.grammar_key

    @abstractmethod
    def _load_ts_language(self) -> TsLanguage:
        """Load and return the tree_sitter.Lanugage for this grammar."""

    def _load_query(self, filename: str, *, required: bool = False) -> Query | None:
        query_path = QUERIES_ROOT / self.query_dir / filename
        if not query_path.is_file():
            if required:
                raise FileNotFoundError(
                    f"Missing required Tree-sitter query file: {query_path}"
                )
            return None

        source = query_path.read_text(encoding="utf-8")
        return Query(self._ts_language, source)

    def _get_parser(self) -> Parser:
        parser: Parser | None = getattr(self._thread_local, "parser", None)
        if parser is None:
            parser = Parser(self._ts_language)
            self._thread_local.parser = parser
        return parser

    def parse(self, source_bytes: bytes) -> Tree:
        return self._get_parser().parse(source_bytes)

    def compute_initial_metrics(
        self, tree: Tree, source_bytes: bytes
    ) -> dict[str, MetricValue]:
        """Fast C-level query run eagerly on initial load and file saves."""
        if self._initial_query is None:
            return {}

        captures = QueryCursor(self._initial_query).captures(tree.root_node)
        func_count = len(captures.get("func", ()))
        branch_count = len(captures.get("branch", ()))
        comment_nodes = captures.get("comment", ())

        base = func_count if func_count > 0 else 1
        metrics = self._compute_line_metrics_from_comments(source_bytes, comment_nodes)
        metrics["cyclomaticComplexity"] = MetricValue(current=base + branch_count)
        return metrics

    @staticmethod
    def _compute_line_metrics_from_comments(
        source_bytes: bytes,
        comment_nodes: list[Node] | tuple[Node, ...],
    ) -> dict[str, MetricValue]:
        lines = source_bytes.split(b"\n")
        if lines and lines[-1] == b"":
            lines.pop()

        line_count = len(lines)
        non_blank_lines = sum(1 for line in lines if line.strip())

        interior_comment_rows: set[int] = set()
        boundary_spans: dict[int, list[tuple[int, int]]] = {}

        for node in comment_nodes:
            r0, c0 = node.start_point
            r1, c1 = node.end_point

            if r0 == r1:
                if r0 < line_count:
                    boundary_spans.setdefault(r0, []).append((c0, c1))
            else:
                if r0 < line_count:
                    boundary_spans.setdefault(r0, []).append((c0, len(lines[r0])))
                for r in range(r0 + 1, min(r1, line_count)):
                    interior_comment_rows.add(r)
                if c1 > 0 and r1 < line_count:
                    boundary_spans.setdefault(r1, []).append((0, c1))

        # Rows strictly inside a multiline comment/docstring are cloc if non-blank
        cloc = sum(1 for r in interior_comment_rows if lines[r].strip())

        # Boundary rows are cloc iff every byte outside comment spans is whitespace
        for r, spans in boundary_spans.items():
            if r in interior_comment_rows:
                continue
            line = lines[r]
            if not line.strip():
                continue

            spans.sort()
            pos = 0
            has_code = False
            for start, end in spans:
                if start > pos and line[pos:start].strip():
                    has_code = True
                    break
                pos = max(pos, end)

            if not has_code and not line[pos:].strip():
                cloc += 1

        return {
            "lineCount": MetricValue(current=line_count),
            "sloc": MetricValue(current=non_blank_lines - cloc),
            "cloc": MetricValue(current=cloc),
        }

    def compute_file_detailed_data(
        self,
        tree: Tree,
        source_bytes: bytes,
    ) -> FileDetailedDto:
        """Override in subclasses to extract imports, top-level functions, and classes."""
        return FileDetailedDto()

    @staticmethod
    def _node_text(node: Node | None, source_bytes: bytes) -> str:
        if node is None:
            return ""
        return (
            source_bytes[node.start_byte : node.end_byte]
            .decode("utf-8", errors="replace")
            .strip()
        )

    def _capture_detailed_nodes(self, tree: Tree, capture_name: str) -> list[Node]:
        if self._detailed_query is None:
            return []
        captures = QueryCursor(self._detailed_query).captures(tree.root_node)
        nodes = list(captures.get(capture_name, ()))
        nodes.sort(key=lambda n: n.start_byte)
        return nodes
