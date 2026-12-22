import React from 'react';
import { VisualizationOpenTarget } from '../../../src/models/types';
import { inputStyle } from '../styles';

interface LightweightAnalysisTabProps {
    openTarget: VisualizationOpenTarget;
    onOpenTargetChange: (e: React.ChangeEvent<HTMLSelectElement>) => void;
    isRunning: boolean;
    onStartAnalysis: () => void;
    onStopAnalysis: () => void;
}

export function LightweightAnalysisTab({
    openTarget,
    onOpenTargetChange,
    isRunning,
    onStartAnalysis,
    onStopAnalysis,
}: LightweightAnalysisTabProps) {
    return (
        <div role="tabpanel">
            <div
                style={{
                    marginBottom: '12px',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '8px',
                }}
            >
                <label htmlFor="lightweight-open-target" style={{ fontSize: '12px' }}>
                    Open Visualization in:
                </label>
                <select
                    id="lightweight-open-target"
                    value={openTarget}
                    disabled={isRunning}
                    onChange={onOpenTargetChange}
                    style={{ ...inputStyle, flex: 1, width: 'auto', opacity: isRunning ? 0.6 : 1 }}
                >
                    <option value="browser">Browser</option>
                    <option value="vscode">VS Code</option>
                </select>
            </div>

            <button
                type="button"
                onClick={isRunning ? onStopAnalysis : onStartAnalysis}
                style={{
                    width: '100%',
                    marginTop: '6px',
                    padding: '8px',
                    background: isRunning
                        ? 'var(--vscode-errorForeground, #f14c4c)'
                        : 'var(--vscode-button-background)',
                    color: 'var(--vscode-button-foreground)',
                    border: 'none',
                    borderRadius: '2px',
                    fontWeight: 600,
                    cursor: 'pointer',
                }}
            >
                {isRunning ? 'Stop Lightweight Analysis' : 'Start Lightweight Analysis'}
            </button>
        </div>
    );
}