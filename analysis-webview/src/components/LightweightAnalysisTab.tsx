import React from 'react';

interface LightweightAnalysisTabProps {
    onStartAnalysis: () => void;
}

export function LightweightAnalysisTab({
    onStartAnalysis,
}: LightweightAnalysisTabProps) {
    return (
        <div role="tabpanel">
            <button
                type="button"
                onClick={onStartAnalysis}
                style={{
                    width: '100%',
                    marginTop: '6px',
                    padding: '8px',
                    background: 'var(--vscode-button-background)',
                    color: 'var(--vscode-button-foreground)',
                    border: 'none',
                    borderRadius: '2px',
                    fontWeight: 600,
                    cursor: 'pointer',
                }}
            >
                Start Lightweight Analysis
            </button>
        </div>
    );
}