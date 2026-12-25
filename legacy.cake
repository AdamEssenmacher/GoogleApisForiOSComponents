#load "legacy_production.cake"
var legacyTarget = Argument("target", "nuget");
// A task action, so that --dryrun, --tree and --description do not start the producer.
Task(legacyTarget).Does(() => {
    RunLegacyProductionCommand(legacyTarget == "plan" ? "plan" : "build", legacyTarget == "plan" ? "nuget" : legacyTarget, Argument("names", ""), "legacy");
});
RunTarget(legacyTarget);
