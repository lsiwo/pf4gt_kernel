<div align="center">

<img src="branding/reos-banner.svg" alt="Re:OS by lsiwo — Freedom to compute. Power to evolve." width="100%">

# Re:OS

**Freedom to compute. Power to evolve.**

*Свобода вычислений. Сила развития.*

[![Source checks](https://github.com/lsiwo/pf4gt_kernel/actions/workflows/source-checks.yml/badge.svg)](https://github.com/lsiwo/pf4gt_kernel/actions/workflows/source-checks.yml) [![Common compile](https://github.com/lsiwo/pf4gt_kernel/actions/workflows/common-612-compile.yml/badge.svg)](https://github.com/lsiwo/pf4gt_kernel/actions/workflows/common-612-compile.yml) [![Re:SU policy](https://github.com/lsiwo/pf4gt_kernel/actions/workflows/resu-policy.yml/badge.svg)](https://github.com/lsiwo/pf4gt_kernel/actions/workflows/resu-policy.yml)

[Specification](docs/TECHNICAL_SPECIFICATION.md) · [Architecture](docs/reos-architecture.md) · [44 technologies](docs/technology-names.md) · [Brand assets](branding/README.md) · [Roadmap](#roadmap) · [Licensing](LICENSE.md)

**RESEARCH / PRE-ALPHA** · Linux 5.10 R1 candidate / 6.12 research · ARM64 · POCO F4 GT · GPL-2.0-only project-authored material

</div>

---

## R1 target: existing Android 17 ROM on POCO F4 GT

The owner-supplied BEPADAAN 5.10.256 binary is the reference; pinned ingres 5.10.272 is a provisional same-series candidate. Preserve the existing custom Android 17 ROM and all working functions. 6.12 and newer ports remain separate research, not first-release defaults. [ROM compatibility contract](docs/ingres-rom-compatibility.md). Exact ROM build and running kernel/KMI still need evidence. No flashable release.

## First downloadable Re:Kernel research build

**Rejected for device use: owner reported bootloop.** Do not retry this binary. [Strict 5.10.269 recovery lane](docs/ingres-269-recovery.md) now takes priority.

- [Raw ARM64 Image package (5.10.272 ThinLTO)](https://github.com/lsiwo/pf4gt_kernel/actions/runs/47908587464/artifacts/16101951107) — successful build, archive 19,794,700 bytes.
- [Same-run paired ABI and package verification](https://github.com/lsiwo/pf4gt_kernel/actions/runs/47913160035/artifacts/16101748270) — successful independent verification.
- [Local ROM preflight instructions](docs/ingres-rom-compatibility.md#unified-offline-r1-preflight).

**Do not flash.** This is a research binary, not a boot.img, installer or validated release. GitHub artifacts expire; the linked build and verification runs retain their status. The next required evidence is from the owner's actual installed ROM and device.

## Vision

Re:OS is an experimental operating-system project exploring a portable, efficient computing platform across different classes of devices. We start with the POCO F4 GT and Redmi K50 Gaming (codename **ingres**, Snapdragon 8 Gen 1 / SM8450), then expand only as verified hardware and software support permits.

The aim is sustained performance per watt, smooth frame delivery, reliable device functionality and a modular architecture for future Android, Linux and Windows application compatibility and AI workloads.

> [!WARNING]
> **No bootable Re:OS ROM or validated Re:Kernel release is available.** This repository contains research prototypes, experimental patches, build tools and documentation. Do not flash development artifacts. Compatibility, performance, root integration and temperature goals are not yet demonstrated on hardware.

## Our ecosystem

<p align="center">
  <a href="branding/README.md"><img src="branding/components/kernel.svg" width="31%" alt="Re:Kernel — Linux/GKI-based kernel integration"></a>
  <a href="branding/README.md"><img src="branding/components/su.svg" width="31%" alt="Re:SU — Owner-controlled privilege subsystem"></a>
  <a href="branding/README.md"><img src="branding/components/ai.svg" width="31%" alt="Re:AI — Isolated heterogeneous AI runtime umbrella"></a>
</p>

<p align="center">
  <a href="branding/README.md"><img src="branding/components/runtime.svg" width="31%" alt="Re:Runtime — Application compatibility umbrella"></a>
  <a href="branding/README.md"><img src="branding/components/adapt.svg" width="31%" alt="Re:Adapt — Adaptive resource orchestration umbrella"></a>
  <a href="branding/README.md"><img src="branding/components/core.svg" width="31%" alt="Re:Core — Capability graph and system service contracts"></a>
</p>

[Explore all 44 component logos and the brand kit →](branding/README.md)

### Designed toward eight goals

| Principle | Engineering commitment |
| :-- | :-- |
| Freedom & accessibility | Owner control, open-source development, inclusive interfaces |
| Speed & capability | Responsive interaction and modular compatibility |
| Performance & efficiency | Sustained frame delivery and measurable energy per workload |
| Quality & future scale | Reproducible verification, safety and extensible platform architecture |

These are design commitments, not measured outcomes or promises of universal support.

## Platform architecture

```mermaid
flowchart TD
    OS["Re:OS • System services & UI (planned)"]
    AI["Re:AI • Compute runtimes (planned)"]
    RT["Re:Runtime • App compatibility (planned)"]
    SU["Re:SU • Owner-authorized privileges (design)"]
    AR["Re:Adapt • Research prototypes"]
    K["Re:Kernel • Linux / GKI"]
    HW["Hardware layer • SM8450 / ingres"]
    OS --> AI
    OS --> RT
    OS --> SU
    OS --> AR
    AI --> K
    RT --> K
    SU --> K
    AR --> K
    K --> HW
```

| Component | Purpose | Current state |
| :-- | :-- | :-- |
| **Re:Kernel** | Kernel, drivers, resource efficiency | Linux 6.12.81 common Image/modules compiled and 111 modules audited; priority 5.10 ROM diagnostics |
| **Re:SU** | Explicit owner-authorized privilege management | Re:Consent host tests passed; Nova not integrated |
| **Re:Core** | Capabilities, services, platform abstraction | Host-side registry and ADB inventory tests |
| **Re:Adapt** | Frame pacing, power, thermal prediction | Offline prototypes; synthetic tests only |
| **Re:AI** | CPU/GPU/NPU/DSP computation | Planned |
| **Re:Runtime** | Android/Linux/Windows app compatibility | Planned |
| **Re:Shell / Re:Update / Re:SDK** | UI, update/recovery and developer tools | Planned |

## Technology family

Our internal working names identify project components, not ownership of upstream code. See the [complete technology registry](docs/technology-names.md) and its [machine-readable version](docs/technology-names.json). Trademark clearance pending.

| Technology | Focus | Evidence |
| :-- | :-- | :-- |
| **Re:Pulse / Re:Prism / Re:Cache** | CPU, GPU, memory | Historical Linux 5.10 experiments |
| **Re:Glacier / Re:Balance** | Thermal prediction and adaptive budget | Offline models, CI tested |
| **Re:Watt / Re:Rhythm / Re:Vault / Re:Link** | Power, latency, storage, network | Research / planned |
| **Re:Sense / Re:Calibrate / Re:Replay / Re:Endurance** | Telemetry, calibration, replay, endurance evidence | Research tools, synthetic tests |
| **Re:Atlas / Re:Probe** | Hardware capabilities and observation | Host prototypes |
| **Re:Consent** | Owner-authorized decision model | 16 host tests passed; no root enforcement |
| **Re:Forge / Re:Weave / Re:Tree / Re:ABI / Re:Origin / Re:Verify** | Build, source provenance and validation | Research infrastructure |
| **Re:Model / Re:Tensor / Re:Dispatch** | AI model and execution layers | Planned |
| **Re:APK / Re:ELF / Re:PE / Re:Render / Re:Translate** | Application compatibility layers | Planned |

## First device

| | |
| :-- | :-- |
| Device | POCO F4 GT / Redmi K50 Gaming |
| Codename | ingres |
| SoC | Qualcomm SM8450 (Waipio) |
| CPU architecture | arm64 |
| Primary research base | Android16-6.12 / Linux 6.12.81 |
| Comparator | Linux 6.6; historical Linux 5.10 |
| Future feasibility | Android17-6.18 and newer compatible technologies |

Targets include preserved camera, display, touch, gaming triggers, audio, modem, connectivity, charging and suspend; 180-minute gaming at a measured surface-temperature target of ≤40 °C under defined test conditions; and improved sustained frame pacing and energy/frame. These are **acceptance targets**, not test results. Never disable thermal protection, emergency shutdown, SELinux or authorization to obtain benchmark results.

## Engineering status

| Check | Evidence |
| :-- | :-- |
| Historical 5.10 patch applicability and models | [CI](https://github.com/lsiwo/pf4gt_kernel/actions/runs/47787001783) |
| Native DTC and synthetic overlay merge | [Passed CI](https://github.com/lsiwo/pf4gt_kernel/actions/runs/47792125381) |
| Real Kleaf DTC and Waipio unconfigured graph | [Passed CI](https://github.com/lsiwo/pf4gt_kernel/actions/runs/47803808246); configured BSP analysis pending |
| Capability graph, baseline probes, module audit tests | [Source checks](https://github.com/lsiwo/pf4gt_kernel/actions/runs/47793136208) |
| 6.12 common compilation | [Successful common build](https://github.com/lsiwo/pf4gt_kernel/actions/runs/47833617877) — Image/modules, Rust, BTF; no device boot |
| Device boot, ROM, Re:SU, KMI and sustained gaming | Not validated |

The [release gates](docs/release-gates.json) remain authoritative. CI research success is not hardware certification.

## Roadmap

| Stage | Goal | Status |
| :-- | :-- | :-- |
| R0 | Architecture, source locks, experimental kernel patches, offline models and host validation | Ongoing |
| R1 | Reproducible kernel build, Qualcomm BSP/DT and module validation, Re:SU, hardware testing and rollback | Blocked |
| R2 | First Re:OS preview for ingres; adaptive runtime and basic compute | Planned |
| R3 | Expand AI backends, application compatibility, services and SDK | Planned |
| R4+ | Independent OS services and additional architectures/devices | Planned |

## Explore the repository

| Directory | Contents |
| :-- | :-- |
| [branding/](branding/) | Master vector identity, all component marks, palette and guidelines |
| [docs/](docs/) | Technical design, experiments and validation criteria |
| [sources/](sources/) | Pinned external source revisions, not bundled dependencies |
| [patches/](patches/) | Historical 5.10 kernel experiments |
| [research/](research/) | Portable research prototypes |
| [reos/](reos/) | Host-side Re:OS platform contracts and tests |
| [tools/](tools/) | Build, calibration and validation tools |
| [.github/workflows/](.github/workflows/) | Research CI |

Start with [the Russian technical specification (v1.4)](docs/TECHNICAL_SPECIFICATION.md), [modern source selection](docs/kernel-base-selection.md), [6.12 build preparation](docs/ingres-612-build-prep.md), [Re:SU design](docs/resu-architecture.md) and [historical technical index](docs/technical-index.md).

## Development & security

Read [CONTRIBUTING.md](CONTRIBUTING.md) before submitting code. Report vulnerabilities according to [SECURITY.md](SECURITY.md). No supported production versions exist yet. Do not submit personal device identifiers, private keys or proprietary vendor binaries.

## Open source & credits

Project-authored material in this repository is offered under **GPL-2.0-only**, to the extent its contributors have rights to license it. Existing upstream material retains its applicable license and copyright. See [LICENSE](LICENSE), [license scope](LICENSE.md), [third-party notices](NOTICE.md) and [release compliance checklist](docs/RELEASE_COMPLIANCE.md).

This independent project builds on work by Linux kernel contributors, AOSP, LineageOS, Qualcomm Innovation Center, Intel, Sony Open Devices, Ingres-lab, Ingres-Centre, SukiSU Nova and other upstream contributors. Not affiliated with or endorsed by those organizations. Product names identify compatibility targets, not ownership or endorsement.

No proprietary firmware or corresponding-source obligations are waived by this notice. No upstream binaries are offered as a Re:OS release.

---

<div align="center">

<img src="branding/reos-mark.svg" width="78" alt="Re:OS mark">

**Freedom to compute. Power to evolve.**

*Research first. Verify before release.*

</div>
