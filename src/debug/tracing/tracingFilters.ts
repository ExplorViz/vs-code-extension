/**
 * Class filter patterns for ExplorViz tracing.
 *
 * The supported syntax mirrors JDI's restricted class filters
 * (MethodEntryRequest.addClassFilter / addClassExclusionFilter) and the
 * validation in the java-debug fork: an exact class name such as
 * "com.example.Main", or a pattern with a single "*" at the start or at the
 * end, such as "com.example.*" or "*Service".
 */

// Characters that Java allows in identifiers (letters, digits, "_", "$", ...) plus the package dot.
const CLASS_NAME_CHARACTERS = /^[\p{L}\p{Nl}\p{Nd}\p{Mn}\p{Mc}\p{Pc}\p{Sc}.]+$/u;

/**
 * Splits user input such as "com.example.*, *Service" into single patterns.
 * Commas and whitespace both separate patterns. Duplicates are removed while
 * the original order is kept.
 */
export function parseFilterList(input: string): string[] {
  const filters = input
    .split(/[,\s]+/)
    .map((filter) => filter.trim())
    .filter((filter) => filter.length > 0);

  return [...new Set(filters)];
}

/**
 * Returns an error message for an unsupported pattern, or undefined if the
 * pattern can be passed to the debug adapter.
 */
export function validateFilterPattern(pattern: string): string | undefined {
  if (pattern === "*") {
    return `"*" alone would trace the whole JVM. Use a package pattern such as com.example.*`;
  }

  const starCount = pattern.split("*").length - 1;
  if (starCount > 1) {
    return `"${pattern}": only one * is supported.`;
  }
  if (starCount === 1 && !pattern.startsWith("*") && !pattern.endsWith("*")) {
    return `"${pattern}": * is only supported at the start or at the end, e.g. com.example.* or *Service.`;
  }

  const name = pattern.replace("*", "");
  if (!CLASS_NAME_CHARACTERS.test(name)) {
    return `"${pattern}" contains characters that are not allowed in Java class names.`;
  }

  const hasEmptySegment =
    name.includes("..") ||
    (name.startsWith(".") && !pattern.startsWith("*")) ||
    (name.endsWith(".") && !pattern.endsWith("*"));
  if (hasEmptySegment) {
    return `"${pattern}" contains an empty package name segment.`;
  }

  return undefined;
}

/**
 * Validates the complete input of a filter box. Used by the input boxes for
 * immediate feedback while the user types.
 */
export function validateFilterInput(
  input: string,
  required: boolean
): string | undefined {
  const filters = parseFilterList(input);

  if (required && filters.length === 0) {
    return "Enter at least one class or package pattern. Tracing the whole JVM is not supported.";
  }

  for (const filter of filters) {
    const error = validateFilterPattern(filter);
    if (error) {
      return error;
    }
  }

  return undefined;
}
