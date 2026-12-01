# Extended planning prose audit — 2026-11-30

Completed read-only review of current disk at `D:/AQ`, HEAD `31c72fee908cc21a1d01162e148d05a5651f4cc6` with an existing dirty worktree. All evidence for this extension is under this TEMP directory. No source files were edited.

**Full semantic coverage: 48/48 authored Markdown files, 5,340 lines, in 75 bounded numbered chunks.** Every chunk has an explicit reviewer read confirmation; full reading is not inferred from hashes or extraction. The persisted ledger distinguishes prior-context reading from final continuation confirmations. All 60 scoped file hashes match the initial inventory, including all 48 prose snapshots, and there are no scope additions/removals.

| Scope | Authored files fully read | Lines |
|---|---:|---:|
| `plans` | 20 | 3392 |
| `docs/superpowers` | 3 | 434 |
| `.superpowers` | 25 | 1514 |

**PLAN-01 — Low — conflicting CO₂ gate constants.** `plans/261106-0950-fix-dl-models-limitations/plan.md:44` defines `sigmoid((CO2-760)/25)`, whereas `:80` defines `sigmoid((CO2-720)/15)`. The corresponding `docs/superpowers/plans/2026-11-06-fix-dl-models-limitations.md:44` and `:80` both use `720/15`. The trigger is following the ignored plan's interface formula instead of its implementation instructions; the consequence is ambiguous calibration and Python/C++ parity fixtures. This establishes a documentation contradiction, with no present runtime defect inferred.

The isolated math probe confirms the full RH/CO₂ gate differs at RH=40%, CO₂=760 ppm: `0.501236312` versus `0.935191475`. Remediation: mark the ignored copy superseded or align both formulas to one chosen contract, with numerical fixtures near the transition. Current line text is saved in `verified-anchors.json`; nine probe cases and the executable probe are included.

No additional substantive contradiction was verified in this extension. Different dated architectures, the November 4 versus November 6 gate evolution, and AQ_Lite plans explicitly scoped to E:/AQ_Lite were not counted as current D:/AQ defects. Historical PASS claims and performance estimates were read as assertions, not proof; internal task completion statuses were not re-audited.

**Verification and limits.** The math probe passed; ledger range/confirmation checks and final 60-file hash comparison passed. No project test suite, firmware build, browser run or training was executed for this planning extension. Earlier firmware evidence remains in the parent directory and is not duplicated here. The coordinating reviewers own other docs outside this scope. Twelve auxiliary diff/config artifacts have inventory/hash coverage only; internal `.agents` was excluded. There are no remaining authored-prose read gaps in the assigned scope.

Reproduce the evidence checks in PowerShell:

```powershell
python 'C:\Users\LEGION\AppData\Local\Temp\aq-comprehensive-20261130-firmware\20261130T155825221Z-47091d78\planning-audit\gate_formula_probe.py'
python 'C:\Users\LEGION\AppData\Local\Temp\aq-comprehensive-20261130-firmware\20261130T155825221Z-47091d78\planning-audit\finalize_planning.py'
```

`read-ledger.jsonl` contains every scoped path, byte count, SHA256, line count, semantic status, read ranges, chunk IDs and reviewer notes. `coverage.json` contains aggregate coverage; `checks.json` records commands/results; `file-manifest.csv` provides a compact importable manifest. `source-readthrough.txt` and `snapshot/` preserve the read material. Line counts use decoded `splitlines()`; UTF-8 BOM and UTF-16 BOM are handled explicitly.

**Authored files fully read**

| Path | Lines | SHA256 |
|---|---:|---|
| `plans/261101-1905-tinyml-edge-sensor-box/plan.md` | 142 | `dc6152047e904ab1559a1361ae068b5591a537907f407163622833604ffd93d6` |
| `plans/261102-1044-multisensor-ai-training/plan.md` | 121 | `413161c6fe10b74581ace92772f7ecb7c878a4e56076711d5de6962df2b03126` |
| `plans/261104-1125-fix-ai-models-bugs/plan.md` | 240 | `4a070006c64a0000bf1360e996af5da6d00c6a372ed6a45f5b383a6d65de1345` |
| `plans/261104-2044-deep-learning-upgrade-4-phases/plan.md` | 287 | `14a755ce924ce75a60600f54042c419e75aa7430c5be8e93095b2a2ff1f8e096` |
| `plans/261106-0950-fix-dl-models-limitations/plan.md` | 176 | `43ba65de3524375dddd03627cabc69a56f1e9bfe175d64144f544dda2400afe1` |
| `plans/261106-1239-fix-train-all-central-ai/plan.md` | 53 | `4a0687dd30dac6d1c4372544cc6498c0f51e0d480ef39ef53362b46ec0d642ab` |
| `plans/261108-1740-esp32s3-fw-15min-duty-cycle/plan.md` | 14 | `c1604096b2862fe202d14040b5a1634ab1484e74c29a44ce7d2da5e1a02c7166` |
| `plans/261108-1805-v5-prototype-forecast-heatmap/plan.md` | 147 | `2f82ee892909b2fb1e40442c90b00820ce15d922af15b0a1d7762e67677fc38d` |
| `plans/261108-2245-esp32-burst-sampling-denoise/plan.md` | 61 | `fa270381bfaf0c13ac4486c9268f1685522dd27f314c2c91920e79971be08e1d` |
| `plans/261108-2325-web-dashboard-map-v5/plan.md` | 92 | `675095f5e5c21b77cfc41904fdd48bd419b3307fa54fbbe6c78e7b6c166e0aac` |
| `plans/261109-0030-esp32s3-platformio-sht40-hw-integration/plan.md` | 53 | `4255bc63a60ea7ed91c72a163f1534639a468bec1d1450762daa3ee9b2f7a39e` |
| `plans/261109-0040-esp32-st7789-lcd-spi-driver/plan.md` | 53 | `a64d3a7173e2022fe35f0dfce5ddec4b73e831f8c9774da8c9ee13dc0faca4b7` |
| `plans/261110-1840-create-aq-lite-project/plan.md` | 66 | `5443910c9bcc2ad40b3e4ab582dae7b0b724084c8f5f282ebc48b08779475de1` |
| `plans/261110-1848-student-model-cutdown/plan.md` | 394 | `8de10263b57b09254939717ae875e43bfdc66e3475d974884600433b7cb33467` |
| `plans/261110-1909-student-edition-sweet-spot/plan.md` | 401 | `152c41fcc53ada25053ad5a8bc069c0c4ccfc3ff1f701e360d1d0eb6a8d75a27` |
| `plans/261113-2250-dashboard-redesign-dark-monochrome/plan.md` | 238 | `196f11d300d8fd7d8f783c24063fed6db4f3ea647c04f57a31b772f1af1b9352` |
| `plans/261114-1435-mobile-responsive-theme-toggle/plan.md` | 438 | `64091c991e8894a0f9525e1fb98860941946d5fa358753a51aa2dc58a58faa92` |
| `plans/261114-1645-mobile-map-chart-optimization/plan.md` | 316 | `79f4603a66a587f86e2bcfce72864dcde88c5a15d8b0b77fdb7d387b17f3321e` |
| `plans/261117-2125-fix-audit-findings/plan.md` | 72 | `5203eae9cdf4148e21b5c3396078fdcba20d35f119a6a4ba6a468dcd27e3c053` |
| `plans/reports/cook-261109-0055-software-progress-report-v5.md` | 28 | `6e9939fd3903b8897440206b799fa378033b8c6760b9af8038fe32836ba6455b` |
| `docs/superpowers/plans/2026-11-06-fix-dl-models-limitations.md` | 176 | `a3d45a4fd66b19410346bd5710ed160390d9a5f008e4c178bde472db9f0454e8` |
| `docs/superpowers/plans/2026-11-08-esp32s3-fw-and-15min-duty-cycle-plan.md` | 188 | `832269416b76a797103422c312623382a6d8098d9774197673ab575cf684d213` |
| `docs/superpowers/specs/2026-11-04-deep-learning-upgrade-design.md` | 70 | `d632de23ac810da8b0063d754bbf7912f21ad1fe4eb49e01d5edd3554f436b8b` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/progress.md` | 33 | `e873a8559f462c08b27b0b52c64fbfc3a4527606df2ccf14a4ecc3d6a6d2196c` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-1-brief.md` | 41 | `dd0a56cfa6ccc04993cb571d42886d0b2bda934a858f5c4684579660d020326b` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-1-report.md` | 94 | `396a7602f4004546c7e1f7c06065fb3430db620d389f4ea944e9359ff3accc4d` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-2-brief.md` | 61 | `a4fda87097aac4ebe07cc0dc216fcab357cf0f6fb0ad290b2ffaf5d853622cde` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-2-report.md` | 113 | `037cf41b757736f4ca7cd287b8b07be52f6eb46d84f73f053edec59c6f055230` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-3-brief.md` | 62 | `cc9237e40e3584b218d30a84b102d0f4cf59eddac166572674b9bcd5d0351b49` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-3-report.md` | 132 | `696064b85f9a9b50d00a20ee19d0c14430f07d5c3c167b27ca0338f268a91f37` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-4-brief.md` | 28 | `c912749c9bcc4e372f5eaa0369c2d14a519600d4ecb8fa745bc69472dbab103f` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-4-report.md` | 103 | `688feecb804705b65d83974f91ec965c104a49de0e171361bfa441abc4b4fa61` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/progress.md` | 30 | `5d1d733ebddd0e9e7b205fe4a098a567d0b347d80aeec0790d1c634df0498cf5` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-1-brief.md` | 70 | `012ad8a07c7a1a34d5c4606d640cd3b794bcbd16afc411ca3e8d439d3333dfb7` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-1-report.md` | 44 | `fb3d7ee48e58c7dcdc942aa6fba6bafb4caf231e7b2eec93be206f81f9d703b6` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-2-brief.md` | 52 | `5c8a2718b04885b717cf2bb3310a59692cc81986dfc9ef3ed120054797825e03` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-2-report.md` | 46 | `30f70eb701d8ea33d0ef7d1c46a8e3b27c9b0d389272c1b440bdc27caa019943` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-3-brief.md` | 53 | `5bc65d89060167241384ba5ee90488f4128e67c7fbf4db5d45019c370a257352` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-3-report.md` | 50 | `4cf983c83f67d8bc0ef321694af5486c17c518a572a63b379471609350b4cf0d` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-4-brief.md` | 40 | `4de6b85d86d60badb6ff40242deb290ec149ed5310448437c5fa71429f4b1bea` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-4-report.md` | 99 | `f7334761b6fd11e5d3bf1acd1f984c95494781095994622f1a6a3468f078c207` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-5-brief.md` | 40 | `1f2ea9d70a20b8395758573226df675d73fea44650abea0f4b33393047a2c99a` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-5-report.md` | 110 | `258cdd0dd8b39cc427887c84936df5bbe89596989be10a59a98473d44fc17b1a` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-6-brief.md` | 21 | `2ece505e91a02b0ed0f5657792e965aae8a50cc14030ac18e7147965cc68aa34` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-6-report.md` | 131 | `f1a94bc9cfacd3e2374a2f9c2d6110494b855a2b276563fa608efe61e2d3825f` |
| `.superpowers/sdd/261108-1805-v5-prototype-forecast-heatmap/progress.md` | 10 | `ed8ea05a992bccb49bc675320887b4c2ecaab514871eec51d99bcb6cf2c3e7aa` |
| `.superpowers/sdd/dashboard-redesign/brief-task-1.md` | 37 | `95c1956613d52130b5279f19b4a4fdc18c6c5af7a8428c7ff4baa258819e9e96` |
| `.superpowers/sdd/dashboard-redesign/progress.md` | 14 | `66ec8cc0265b3eacde79018b08463645ed0af62235e8c2013e36daa3d430162b` |

**Auxiliary inventory only — not semantically read**

| Path | Lines | SHA256 |
|---|---:|---|
| `.superpowers/sdd/.gitignore` | 2 | `240a3e0d37d2e86b614063f5347eb02d4f99ca6c254de6b82871ff8d95532a7d` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/final-review-package.diff` | 3395 | `82e99642ccecbd803b905be5d9716201ba01d481a3236fbf5983fb77dae573b1` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-1-review-package.diff` | 1130 | `65bc2c2edafb21b07d5d31fb57f43d14dcb0072d0a4b45c14a065bfc4a7fb9bc` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-2-review-package.diff` | 760 | `06de8fea07a2198431b35f400ffd5197cd39328812245190aa2b11f858386f17` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-3-review-package.diff` | 900 | `b6bbd7d00724dd461553f52e6424d48d0d97f448f701c462b354ef243366904b` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-4-review-package-utf8.diff` | 636 | `f16488c6e624ade9c800cbf7eed65cf428650f68436cd86c84a9a738488583ee` |
| `.superpowers/sdd/2026-11-08-esp32s3-fw-and-15min-duty-cycle/task-4-review-package.diff` | 636 | `40a688ce2c3a5d5af2ef1feaa6be0c9122e8c002706f962552c34dfd87787de2` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-1-diff.txt` | 413 | `f3062bb2728b51aad129550959e096e87249150bb8ee0d6e730b2dcaf2b11845` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-2-diff.txt` | 1082 | `76da1bd53a0334b2e19e8c3a75eb25b3a81cd2d2f2a55fde8db7c410af3ec016` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-3-diff.txt` | 419 | `e3b245208fca471e6f9033123da01c937ed1d803a03df02680d2974e943a4896` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-4-diff.txt` | 1264 | `385f9ae5fc4b2a4c1d629fc715477223b4fa0750ea23ca9bb131e452e0ffbee6` |
| `.superpowers/sdd/261104-1125-fix-ai-models-bugs/task-5-diff.txt` | 349 | `3539969848b750d2ec6b951d866be1c17b5b79ebfa92b731750b0e93f46ac777` |
