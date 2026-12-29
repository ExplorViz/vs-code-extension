import tree_sitter_swift
from tree_sitter import Language as TsLanguage

from services.parsing.base_analyzer import BaseLanguageAnalyzer


class SwiftAnalyzer(BaseLanguageAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "swift"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_swift.language())
