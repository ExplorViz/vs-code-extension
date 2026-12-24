const END_OF_RECORDING = "The trace ends at this point.";

/**
 * Explains why the debug adapter stopped the recording on its own.
 *
 * @param reason the reason from the adapter's tracingState event (same values as explorviz.partial_end_reason)
 * @returns undefined if the user does not need a message, e.g. because they stopped the recording themselves
 */
export function describeRecordingStopReason(reason: unknown): string | undefined {
  switch (reason) {
    case "debugger_evaluation":
      return (
        "ExplorViz stopped the recording because the debugger ran code of your program, for example for " +
        `a Watch or hover expression, the Debug Console, or a breakpoint with a condition or log message. ${END_OF_RECORDING}`
      );
    case "restart_frame":
      return `ExplorViz stopped the recording because a stack frame was restarted. ${END_OF_RECORDING}`;
    case "hot_code_replace":
      return `ExplorViz stopped the recording because changed code was loaded into the running program. ${END_OF_RECORDING}`;
    case "unsafe_resume":
      return (
        "ExplorViz stopped the recording because several threads were continued at once, or a thread was continued " +
        `that had not stopped for you. ${END_OF_RECORDING}`
      );
    case "event_subscription_failed":
      return "ExplorViz stopped the recording because of an internal error. Restart the debug session to record again.";
    default:
      return undefined;
  }
}
