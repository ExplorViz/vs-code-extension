import * as vscode from 'vscode';
import {
    AutoOpenVisualizationSettings,
    ConnectivityMode,
    VisualizationOpenTarget
} from '../models/types';

const AUTO_OPEN_ENABLED_KEY = 'explorviz.autoOpenVisualization.enabled';
const AUTO_OPEN_TARGET_KEY = 'explorviz.autoOpenVisualization.target';
const CONNECTIVITY_MODE_KEY = 'explorviz.connectivityMode';
const EXPORT_TARGET_PATH_KEY = 'explorviz.offlineAnalysisExportTargetPath';

export class AnalysisPreferenceStore {
    constructor(private readonly context: vscode.ExtensionContext) { }

    public getAutoOpenSettings(): AutoOpenVisualizationSettings {
        const enabled = this.context.globalState.get<boolean>(AUTO_OPEN_ENABLED_KEY, true);
        const rawTarget = this.context.globalState.get<string>(AUTO_OPEN_TARGET_KEY, 'browser');
        const target: VisualizationOpenTarget = rawTarget === 'vscode' ? 'vscode' : 'browser';
        return { enabled, target };
    }

    public async updateAutoOpenSettings(
        next: Partial<AutoOpenVisualizationSettings>
    ): Promise<AutoOpenVisualizationSettings> {
        const current = this.getAutoOpenSettings();
        const updated: AutoOpenVisualizationSettings = {
            enabled: next.enabled ?? current.enabled,
            target:
                next.target === 'vscode' || next.target === 'browser'
                    ? next.target
                    : current.target,
        };

        await this.context.globalState.update(AUTO_OPEN_ENABLED_KEY, updated.enabled);
        await this.context.globalState.update(AUTO_OPEN_TARGET_KEY, updated.target);

        return updated;
    }

    public getConnectivityMode(): ConnectivityMode {
        const stored = this.context.globalState.get<string>(CONNECTIVITY_MODE_KEY, 'online');
        return stored === 'offline' ? 'offline' : 'online';
    }

    public async updateConnectivityMode(mode: ConnectivityMode): Promise<ConnectivityMode> {
        const normalized: ConnectivityMode = mode === 'offline' ? 'offline' : 'online';
        await this.context.globalState.update(CONNECTIVITY_MODE_KEY, normalized);
        return normalized;
    }

    public getExportTargetPath(): string {
        return this.context.globalState.get<string>(EXPORT_TARGET_PATH_KEY, '');
    }

    public async updateExportTargetPath(exportTargetPath: string): Promise<string> {
        await this.context.globalState.update(EXPORT_TARGET_PATH_KEY, exportTargetPath);
        return exportTargetPath;
    }
}