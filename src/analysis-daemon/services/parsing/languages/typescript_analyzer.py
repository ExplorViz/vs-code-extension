import tree_sitter_typescript
from tree_sitter import Language as TsLanguage

from services.parsing.base_analyzer import BaseLanguageAnalyzer


class TypeScriptAnalyzer(BaseLanguageAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "typescript"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_typescript.language_typescript())


class TsxAnalyzer(TypeScriptAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "tsx"

    @property
    def query_dir(self) -> str:
        return "typescript"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_typescript.language_tsx())
