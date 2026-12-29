import re

import tree_sitter_java
from models.landscape.file_detailed_data import (
    ClazzDto,
    FieldDto,
    FileDetailedDto,
    FunctionDto,
)
from tree_sitter import Language as TsLanguage
from tree_sitter import Node, Tree

from services.parsing.base_analyzer import BaseLanguageAnalyzer

_CLASS_NODE_TYPES: dict[str, str] = {
    "class_declaration": "CLASS",
    "interface_declaration": "INTERFACE",
    "enum_declaration": "ENUM",
    "record_declaration": "RECORD",
    "annotation_type_declaration": "ANNOTATION",
}


class JavaAnalyzer(BaseLanguageAnalyzer):
    @property
    def grammar_key(self) -> str:
        return "java"

    def _load_ts_language(self) -> TsLanguage:
        return TsLanguage(tree_sitter_java.language())

    def compute_file_detailed_data(
        self,
        tree: Tree,
        source_bytes: bytes,
    ) -> FileDetailedDto:
        package_nodes = self._capture_detailed_nodes(tree, "package")
        package_name = (
            self._node_text(package_nodes[0], source_bytes) if package_nodes else ""
        )

        import_names = self._extract_imports(tree, source_bytes)
        classes = [
            self._extract_type(child, source_bytes)
            for child in tree.root_node.named_children
            if child.type in _CLASS_NODE_TYPES
        ]

        return FileDetailedDto(
            package_name=package_name,
            import_names=import_names,
            classes=classes,
        )

    def _extract_imports(self, tree: Tree, source_bytes: bytes) -> list[str]:
        imports: list[str] = []
        seen: set[str] = set()
        for node in self._capture_detailed_nodes(tree, "import"):
            text = self._node_text(node, source_bytes)
            text = re.sub(r"^import\s+", "", text).rstrip(";").strip()
            if text and text not in seen:
                seen.add(text)
                imports.append(text)
        return imports

    def _extract_type(self, node: Node, source_bytes: bytes) -> ClazzDto:
        name = self._node_text(node.child_by_field_name("name"), source_bytes)
        clazz_type = _CLASS_NODE_TYPES[node.type]
        superclasses = self._extract_supertypes(node, source_bytes)
        fields: list[FieldDto] = []
        functions: list[FunctionDto] = []
        inner_classes: list[ClazzDto] = []

        if node.type == "record_declaration":
            params_node = node.child_by_field_name("parameters")
            if params_node is not None:
                for param in params_node.named_children:
                    if param.type != "formal_parameter":
                        continue
                    param_name = self._node_text(
                        param.child_by_field_name("name"), source_bytes
                    )
                    param_type = self._node_text(
                        param.child_by_field_name("type"), source_bytes
                    )
                    if param_name:
                        fields.append(FieldDto(name=param_name, type=param_type))

        body = node.child_by_field_name("body")
        if body is not None:
            self._collect_body_members(
                body, source_bytes, fields, functions, inner_classes
            )

        return ClazzDto(
            name=name,
            type=clazz_type,
            superclass_fqns=superclasses,
            fields=fields,
            functions=functions,
            inner_classes=inner_classes,
        )

    def _collect_body_members(
        self,
        body: Node,
        source_bytes: bytes,
        fields: list[FieldDto],
        functions: list[FunctionDto],
        inner_classes: list[ClazzDto],
    ) -> None:
        for member in body.named_children:
            if member.type == "enum_body_declarations":
                self._collect_body_members(
                    member, source_bytes, fields, functions, inner_classes
                )
            elif member.type in ("field_declaration", "constant_declaration"):
                field_type = self._node_text(
                    member.child_by_field_name("type"), source_bytes
                )
                for declarator in member.children_by_field_name("declarator"):
                    field_name = self._node_text(
                        declarator.child_by_field_name("name"), source_bytes
                    )
                    if field_name:
                        fields.append(FieldDto(name=field_name, type=field_type))
            elif member.type in (
                "method_declaration",
                "annotation_type_element_declaration",
            ):
                method_name = self._node_text(
                    member.child_by_field_name("name"), source_bytes
                )
                return_type = self._node_text(
                    member.child_by_field_name("type"), source_bytes
                )
                if method_name:
                    functions.append(
                        FunctionDto(name=method_name, return_type=return_type)
                    )
            elif member.type in (
                "constructor_declaration",
                "compact_constructor_declaration",
            ):
                ctor_name = self._node_text(
                    member.child_by_field_name("name"), source_bytes
                )
                if ctor_name:
                    functions.append(
                        FunctionDto(name=ctor_name, return_type="constructor")
                    )
            elif member.type in _CLASS_NODE_TYPES:
                inner_classes.append(self._extract_type(member, source_bytes))

    def _extract_supertypes(self, node: Node, source_bytes: bytes) -> list[str]:
        result: list[str] = []

        superclass_node = node.child_by_field_name("superclass")
        if superclass_node is not None:
            text = re.sub(
                r"^extends\s+", "", self._node_text(superclass_node, source_bytes)
            ).strip()
            if text:
                result.append(text)

        interfaces_node = node.child_by_field_name("interfaces")
        if interfaces_node is not None:
            result.extend(self._extract_type_list(interfaces_node, source_bytes))

        for child in node.named_children:
            if child.type == "extends_interfaces":
                result.extend(self._extract_type_list(child.source_bytes))

        return result

    def _extract_type_list(self, container: Node, source_bytes: bytes) -> list[str]:
        names: list[str] = []
        for child in container.named_children:
            if child.type == "type_list":
                for type_node in child.named_children:
                    text = self._node_text(type_node, source_bytes)
                    if text:
                        names.append(text)
        return names
