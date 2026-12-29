import tree_sitter_c
from tree_sitter import Language as TsLanguage

from services.parsing.base_analyzer import BaseLanguageAnalyzer


class CAnalyzer(BaseLanguageAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "c"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_c.language())
