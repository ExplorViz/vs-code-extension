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
} from './models/types';
import { OfflineAnalysisRunner } from './analysis/offlineAnalysisRunner';
import { VisualizationLauncher } from './analysis/visualizationLauncher';

export class AnalysisControlProvider implements vscode.WebviewViewProvider {
    public static readonly viewType = 'explorviz.analysisControlView';

    private readonly statusBarItem: vscode.StatusBarItem;
    private readonly preferences: AnalysisPreferenceStore;
    private readonly gitService: GitRepositoryService;
    private readonly launcher: VisualizationLauncher;
    private readonly offlineRunner: OfflineAnalysisRunner;
    private readonly daemonClient: DaemonClient;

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
        });
        context.subscriptions.push(this.daemonClient);

        this.statusBarItem = vscode.window.createStatusBarItem(
            vscode.StatusBarAlignment.Right,
            100
        );
        this.statusBarItem.text = '$(sync~spin) ExplorViz: Analysis running...';
        this.statusBarItem.tooltip = 'A full analysis is currently running in the background';
        context.subscriptions.push(this.statusBarItem);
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
                webviewView.webview.postMessage({
                    type: 'analysisStateChanged',
                    isRunning: this.isAnalysisRunning,
                });
                webviewView.webview.postMessage({
                    type: 'autoOpenSettingsChanged',
                    settings: this.preferences.getAutoOpenSettings(),
                });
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

        webviewView.webview.postMessage({
            type: 'exportTargetPathChanged',
            exportTargetPath: this.preferences.getExportTargetPath(),
        });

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

    private async handleWebviewMessage(webview: vscode.Webview, data: any): Promise<void> {
        if (data.type === 'webviewReady') {
            webview.postMessage({
                type: 'analysisStateChanged',
                isRunning: this.isAnalysisRunning,
            });
            webview.postMessage({
                type: 'autoOpenSettingsChanged',
                settings: this.preferences.getAutoOpenSettings(),
            });
            webview.postMessage({
                type: 'connectivityModeChanged',
                mode: this.connectivityMode,
            });
            await this.postGitRepositoryInfo(webview);
            return;
        }

        if (data.type === 'updateConnectivityMode') {
            const nextMode: ConnectivityMode = data.mode === 'offline' ? 'offline' : 'online';
            this.connectivityMode = await this.preferences.updateConnectivityMode(nextMode);
            this.currentView?.webview.postMessage({
                type: 'connectivityModeChanged',
                mode: this.connectivityMode,
            });
            return;
        }

        if (data.type === 'updateExportTargetPath') {
            const rawPath = typeof data.exportTargetPath === 'string' ? data.exportTargetPath : '';
            const nextPath = await this.preferences.updateExportTargetPath(rawPath);
            this.currentView?.webview.postMessage({
                type: 'exportTargetPathChanged',
                exportTargetPath: nextPath,
            });
            return;
        }

        if (data.type === 'startFullAnalysis') {
            await this.handleStartFullAnalysis(data);
            return;
        }

        if (data.type === 'updateAutoOpenSettings') {
            const updated: AutoOpenVisualizationSettings =
                await this.preferences.updateAutoOpenSettings({
                    enabled: typeof data.enabled === 'boolean' ? data.enabled : undefined,
                    target:
                        data.target === 'vscode' || data.target === 'browser'
                            ? data.target
                            : undefined,
                });

            this.currentView?.webview.postMessage({
                type: 'autoOpenSettingsChanged',
                settings: updated,
            });
        }
    }

    private async handleStartFullAnalysis(data: any): Promise<void> {
        const config = FullAnalysisConfig.fromUnknown(data.config);
        const exportTargetPath =
            typeof data.exportTargetPath === 'string'
                ? data.exportTargetPath.trim()
                : this.preferences.getExportTargetPath().trim();

        if (!config.repository.branch || config.repository.branch === DEFAULT_BRANCH_OPTION) {
            const activeBranch = await this.gitService.resolveCurrentBranch(config.repository.repoPath);
            if (activeBranch) {
                config.repository.branch = activeBranch;
            }
        }

        const mode: ConnectivityMode =
            data.connectivityMode === 'offline' || data.connectivityMode === 'online'
                ? data.connectivityMode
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
        this.currentView?.webview.postMessage({ type: 'clearAnalysisBanner' });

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

        this.currentView?.webview.postMessage({
            type: 'fullAnalysisFinished',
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

    private setAnalysisRunning(running: boolean): void {
        this.isAnalysisRunning = running;
        if (running) {
            this.statusBarItem.show();
        } else {
            this.statusBarItem.hide();
        }
        this.currentView?.webview.postMessage({
            type: 'analysisStateChanged',
            isRunning: this.isAnalysisRunning,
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
        webview.postMessage({
            type: 'gitRepositoryInfo',
            repoPath: info.repoPath,
            isGitRepo: info.isGitRepo,
            branches: info.branches,
        });
    }
}