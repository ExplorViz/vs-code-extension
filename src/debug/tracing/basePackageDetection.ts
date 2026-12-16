import * as vscode from "vscode";
import {
  computeBasePackageFilters,
  isTestSourcePath,
  parsePackageDeclaration,
  sourceFileOfClass,
} from "./basePackages";

export interface LaunchTarget {
  projectName?: string;
  mainClass?: string;
}

export interface BasePackageDetectionResult {
  /** Suggested include filters, e.g. ["com.example.*", "com2.example.*"]. */
  filters: string[];
  /** True if some application classes are in the unnamed (default) package. */
  hasUnnamedPackageClasses: boolean;
  /** All package names found in the application sources, e.g. ["shop"]. */
  packageNames: string[];
}

/** One entry of the Java extension's "java.project.listSourcePaths" result. */
interface JavaSourcePath {
  path: string;
  displayPath: string;
  projectName: string;
  projectType: string;
}

interface ListSourcePathsResult {
  status: boolean;
  message?: string;
  data?: JavaSourcePath[];
}

const EXCLUDED_FOLDERS =
  "**/{node_modules,target,build,out,dist,bin,.gradle,.metadata,.git}/**";
const MAX_FILES_PER_SOURCE_ROOT = 20000;
const READ_BATCH_SIZE = 50;
// The package declaration is at the top of a file, so the beginning is enough.
const MAX_BYTES_TO_READ = 64 * 1024;

/**
 * Suggests default include filters for the Java project that is launched.
 *
 * It reads the package declarations of the application's source files (not
 * the test sources, unless the main class is a test class) and groups them
 * by their first segment (see computeBasePackageFilters).
 */
export async function detectBasePackageFilters(
  folder: vscode.WorkspaceFolder | undefined,
  target: LaunchTarget
): Promise<BasePackageDetectionResult> {
  const sourceRoots = await findApplicationSourceRoots(folder, target);
  const packageNames = new Set<string>();
  let hasUnnamedPackageClasses = false;

  for (const root of sourceRoots) {
    const files = await vscode.workspace.findFiles(
      new vscode.RelativePattern(root.uri, "**/*.java"),
      EXCLUDED_FOLDERS,
      MAX_FILES_PER_SOURCE_ROOT
    );
    const applicationFiles = root.skipTestFiles
      ? files.filter((file) => !isTestSourcePath(vscode.workspace.asRelativePath(file, false)))
      : files;

    for (let i = 0; i < applicationFiles.length; i += READ_BATCH_SIZE) {
      const batch = applicationFiles.slice(i, i + READ_BATCH_SIZE);
      const packages = await Promise.all(batch.map(readPackageName));

      for (const packageName of packages) {
        if (packageName === null) {
          continue; // The file could not be read.
        }
        if (packageName === undefined) {
          hasUnnamedPackageClasses = true;
        } else {
          packageNames.add(packageName);
        }
      }
    }
  }

  return {
    filters: computeBasePackageFilters(packageNames),
    hasUnnamedPackageClasses,
    packageNames: [...packageNames].sort(),
  };
}

interface SourceRoot {
  uri: vscode.Uri;
  /** Only needed when the Java extension gave us no source folders. */
  skipTestFiles: boolean;
}

// TODO: write tests to validate this function
async function findApplicationSourceRoots(
  folder: vscode.WorkspaceFolder | undefined,
  target: LaunchTarget
): Promise<SourceRoot[]> {
  const sourcePaths = await listJavaSourcePaths();

  if (sourcePaths.length === 0) {
    // The Java extension is not ready or not installed: scan the workspace
    // folder and skip files in conventional test folders.
    const folders = folder ? [folder] : vscode.workspace.workspaceFolders ?? [];
    // TODO: Is there a reason why target is not used here to filter folders?
    return folders.map((f) => ({ uri: f.uri, skipTestFiles: true }));
  }

  // Only the launched project, not unrelated projects of the workspace.
  let candidates = sourcePaths;
  if (target.projectName) {
    const sameProject = candidates.filter((s) => s.projectName === target.projectName);
    if (sameProject.length > 0) {
      candidates = sameProject;
    }
  } else if (folder) {
    const inFolder = candidates.filter((s) => isInside(s.path, folder.uri.fsPath));
    if (inFolder.length > 0) {
      candidates = inFolder;
    }
  }

  // Test sources are skipped, unless the launched main class is in one of them.
  const mainClassRoot = target.mainClass
    ? await findSourcePathOfClass(candidates, target.mainClass)
    : undefined;

  return candidates
    .filter((s) => s === mainClassRoot || !isTestSourcePath(relativeToWorkspace(s.path)))
    .map((s) => ({ uri: vscode.Uri.file(s.path), skipTestFiles: false }));
}

async function listJavaSourcePaths(): Promise<JavaSourcePath[]> {
  try {
    const result = await vscode.commands.executeCommand<ListSourcePathsResult>(
      "java.execute.workspaceCommand",
      "java.project.listSourcePaths"
    );
    return result?.status && Array.isArray(result.data) ? result.data : [];
  } catch {
    return [];
  }
}

async function findSourcePathOfClass(
  sourcePaths: JavaSourcePath[],
  className: string
): Promise<JavaSourcePath | undefined> {
  const relativeFile = sourceFileOfClass(className);

  for (const sourcePath of sourcePaths) {
    try {
      await vscode.workspace.fs.stat(vscode.Uri.joinPath(vscode.Uri.file(sourcePath.path), relativeFile));
      return sourcePath;
    } catch {
      // Not in this source folder.
    }
  }

  return undefined;
}

/**
 * Returns the package name, undefined for the unnamed package, or null if the
 * file could not be read.
 */
async function readPackageName(file: vscode.Uri): Promise<string | undefined | null> {
  try {
    const bytes = await vscode.workspace.fs.readFile(file);
    const source = Buffer.from(bytes.buffer, bytes.byteOffset, bytes.byteLength).toString(
      "utf8",
      0,
      Math.min(bytes.byteLength, MAX_BYTES_TO_READ)
    );
    return parsePackageDeclaration(source);
  } catch {
    return null;
  }
}

function relativeToWorkspace(fsPath: string): string {
  return vscode.workspace.asRelativePath(vscode.Uri.file(fsPath), false);
}

function isInside(childPath: string, parentPath: string): boolean {
  const child = childPath.replace(/\\/g, "/");
  const parent = parentPath.replace(/\\/g, "/").replace(/\/$/, "");
  return child === parent || child.startsWith(`${parent}/`);
}
