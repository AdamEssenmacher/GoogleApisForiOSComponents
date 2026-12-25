# Non-Firebase package production

The Firebase 13 packages and some of the existing non-Firebase products require
different shared native dependencies. Which producer builds a product follows from
what it depends on:

| Products | Built from | Why |
| --- | --- | --- |
| Sign-In, Cast, Tag Manager, ML Kit Core and Barcode Scanning | The source commit pinned in `eng/legacy-producer.json`, in an isolated workspace | They depend on packages that Firebase 13 migrated, and still need those packages as they were before the migration. |
| Maps, Places, User Messaging Platform, Analytics | This checkout, with the original Cake tasks | Nothing they build against changed in the migration. |
| The 23 Firebase 13 packages | The verified archive | See [FIREBASE_13_NATIVE_DELIVERY.md](FIREBASE_13_NATIVE_DELIVERY.md). |

The split is computed from the dependency graph recorded in the lock, so a product
moves to the second row once nothing in its closure is a migrated package.

Sign-In stays at native 10.1.0 and package 10.1.0.2, with its existing dependency
bounds, managed APIs, target frameworks, native ownership and packed-framework
delivery. Maps, Places and the other products in the second row are built exactly
as they were before, so a change to one is built and validated from the commit
that makes it and never waits on the lock.

## Commands and outputs

Existing commands continue to select the appropriate producer:

```sh
dotnet tool restore
dotnet tool run dotnet-cake -- --target=nuget --names=Google.SignIn
dotnet tool run dotnet-cake -- --target=libs --names=Google.Maps
dotnet tool run dotnet-cake -- --target=nuget --names=Firebase.Core
```

Products that depend on a migrated package build in an isolated copy of the locked
repository source, using the original CocoaPods pins, Ruby hooks, project files and
pack commands. The other non-Firebase products run the same original tasks in this
checkout. Firebase 13 selections use the verified archive producer. An unfiltered
or mixed build partitions those requests; an unsupported Firebase 13 acquisition
never falls back to CocoaPods. The lock distinguishes Cake registry aliases from
artifact IDs. `legacy.cake --target=plan` prints the partition for a selection.

Legacy NuGets are copied to `output/`; modern NuGets remain in `output/firebase13/`.
The copy rejects missing, extra, duplicate or wrong-version packages. The frameworks
a selected product and its dependencies were built against, and the Podfile
resolution evidence, are copied back to their established `externals/` paths; a
product's binding audit needs its dependencies' headers too. Firebase 13 stages its
own frameworks under `externals/firebase13/`. Its binding audit links them into
`externals/` by name and refuses to replace a legacy framework there, so run the
two audits from separate checkouts or clear `externals/` between them.

The explicit legacy entry point is also available:

```sh
dotnet tool run dotnet-cake legacy.cake --target=nuget --names=Google.SignIn
dotnet tool run dotnet-cake legacy.cake --target=plan --names=Google.TagManager
```

The Sign-In/Firebase integration fixture build explicitly requests its Firebase 12
baseline with `--producer=legacy`. That option selects historical production inputs;
it is not a Firebase 13 fallback. Existing Sign-In NuGet bounds still constrain
consumer combinations with Firebase 13. This producer isolation does not change
those published declarations.

## Components registered after the lock

The lock lists the components as they were before the migration, and cannot gain entries.
A component added to `components.cake` afterwards has no earlier form, so the producer
builds it from this checkout, by name or in an unfiltered build. That works only when
nothing it depends on is produced elsewhere: the checkout's own build would pack those
dependencies itself, which their projects refuse. A new component that depends on a
package packed from the Firebase 13 archive, or on a product built from the locked
baseline, is rejected before any native build starts. Such a component needs its own
production route first.

## Source isolation and reproducibility

The producer materializes only the pinned Git tree into `output/legacy-sources/`.
It does not reset the checkout, move a branch, or copy untracked files or local
credentials. A shallow checkout may need one Git fetch of the pinned source commit.
CocoaPods retains its existing producer-time networking requirements. Consumer
native acquisition remains specific to each package's original delivery model.

Metadata-only source copies are discarded automatically. Build workspaces remain
for inspection and are removed by the existing `clean` target. For the products
built from the lock, the current source, package readmes/icons, shared compiler
inputs and Cake declarations are checked against the locked inputs. A later edit,
or a file removed from one of them, fails with guidance instead of silently
building stale source. The fingerprints of the published 10.1.0.2 release are kept
as a fixture and serve as regression evidence.

## Changing a product built from the lock

The locked commit must predate the Firebase 13 migration, because a later commit
holds the Firebase 13 versions of the shared packages and cannot build these
products; the producer refuses such a lock. Until a product is itself moved to the
Firebase 13 shared packages, change it like this:

1. Branch from the commit the lock names and make the change there. Push the
   branch, so the commit can be fetched by a shallow checkout.
2. Make the identical change on the default branch, and point the lock's `commit`
   and `tree` at the new branch commit. Update the product's version in the lock's
   graph if the change is a new package revision.

The same applies to the shared inputs these products are checked against, such as
`global.json` or `Directory.Build.props`: change them on that branch as well, or
the check fails for the locked products. This route has unit-level coverage only;
no locked product has been changed through it yet.

Release fingerprints and native-reference inspection use the same locked source
that actually builds these packages. The producer commit is recorded separately in
validation manifests. The frozen legacy metadata and source fingerprints match the
published Sign-In 10.1.0.2 release, allowing reuse without a binding revision. No
existing package ID/version may be overwritten with a different payload.

## Validation

The read-only Firebase experiment workflow validates producer partitioning, pinned
source materialization, output identity checks, mutation rejection and the published
Sign-In fingerprint fixture. Its separate `legacy-signin` job runs the original
production command, validates the exact CocoaPods resolution and packed native
references, and builds direct/transitive simulator, unsigned-device and Catalyst
consumers with native HTTP(S) acquisition blocked. Combined consumers use matching
Firebase 12 fixtures. The existing Sign-In release pipeline uses that same baseline.

No publication job or deployment approval is added by this validation lane. Real
OAuth/account interaction and Windows/Pair-to-Mac execution remain outside these
secret-free checks. Deferred products retain their original source and pins; the
new native execution gate exercises Sign-In rather than every deferred SDK.
