from enum import StrEnum
from typing import Literal


class TypeOfAnalysis(StrEnum):
    """The kind of analysis a model was obtained from."""

    RUNTIME = "runtime"
    STATIC = "static"
    STATIC_AND_RUNTIME = "static+runtime"
    EDITING = "editing"


class ModelType(StrEnum):
    """Classification of the analysis subject from which a model originates."""

    UNKNOWN = "unknown"
    SERVICE = "service"
    INSTRUMENTATION_SCOPE = "instrumentation_scope"
    CODE = "code"
    DATABASE = "database"
    RPC = "rpc"
    HTTP = "http"
    MESSAGING = "messaging"


class Language(StrEnum):
    C = "C"
    CPP = "CPP"
    CSHARP = "CSHARP"
    GO = "GO"
    JAVA = "JAVA"
    JAVASCRIPT = "JAVASCRIPT"
    KOTLIN = "KOTLIN"
    PHP = "PHP"
    PYTHON = "PYTHON"
    RUST = "RUST"
    SWIFT = "SWIFT"
    TYPESCRIPT = "TYPESCRIPT"
    PLAINTEXT = "PLAINTEXT"
    LANGUAGE_UNSPECIFIED = "LANGUAGE_UNSPECIFIED"


CommitComparison = Literal["ADDED", "REMOVED", "MODIFIED", "UNCHANGED"]
EditingState = Literal["added", "removed"]
