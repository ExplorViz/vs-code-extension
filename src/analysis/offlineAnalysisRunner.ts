import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';
import { execFile } from 'child_process';
import { promisify } from 'util';
import { FullAnalysisConfig } from '../models/fullAnalysisConfig';

const execFileAsync = promisify(execFile);

const OFFLINE_JAR_DIR = ['resources', 'code-analyzer'];
const OFFLINE_JAR_FILENAME = 'code-analyzer.jar';

export class OfflineAnalysisRunner {
    constructor(
        private readonly context: vscode.ExtensionContext,
        private readonly fallbackWorkspacePathProvider: () => string | undefined
    ) { }

    public resolveOfflineJarPath(): string {
        const isDevMode = this.context.extensionMode === vscode.ExtensionMode.Development;
        const candidatePath = path.join(
            this.context.extensionPath,
            ...OFFLINE_JAR_DIR,
            OFFLINE_JAR_FILENAME
        );

        if (isDevMode && !fs.existsSync(candidatePath)) {
            throw new Error(
                `Code Analyzer JAR not found in dev mode at: ${candidatePath}. ` +
                `Build the JAR and place it in ${path.join(...OFFLINE_JAR_DIR)} ` +
                'before running full analysis in offline mode.'
            );
        }

        if (!fs.existsSync(candidatePath)) {
            throw new Error(`Code Analyzer JAR not found at : ${candidatePath}`);
        }

        return candidatePath;
    }

    public async run(config: FullAnalysisConfig, exportTargetPath: string): Promise<void> {
        const jarPath = this.resolveOfflineJarPath();

        const resolvedExportTargetPath =
            exportTargetPath.trim() ||
            this.fallbackWorkspacePathProvider() ||
            '/tmp/explorviz-json-export';

        await fs.promises.mkdir(resolvedExportTargetPath, { recursive: true });

        const samplingPeriod =
            config.filters.commitSamplingPeriod && config.filters.commitSamplingPeriod !== 'disabled'
                ? config.filters.commitSamplingPeriod
                : '';

        const args: string[] = [
            '-Dexplorviz.gitanalysis.run-mode=non-interactive',
            `-Dexplorviz.gitanalysis.local.storage-path=${config.repository.repoPath}`,
            '-Dexplorviz.gitanalysis.remote.storage-path=/tmp/explorviz-repo-cache',
            `-Dexplorviz.gitanalysis.branch=${config.repository.branch}`,
            '-Dexplorviz.gitanalysis.fetch-remote-data=false',
            '-Dexplorviz.gitanalysis.send-to-remote=false',
            `-Dexplorviz.gitanalysis.include-in-analysis-expressions=${config.filters.inclusionSearchExpressions}`,
            `-Dexplorviz.gitanalysis.exclude-from-analysis-expressions=${config.filters.exclusionSearchExpression}`,
            `-Dexplorviz.gitanalysis.start-commit-sha1=${config.repository.startCommit}`,
            `-Dexplorviz.gitanalysis.end-commit-sha1=${config.repository.endCommit}`,
            `-Dexplorviz.gitanalysis.commit-analysis-limit=${config.repository.commitCount ?? ''}`,
            `-Dexplorviz.gitanalysis.commit-sampling-interval=${config.filters.commitSamplingInterval ?? ''}`,
            `-Dexplorviz.gitanalysis.commit-sampling-period=${samplingPeriod}`,
            `-Dexplorviz.gitanalysis.first-parent-commits-only=${String(config.repository.firstParentCommitsOnly)}`,
            `-Dexplorviz.gitanalysis.skip-commits-without-relevant-file-changes=${String(config.repository.skipCommitsWithoutRelevantChanges)}`,
            `-Dexplorviz.gitanalysis.include-data-structures=${String(config.analysisConfiguration.includeDataStructures)}`,
            `-Dexplorviz.gitanalysis.export-target-path=${resolvedExportTargetPath}`,
            '-jar',
            jarPath,
        ];

        const { stdout, stderr } = await execFileAsync('java', args, {
            cwd: path.dirname(jarPath),
            maxBuffer: 10 * 1024 * 1024,
        });

        if (stdout) {
            console.log('[ExplorViz Code Analyzer]', stdout);
        }
        if (stderr) {
            console.warn('[ExplorViz Code Analyzer stderr]', stderr);
        }
    }
}