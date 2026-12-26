# CI validation scope

Automatic validation uses three workflows:

- `Firebase CI and release` plans the Firebase, Google Sign-In, Google Maps,
  Google Places and ML Kit channels on pull requests and validates them on main, including
  package inspection and consumer/runtime checks. Maps and Places are described
  in [MAPS_PLACES_RELEASES.md](MAPS_PLACES_RELEASES.md), and ML Kit in
  [MLKIT_RELEASES.md](MLKIT_RELEASES.md). The required `Firebase validation` check and approval-gated main
  publication remain part of that workflow. It cancels superseded runs for the
  same pull request. On main, a push's Firebase native validation replaces an
  earlier-queued one that is still waiting behind another, never one that is
  running. Re-runs and explicitly dispatched runs are never replaced. See
  [FIREBASE_RELEASES.md](FIREBASE_RELEASES.md) for queue order and recovery.
- `Google Foundation Validation` runs after merge on main, or for any branch
  through a manual run, so pull requests never queue the self-hosted Mac
  (docs/SELF_HOSTED_MACOS_RUNNER.md). A Linux planner then schedules the Maps
  and Places Mac jobs independently when their selected inputs change. Those
  jobs run build/pack, direct/transitive consumers, the Maps resource manifest
  check, and simulator tests. Both SDKs are proprietary, so the packages carry
  only the binding and consumers download the SDK from Google through
  `Xamarin.Build.Download`. The release workflow's Maps and Places channels run
  the same checks against the candidate they would publish.
- `Firebase 13 packed delivery` runs its hosted `schema` job on pull requests that
  touch the packed producer, the legacy producer or their inputs. Its Mac job,
  the packed-package consumer matrix, runs only when a maintainer runs the workflow manually on a branch.

The `CI` workflow is an explicit `workflow_dispatch` component build. Its `names`
input and package artifact remain available; it no longer automatically repeats
Google Sign-In build/pack already covered by the release workflow.

## Maps and Places planning

The planner compares the current revision with the previous main SHA. Cake
exports each selected dependency closure. The comparison includes native pins/download coordinates, package/project inputs, packed files,
SDK/tool pins and normalized shared build logic. Unselected component declarations
and assignments do not trigger a native foundation build. Selected transitive
packages and shared changes do.

Manual runs always validate both components. Changes to the planner, its workflow
or foundation test tooling also validate both. Unknown Cake helpers are treated
conservatively. Invalid metadata, unsupported dynamic project inputs and planning
errors fail the plan; they never produce a successful skip.

The additional component normalization is used only for CI relevance. Existing
publication fingerprints and package-version checks retain their original path.

Run the planner and fingerprint regressions with:

```sh
python3 -m unittest discover -s tests/ci -v
dotnet test scripts/FirebaseBindingAudit.Tests/FirebaseBindingAudit.Tests.csproj
```
