import * as vscode from "vscode";
import { ExtensionState } from "../state/extensionState";
import { SessionViewProvider } from "../SessionViewProvider";
import { dapRequest } from "../debug/dapRequest";
import { TracingLaunchConfigurator } from "../debug/tracing/tracingLaunchConfigurator";

export function registerDebugCommands(
  context: vscode.ExtensionContext,
  state: ExtensionState,
  sessionViewProvider: SessionViewProvider,
  tracingLaunchConfigurator: TracingLaunchConfigurator
): void {
  context.subscriptions.push(
    vscode.commands.registerCommand(
      "explorviz-vscode-extension.startDebugging",
      async () => {
        try {
          // Asks whether to record from launch, then starts the selected configuration.
          await tracingLaunchConfigurator.startDebugging();
        } catch (error) {
          console.error("Failed to start a debug session:", error);
          void vscode.window.showErrorMessage(
            "ExplorViz could not start the debug session."
          );
        }
      }
    )
  );

  context.subscriptions.push(
    vscode.commands.registerCommand(
      "explorviz-vscode-extension.stopDebugging",
      async () => {
        try {
          await vscode.commands.executeCommand("workbench.action.debug.stop");
        } catch (error) {
          console.error("Failed to stop the debug session:", error);
          void vscode.window.showErrorMessage(
            "ExplorViz could not stop the debug session."
          );
        }
      }
    )
  );

  context.subscriptions.push(
    vscode.commands.registerCommand(
      "explorviz-vscode-extension.startRecordingTracing",
      () => {
        // Manual START during a running session comes with M6. The button is
        // disabled; this message only appears if the command is run another way.
        void vscode.window.showInformationMessage(
          "Starting a recording during a debug session is not available yet. " +
            "Start a new debug session with ExplorViz and choose to record from the start."
        );
      }
    )
  );

  context.subscriptions.push(
    vscode.commands.registerCommand(
      "explorviz-vscode-extension.stopRecordingTracing",
      async () => {
        const session = vscode.debug.activeDebugSession;
        if (session?.type === "java") {
          try {
            await dapRequest(session, "stopTracing", {});
          } catch (error) {
            void vscode.window.showErrorMessage(
              `ExplorViz: ${error instanceof Error ? error.message : String(error)}`
            );
          }
        }
        state.debug.isRecordingTracing = false;
        sessionViewProvider.refreshHTML();
      }
    )
  );
}