import tree_sitter_java
from tree_sitter import Language as TsLanguage

from services.parsing.base_analyzer import BaseLanguageAnalyzer


class JavaAnalyzer(BaseLanguageAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "java"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_java.language())
