# Test fixtures

Everything here was made for the tests. Nothing comes from the game.

- `src/v1` and `src/v2` hold two small test scripts written for sf-pex-tools (MIT). `Alpha` uses a struct, a guard
  (`LockGuard`, `TryLockGuard`) and `GetAllMatchingStructs`. `Beta` uses property groups, a full property and a
  state. `v2` changes one number in Alpha (`100` to `250`) and adds a comment to Beta.
- `pex/a1` and `pex/a2` are two compilations of `src/v1`. They are the same code, but their bytes differ.
  `pex/b` is `src/v2`.
- `src/summary` holds two more made-up scripts for the `summary` tests: `PexDoor` extends `PexDoorBase`, handles another
  script's event and builds its call arguments from other values. `pex/summary` is its compilation.
- `src/summary-changed` is a changed copy of `src/summary` with one more script, `Window`, for `summary --against`.
  `pex/summary-changed` is its compilation, and `pex/summary-changed-optimized` the same with `-optimize`.
- `src/array-type` holds `Shelf`, a made-up script that tests which type an array has (`akThings is Form[]`).
  `pex/array-type` is its compilation.
- `src/details` and `src/details-changed` hold two versions of `Lamp`, a made-up script, that differ in small ways.
  `pex/details` is compiled with `-optimize` and `pex/details-changed` without.
- `src/read-only` holds `Sign`, a made-up script with read-only properties. `pex/read-only` is its compilation.
- `src/renamed` holds `Lantern` and `Torch`, one made-up script under two names, which names its own type in many
  ways. `pex/renamed` is its compilation.
- `model` holds a made-up model, a table with a mug and a label (`meshes/made/table.nif` and its `.mesh` files), for
  `model_render.py`. `make_model.py` writes it, and a test checks that the files match.
- `a1.ba2` and `b.ba2` are `pex/a1` and `pex/b` packed with Archive2 (general archive, version 2).

They were made on 2026-11-18 (`Window` and the `array-type` set on 2026-12-21, the rest
of the `summary` sets, the `details` sets, the `read-only` set and the `renamed` set on 2026-12-22) with the Steam Creation Kit's `PapyrusCompiler.exe` (no `-release`, and
no `-optimize` except where named)
and `Archive2.exe`, using `make_fixtures.py`:

```
python -I tests/fixtures/make_fixtures.py --tools "<Starfield>\Tools" --imports "<Bethesda's Scripts\Source>"
```

The compiler needs Bethesda's script sources as imports (from `Tools\ContentResources.zip`). They're used only
while compiling and aren't copied here. Rebuilding gives different `.pex` bytes every time (that's what the tool
is for), so the checksums below change if you rebuild.

```
fd67426d88afc48a00f7cf2114086c9f9b398e0cee036ff32c02e408763fb493  a1.ba2
22dd420f75f87fbefef7e7abec4fbd4649a7731dfeeb6aef7031b29e7e91e433  b.ba2
593000b5b3016a7fcee3320703f728724154dfdd192dd894b4e7d6178886bf67  pex/a1/SfPexToolsTest/Alpha.pex
8a69720f6439e1c7ea370040ce71bb1dd692d30fea4f868895f62892d71e9b4c  pex/a1/SfPexToolsTest/Beta.pex
672986cd63727b71bbd5a471e17712feeccda82ae85080009e438450b5ba7335  pex/a2/SfPexToolsTest/Alpha.pex
42e8c6131b5e88aa7360cefeae01605e4eb7a86b3550bf85fc0444bbd4ffecec  pex/a2/SfPexToolsTest/Beta.pex
10c3af28f218ee0da292e2918ffabc7b91707709f08ed0368cf516bb1c1f71f6  pex/b/SfPexToolsTest/Alpha.pex
547b66bb2754b80d720b06d81fe395eaae1bd50f3df27ba8a50dd0b9f2b2ebd1  pex/b/SfPexToolsTest/Beta.pex
e2fe00de9af702403d0555e4984564f5ced96fa4dd94e9dc1ec7f02a7c746c1b  pex/array-type/SfPexToolsTest/Shelf.pex
3397e5ffc913ffd7fb0e5c0d0c42b8569c74dcb052686359ba5bc3181708361e  pex/details/SfPexToolsTest/Lamp.pex
51890667efcd5626709ee45defb6abed0c56e48aa5d303a4bb511c28edfa40c8  pex/details-changed/SfPexToolsTest/Lamp.pex
4ce4a443a0ece71cf34478a7bec532dc61714523baf9f2eeec36d84fc8fa0705  pex/read-only/SfPexToolsTest/Sign.pex
73792a2e044bb8ef5679fcf86f042ad9f78616b42aa8e7f4fa82362c6044c03d  pex/renamed/SfPexToolsTest/Lantern.pex
3190f57f8e382210de0940498830592ca6f7d3fbd167caac277b7d59499c04e3  pex/renamed/SfPexToolsTest/Torch.pex
3aa5197cb8b069750851c54270093b501b8b353b3f7793e5b2779ef8f6e7fb73  pex/summary/SfPexToolsTest/PexDoor.pex
40ae2a40d77a9f880c11ae09ec780ad2fe3450ede10194b9fb03c6169bdb865b  pex/summary/SfPexToolsTest/PexDoorBase.pex
f07344888e757b3c3ae6098b1c7e25717516723b7c31d193606ab077ad024bc9  pex/summary-changed/SfPexToolsTest/PexDoor.pex
5a65ade4198e6d2ae5af4a23231cbfad99768ce35fd04d8b6868dce50524ab09  pex/summary-changed/SfPexToolsTest/PexDoorBase.pex
0285509d9b2ac53d749bdc03cd834f3e616dda8948685b6bb1769410315745fc  pex/summary-changed/SfPexToolsTest/Window.pex
cf7fb3e711005ce364c4d65eae4429045089b54e6b3f3a6158dfc8e6fda8d70a  pex/summary-changed-optimized/SfPexToolsTest/PexDoor.pex
f9b219505f48c4225dad6c202a102129eaf7375caf06e9c4a7e7b88482211695  pex/summary-changed-optimized/SfPexToolsTest/PexDoorBase.pex
f42b51579cf9963511453a975bff50298522c64627766e7f26b08bf568657a9b  pex/summary-changed-optimized/SfPexToolsTest/Window.pex
```

Other archive kinds (LZ4, stored, version 1 and 8, textures, damaged archives) are built during the tests by
`tests/ba2_writer.py`.
