// TODO: write tests to validate this function
/**
 * Pure helpers for finding the base packages of a Java project.
 * They do not use the VS Code API, so they can be tested without VS Code.
 */

/**
 * Reads the package name from the beginning of a Java source file.
 * Returns undefined for files in the unnamed (default) package.
 */
export function parsePackageDeclaration(source: string): string | undefined {
  let index = skipWhitespaceAndComments(source, 0);

  // Package annotations, which can only appear in package-info.java.
  const annotation = /@[\p{L}_$][\p{L}\p{N}_$.]*\s*(\([^)]*\))?/uy;
  for (;;) {
    annotation.lastIndex = index;
    if (!annotation.exec(source)) {
      break;
    }
    index = skipWhitespaceAndComments(source, annotation.lastIndex);
  }

  const packageDeclaration =
    /package\s+([\p{L}_$][\p{L}\p{N}_$]*(?:\s*\.\s*[\p{L}_$][\p{L}\p{N}_$]*)*)\s*;/uy;
  packageDeclaration.lastIndex = index;
  const match = packageDeclaration.exec(source);

  return match ? match[1].replace(/\s+/g, "") : undefined;
}

function skipWhitespaceAndComments(source: string, start: number): number {
  let index = start;

  for (;;) {
    while (index < source.length && /\s/.test(source[index])) {
      index++;
    }

    if (source.startsWith("//", index)) {
      const end = source.indexOf("\n", index);
      index = end < 0 ? source.length : end + 1;
    } else if (source.startsWith("/*", index)) {
      const end = source.indexOf("*/", index + 2);
      index = end < 0 ? source.length : end + 2;
    } else {
      return index;
    }
  }
}

/**
 * Computes the default include filters from the package names of a project.
 *
 * The packages are grouped by their first segment (e.g. "com", "com2", "org").
 * For each group, the longest common prefix of complete segments becomes one
 * filter. Example:
 *
 *   com.example.service, com.example.repository, com2.example.model
 *   -> ["com.example.*", "com2.example.*"]
 */
export function computeBasePackageFilters(packageNames: Iterable<string>): string[] {
  const prefixByFirstSegment = new Map<string, string[]>();

  for (const packageName of packageNames) {
    const segments = packageName.split(".").filter((segment) => segment.length > 0);
    if (segments.length === 0) {
      continue;
    }

    const currentPrefix = prefixByFirstSegment.get(segments[0]);
    prefixByFirstSegment.set(
      segments[0],
      currentPrefix ? commonSegmentPrefix(currentPrefix, segments) : segments
    );
  }

  return [...prefixByFirstSegment.values()]
    .map((prefix) => `${prefix.join(".")}.*`)
    .sort();
}

function commonSegmentPrefix(a: string[], b: string[]): string[] {
  let length = 0;
  while (length < a.length && length < b.length && a[length] === b[length]) {
    length++;
  }
  return a.slice(0, length);
}

/**
 * Detects test source folders by the usual Maven/Gradle and Eclipse layouts,
 * e.g. "src/test/java", "src/integrationTest/java" or a "test" source folder.
 * The path should be relative to the workspace folder.
 */
export function isTestSourcePath(relativePath: string): boolean {
  const normalized = `/${relativePath.replace(/\\/g, "/")}/`;

  return (
    /\/src\/(test|tests|it|[a-z]+Test)\//.test(normalized) ||
    /\/(test|tests)\/$/.test(normalized)
  );
}

/**
 * Converts a JDI class name such as "com.example.Outer$Inner" into the
 * relative path of its source file, e.g. "com/example/Outer.java".
 */
export function sourceFileOfClass(className: string): string {
  const topLevelClass = className.split("$")[0];
  return `${topLevelClass.replace(/\./g, "/")}.java`;
}
