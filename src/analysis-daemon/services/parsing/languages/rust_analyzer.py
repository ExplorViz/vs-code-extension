import tree_sitter_rust
from tree_sitter import Language as TsLanguage

from services.parsing.base_analyzer import BaseLanguageAnalyzer


class RustAnalyzer(BaseLanguageAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "rust"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_rust.language())
