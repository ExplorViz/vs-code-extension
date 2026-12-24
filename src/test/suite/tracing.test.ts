import * as assert from "assert";
import {
  computeBasePackageFilters,
  isTestSourcePath,
  parsePackageDeclaration,
  sourceFileOfClass,
} from "../../debug/tracing/basePackages";
import { describeRecordingStopReason } from "../../debug/tracing/recordingStopReason";
import {
  findPackageNameWarning,
  parseFilterList,
  validateFilterInput,
  validateFilterPattern,
} from "../../debug/tracing/tracingFilters";

suite("Tracing filters", () => {
  test("parses comma and space separated lists without duplicates", () => {
    assert.deepStrictEqual(parseFilterList(" shop.*, *Service  shop.*,,"), ["shop.*", "*Service"]);
    assert.deepStrictEqual(parseFilterList("   "), []);
  });

  test("accepts supported patterns", () => {
    for (const pattern of ["com.example.*", "*Service", "*.Main", "Main", "com.example.Main", "a.b$C"]) {
      assert.strictEqual(validateFilterPattern(pattern), undefined, pattern);
    }
  });

  test("rejects unsupported patterns", () => {
    for (const pattern of ["*", "com.*.Service", "*a*", "com..example.*", ".Main", "Main.", "com-example.*"]) {
      assert.notStrictEqual(validateFilterPattern(pattern), undefined, pattern);
    }
  });

  test("requires at least one include filter", () => {
    assert.notStrictEqual(validateFilterInput("", true), undefined);
    assert.strictEqual(validateFilterInput("", false), undefined);
    assert.strictEqual(validateFilterInput("shop.*", true), undefined);
  });

  test("warns when a package name is used without .*", () => {
    const packages = new Set(["shop", "com.example.service"]);
    assert.match(findPackageNameWarning("shop", packages) ?? "", /use shop\.\*/);
    assert.notStrictEqual(findPackageNameWarning("Shop.*, com.example.service", packages), undefined);
    // Unknown, but looks like a package: the last segment starts with a lowercase letter.
    assert.notStrictEqual(findPackageNameWarning("org.library.util", new Set()), undefined);
  });

  test("does not warn for patterns and class names", () => {
    const packages = new Set(["shop"]);
    for (const input of ["shop.*", "shop.Shop", "*Service", "Main", "shop.Outer$Inner", "*", ""]) {
      assert.strictEqual(findPackageNameWarning(input, packages), undefined, input);
    }
  });
});

suite("Base package detection", () => {
  test("groups packages by first segment (example from the design)", () => {
    assert.deepStrictEqual(
      computeBasePackageFilters([
        "com.example.service",
        "com.example.repository",
        "com2.example.model",
        "com2.example.util",
      ]),
      ["com.example.*", "com2.example.*"]
    );
  });

  test("uses the most specific common prefix", () => {
    assert.deepStrictEqual(
      computeBasePackageFilters([
        "org.springframework.samples.petclinic.owner",
        "org.springframework.samples.petclinic.vet",
        "org.springframework.samples.petclinic",
      ]),
      ["org.springframework.samples.petclinic.*"]
    );
    assert.deepStrictEqual(computeBasePackageFilters(["shop"]), ["shop.*"]);
    assert.deepStrictEqual(computeBasePackageFilters([]), []);
  });

  test("reads package declarations after comments and annotations", () => {
    assert.strictEqual(parsePackageDeclaration("package shop;\n\npublic class Shop {}"), "shop");
    assert.strictEqual(
      parsePackageDeclaration("﻿/* License */\n// note\npackage com . example ;"),
      "com.example"
    );
    assert.strictEqual(
      parsePackageDeclaration('@Deprecated\n@Foo(value = "x")\npackage com.example.api;'),
      "com.example.api"
    );
  });

  test("returns undefined for the unnamed package", () => {
    assert.strictEqual(parsePackageDeclaration("import java.util.*;\npublic class Tracer {}"), undefined);
    assert.strictEqual(parsePackageDeclaration('class A { String s = "package x;"; }'), undefined);
  });

  test("recognizes test source folders", () => {
    assert.strictEqual(isTestSourcePath("petclinic/src/test/java"), true);
    assert.strictEqual(isTestSourcePath("src/integrationTest/java"), true);
    assert.strictEqual(isTestSourcePath("test"), true);
    assert.strictEqual(isTestSourcePath("src/main/java"), false);
    assert.strictEqual(isTestSourcePath("src/main/java/com/example/test/Helper.java"), false);
  });

  test("maps a class name to its source file", () => {
    assert.strictEqual(sourceFileOfClass("shop.Shop"), "shop/Shop.java");
    assert.strictEqual(sourceFileOfClass("com.example.Outer$Inner"), "com/example/Outer.java");
  });
});

suite("Recording stop reasons", () => {
  test("explains why the debug adapter stopped the recording", () => {
    const reasons = [
      "debugger_evaluation",
      "restart_frame",
      "hot_code_replace",
      "unsafe_resume",
      "event_subscription_failed",
    ];
    for (const reason of reasons) {
      assert.match(describeRecordingStopReason(reason) ?? "", /^ExplorViz stopped the recording because /, reason);
    }
  });

  test("shows no message if the recording started or was stopped by the user", () => {
    for (const reason of [undefined, null, "recording_stopped", "vm_terminated", "vm_disconnected", 5]) {
      assert.strictEqual(describeRecordingStopReason(reason), undefined);
    }
  });
});
