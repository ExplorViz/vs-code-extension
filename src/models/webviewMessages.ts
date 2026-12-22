import { FullAnalysisConfig } from "./fullAnalysisConfig";
import {
    AnalysisStatusBanner,
    AutoOpenVisualizationSettings,
    ConnectivityMode,
    VisualizationOpenTarget,
} from "./types";

export const EXT_TO_WV_MSG_TYPES = {
    ANALYSIS_STATE_CHANGED: 'analysisStateChanged',
    FULL_ANALYSIS_FINISHED: 'fullAnalysisFinished',
    CLEAR_ANALYSIS_BANNER: 'clearAnalysisBanner',
    AUTO_OPEN_SETTINGS_CHANGED: 'autoOpenSettingsChanged',
    CONNECTIVITY_MODE_CHANGED: 'connectivityModeChanged',
    EXPORT_TARGET_PATH_CHANGED: 'exportTargetPathChanged',
    GIT_REPOSITORY_INFO: 'gitRepositoryInfo',
    LIGHTWEIGHT_STATE_CHANGED: 'lightweightStateChanged',
} as const;

export const WV_TO_EXT_MSG_TYPES = {
    WEBVIEW_READY: 'webviewReady',
    UPDATE_CONNECTIVITY_MODE: 'updateConnectivityMode',
    UPDATE_EXPORT_TARGET_PATH: 'updateExportTargetPath',
    START_FULL_ANALYSIS: 'startFullAnalysis',
    UPDATE_AUTO_OPEN_SETTINGS: 'updateAutoOpenSettings',
    START_LIGHTWEIGHT_ANALYSIS: 'startLightweightAnalysis',
    STOP_LIGHTWEIGHT_ANALYSIS: 'stopLightweightAnalysis',
} as const;

export type ExtensionToWebviewMessage =
    | {
        type: typeof EXT_TO_WV_MSG_TYPES.ANALYSIS_STATE_CHANGED;
        isRunning: boolean;
    }
    | {
        type: typeof EXT_TO_WV_MSG_TYPES.FULL_ANALYSIS_FINISHED;
        banner: AnalysisStatusBanner;
    }
    | {
        type: typeof EXT_TO_WV_MSG_TYPES.CLEAR_ANALYSIS_BANNER;
    }
    | {
        type: typeof EXT_TO_WV_MSG_TYPES.AUTO_OPEN_SETTINGS_CHANGED;
        settings: AutoOpenVisualizationSettings;
    }
    | {
        type: typeof EXT_TO_WV_MSG_TYPES.CONNECTIVITY_MODE_CHANGED;
        mode: ConnectivityMode;
    }
    | {
        type: typeof EXT_TO_WV_MSG_TYPES.EXPORT_TARGET_PATH_CHANGED;
        exportTargetPath: string;
    }
    | {
        type: typeof EXT_TO_WV_MSG_TYPES.GIT_REPOSITORY_INFO;
        repoPath: string;
        isGitRepo: boolean;
        branches: string[];
    }
    | {
        type: typeof EXT_TO_WV_MSG_TYPES.LIGHTWEIGHT_STATE_CHANGED;
        isRunning: boolean;
    };

export type WebviewToExtensionMessage =
    | {
        type: typeof WV_TO_EXT_MSG_TYPES.WEBVIEW_READY;
    }
    | {
        type: typeof WV_TO_EXT_MSG_TYPES.UPDATE_CONNECTIVITY_MODE;
        mode: ConnectivityMode;
    }
    | {
        type: typeof WV_TO_EXT_MSG_TYPES.UPDATE_EXPORT_TARGET_PATH;
        exportTargetPath: string;
    }
    | {
        type: typeof WV_TO_EXT_MSG_TYPES.START_FULL_ANALYSIS;
        connectivityMode: ConnectivityMode;
        exportTargetPath: string;
        config: FullAnalysisConfig;
    }
    | {
        type: typeof WV_TO_EXT_MSG_TYPES.UPDATE_AUTO_OPEN_SETTINGS;
        enabled?: boolean;
        target?: VisualizationOpenTarget;
    }
    | {
        type: typeof WV_TO_EXT_MSG_TYPES.START_LIGHTWEIGHT_ANALYSIS;
        target?: VisualizationOpenTarget;
    }
    | {
        type: typeof WV_TO_EXT_MSG_TYPES.STOP_LIGHTWEIGHT_ANALYSIS;
    };