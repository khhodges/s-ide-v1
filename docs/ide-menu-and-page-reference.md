# Church Machine IDE — annotated menu and page reference

**Checked:** 30 November 2026, against the current workspace source.

**Illustrated edition:** [Open the hierarchy with small page screenshots](../generated-artifacts/ide-menu-reference/ide-menu-illustrated.html).
The downloadable HTML edition embeds its images and works without the IDE.
Images show the initial viewport; repeated destinations share a capture.
Hardware actions are labelled rather than executed for a screenshot.

This is a navigation and responsibility inventory, not a claim that every
operation has been tested or is available on every connected board. Hardware,
server permissions, selected artifacts and current state can enable or disable
controls. Documentation describes features; it does not configure the machine.

The structure below follows the main IDE menu. “FPGA builder & test” retains
the requested grouping; its actual menu heading is **Builder**.
“Documentation” appears as **Docs**. The current menu spells Amoeba **Amobea**.

## 1. Home

- **Landing page** — Opens the site's entry page and navigation to the available
  tools. It is not a Namespace configuration or FPGA programming page.

## 2. Amoeba — Phase 1

These are separate design/demo views. Their controls must not be interpreted as
approval, installation, execution or alteration of live machine artifacts.

- **Individual view** — Presents task-oriented activities, editable task
  details, custom task creation, a review step and a synthetic demo result.
  Manages the demonstration's task inputs, not actual external transactions.
- **Thread Studio** — Reviews and edits a synthetic Thread/Transaction design:
  transactions, tuple reservations, field or JSON updates, releases, schema and
  storage accounting, intended message disclosure and checkpoint scope.
  Includes protected-layout and diagnostic explanations. Saving the design or
  reviewing a payload is not a live Thread build, send or checkpoint operation.

## 3. Code

- **Programs / Editor** — Opens the programming workspace for source editing,
  language/example selection, file import/export, compilation, diagnostics,
  saved-program actions and simulator loading through the available controls.
  Compilation, saving, simulator execution and hardware activation are distinct
  actions; editing source does not itself update the FPGA.
  - **Disassembly** — Inspects machine words for the available saved/candidate
    LUMP; visibility depends on the current artifact.
  - **Console Output** — Displays compilation messages, action results and
    execution output.
  - **Syntax** — Shows instruction/language syntax help.
  - **History** — Shows explanatory historical material.
  - **JS** — Browses simulator implementation source for reference.
- **Resume Draft** — Conditional shortcut back to the standalone starter
  editor at `/start`; appears when a resumable draft is available.
- **Math / REPL** — Opens interactive calculation and learning tools. Controls
  operate the selected calculator/demo rather than configuring a Namespace.
  - **HP-35** — RPN scientific calculation and associated trace/learning views.
  - **Abacus** — Interactive bead-based place-value calculation.
  - **Slide Rule** — Analogue logarithmic-scale calculation.
  - **Pure Math** — Interactive lambda-calculus expressions.
  - **Supporting panels** — Challenge, History, and mode-dependent How It
    Works, How to Use and Trace panels.
- **Source Library** — Browses example source scaffolds by language for use in
  the editor. Shares its host page with Logic Catalog and Lump Registry;
  browsing an example does not publish or install it.

## 4. FPGA builder & test

- **Connect Wukong** — Connection/setup workspace for the physical board:
  connection instructions, bridge downloads, programming-wizard entry points,
  proof-of-life/status and connection troubleshooting. Connection, flashing
  and application-image loading are separate operations.
  - **Connection** — USB/JTAG/UART setup, bridge connection guidance, available
    downloads and live connection/proof-of-life information.
  - **Configuration** — Explains programming versus runtime communication
    responsibilities, scripts/ports and reference connection images.
  - **Unit Under Test** — Wukong board identification and physical reference.
- **Builder** — Opens the Builder workspace and its selected/default subpage.
  This is a container/entry point, not a separate additional build operation.
- **IDE node** — Reads and saves the canonical local node name used for
  ownership checks and locally owned aliases. Changes future ownership
  interpretation; does not rename saved LUMPs, rewrite source or change the
  installed Namespace.
- **Alice / Mallory Test Lab** — Opens an isolated simulator laboratory:
  scenario selection, fixture loading, stepping/running and reset, with
  evidence about capability denial and separate Thread data. Some scenarios
  use pinned historical binaries. Results are not physical FPGA qualification.
- **Build Log** — Opens the Builder Log view for build activity and diagnostics.
  Reviewing a log is not approval to start or install a build.
- **Thread LUMP** — Designs Thread layout and storage geometry, including
  stack/heap-related allocation and tuple-definition controls. Supports local
  definition saving, validation, JSON exchange and explicit definition
  approval for matching future builds. These are not live tuple allocation
  or automatic Thread activation.
- **Namespace LUMP** — Designs Namespace memory geometry, Thread provisioning
  and Namespace-slot capacity, with layout/accounting and build-setting
  controls. Distinct from selecting application members in Namespace Design.
- **Built Namespace** — Inspects the resulting resident Namespace layout and
  contents. Has a main-menu entry even though its top tab is initially hidden
  in the HTML; do not assume it is always displayed as a normal tab.
- **Versions** — Compares reported IDE/server, GitHub, attached FPGA, bridge
  and bitstream identities; shows remote build status, release information,
  bitstream history and configuration-health advice. Reports evidence rather
  than silently aligning or upgrading components.
- **Build** / **Build Approval** — Reviews pending hardware/build configuration,
  validation and approval controls; exposes build launch/progress and vendor
  log information. A vendor build is not the same as installing its result.
- **Testing** — Physical-board status and test/control surface: bridge, board
  and boot state, available machine controls and live event information.
  Treat commands here as hardware actions, unlike private simulator controls.
- **FPGA** — **Action, not a page:** connects/disconnects the direct WebSerial
  interface using the installed serial driver.
- **Bridge** — **Action, not a page:** connects/disconnects the serial bridge
  interface; requires the corresponding driver/bridge to be available.
- **BRAM** — **Action opening a dialog, not a page:** requests a connected
  board's debug-memory read and presents returned words for inspection.
- **Devices** — Registered/calling-home board inventory, online status,
  refresh, fault-log access and available deployment controls. “Deploy All”
  is an external hardware action, not an inventory refresh.
  - **FPGA Devices** — Board list and device operations.
  - **Launch Readiness** — Test/readiness status, refresh and reset of recorded
    test statuses.
  - **Reliability** — Reliability information with board filtering and refresh;
    no separate top-level menu item.
- **Launch Readiness** — Direct menu shortcut to the Devices workspace's
  readiness tab, not another independent configuration store.

## 5. Tutorial

Tutorial pages manage lesson selection and learning activities, not hardware
configuration merely by opening a lesson.

- **Get Started** — Onboarding/checklist page with routes into initial setup,
  connection and first-use activities.
- **Slide Rule** — Lesson on logarithmic scales and analogue calculation.
- **CLOOMC Language** — Language and programming introduction.
- **Security** — Capability/security concepts and examples.
- **Threads** — Thread concepts and execution context.
- **Abstractions** — Abstraction structure and use.
- **Namespace** — Namespace organisation and capability references.
- **Secure Boot** — Boot sequence and trust concepts.
- **Loops** — Loop-programming examples.
- **Strings** — String-programming examples.
- **Contacts** — Contact-data programming example.
- **Biology of Abstractions** — Opens the explanatory technical figure/article;
  also linked from Documentation.

## 6. Namespace

- **Namespace Table** / **Namespace Design** — Selects a saved Namespace and
  manages its application composition, assigned slots/LUMPs and explicit
  binding workflow. Shows capacity information and links to Memory Glass.
  Saved selection, unsaved edits, prepared simulation and installed hardware
  are different states.
- **Development Image** — Reviews the selected saved Namespace/image through
  the development-image application, with simulation preparation and explicit
  FPGA-send controls. Run/Step prepares private simulation; FPGA Load is a
  separate action. Review is based on selected saved binaries, not automatic
  recompilation of editor text.
- **Memory Map (Glass)** — Opens the selected Namespace's Memory Glass
  visualisation for inspecting layout/occupancy and associated saved content.
  Shares the Development Image viewer infrastructure rather than introducing
  an independent Namespace configuration.
- **GT Inspector** — Groups Golden Tokens found in loaded C-lists and live
  context registers by type; refreshes the inventory and shows occurrences.
  Inspecting a token does not grant its authority.
- **Memory Dump** — Displays memory words at a chosen address and word count,
  with previous/next navigation. An inspection page, not the board BRAM command.

## 7. Simulator

- **Simulator Dashboard** — Inspects software-machine execution and state;
  simulator controls operate the prepared simulated program, not the FPGA.
  - **Context Registers** — CR capability views and links to register details.
  - **Data Registers** — Numeric DR values.
  - **Gate Log** — Capability/security-gate event information.
  - **Machine State** — Current machine/execution state.
  - **Memory Status** — Memory usage/status accounting.
- **Logic Catalog** — Browses abstractions and their metadata; shares a page
  with Source Library and Lump Registry. Opening a catalog item is not
  automatic adoption of a newer executable revision.
- **Pipeline** — Visualises the simulator's instruction-processing pipeline.
- **Trace** — Reviews execution trace records and provides trace clearing;
  clearing displayed trace is not machine reset or history-file deletion.
- **GC** — Interactive four-phase simulator garbage-collection tool, with
  phase progress and live/freed entry/word accounting. Run GC operates this
  simulated collection workflow; it is not server archive retention.

## 8. Abstractions

- **LUMP Repository** — Browses/sorts stored LUMPs, opens their inspection
  workspace, and offers creation/import and simulator-run actions.
  - **Logic** — Public logic/API-oriented inspection of the selected LUMP.
  - **Source** — Available embedded/source view.
  - **Binary** — Binary structure and word-level inspection.
  - **Run in Simulator** — Explicit action using the selected binary, not
    direct FPGA execution.
- **Mum Tunnel** — Peer-identity/pairing demonstration using an identity string
  or camera input, connection and Hello interaction; includes local key
  regeneration. This is separate from Wukong's USB bridge connection.
- **GitHub / Community** — Repository/community interaction and the available
  source-sharing/integration controls. Not the authority for installed
  Namespace membership or the identity of a running FPGA image.

## 9. Architecture

These pages explain or navigate the system; they do not alter hardware settings.

- **Instruction Reference** — Instruction encoding/operation reference.
- **Hardware Architecture** — Hardware organisation and architectural reference.
- **Site Map** — Navigation/index of IDE views and technical figures.
- **CM Simulator** — Opens the separate simulator application under `/ctmm/`;
  it is not another panel of the main IDE's running simulation.
- **Church Machine IDE** — Opens the main IDE entry URL.

## 10. Documentation

All entries below are reference, presentation or document-navigation surfaces,
not live settings or machine-operation pages.

- **ISA Reference** — Full instruction-set and capability-encoding documentation.
- **Hardware Guide** — Board setup, interfaces, registers and hardware guidance.
- **CLOOMC++ Guide** — Language/foundation, capability model and boot background.
- **API Reference** — Server endpoints and communication/protocol reference.
- **IDE Introduction** — Introductory presentation/slides.
- **Facilitator Handout** — Companion material for presenting/teaching the IDE.
- **Quick Start & Guides** — Starting instructions and related guides.
- **Biology of Abstractions** — Abstraction-model article/figure; duplicate
  destination also available in Tutorial.
- **Technical Figures** — Technical-diagram directory and linked explanations.
- **Six Laws of CLOOMC** — Separate explanatory document collection/viewer.
- **Patent Portfolio** — Portfolio index and associated documents.
- **Unified Patent Submission** — Consolidated patent document.
- **Business Plan** — Separate business-planning document.
- **Investor Deck** — Separate investor presentation.

## 11. Other pages, panels and disconnected destinations

“Disconnected” here means **absent as a direct item in the main IDE menu**.
Some are intentionally reached from another page, a toolbar or a direct URL;
their absence is not proof of a broken link.

| Destination | How reached / status | Functions and settings |
| --- | --- | --- |
| Internal IDE Home | Internal `home` view; distinct from the menu's `/` landing link | IDE overview, destination cards/chips and learning/debug entry links. |
| Namespace DNA | Home-page chip; internal `namespace-dna` view | Graph of Namespace slots and declared GT links; hover inspection and a Memory Glass link. Does not create capability grants. |
| Settings | Settings/gear controls; full-page-style dialog, not a main-menu page | User/learning profile, FPGA board preference, browser dot pet name/default issue, popup preferences, board/fault/compile notifications, family/friend entries and IDE-hierarchy status. These settings are not the same as IDE node identity or saved Namespace layout. |
| Default home-page control | Lightning-bolt control inside the menu | Chooses/clears the preferred opening view; affects navigation preference, not boot entry. |
| Step settings | Simulator toolbar popover | Walking/stepping options and instruction/boot breakpoint choices; simulation settings rather than board configuration. |
| Context-register detail | Dashboard/register selection and CR toolbar | Inspect selected capability registers and specialised CR views; not a new Namespace editor. |
| Editor view switcher | Inside Programs / Editor | Selects editor-related simulator views; does not itself replace owned source drafts. |
| Lump Registry | Third tab of Logic Catalog / Source Library | Compiled/server-stored LUMP registry and identities; no direct main-menu entry of its own. |
| Reliability | Devices tab | Board-filtered reliability reports; linked within Devices rather than directly in the menu. |
| Topology | Builder `cyberspace` tab, initially hidden | Computer/Namespace/abstraction topology design and attributes. Availability is conditional; not a normal visible top tab by default. |
| Build Details | Expandable/internal build detail panel | Additional build status/log diagnostics; not an independent build approval. |
| Startup/flash wizard | Connect Wukong page | Guided programming/connection steps. Actions can program hardware; simply viewing the wizard does not. |
| Starter editor | `/start` and `/starter`; conditional Resume Draft shortcut | Separate beginner programming workspace and its draft workflow, distinct from the main editor. |
| Getting Started guide | `/start-guide` | Separate three-step board flashing, connection and first-program guide; distinct from the IDE's Get Started view. |
| Taxi Laboratory | `/simulator/taxi-demo/index.html`; no direct main-menu entry found | Isolated two-Thread task/queue demonstration: Run, Step 2500, reset, automatic/manual time ticks, button/serial events, transmitter-ready input and output/queue inspection. Not live hardware. |
| Standalone Development Image | `/development-image/` | Standalone saved-image review surface also embedded by the main IDE; has its own smaller navigation menu. It is not a separate source of Namespace authority. |
| Switch lifecycle document | `/docs/switch-lifecycle.html`; no direct main-menu entry found | Separate lifecycle explanation/reference page, not a SWITCH configuration control. |
| Release history | Settings History control | Release/changelog information; not an update or rollback command. |

### Navigation differences and limits

- The standalone Development Image menu is a **smaller, separately maintained
  menu**, not an exact copy of the main IDE menu. For example, the reviewed
  Source Library link targets the Abstractions host view without explicitly
  choosing its Source Library tab.
- Builder tab wording differs from menu wording: **Build Log → Log**,
  **Connect Wukong → Connect**, and **Build → Build Approval**.
- Built Namespace is menu-linked despite an initially hidden tab; Topology is
  initially hidden and has no direct main-menu item.
- This inventory includes the inspected IDE views, known standalone simulator
  pages and directly identified server routes. It does not enumerate every
  document/figure URL, API endpoint, generated preview or development sandbox.
- Descriptions were checked from source, not by clicking commands, running
  simulations, connecting a board or changing saved settings.

## Source basis

- Main menu, views, panels and controls: `simulator/index.html`.
- View navigation: `simulator/app-shell.js`.
- Serial/BRAM actions and settings: `simulator/app-run.js`.
- Builder/layout controls: `simulator/builder.js`,
  `simulator/app-lump-editor.js`, `simulator/development-image-view.js`.
- Phase 1 views: `simulator/amobea/src/main.tsx`, `IndividualView.tsx`
  and `ThreadStudio.tsx` in the same directory.
- Standalone demonstrations: `simulator/starter.html`,
  `simulator/alice-mallory-lab.html`, `simulator/taxi-demo/index.html`.
- Separate image-viewer menu: `artifacts/development-image/src/IdeMenu.tsx`.
- Standalone serving routes: `server/app.py`.
