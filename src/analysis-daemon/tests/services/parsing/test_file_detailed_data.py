from services.parsing.languages.java_analyzer import JavaAnalyzer


def test_java_file_detailed_data() -> None:
    analyzer = JavaAnalyzer()
    source = (
        b"package com.example.demo;\n"
        b"\n"
        b"import java.util.List;\n"
        b"import java.io.*;\n"
        b"import static java.util.Collections.emptyList;\n"
        b"\n"
        b"public class Service extends BaseService implements Runnable {\n"
        b"    private String name, label;\n"
        b"    public Service(String name) { this.name = name; }\n"
        b"    public List<String> getItems() { return emptyList(); }\n"
        b"\n"
        b"    record Pair(int x, int y) {}\n"
        b"}\n"
    )
    dto = analyzer.compute_file_detailed_data(analyzer.parse(source), source)

    assert dto.package_name == "com.example.demo"
    assert dto.import_names == [
        "java.util.List",
        "java.io.*",
        "static java.util.Collections.emptyList",
    ]
    assert dto.functions == []
    assert len(dto.classes) == 1

    cls = dto.classes[0]
    assert cls.name == "Service"
    assert cls.type == "CLASS"
    assert cls.superclass_fqns == ["BaseService", "Runnable"]
    assert [(f.name, f.type) for f in cls.fields] == [
        ("name", "String"),
        ("label", "String"),
    ]
    assert [(m.name, m.return_type) for m in cls.functions] == [
        ("Service", "constructor"),
        ("getItems", "List<String>"),
    ]
    assert len(cls.inner_classes) == 1
    assert cls.inner_classes[0].name == "Pair"
    assert cls.inner_classes[0].type == "RECORD"
    assert [(f.name, f.type) for f in cls.inner_classes[0].fields] == [
        ("x", "int"),
        ("y", "int"),
    ]
