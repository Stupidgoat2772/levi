# VDB Build Report — 66 Books (MACULA originals)

- Hebrew books parsed: **930** file-sets (per-chapter), Greek books: **29**
- Word occurrences: **2,589,170** → unique surface vectors: **58,645** (heb 39,981 / grc 18,664)
- Unique lemma vectors: **13,850**
- Phrase/clause occurrence nodes: **441,299**
- Relata edges: **14,158,932**

## Invariants
- Zero VDB contamination: **PASS**
- Dedup-on-words (D7): **PASS** (words + lemmas only; phrases are occurrence nodes)
- No dangling word relata (excl. LXX): **PASS**
- LXX cross-canon anchors: **1,464,708** (content-addressed OT-Greek forms — resolve when LXX Greek joins the VDB; intentional, not bugs)
- Epistemic tiers: surface=0, gloss/strongs/domain/lemma/LXX=2 (relata-carried, not embedded)
