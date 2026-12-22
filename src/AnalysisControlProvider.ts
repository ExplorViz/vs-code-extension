import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';
import { AnalysisPreferenceStore } from './state/analysisPreferencesStore';
import { DaemonClient } from './socket/daemonClient';
import { DEFAULT_BRANCH_OPTION, GitRepositoryService } from './git/gitRepositoryService';
import { FullAnalysisConfig } from './models/fullAnalysisConfig';
import {
    affectsDaemonServiceUrls,
    AnalysisStatusBanner,
    AutoOpenVisualizationSettings,
    ConnectivityMode,
    VisualizationOpenTarget,
} from './models/types';
import {
    EXT_TO_WV_MSG_TYPES,
    ExtensionToWebviewMessage,
    WV_TO_EXT_MSG_TYPES,
    WebviewToExtensionMessage,
} from './models/webviewMessages';
import { OfflineAnalysisRunner } from './analysis/offlineAnalysisRunner';
import { VisualizationLauncher } from './analysis/visualizationLauncher';
import { FileChangeBatch, WorkspaceFileWatcher } from './analysis/workspaceFileWatcher';

export class AnalysisControlProvider implements vscode.WebviewViewProvider {
    public static readonly viewType = 'explorviz.analysisControlView';

    private readonly statusBarItem: vscode.StatusBarItem;
    private readonly preferences: AnalysisPreferenceStore;
    private readonly gitService: GitRepositoryService;
    private readonly launcher: VisualizationLauncher;
    private readonly offlineRunner: OfflineAnalysisRunner;
    private readonly daemonClient: DaemonClient;

    private readonly lightweightStatusBarItem: vscode.StatusBarItem;
    private isLightweightRunning = false;
    private lightweightOpenTarget: VisualizationOpenTarget | undefined;
    private readonly workspaceFileWatcher: WorkspaceFileWatcher;
    private activeLightweightWorkspaceUri: string | undefined;

    private currentView: vscode.WebviewView | undefined;
    private isAnalysisRunning = false;
    private connectivityMode: ConnectivityMode;

    constructor(private readonly context: vscode.ExtensionContext) {
        this.preferences = new AnalysisPreferenceStore(context);
        this.gitService = new GitRepositoryService();
        this.launcher = new VisualizationLauncher();
        this.offlineRunner = new OfflineAnalysisRunner(context, () =>
            this.gitService.getWorkspaceCandidatePath()
        );
        this.connectivityMode = this.preferences.getConnectivityMode();

        this.daemonClient = new DaemonClient(context, {
            onAnalysisAccepted: () => {
                this.setAnalysisRunning(true);
                this.currentView?.webview.postMessage({ type: 'clearAnalysisBanner' });
            },
            onAnalysisFinished: (banner) => {
                void this.handleDaemonAnalysisFinished(banner);
            },
            onConnectionClosed: () => {
                this.setAnalysisRunning(false);
            },
            onLightweightSessionEnded: () => {
                this.setLightweightRunning(false);
            },
        });
        context.subscriptions.push(this.daemonClient);

        this.workspaceFileWatcher = new WorkspaceFileWatcher((batch: FileChangeBatch) => {
            if (!this.isLightweightRunning || !this.activeLightweightWorkspaceUri) {
                return;
            }
            this.daemonClient.sendLightweightFsEvents(this.activeLightweightWorkspaceUri, batch);
        });
        context.subscriptions.push(this.workspaceFileWatcher);

        this.statusBarItem = vscode.window.createStatusBarItem(
            vscode.StatusBarAlignment.Right,
            100
        );
        this.statusBarItem.text = '$(sync~spin) ExplorViz: Analysis running...';
        this.statusBarItem.tooltip = 'A full analysis is currently running in the background';
        context.subscriptions.push(this.statusBarItem);

        this.lightweightStatusBarItem = vscode.window.createStatusBarItem(
            vscode.StatusBarAlignment.Right,
            99
        );
        this.lightweightStatusBarItem.text = '$(radio-tower) ExplorViz: Lightweight analysis active';
        this.lightweightStatusBarItem.tooltip = 'Lightweight analysis session is currently active';
        context.subscriptions.push(this.lightweightStatusBarItem);
    }

    public resolveWebviewView(
        webviewView: vscode.WebviewView,
        _context: vscode.WebviewViewResolveContext,
        _token: vscode.CancellationToken
    ) {
        this.currentView = webviewView;

        const visibilitySub = webviewView.onDidChangeVisibility(() => {
            if (webviewView.visible) {
                void this.postGitRepositoryInfo(webviewView.webview);
                this.postToWebview(
                    {
                        type: EXT_TO_WV_MSG_TYPES.ANALYSIS_STATE_CHANGED,
                        isRunning: this.isAnalysisRunning,
                    },
                    webviewView.webview
                );
                this.postToWebview(
                    {
                        type: EXT_TO_WV_MSG_TYPES.AUTO_OPEN_SETTINGS_CHANGED,
                        settings: this.preferences.getAutoOpenSettings(),
                    },
                    webviewView.webview
                );
                this.postToWebview(
                    {
                        type: EXT_TO_WV_MSG_TYPES.LIGHTWEIGHT_STATE_CHANGED,
                        isRunning: this.isLightweightRunning,
                    },
                    webviewView.webview
                );
            }
        });

        const workspaceSub = vscode.workspace.onDidChangeWorkspaceFolders(() => {
            void this.postGitRepositoryInfo();
        });

        const configSub = vscode.workspace.onDidChangeConfiguration((event) => {
            if (affectsDaemonServiceUrls(event)) {
                void this.daemonClient.syncServiceUrls();
            }
        });

        this.postToWebview(
            {
                type: EXT_TO_WV_MSG_TYPES.EXPORT_TARGET_PATH_CHANGED,
                exportTargetPath: this.preferences.getExportTargetPath(),
            },
            webviewView.webview
        );

        webviewView.onDidDispose(() => {
            configSub.dispose();
            visibilitySub.dispose();
            workspaceSub.dispose();
            if (this.currentView === webviewView) {
                this.currentView = undefined;
            }
        });

        webviewView.webview.options = {
            enableScripts: true,
            localResourceRoots: [
                vscode.Uri.file(path.join(this.context.extensionPath, 'out', 'analysis-webview')),
            ],
        };

        webviewView.webview.html = this._getHtmlForWebview();

        const port = this.daemonClient.getPort();
        if (port) {
            void this.daemonClient.syncServiceUrls(port);
            this.daemonClient.connectWebSocket(port);
        }

        webviewView.webview.onDidReceiveMessage(async (data) => {
            await this.handleWebviewMessage(webviewView.webview, data);
        });
    }

    private postToWebview(
        message: ExtensionToWebviewMessage,
        targetWebview?: vscode.Webview
    ): void {
        const webview = targetWebview ?? this.currentView?.webview;
        if (!webview) {
            return;
        }
        void webview.postMessage(message);
    }

    private async handleWebviewMessage(
        webview: vscode.Webview,
        rawMessage: unknown
    ): Promise<void> {
        if (!rawMessage || typeof rawMessage !== 'object') {
            return;
        }

        const message = rawMessage as Partial<WebviewToExtensionMessage>;
        if (typeof message.type !== 'string') {
            return;
        }

        switch (message.type) {
            case WV_TO_EXT_MSG_TYPES.WEBVIEW_READY: {
                this.postToWebview(
                    {
                        type: EXT_TO_WV_MSG_TYPES.ANALYSIS_STATE_CHANGED,
                        isRunning: this.isAnalysisRunning,
                    },
                    webview
                );
                this.postToWebview(
                    {
                        type: EXT_TO_WV_MSG_TYPES.LIGHTWEIGHT_STATE_CHANGED,
                        isRunning: this.isLightweightRunning,
                    },
                    webview
                );
                this.postToWebview(
                    {
                        type: EXT_TO_WV_MSG_TYPES.AUTO_OPEN_SETTINGS_CHANGED,
                        settings: this.preferences.getAutoOpenSettings(),
                    },
                    webview
                );
                this.postToWebview(
                    {
                        type: EXT_TO_WV_MSG_TYPES.CONNECTIVITY_MODE_CHANGED,
                        mode: this.connectivityMode,
                    },
                    webview
                );
                await this.postGitRepositoryInfo(webview);
                return;
            }

            case WV_TO_EXT_MSG_TYPES.UPDATE_CONNECTIVITY_MODE: {
                const nextMode: ConnectivityMode =
                    message.mode === 'offline' ? 'offline' : 'online';
                this.connectivityMode = await this.preferences.updateConnectivityMode(nextMode);
                this.postToWebview({
                    type: EXT_TO_WV_MSG_TYPES.CONNECTIVITY_MODE_CHANGED,
                    mode: this.connectivityMode,
                });
                return;
            }

            case WV_TO_EXT_MSG_TYPES.UPDATE_EXPORT_TARGET_PATH: {
                const rawPath =
                    typeof message.exportTargetPath === 'string' ? message.exportTargetPath : '';
                const nextPath = await this.preferences.updateExportTargetPath(rawPath);
                this.postToWebview({
                    type: EXT_TO_WV_MSG_TYPES.EXPORT_TARGET_PATH_CHANGED,
                    exportTargetPath: nextPath,
                });
                return;
            }

            case WV_TO_EXT_MSG_TYPES.START_FULL_ANALYSIS: {
                await this.handleStartFullAnalysis(message);
                return;
            }

            case WV_TO_EXT_MSG_TYPES.UPDATE_AUTO_OPEN_SETTINGS: {
                const updated: AutoOpenVisualizationSettings =
                    await this.preferences.updateAutoOpenSettings({
                        enabled: typeof message.enabled === 'boolean' ? message.enabled : undefined,
                        target:
                            message.target === 'vscode' || message.target === 'browser'
                                ? message.target
                                : undefined,
                    });

                this.postToWebview({
                    type: EXT_TO_WV_MSG_TYPES.AUTO_OPEN_SETTINGS_CHANGED,
                    settings: updated,
                });
                return;
            }

            case WV_TO_EXT_MSG_TYPES.START_LIGHTWEIGHT_ANALYSIS: {
                await this.handleStartLightweightAnalysis(message);
                return;
            }

            case WV_TO_EXT_MSG_TYPES.STOP_LIGHTWEIGHT_ANALYSIS: {
                await this.handleStopLightweightAnalysis();
                return;
            }
        }
    }

    private async handleStartFullAnalysis(
        message: Partial<
            Extract<
                WebviewToExtensionMessage,
                { type: typeof WV_TO_EXT_MSG_TYPES.START_FULL_ANALYSIS }
            >
        >
    ): Promise<void> {
        const config = FullAnalysisConfig.fromUnknown(message.config);
        const exportTargetPath =
            typeof message.exportTargetPath === 'string'
                ? message.exportTargetPath.trim()
                : this.preferences.getExportTargetPath().trim();

        if (!config.repository.branch || config.repository.branch === DEFAULT_BRANCH_OPTION) {
            const activeBranch = await this.gitService.resolveCurrentBranch(config.repository.repoPath);
            if (activeBranch) {
                config.repository.branch = activeBranch;
            }
        }

        const mode: ConnectivityMode =
            message.connectivityMode === 'offline' || message.connectivityMode === 'online'
                ? message.connectivityMode
                : this.connectivityMode;

        if (mode === 'offline') {
            await this.executeOfflineFullAnalysis(config, exportTargetPath);
        } else {
            this.daemonClient.sendStartFullAnalysisToDaemon(config);
        }
    }

    private async executeOfflineFullAnalysis(
        config: FullAnalysisConfig,
        exportTargetPath: string
    ): Promise<void> {
        if (this.isAnalysisRunning) {
            return;
        }

        try {
            this.offlineRunner.resolveOfflineJarPath();
        } catch (err) {
            const message = err instanceof Error ? err.message : String(err);
            void vscode.window.showErrorMessage(message);
            return;
        }

        this.setAnalysisRunning(true);
        this.postToWebview({
            type: EXT_TO_WV_MSG_TYPES.CLEAR_ANALYSIS_BANNER,
        });

        try {
            await this.offlineRunner.run(config, exportTargetPath);
        } catch (err) {
            const message = err instanceof Error ? err.message : String(err);
            void vscode.window.showErrorMessage(`Offline analysis failed: ${message}`);
        } finally {
            this.setAnalysisRunning(false);
        }
    }

    private async handleDaemonAnalysisFinished(banner: AnalysisStatusBanner): Promise<void> {
        this.setAnalysisRunning(false);
        void this.postGitRepositoryInfo();

        this.postToWebview({
            type: EXT_TO_WV_MSG_TYPES.FULL_ANALYSIS_FINISHED,
            banner,
        });

        if (banner.status === 'completed') {
            const { enabled, target } = this.preferences.getAutoOpenSettings();
            if (enabled) {
                const targetUrl = this.launcher.buildFinishedAnalysisUrl(banner.landscapeToken);
                if (targetUrl) {
                    if (target === 'vscode') {
                        await this.launcher.openUrlInVsCodeTab(targetUrl);
                    } else {
                        await this.launcher.openUrlInExternalBrowser(targetUrl);
                    }
                }
            }
        }
    }

    private async handleStartLightweightAnalysis(
        message: Partial<
            Extract<
                WebviewToExtensionMessage,
                { type: typeof WV_TO_EXT_MSG_TYPES.START_LIGHTWEIGHT_ANALYSIS }
            >
        >
    ): Promise<void> {
        if (this.isLightweightRunning) {
            return;
        }

        const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
        if (!workspaceFolder) {
            void vscode.window.showWarningMessage('No workspace folder is currently open.');
            return;
        }

        const workspaceUri = workspaceFolder.uri.toString();
        const ok = await this.daemonClient.sendStartLightweightAnalysisToDaemon(workspaceUri);
        if (!ok) {
            return;
        }

        const port = this.daemonClient.getPort();
        if (!port) {
            return;
        }

        const targetUrl = this.launcher.buildLightweightAnalysisUrl(port);
        if (!targetUrl) {
            return;
        }

        const target =
            message.target === 'vscode' || message.target === 'browser'
                ? message.target
                : this.preferences.getAutoOpenSettings().target;

        this.activeLightweightWorkspaceUri = workspaceUri;
        this.lightweightOpenTarget = target;
        this.setLightweightRunning(true);
        this.workspaceFileWatcher.start(workspaceFolder);

        if (target === 'vscode') {
            await this.launcher.openUrlInVsCodeTab(targetUrl);
        } else {
            await this.launcher.openUrlInExternalBrowser(targetUrl);
        }
    }

    private setAnalysisRunning(running: boolean): void {
        this.isAnalysisRunning = running;
        if (running) {
            this.statusBarItem.show();
        } else {
            this.statusBarItem.hide();
        }
        this.postToWebview({
            type: EXT_TO_WV_MSG_TYPES.ANALYSIS_STATE_CHANGED,
            isRunning: this.isAnalysisRunning,
        });
    }

    private async handleStopLightweightAnalysis(): Promise<void> {
        await this.daemonClient.sendStopLightweightAnalysisToDaemon();
        this.setLightweightRunning(false);

        if (this.lightweightOpenTarget === 'vscode') {
            for (const group of vscode.window.tabGroups.all) {
                for (const tab of group.tabs) {
                    if (
                        tab.input instanceof vscode.TabInputWebview &&
                        tab.input.viewType.includes('simpleBrowser')
                    ) {
                        await vscode.window.tabGroups.close(tab);
                    }
                }
            }
        }
        this.lightweightOpenTarget = undefined;
    }

    private setLightweightRunning(running: boolean): void {
        this.isLightweightRunning = running;
        if (running) {
            this.lightweightStatusBarItem.show();
        } else {
            this.workspaceFileWatcher.stop();
            this.activeLightweightWorkspaceUri = undefined;
            this.lightweightStatusBarItem.hide();
        }
        this.postToWebview({
            type: EXT_TO_WV_MSG_TYPES.LIGHTWEIGHT_STATE_CHANGED,
            isRunning: this.isLightweightRunning,
        });
    }

    private _getHtmlForWebview(): string {
        const filePath = path.join(
            this.context.extensionPath,
            'out',
            'analysis-webview',
            'index.html'
        );
        return fs.readFileSync(filePath, 'utf-8');
    }

    private async postGitRepositoryInfo(targetWebview?: vscode.Webview): Promise<void> {
        const webview = targetWebview ?? this.currentView?.webview;
        if (!webview) {
            return;
        }

        const info = await this.gitService.loadGitRepositoryInfo();
        this.postToWebview(
            {
                type: EXT_TO_WV_MSG_TYPES.GIT_REPOSITORY_INFO,
                repoPath: info.repoPath,
                isGitRepo: info.isGitRepo,
                branches: info.branches,
            },
            webview
        );
    }
}