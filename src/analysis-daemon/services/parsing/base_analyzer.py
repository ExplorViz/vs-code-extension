import threading
from abc import ABC, abstractmethod
from pathlib import Path

from models.landscape.models import MetricValue
from tree_sitter import Language as TsLanguage
from tree_sitter import Parser, Query, QueryCursor, Tree

QUERIES_ROOT = Path(__file__).resolve().parent / "queries"


class BaseLanguageAnalyzer(ABC):
    """Singleton per Tree-sitter grammer. Safe to call parse() from multiple threads."""

    def __init__(self) -> None:
        self._ts_language: TsLanguage = self._load_ts_language()
        self._thread_local = threading.local()
        self._complexity_query: Query | None = self._load_query(
            "complexity.scm", required=True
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

    def compute_initial_metrics(self, tree: Tree) -> dict[str, MetricValue]:
        """Fast C-level query run eagerly on initial load and file saves."""
        if self._complexity_query is None:
            return {}

        captures = QueryCursor(self._complexity_query).captures(tree.root_node)
        func_count = len(captures.get("func", ()))
        branch_count = len(captures.get("branch", ()))

        base = func_count if func_count > 0 else 1
        total_cc = base + branch_count

        return {
            "cyclomaticComplexity": MetricValue(current=total_cc),
        }

    def compute_detailed_metrics(
        self,
        tree: Tree,
        source_bytes: bytes,
    ) -> dict[str, MetricValue]:
        """Override in subclasses for on-demand popup metrics (imports, classes, etc.)."""
        return {}
