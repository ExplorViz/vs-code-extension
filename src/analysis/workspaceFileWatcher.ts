import * as path from 'path';
import * as vscode from 'vscode';

const IGNORED_SEGMENTS = new Set([
    '.git',
    '.hg',
    '.svn',
    'node_modules',
    '.venv',
    'venv',
    '__pycache__',
    '.pytest_cache',
    '.mypy_cache',
    '.idea',
    '.vscode',
    'dist',
    'build',
    'out',
    'target',
    '.next',
    '.gradle',
]);

export interface FileChangeBatch {
    created: string[];
    deleted: string[];
    modified: string[];
}

export class WorkspaceFileWatcher implements vscode.Disposable {
    private watcher: vscode.FileSystemWatcher | undefined;
    private pendingCreated = new Set<string>();
    private pendingDeleted = new Set<string>();
    private pendingModified = new Set<string>();
    private debounceTimer: NodeJS.Timeout | undefined;
    private maxWaitTimer: NodeJS.Timeout | undefined;

    constructor(
        private readonly onBatch: (batch: FileChangeBatch) => void,
        private readonly debounceMs = 75,
        private readonly maxWaitMs = 300
    ) { }

    public start(folder: vscode.WorkspaceFolder): void {
        this.stop();

        // ignoreCreateEvents = false, ignoreChangeEvents = false, ignoreDeleteEvents = false
        const pattern = new vscode.RelativePattern(folder, '**/*');
        const watcher = vscode.workspace.createFileSystemWatcher(pattern, false, false, false);

        watcher.onDidCreate((uri) => this.recordEvent(folder, uri, 'created'));
        watcher.onDidChange((uri) => this.recordEvent(folder, uri, 'modified'));
        watcher.onDidDelete((uri) => this.recordEvent(folder, uri, 'deleted'));

        this.watcher = watcher;
    }

    public stop(): void {
        if (this.debounceTimer) {
            clearTimeout(this.debounceTimer);
            this.debounceTimer = undefined;
        }
        if (this.maxWaitTimer) {
            clearTimeout(this.maxWaitTimer);
            this.maxWaitTimer = undefined;
        }
        this.pendingCreated.clear();
        this.pendingDeleted.clear();
        this.pendingModified.clear();
        this.watcher?.dispose();
        this.watcher = undefined;
    }

    public dispose(): void {
        this.stop();
    }

    private recordEvent(
        folder: vscode.WorkspaceFolder,
        uri: vscode.Uri,
        kind: 'created' | 'deleted' | 'modified'
    ): void {
        const relPath = path.relative(folder.uri.fsPath, uri.fsPath);
        if (!relPath || relPath.startsWith('..')) {
            return;
        }

        const segments = relPath.split(path.sep);
        if (segments.some((seg) => IGNORED_SEGMENTS.has(seg))) {
            return;
        }

        const normalized = segments.join('/');
        if (kind === 'created') {
            this.pendingDeleted.delete(normalized);
            this.pendingModified.delete(normalized);
            this.pendingCreated.add(normalized);
        } else if (kind === 'deleted') {
            this.pendingCreated.delete(normalized);
            this.pendingModified.delete(normalized);
            this.pendingDeleted.add(normalized);
        } else {
            if (!this.pendingCreated.has(normalized)) {
                this.pendingDeleted.delete(normalized);
                this.pendingModified.add(normalized);
            }
        }

        if (this.debounceTimer) {
            clearTimeout(this.debounceTimer);
        }
        this.debounceTimer = setTimeout(() => this.flush(), this.debounceMs);

        if (!this.maxWaitTimer) {
            this.maxWaitTimer = setTimeout(() => this.flush(), this.maxWaitMs);
        }
    }

    private flush(): void {
        if (this.debounceTimer) {
            clearTimeout(this.debounceTimer);
            this.debounceTimer = undefined;
        }
        if (this.maxWaitTimer) {
            clearTimeout(this.maxWaitTimer);
            this.maxWaitTimer = undefined;
        }

        if (
            this.pendingCreated.size === 0 &&
            this.pendingDeleted.size === 0 &&
            this.pendingModified.size === 0
        ) {
            return;
        }

        const batch: FileChangeBatch = {
            created: Array.from(this.pendingCreated),
            deleted: Array.from(this.pendingDeleted),
            modified: Array.from(this.pendingModified),
        };
        this.pendingCreated.clear();
        this.pendingDeleted.clear();
        this.pendingModified.clear();

        this.onBatch(batch);
    }
}