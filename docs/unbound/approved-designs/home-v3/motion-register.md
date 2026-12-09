# Home R3 interaction coverage

| Control | Trigger / effect | Boundary |
|---|---|---|
| Campus previous / next | Crossfade with subtle perspective, index transition | rapid clicks, only one active layer |
| Campus pause / resume | Toggle icon pulse, cycle progress cancellation / restart | visibility, focus and modal gating |
| Campus collapse / expand | Height, image scale and content opacity transition | generation guard and inert content |
| Album entry | Modal on desktop / bottom sheet on mobile | backdrop, Escape, focus restoration |
| Album thumbnail | Detail reveal, scale and opacity | return to grid, previous / next, zoom |
| Exam date | Editor sheet, invalid input feedback, saved number transition | cancel preserves value, example data only |
| Focus entry | Press response, icon movement, page transition | preview timer continuity, no actual study records |
| Notices / bell | Message slide, bell oscillation, detail sheet | example notices only |
| Summary cards | Press / hover icon response | destinations are entry previews |
| Goal | Animated progress display | sample value only |
| Navigation dock | Shared sliding indicator and grouped sheet | fixed dock, current state follows actual preview view |
| Search | Modal, staggered results, no-results state | keyboard, Escape |
| Theme | Color interpolation and icon transition | reduced motion |
| Global dialogs | Enter and exit, keyboard focus containment | interrupted close guarded |

All above are fixture-level. Remaining: full real HomeView and SchoolHero integration, actual API states, route shell, true persisted selection and real focus timer. No fabricated backend success. A true touch device check and formal performance profiling are still required.
