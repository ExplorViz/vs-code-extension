import tree_sitter_kotlin
from tree_sitter import Language as TsLanguage

from services.parsing.base_analyzer import BaseLanguageAnalyzer


class KotlinAnalyzer(BaseLanguageAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "kotlin"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_kotlin.language())
