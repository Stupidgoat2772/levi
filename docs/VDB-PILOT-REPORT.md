# VDB Pilot Report — Genesis + John (Stage 1: spine + dedup + invariants)

**Word occurrences (Gen+John):** 36,683 → **deduped surface vectors: 9,847**
**Lemma occurrences:** 36,675 → **deduped lemma vectors: 2,758**
- **Genesis**: 20614 word occurrences parsed, 19969 with gloss relata (tier 2)
- **Genesis** verse chunks (existing 31K table — one per verse; true pericope layers pending morphhb פ/ס + SBLGNT paragraph ingest): 1533
- **John**: 16069 word occurrences parsed, 15339 with gloss relata (tier 2)
- **John** verse chunks (existing 31K table — one per verse; true pericope layers pending morphhb פ/ס + SBLGNT paragraph ingest): 879

## Invariants (build-plan §5)
- **Zero VDB contamination:** PASS (no Latin/English in Hebrew surfaces)
- **Dedup key uniqueness:** PASS (word-level content addressing)
- **Epistemic tiers:** tier 0 = surface, 2 = gloss/strongs (attached as relata, not embedded) — labeled in next stage's relata table
- **1:1 VDB↔KG parity, dangling cross-refs, condensed uniqueness:** deferred to relata materialization (cross-ref overlay is build-plan §4 stage 6)
