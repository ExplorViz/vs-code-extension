import tree_sitter_c_sharp
from tree_sitter import Language as TsLanguage

from services.parsing.base_analyzer import BaseLanguageAnalyzer


class CSharpAnalyzer(BaseLanguageAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "csharp"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_c_sharp.language())
