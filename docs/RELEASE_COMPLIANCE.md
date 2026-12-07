# Release compliance checklist (required before any binary or ROM distribution)

Status: **blocked**. No production binary release is approved. A README disclaimer does not create legal permission.

- [ ] Identify every delivered file, dependency, module, firmware, toolchain component and third-party asset; record exact revision, license, author notices, provenance and distribution rights in a release-specific SBOM.
- [ ] Resolve conflicting or absent licensing, including Nova kernel vs userspace, external Qualcomm modules, device trees, vendor files and any binary reference archive. Public availability is not permission. Obtain rights or omit components.
- [ ] Retain complete original copyright, SPDX, LICENSE/COPYING and required NOTICE notices. Document changes and dates to GPL-covered files.
- [ ] For GPLv2 executable distribution, provide complete corresponding source by a valid GPLv2 section 3 method. Prefer publishing the exact corresponding source with the binary at equivalent access, including build scripts, configs, patches and interface definitions as applicable. A link to an unrelated upstream branch is insufficient.
- [ ] For GPLv3 components, comply with their separate conditions, including corresponding source and installation information where applicable. Keep incompatible combinations out of GPLv2-only kernel derivatives without a valid licensing basis.
- [ ] For Apache-2.0/BSD/MIT and other components, preserve required attribution, license text, modifications and NOTICE where applicable.
- [ ] Verify rights to redistribute firmware, HAL blobs, codec components, fonts, model weights, icons, drivers and SDK redistributables. Exclude Google proprietary apps/services, Microsoft code and other closed components unless licensed. Assess patent and trademark risks separately.
- [ ] Check project/product name clearance in intended jurisdictions; no claim of official endorsement. Do not use third-party logos without authorization.
- [ ] Audit privacy, security, export/regulatory obligations where relevant and applicable consumer rights; disclaimers do not eliminate statutory obligations.
- [ ] Review the release artifact, source archive, manifest, hashes and recovery instructions. Pass all technical release gates, independent license review and owner approval.

This is a release process, not a certification or legal opinion. No license file can guarantee immunity from claims. Consult qualified counsel for actual redistribution rights and complex license compatibility.

References: [Linux licensing rules](https://docs.kernel.org/process/license-rules.html), [GPLv2 text](../LICENSE), [FSF GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html), [AOSP licenses](https://source.android.com/docs/setup/contribute/licenses), [SFLC compliance guide](https://softwarefreedom.org/resources/2014/SFLC-Guide_to_GPL_Compliance_2d_ed.html).
