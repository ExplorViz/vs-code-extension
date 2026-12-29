from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class FieldDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    type: str


class FunctionDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    return_type: str = Field(default="", alias="returnType")
    metrics: dict[str, float] = Field(default_factory=dict)


class ClazzDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    type: str
    metrics: dict[str, float] = Field(default_factory=dict)
    functions: list[FunctionDto] = Field(default_factory=list)
    fields: list[FieldDto] = Field(default_factory=list)
    inner_classes: list[ClazzDto] = Field(default_factory=list, alias="innerClasses")
    superclass_fqns: list[str] = Field(default_factory=list, alias="superclassFqns")


class FileDetailedDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = ""
    language: str = ""
    package_name: str = Field(default="", alias="packageName")
    import_names: list[str] = Field(default_factory=list, alias="importNames")
    added_lines: int = Field(default=0, alias="addedLines")
    modified_lines: int = Field(default=0, alias="modifiedLines")
    deleted_lines: int = Field(default=0, alias="deletedLines")
    metrics: dict[str, float] = Field(default_factory=dict)
    classes: list[ClazzDto] = Field(default_factory=list)
    functions: list[FunctionDto] = Field(default_factory=list)
    file_url: str | None = Field(default=None, alias="fileUrl")
