# FOUR SIGNS · Phoenix Feather Refinement X

独立实验候选，不覆盖任何正式资产或 `main`。

## Source
- Retained GitHub Actions artifact: `four-signs-mint-realistic`, run `49359075963`.
- Source file: `fire-phoenix-bird/fire-phoenix-bird.glb`.
- License: CC0-1.0; build checks the adjacent `manifest.json` SHA-256 and license.
- The exhibition baseline applies `doubleSided=true`; the builder repeats that correction. Geometry SHA is recorded separately.

## Build
```bash
python -m pip install -r requirements.txt
python build_zhuque_feathers.py --input assets/mint/fire-phoenix-bird/fire-phoenix-bird.glb --manifest assets/mint/fire-phoenix-bird/manifest.json --output out/ZHUQUE-FEATHER-REFINE-X.glb --report out/build-report.json
python validate_glb.py --input out/ZHUQUE-FEATHER-REFINE-X.glb --report out/validation.json
```

The candidate retains the original phoenix body and PBR maps, adds independent 3D feather vanes across both wings (front/back) and five curved tail plumes. This remains an art candidate, not a production-ready asset.

## Gate status
- Q0: retained source artifact, CC0 manifest and SHA provenance checked.
- Q1: structural GLB/geometry checks run by `validate_glb.py`; no claim of watertightness or global self-intersection proof.
- Q2: art review remains human/visual; multi-angle software renders are evidence, not approval.
- Q3: embedded PBR/UV structure checked; target Three.js browser rendering remains separate.
- Q5: Khronos validator and target-browser re-import are not claimed.
- Q6: browser GPU/mobile performance is NOT_RUN.

## Xuanwu decision
High-detail separate tortoise+snake compositions were rejected in local multi-angle review: the snake read as a belt/raised coil and obscured or floated relative to the shell. UV-mask scute experiments selected snake-coil faces, so they were rejected. Keep the original integrated Xuanwu as the comparison baseline; do not reuse those failed composites without a new contact design.
