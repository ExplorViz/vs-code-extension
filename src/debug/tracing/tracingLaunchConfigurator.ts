import * as vscode from "vscode";
import { getCollectorEndpoint } from "../../config/extensionConfig";
import { BasePackageDetectionResult, detectBasePackageFilters } from "./basePackageDetection";
import { findPackageNameWarning, parseFilterList, validateFilterInput } from "./tracingFilters";

/**
 * Tracing settings for launch-time recording. The java-debug fork reads these
 * fields from the launch arguments (LaunchArguments).
 */
interface LaunchTracingSettings {
  recordTraceOnLaunch: boolean;
  classIncludeFilters: string[];
  classExcludeFilters: string[];
  /** OpenTelemetry Collector address (OTLP/gRPC) for the recorded spans. */
  otlpEndpoint?: string;
  /** Application name in ExplorViz (resource attribute service.name). */
  serviceName?: string;
}

interface RecordChoice extends vscode.QuickPickItem {
  record: boolean;
}

/**
 * Adds the ExplorViz fields to Java launch configurations.
 *
 * - Every Java launch gets a new debugRunId, so ExplorViz and the debug
 *   adapter use the same id for the session.
 * - When the session is started with the ExplorViz "Start Debugging" button,
 *   the user decides before launch whether tracing starts with the
 *   application, and which classes are traced.
 *
 * The provider works with the launch configuration that is selected in the
 * Run and Debug view, or with the default Java configuration if there is no
 * launch.json.
 */
export class TracingLaunchConfigurator implements vscode.DebugConfigurationProvider {
  private explorVizLaunchPending = false;

  /** Starts the selected debug configuration and asks for the tracing settings. */
  async startDebugging(): Promise<void> {
    this.explorVizLaunchPending = true;
    try {
      await vscode.commands.executeCommand("workbench.action.debug.start");
    } finally {
      // Also reset it if the selected configuration is not a Java configuration.
      this.explorVizLaunchPending = false;
    }
  }

  async resolveDebugConfigurationWithSubstitutedVariables(
    folder: vscode.WorkspaceFolder | undefined,
    config: vscode.DebugConfiguration
  ): Promise<vscode.DebugConfiguration | undefined> {
    const isExplorVizLaunch = this.explorVizLaunchPending;
    this.explorVizLaunchPending = false;

    // Tracing is only supported for launched applications, not for attach.
    if (config.request === "attach") {
      return config;
    }

    config.debugRunId = crypto.randomUUID();

    // Without a debugger ("Run Without Debugging") there are no JDI events.
    if (!isExplorVizLaunch || config.noDebug === true) {
      return config;
    }

    const settings = await askForLaunchTracingSettings(folder, config);
    if (!settings) {
      // The user closed a prompt: do not start the debug session.
      return undefined;
    }

    Object.assign(config, settings);
    return config;
  }
}

export function registerTracingLaunchConfigurator(
  context: vscode.ExtensionContext
): TracingLaunchConfigurator {
  const configurator = new TracingLaunchConfigurator();
  context.subscriptions.push(
    vscode.debug.registerDebugConfigurationProvider("java", configurator)
  );
  return configurator;
}

async function askForLaunchTracingSettings(
  folder: vscode.WorkspaceFolder | undefined,
  config: vscode.DebugConfiguration
): Promise<LaunchTracingSettings | undefined> {
  const choice = await vscode.window.showQuickPick<RecordChoice>(
    [
      {
        label: "$(record) Yes",
        description: "Record a trace from the start of the application",
        record: true,
      },
      {
        label: "$(debug-alt) No",
        description: "Start debugging without recording",
        record: false,
      },
    ],
    {
      title: "ExplorViz: Start Debugging",
      placeHolder: "Record a trace from the start of the application?",
      ignoreFocusOut: true,
    }
  );

  if (!choice) {
    return undefined;
  }

  if (!choice.record) {
    return { recordTraceOnLaunch: false, classIncludeFilters: [], classExcludeFilters: [] };
  }

  const detection = await vscode.window.withProgress(
    { location: vscode.ProgressLocation.Window, title: "ExplorViz: detecting base packages" },
    () => detectBasePackagesSafely(folder, config)
  );
  const knownPackageNames = new Set(detection.packageNames);

  const includeInput = await vscode.window.showInputBox({
    title: "ExplorViz tracing (1/2): classes to record",
    prompt: includePrompt(detection),
    value: detection.filters.join(", "),
    placeHolder: "com.example.*, *Service",
    ignoreFocusOut: true,
    validateInput: (value) => checkFilterInput(value, true, knownPackageNames),
  });

  if (includeInput === undefined) {
    return undefined;
  }

  const excludeInput = await vscode.window.showInputBox({
    title: "ExplorViz tracing (2/2): classes to skip (optional)",
    prompt:
      "Comma-separated class or package patterns that are never recorded. Leave empty to skip nothing.",
    placeHolder: "com.example.config.*",
    ignoreFocusOut: true,
    validateInput: (value) => checkFilterInput(value, false, knownPackageNames),
  });

  if (excludeInput === undefined) {
    return undefined;
  }

  return {
    recordTraceOnLaunch: true,
    classIncludeFilters: parseFilterList(includeInput),
    classExcludeFilters: parseFilterList(excludeInput),
    otlpEndpoint: getCollectorEndpoint(),
    serviceName: serviceNameFor(folder, config),
  };
}

/** The Java project name, else the workspace folder name, else the main class. */
function serviceNameFor(
  folder: vscode.WorkspaceFolder | undefined,
  config: vscode.DebugConfiguration
): string | undefined {
  for (const candidate of [config.projectName, folder?.name, config.mainClass]) {
    if (typeof candidate === "string" && candidate.trim().length > 0) {
      return candidate.trim();
    }
  }
  return undefined;
}

/**
 * Feedback for a filter input box: an error blocks Enter, a warning
 * (e.g. "shop" instead of "shop.*") is only shown.
 */
function checkFilterInput(
  value: string,
  required: boolean,
  knownPackageNames: ReadonlySet<string>
): string | vscode.InputBoxValidationMessage | undefined {
  const error = validateFilterInput(value, required);
  if (error) {
    return error;
  }

  const warning = findPackageNameWarning(value, knownPackageNames);
  if (warning) {
    return { message: warning, severity: vscode.InputBoxValidationSeverity.Warning };
  }

  return undefined;
}

async function detectBasePackagesSafely(
  folder: vscode.WorkspaceFolder | undefined,
  config: vscode.DebugConfiguration
): Promise<BasePackageDetectionResult> {
  try {
    return await detectBasePackageFilters(folder, {
      projectName: typeof config.projectName === "string" ? config.projectName : undefined,
      mainClass: typeof config.mainClass === "string" ? config.mainClass : undefined,
    });
  } catch (error) {
    console.error("ExplorViz could not detect the base packages:", error);
    return { filters: [], hasUnnamedPackageClasses: false, packageNames: [] };
  }
}

function includePrompt(detection: BasePackageDetectionResult): string {
  let prompt =
    detection.filters.length > 0
      ? "Comma-separated class or package patterns. The suggestion comes from the project's packages. " +
        "Please review it: a short prefix such as com.* can also match library classes."
      : "No base package was found. Enter at least one class or package pattern, e.g. com.example.*";

  if (detection.hasUnnamedPackageClasses) {
    prompt += " Classes in the default package are only recorded if you add their names, e.g. Main.";
  }

  return prompt;
}
