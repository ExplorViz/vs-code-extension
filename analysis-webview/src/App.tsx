import React, { useEffect, useState } from 'react';
import { FullAnalysisTab } from './components/FullAnalysisTab';
import { LightweightAnalysisTab } from './components/LightweightAnalysisTab';
import { FullAnalysisConfig } from '../../src/models/fullAnalysisConfig';
import {
    connectivityPillGroupStyle,
    connectivityToggleContainerStyle,
    getConnectivityOptionStyle
} from './styles';
import type {
    ActiveTab,
    AnalysisStatusBanner,
    AutoOpenVisualizationSettings,
    ConnectivityMode,
    VisualizationOpenTarget,
} from '../../src/models/types';
import {
    EXT_TO_WV_MSG_TYPES,
    ExtensionToWebviewMessage,
    WV_TO_EXT_MSG_TYPES,
    WebviewToExtensionMessage,
} from '../../src/models/webviewMessages';

declare const acquireVsCodeApi: () => {
    postMessage: (msg: WebviewToExtensionMessage) => void
};
const vscode = acquireVsCodeApi();

export default function App() {
    const [activeTab, setActiveTab] = useState<ActiveTab>('full');
    const [connectivityMode, setConnectivityMode] = useState<ConnectivityMode>('online');
    const [isAnalysisRunning, setIsAnalysisRunning] = useState(false);
    const [analysisBanner, setAnalysisBanner] = useState<AnalysisStatusBanner | null>(null);
    const [autoOpenEnabled, setAutoOpenEnabled] = useState(true);
    const [autoOpenTarget, setAutoOpenTarget] = useState<VisualizationOpenTarget>('browser');
    const [exportTargetPath, setExportTargetPath] = useState<string>('');

    useEffect(() => {
        const handleMessage = (event: MessageEvent) => {
            const rawMessage = event.data;
            if (!rawMessage || typeof rawMessage !== 'object') {
                return;
            }

            const message = rawMessage as Partial<ExtensionToWebviewMessage>;
            if (typeof message.type !== 'string') {
                return;
            }

            switch (message.type) {
                case EXT_TO_WV_MSG_TYPES.ANALYSIS_STATE_CHANGED:
                    setIsAnalysisRunning(Boolean(message.isRunning));
                    break;

                case EXT_TO_WV_MSG_TYPES.FULL_ANALYSIS_FINISHED:
                    if (message.banner) {
                        setAnalysisBanner(message.banner);
                    }
                    break;

                case EXT_TO_WV_MSG_TYPES.CLEAR_ANALYSIS_BANNER:
                    setAnalysisBanner(null);
                    break;

                case EXT_TO_WV_MSG_TYPES.AUTO_OPEN_SETTINGS_CHANGED:
                    if (message.settings) {
                        const settings: AutoOpenVisualizationSettings = message.settings;
                        setAutoOpenEnabled(Boolean(settings.enabled));
                        setAutoOpenTarget(settings.target === 'vscode' ? 'vscode' : 'browser');
                    }
                    break;

                case EXT_TO_WV_MSG_TYPES.CONNECTIVITY_MODE_CHANGED:
                    if (message.mode === 'online' || message.mode === 'offline') {
                        setConnectivityMode(message.mode);
                    }
                    break;

                case EXT_TO_WV_MSG_TYPES.EXPORT_TARGET_PATH_CHANGED:
                    if (typeof message.exportTargetPath === 'string') {
                        setExportTargetPath(message.exportTargetPath);
                    }
                    break;

                case EXT_TO_WV_MSG_TYPES.GIT_REPOSITORY_INFO:
                    // Handled by FUllAnalysisTab
                    break;
            }
        };

        window.addEventListener('message', handleMessage);
        vscode.postMessage({ type: WV_TO_EXT_MSG_TYPES.WEBVIEW_READY });

        return () => window.removeEventListener('message', handleMessage);
    }, []);

    const handleConnectivityChange = (mode: ConnectivityMode) => {
        if (mode === connectivityMode) {
            return;
        }
        setConnectivityMode(mode);
        vscode.postMessage({
            type: WV_TO_EXT_MSG_TYPES.UPDATE_CONNECTIVITY_MODE,
            mode,
        });
    };

    const handleAutoOpenToggle = (e: React.ChangeEvent<HTMLInputElement>) => {
        const checked = e.target.checked;
        setAutoOpenEnabled(checked);

        vscode.postMessage({
            type: WV_TO_EXT_MSG_TYPES.UPDATE_AUTO_OPEN_SETTINGS,
            enabled: checked,
            target: autoOpenTarget,
        });
    };

    const handleAutoOpenTargetChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
        const nextTarget: VisualizationOpenTarget =
            e.target.value === 'vscode' ? 'vscode' : 'browser';
        setAutoOpenTarget(nextTarget);

        vscode.postMessage({
            type: WV_TO_EXT_MSG_TYPES.UPDATE_AUTO_OPEN_SETTINGS,
            enabled: autoOpenEnabled,
            target: nextTarget,
        });
    };

    const handleExportTargetPathChange = (e: React.ChangeEvent<HTMLInputElement>) => {
        const nextPath = e.target.value;
        setExportTargetPath(nextPath);
        vscode.postMessage({
            type: WV_TO_EXT_MSG_TYPES.UPDATE_EXPORT_TARGET_PATH,
            exportTargetPath: nextPath,
        });
    };

    const handleStartFullAnalysis = (config: FullAnalysisConfig) => {
        vscode.postMessage({
            type: WV_TO_EXT_MSG_TYPES.START_FULL_ANALYSIS,
            connectivityMode,
            exportTargetPath: exportTargetPath.trim(),
            config
        });
    };

    const handleStartLightweightAnalysis = () => {
        vscode.postMessage({
            type: WV_TO_EXT_MSG_TYPES.START_LIGHTWEIGHT_ANALYSIS,
        });
    };

    const handleDismissBanner = () => {
        setAnalysisBanner(null);
    };

    return (
        <div
            style={{
                padding: '12px',
                fontFamily: 'var(--vscode-font-family)',
                color: 'var(--vscode-foreground)',
                fontSize: '13px'
            }}
        >
            <h3 style={{ marginTop: 0, marginBottom: '12px' }}>Analysis Controls</h3>

            <div style={{ marginBottom: '16px' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer' }}>
                    <input
                        type="checkbox"
                        checked={autoOpenEnabled}
                        onChange={handleAutoOpenToggle}
                    />
                    Open Visualization Automatically
                </label>

                {autoOpenEnabled && (
                    <div
                        style={{
                            marginTop: '8px',
                            marginLeft: '22px',
                            display: 'flex',
                            alignItems: 'center',
                            gap: '8px',
                        }}
                    >
                        <label htmlFor="auto-open-target" style={{ fontSize: '12px' }}>
                            Open in:
                        </label>
                        <select
                            id="auto-open-target"
                            value={autoOpenTarget}
                            onChange={handleAutoOpenTargetChange}
                            style={{
                                flex: 1,
                                padding: '4px 6px',
                                background: 'var(--vscode-dropdown-background)',
                                color: 'var(--vscode-dropdown-foreground)',
                                border: '1px solid var(--vscode-dropdown-border)',
                                borderRadius: '2px',
                                fontFamily: 'var(--vscode-font-family)',
                                fontSize: '12px',
                            }}
                        >
                            <option value="browser">Browser</option>
                            <option value="vscode">VS Code</option>
                        </select>
                    </div>
                )}
            </div>

            <div style={connectivityToggleContainerStyle}>
                <span style={{ fontWeight: 500 }}>Connectivity Mode:</span>
                <div
                    role="group"
                    aria-label="Connectivity Mode"
                    style={connectivityPillGroupStyle}
                >
                    <button
                        type="button"
                        aria-pressed={connectivityMode === 'online'}
                        onClick={() => handleConnectivityChange('online')}
                        style={getConnectivityOptionStyle(connectivityMode === 'online')}
                    >
                        Online
                    </button>
                    <button
                        type="button"
                        aria-pressed={connectivityMode === 'offline'}
                        onClick={() => handleConnectivityChange('offline')}
                        style={getConnectivityOptionStyle(connectivityMode === 'offline')}
                    >
                        Offline
                    </button>
                </div>
            </div>

            <div style={{ display: connectivityMode === 'offline' ? 'block' : 'none', marginBottom: '14px' }}>
                <label
                    htmlFor="analysis-export-target-path"
                    style={{ display: 'block', marginBottom: '4px', fontSize: '12px', fontWeight: 500 }}
                >
                    Export Target Path
                </label>
                <input
                    id="analysis-export-target-path"
                    type="text"
                    value={exportTargetPath}
                    placeholder="e.g. /path/to/export-dir"
                    onChange={handleExportTargetPathChange}
                    style={{
                        width: '100%',
                        boxSizing: 'border-box',
                        padding: '5px 7px',
                        background: 'var(--vscode-input-background)',
                        color: 'var(--vscode-input-foreground)',
                        border: '1px solid var(--vscode-input-border, transparent)',
                        borderRadius: '2px',
                        fontFamily: 'var(--vscode-font-family)',
                        fontSize: '12px',
                    }}
                />
            </div>

            <div style={{ marginTop: '20px' }}>
                <div
                    role="tablist"
                    style={{
                        display: 'flex',
                        borderBottom: '1px solid var(--vscode-panel-border, var(--vscode-widget-border, rgba(128, 128, 128, 0.35)))',
                        marginBottom: '12px'
                    }}
                >
                    <button
                        type="button"
                        role="tab"
                        aria-selected={activeTab === 'full'}
                        onClick={() => setActiveTab('full')}
                        style={{
                            flex: 1,
                            padding: '8px 6px',
                            background: 'transparent',
                            color:
                                activeTab === 'full'
                                    ? 'var(--vscode-panelTitle-activeForeground, var(--vscode-foreground))'
                                    : 'var(--vscode-panelTitle-inactiveForeground, var(--vscode-descriptionForeground))',
                            border: 'none',
                            borderBottom:
                                activeTab === 'full'
                                    ? '2px solid var(--vscode-panelTitle-activeBorder, var(--vscode-focusBorder, #007acc))'
                                    : '2px solid transparent',
                            fontWeight: activeTab === 'full' ? 600 : 400,
                            fontSize: '12px',
                            cursor: 'pointer'
                        }}
                    >
                        Full Analysis
                    </button>
                    <button
                        type="button"
                        role="tab"
                        aria-selected={activeTab === 'lightweight'}
                        onClick={() => setActiveTab('lightweight')}
                        style={{
                            flex: 1,
                            padding: '8px 6px',
                            background: 'transparent',
                            color:
                                activeTab === 'lightweight'
                                    ? 'var(--vscode-panelTitle-activeForeground, var(--vscode-foreground))'
                                    : 'var(--vscode-panelTitle-inactiveForeground, var(--vscode-descriptionForeground))',
                            border: 'none',
                            borderBottom:
                                activeTab === 'lightweight'
                                    ? '2px solid var(--vscode-panelTitle-activeBorder, var(--vscode-focusBorder, #007acc))'
                                    : '2px solid transparent',
                            fontWeight: activeTab === 'lightweight' ? 600 : 400,
                            fontSize: '12px',
                            cursor: 'pointer'
                        }}
                    >
                        Lightweight Analysis
                    </button>
                </div>

                <div style={{ display: activeTab === 'lightweight' ? 'block' : 'none' }}>
                    <LightweightAnalysisTab
                        onStartAnalysis={handleStartLightweightAnalysis}
                    />
                </div>
                <div style={{ display: activeTab === 'full' ? 'block' : 'none' }}>
                    <FullAnalysisTab
                        isAnalysisRunning={isAnalysisRunning}
                        analysisBanner={analysisBanner}
                        onDismissBanner={handleDismissBanner}
                        onStartAnalysis={handleStartFullAnalysis}
                    />
                </div>
            </div>
        </div>
    );
}