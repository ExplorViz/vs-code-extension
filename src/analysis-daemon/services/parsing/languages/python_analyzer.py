import tree_sitter_python
from tree_sitter import Language as TsLanguage

from services.parsing.base_analyzer import BaseLanguageAnalyzer


class PythonAnalyzer(BaseLanguageAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "python"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_python.language())
