import * as http from 'http';
import * as vscode from 'vscode';
import WebSocket from 'ws';
import { FullAnalysisConfig } from '../models/fullAnalysisConfig';
import {
    AnalysisStatusBanner,
    DaemonServiceUrls,
    readDaemonServiceUrls,
} from '../models/types';
import { FileChangeBatch } from '../analysis/workspaceFileWatcher';

export interface DaemonClientCallbacks {
    onAnalysisAccepted: () => void;
    onAnalysisFinished: (banner: AnalysisStatusBanner) => void;
    onConnectionClosed: () => void;
    onLightweightSessionEnded: () => void;
}

export class DaemonClient implements vscode.Disposable {
    private wsClient: WebSocket | undefined;

    constructor(
        private readonly context: vscode.ExtensionContext,
        private readonly callbacks: DaemonClientCallbacks
    ) { }

    public getPort(): number | undefined {
        return this.context.globalState.get<number>('explorvizDaemonPort');
    }

    public connectWebSocket(port: number = this.getPort() ?? 0): void {
        if (!port) {
            return;
        }

        if (this.wsClient) {
            this.wsClient.terminate();
            this.wsClient = undefined;
        }

        const ws = new WebSocket(`ws://127.0.0.1:${port}/ws/analysis`);
        this.wsClient = ws;

        ws.on('message', (raw) => {
            try {
                const msg = JSON.parse(raw.toString());
                if (msg?.event === 'analysis_finished') {
                    const rawStatus = typeof msg.status === 'string' ? msg.status : 'unknown';
                    const normalizedStatus: AnalysisStatusBanner['status'] =
                        rawStatus === 'completed'
                            ? 'completed'
                            : rawStatus === 'cancelled'
                                ? 'cancelled'
                                : 'failed';

                    const landscapeToken = typeof msg.landscapeToken === 'string'
                        ? msg.landscapeToken
                        : '';
                    const banner: AnalysisStatusBanner = {
                        status: normalizedStatus,
                        landscapeToken,
                        error: typeof msg.error === 'string' ? msg.error : undefined,
                    };

                    this.callbacks.onAnalysisFinished(banner);
                }

                if (msg?.event === 'lightweight_session_ended') {
                    this.callbacks.onLightweightSessionEnded();
                }
            } catch {
                // Ignore malformed WebSocket frames
            }
        });

        ws.on('close', () => {
            this.callbacks.onConnectionClosed();
        });

        ws.on('error', (err) => {
            console.error('[ExplorViz Extension] WebSocket error:', err.message);
        });
    }

    public sendStartFullAnalysisToDaemon(config: FullAnalysisConfig): boolean {
        const port = this.getPort();
        if (!port) {
            vscode.window.showErrorMessage('ExplorViz Daemon port not found.');
            return false;
        }

        if (!this.wsClient || this.wsClient.readyState !== WebSocket.OPEN) {
            this.connectWebSocket(port);
        }

        const payload = JSON.stringify(config);

        const req = http.request(
            {
                hostname: '127.0.0.1',
                port,
                path: '/start-full-analysis',
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Content-Length': Buffer.byteLength(payload)
                },
            },
            (res) => {
                let body = '';
                res.on('data', (chunk) => {
                    body += chunk;
                });
                res.on('end', () => {
                    if (res.statusCode && res.statusCode >= 200 && res.statusCode < 300) {
                        this.callbacks.onAnalysisAccepted();
                    } else {
                        this.callbacks.onConnectionClosed();
                        vscode.window.showErrorMessage(
                            `Daemon rejected analysis (${res.statusCode}): ${body}`
                        );
                    }
                });
            }
        );

        req.on('error', (err) => {
            this.callbacks.onConnectionClosed();
            vscode.window.showErrorMessage(`Failed to send analysis config to daemon: ${err.message}`);
        });

        req.write(payload);
        req.end();
        return true;
    }

    public sendStartLightweightAnalysisToDaemon(workspaceUri: string): Promise<boolean> {
        const port = this.getPort();
        if (!port) {
            void vscode.window.showErrorMessage('ExplorViz Daemon is not running.');
            return Promise.resolve(false);
        }

        if (!this.wsClient || this.wsClient.readyState !== WebSocket.OPEN) {
            this.connectWebSocket(port);
        }

        const payload = JSON.stringify({ workspaceUri });

        return new Promise<boolean>((resolve) => {
            const req = http.request(
                {
                    hostname: '127.0.0.1',
                    port,
                    path: '/start-lightweight-analysis',
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'Content-Length': Buffer.byteLength(payload),
                    },
                },
                (res) => {
                    let body = '';
                    res.on('data', (chunk) => {
                        body += chunk;
                    });
                    res.on('end', () => {
                        if (res.statusCode && res.statusCode >= 200 && res.statusCode < 300) {
                            resolve(true);
                        } else {
                            void vscode.window.showErrorMessage(
                                `Daemon rejected lightweight analysis (${res.statusCode}): ${body}`
                            );
                            resolve(false);
                        }
                    });
                }
            );

            req.on('error', (err) => {
                void vscode.window.showErrorMessage(
                    `Failed to send lightweight analysis request to daemon: ${err.message}`
                );
                resolve(false);
            });

            req.write(payload);
            req.end();
        });
    }

    public sendStopLightweightAnalysisToDaemon(): Promise<boolean> {
        const port = this.getPort();
        if (!port) {
            return Promise.resolve(false);
        }

        return new Promise<boolean>((resolve) => {
            const req = http.request(
                {
                    hostname: '127.0.0.1',
                    port,
                    path: '/stop-lightweight-analysis',
                    method: 'POST',
                },
                (res) => {
                    res.resume();
                    res.on('end', () => {
                        resolve(Boolean(res.statusCode && res.statusCode >= 200 && res.statusCode < 300));
                    });
                }
            );

            req.on('error', (err) => {
                console.error('[ExplorViz Extension] Failed to stop lightweight analysis:', err.message);
                resolve(false);
            });

            req.end();
        });
    }

    public sendLightweightFsEvents(workspaceUri: string, batch: FileChangeBatch): void {
        const port = this.getPort();
        if (!port) {
            return;
        }

        const payload = JSON.stringify({
            workspaceUri,
            created: batch.created,
            deleted: batch.deleted,
            modified: batch.modified,
        });

        const req = http.request(
            {
                hostname: '127.0.0.1',
                port,
                path: '/lightweight-fs-events',
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Content-Length': Buffer.byteLength(payload),
                },
            },
            (res) => {
                let body = '';
                res.on('data', (chunk) => {
                    body += chunk;
                });
                res.on('end', () => {
                    if (!res.statusCode || res.statusCode < 200 || res.statusCode >= 300) {
                        console.error(
                            `[ExplorViz Extension] Daemon rejected fs events (${res.statusCode}): ${body}`
                        );
                    }
                });
            }
        );

        req.on('error', (err) => {
            console.error(
                '[ExplorViz Extension] Failed to send lightweight fs events to daemon:',
                err.message
            );
        });

        req.write(payload);
        req.end();
    }

    public async syncServiceUrls(
        targetPort?: number,
        urls: DaemonServiceUrls = readDaemonServiceUrls()
    ): Promise<void> {
        const port = targetPort ?? this.getPort();
        if (!port) {
            return;
        }

        const payload = JSON.stringify(urls);

        const req = http.request(
            {
                hostname: '127.0.0.1',
                port,
                path: '/api/config/service-urls',
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Content-Length': Buffer.byteLength(payload),
                },
            },
            (res) => {
                res.on('data', () => { });
            }
        );

        req.on('error', (err) => {
            console.error('[ExplorViz Extension] Failed to sync service URLs to daemon:', err.message);
        });

        req.write(payload);
        req.end();
    }

    public dispose(): void {
        if (this.wsClient) {
            this.wsClient.terminate();
            this.wsClient = undefined;
        }
    }
}