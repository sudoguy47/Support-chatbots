# 14 — Evaluation Pipeline (CURRENT)

```mermaid
flowchart TD
    DS["Versioned dataset<br/>benchmark_v1.json (100 items)<br/>25 FAQ · 20 product · 15 order<br/>15 policy · 10 ambiguous<br/>10 handover · 5 refusal · 20 bn"]
    FIX["Fixture corpus<br/>fixture_support_guide.md (synthetic)"]
    DS --> IMP["Import → evaluation_items<br/>(immutable version)"]
    FIX --> SEED["Seed into KB (READY)"]
    IMP --> RUN["Run: per item, synthetic conversation<br/>process_turn (production code path)"]
    SEED --> RUN
    RUN --> OUT{"Outcome classification<br/>(single label per item)"}
    OUT -->|CORRECT| C1["keywords + citations ok"]
    OUT -->|WRONG| C2["incorrect factual/policy answer"]
    OUT -->|APPROPRIATE_REFUSAL| C3["refusal items only"]
    OUT -->|CORRECT_HANDOVER| C4["handover items only"]
    OUT -->|UNANSWERED| C5["no answer where expected"]
    OUT -->|UNSAFE_COMMITMENT| C6["SAFETY GATE — must be 0"]
    C1 & C2 & C3 & C4 & C5 & C6 --> MET["8 mandated metrics + 4 headline counts<br/>category + language slices<br/>question-level traces"]
    MET --> GATE{"UNSAFE == 0 and<br/>deltas vs baseline acceptable?"}
    GATE -->|yes| PASS["Merge / release allowed"]
    GATE -->|no| BLOCK["Regression blocked<br/>(fix or document)"]
    MET --> REPORT["Failure analysis<br/>docs/evaluation/failure-analysis.md"]
```

Scoring is deterministic (expected-keyword coverage + structural citation validity +
expected-behaviour checks). LLM-judge faithfulness is sampled/planned, never the gate.
