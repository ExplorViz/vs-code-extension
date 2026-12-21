import * as vscode from 'vscode';
import { readDaemonServiceUrls } from '../models/types';

export class VisualizationLauncher {
    private buildVisualizationBaseUrl(): URL | undefined {
        const serviceUrls = readDaemonServiceUrls();
        const baseUrl = serviceUrls.offlineFrontendUrl?.trim();
        if (!baseUrl) {
            return undefined;
        }

        try {
            const url = new URL(baseUrl);
            const normalizedPath = url.pathname.replace(/\/+$/, '');
            url.pathname = `${normalizedPath}/visualization`;
            return url;
        } catch {
            return undefined;
        }
    }

    public buildFinishedAnalysisUrl(landscapeToken: string): string | undefined {
        const trimmedToken = landscapeToken.trim();
        if (!trimmedToken) {
            return undefined;
        }

        const url = this.buildVisualizationBaseUrl();
        if (!url) {
            return undefined;
        }

        url.searchParams.set('landscapeToken', trimmedToken);
        return url.toString();
    }

    public buildLightweightAnalysisUrl(port: number): string | undefined {
        if (!Number.isInteger(port) || port <= 0) {
            return undefined;
        }

        const url = this.buildVisualizationBaseUrl();
        if (!url) {
            return undefined;
        }

        url.searchParams.set('lightweight', 'true');
        url.searchParams.set('port', String(port));
        return url.toString();
    }

    public async openUrlInExternalBrowser(rawUrl: string): Promise<void> {
        try {
            const uri = vscode.Uri.parse(rawUrl, true);
            if (uri.scheme !== 'http' && uri.scheme !== 'https') {
                console.warn(`[ExplorViz Extension] Blocked non-HTTP(S) URL: ${rawUrl}`);
                return;
            }
            await vscode.env.openExternal(uri);
        } catch (err) {
            const message = err instanceof Error ? err.message : String(err);
            vscode.window.showWarningMessage(`Could not open analysis URL in browser: ${message}`);
        }
    }

    public async openUrlInVsCodeTab(rawUrl: string): Promise<void> {
        try {
            const uri = vscode.Uri.parse(rawUrl, true);
            if (uri.scheme !== 'http' && uri.scheme !== 'https') {
                console.warn(`[ExplorViz Extension] Blocked non-HTTP(S) URL: ${rawUrl}`);
                return;
            }
            await vscode.commands.executeCommand('simpleBrowser.show', uri.toString(true));
        } catch (err) {
            const message = err instanceof Error ? err.message : String(err);
            vscode.window.showWarningMessage(`Could not open analysis URL in VS Code tab: ${message}`);
        }
    }
}