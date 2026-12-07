import * as path from 'path';
import * as vscode from 'vscode';
import { execFile } from 'child_process';
import { promisify } from 'util';

const execFileAsync = promisify(execFile);

export const DEFAULT_BRANCH_OPTION = 'use current branch';

export interface GitRepoInfo {
    repoPath: string;
    isGitRepo: boolean;
    branches: string[];
}

export class GitRepositoryService {
    public getWorkspaceCandidatePath(): string | undefined {
        const folders = vscode.workspace.workspaceFolders;
        if (!folders || folders.length === 0) {
            return undefined;
        }
        return folders[0].uri.fsPath;
    }

    public async loadGitRepositoryInfo(
        cwd: string = this.getWorkspaceCandidatePath() ?? ''
    ): Promise<GitRepoInfo> {
        if (!cwd) {
            return { repoPath: '', isGitRepo: false, branches: [] };
        }

        try {
            const { stdout: topLevelOut } = await execFileAsync(
                'git',
                ['rev-parse', '--show-toplevel'],
                { cwd }
            );
            const repoPath = topLevelOut.trim();

            const isExactWorkspaceRepo = path.resolve(repoPath) === path.resolve(cwd);
            if (!isExactWorkspaceRepo) {
                return { repoPath: repoPath, isGitRepo: false, branches: [] };
            }

            const { stdout: branchOut } = await execFileAsync(
                'git',
                ['for-each-ref', '--format=%(refname:short)', 'refs/heads'],
                { cwd: repoPath }
            );

            const branches = branchOut
                .split(/\r?\n/)
                .map((b) => b.trim())
                .filter((b) => b.length > 0);

            return { repoPath: repoPath, isGitRepo: true, branches };
        } catch {
            return { repoPath: cwd, isGitRepo: false, branches: [] };
        }
    }

    public async resolveCurrentBranch(repoPath: string): Promise<string> {
        if (!repoPath) {
            return '';
        }

        try {
            const { stdout } = await execFileAsync(
                'git',
                ['branch', '--show-current'],
                { cwd: repoPath }
            );
            const branchName = stdout.trim();

            if (!branchName || branchName === 'HEAD') {
                return '';
            }

            return branchName;
        } catch {
            return '';
        }
    }
}