import { execFileSync, execSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const EXT_ROOT = path.resolve(__dirname, '..');

const JAR_REPO_URL =
    process.env.JAR_REPO_URL ?? 'gitlab@git.se.informatik.uni-kiel.de:ExplorViz/code/code-analyzer.git';
const JAR_REPO_REF = process.env.JAR_REPO_REF ?? 'extension-analysis'; // TODO: Later update to main
const WORK_DIR =
    process.env.WORK_DIR ?? path.join(EXT_ROOT, '.build-cache', 'code-analyzer-src');

const BUILD_CMD = [
    './gradlew build',
    '-Dquarkus.package.jar.type=uber-jar',
    '-x test',
    '-x checkstyleMain',
    '-x checkstyleTest',
    '-x spotlessJavaCheck',
].join(' ');

const BUILD_OUTPUT_DIR = process.env.BUILD_OUTPUT_DIR ?? 'build';

const JAR_PATTERN = new RegExp(process.env.JAR_PATTERN ?? '(runner)?\\.jar$');

const TARGET_DIR =
    process.env.TARGET_DIR ?? path.join(EXT_ROOT, 'resources', 'code-analyzer');

const rawOutputName = process.env.OUTPUT_JAR_NAME ?? 'code-analyzer.jar';
const OUTPUT_JAR_NAME = rawOutputName.endsWith('.jar') ? rawOutputName : `${rawOutputName}.jar`;

const MOVE_JAR = process.env.MOVE_JAR === 'true';

function runGit(args, cwd = EXT_ROOT) {
    execFileSync('git', args, { cwd, stdio: 'inherit' });
}

function collectFilesRecursive(dir) {
    const results = [];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const fullPath = path.join(dir, entry.name);
        if (entry.isDirectory()) {
            results.push(...collectFilesRecursive(fullPath));
        } else if (entry.isFile()) {
            results.push({ name: entry.name, fullPath });
        }
    }
    return results;
}

function findBuiltJar(searchRoot, pattern) {
    if (!fs.existsSync(searchRoot)) {
        throw new Error(`Build output directory not found: ${searchRoot}`);
    }

    const candidates = collectFilesRecursive(searchRoot)
        .filter(({ name }) => {
            if (!pattern.test(name)) {
                return false;
            }
            if (name.endsWith('-plain.jar') || name.endsWith('.jar.original')) {
                return false;
            }
            return true;
        })
        .map(({ name, fullPath }) => ({
            name,
            fullPath,
            mtimeMs: fs.statSync(fullPath).mtimeMs,
        }))
        .sort((a, b) => b.mtimeMs - a.mtimeMs);

    if (candidates.length === 0) {
        throw new Error(`No built JAR matching ${pattern} found under ${searchRoot}`);
    }

    if (candidates.length > 1) {
        console.warn(
            `Multiple matching JARs found under ${searchRoot}; selecting newest (${candidates[0].name}):`
        );
        for (const c of candidates) {
            console.warn(`  - ${c.name}`);
        }
    }

    return candidates[0].fullPath;
}

fs.mkdirSync(path.dirname(WORK_DIR), { recursive: true });
fs.mkdirSync(TARGET_DIR, { recursive: true });

if (fs.existsSync(path.join(WORK_DIR, '.git'))) {
    console.log(`==> Updating existing repository in ${WORK_DIR}...`);
    runGit(['fetch', '--all', '--tags', '--prune'], WORK_DIR);
    runGit(['checkout', JAR_REPO_REF], WORK_DIR);
    try {
        runGit(['pull', '--ff-only', 'origin', JAR_REPO_REF], WORK_DIR);
    } catch {
        // Ref may be tag or commit SHA
    }
} else {
    console.log(`==> Cloning ${JAR_REPO_URL} (${JAR_REPO_REF}) into ${WORK_DIR}...`);
    fs.rmSync(WORK_DIR, { recursive: true, force: true });
    runGit(['clone', '--branch', JAR_REPO_REF, '--single-branch', JAR_REPO_URL, WORK_DIR]);
}

const gradleExecutable = process.platform === 'win32' ? 'gradlew.bat' : './gradlew';
const finalBuildCmd = BUILD_CMD.replace('./gradlew', gradleExecutable);

console.log(`==> Building uber-JAR: ${finalBuildCmd}`);
execSync(finalBuildCmd, { cwd: WORK_DIR, stdio: 'inherit' });

const builtJarPath = findBuiltJar(path.join(WORK_DIR, BUILD_OUTPUT_DIR), JAR_PATTERN);
const destinationPath = path.join(TARGET_DIR, OUTPUT_JAR_NAME);

fs.copyFileSync(builtJarPath, destinationPath);
if (MOVE_JAR) {
    fs.rmSync(builtJarPath, { force: true });
    console.log(`==> Moved JAR: ${builtJarPath} -> ${destinationPath}`);
} else {
    console.log(`==> Placed JAR: ${destinationPath}`);
}