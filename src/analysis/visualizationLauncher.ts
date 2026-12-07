import * as vscode from 'vscode';
import { readDaemonServiceUrls } from '../models/types';

export class VisualizationLauncher {
    public buildFinishedAnalysisUrl(landscapeToken: string): string | undefined {
        const trimmedToken = landscapeToken.trim();
        if (!trimmedToken) {
            return undefined;
        }

        const serviceUrls = readDaemonServiceUrls();
        const baseUrl = serviceUrls.offlineFrontendUrl?.trim();
        if (!baseUrl) {
            return undefined;
        }

        try {
            const url = new URL(baseUrl);
            const normalizedPath = url.pathname.replace(/\/+$/, '');
            url.pathname = `${normalizedPath}/visualization`;
            url.searchParams.set('landscapeToken', trimmedToken);
            return url.toString();
        } catch {
            return undefined;
        }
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