# Non-Firebase package production

The Firebase 13 packages and some of the existing non-Firebase products require
different shared native dependencies. Which producer builds a product follows from
what it depends on:

| Products | Built from | Why |
| --- | --- | --- |
| Cast, Tag Manager | The source commit pinned in `eng/legacy-producer.json`, in an isolated workspace | They depend on packages that Firebase 13 migrated, and still need those packages as they were before the migration. |
| Sign-In | Sources pinned in `tools/signin-native/`, against the Firebase 13 packages | It moved to the migrated packages in 10.1.0.3. See [SIGNIN_RELEASES.md](SIGNIN_RELEASES.md). |
| Maps, Places, User Messaging Platform, Analytics | This checkout, with the original Cake tasks | Nothing they build against changed in the migration. |
| ML Kit Core and Barcode Scanning | This checkout, with the original Cake tasks | They take the migrated packages from NuGet, by ranges that accept both versions. See [MLKIT_RELEASES.md](MLKIT_RELEASES.md). |
| The 23 Firebase 13 packages | The verified archive | See [FIREBASE_13_NATIVE_DELIVERY.md](FIREBASE_13_NATIVE_DELIVERY.md). |

The split is computed from the dependency graph recorded in the lock, so a product
builds from this checkout once nothing in its closure is a migrated package. `REBUILT` in
`tools/legacy/producer.py` names the products that moved to the migrated packages and
the script that builds each one, and `UNLOCKED` the products that no longer need the old
versions and build from this checkout. The lock's record of both is no longer used.

Maps, Places and the other products built from this checkout are built exactly
as they were before, so a change to one is built and validated from the commit
that makes it and never waits on the lock.

## Commands and outputs

Existing commands continue to select the appropriate producer:

```sh
dotnet tool restore
dotnet tool run dotnet-cake -- --target=nuget --names=Google.TagManager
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
dotnet tool run dotnet-cake legacy.cake --target=nuget --names=Google.TagManager
dotnet tool run dotnet-cake legacy.cake --target=plan --names=Google.TagManager
```

`--producer=legacy` builds the Firebase 12 packages from the locked baseline. It selects
historical production inputs; it is not a Firebase 13 fallback.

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
building stale source.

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

No release channel publishes a product built from the lock.

## Validation

The hosted `schema` job of the packed-delivery workflow tests producer partitioning,
pinned source materialization, output identity checks and mutation rejection. Native
builds of the locked products run only on demand; no workflow validates their consumers.
