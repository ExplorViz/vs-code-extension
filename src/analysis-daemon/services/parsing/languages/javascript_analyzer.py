import tree_sitter_javascript
from tree_sitter import Language as TsLanguage

from services.parsing.base_analyzer import BaseLanguageAnalyzer


class JavaScriptAnalyzer(BaseLanguageAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "javascript"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_javascript.language())
