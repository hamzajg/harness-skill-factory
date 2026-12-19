# Engineering and learning principles

## 1. Preserve human engineering capability

The learner must engage directly with the problem. HSF should make practice measurable and useful, not automate away the learning objective.

## 2. Make the learning contract explicit

Every challenge declares its objectives, competencies, constraints, expected deliverables, permitted assistance, evaluation dimensions, and progression behaviour.

## 3. Separate content, execution, and assessment

- Content describes what the learner is asked to do.
- The engine manages assignments, workspaces, attempts, and progression.
- Deterministic evaluators check verifiable requirements.
- AI analyses qualitative aspects against a supplied rubric.
- Presentation renders the same content for CLI and browser surfaces.

## 4. Prefer evidence over impressions

Assessment claims should cite test results, file paths, code locations, learner explanations, or other supplied evidence. An unsupported AI opinion is not a finding.

## 5. Keep canonical content reproducible

Canonical challenge definitions are versioned. A learner's attempt records the exact challenge ID and version. Generated content is not canonical until validated and reviewed.

## 6. AI is bounded, optional, and replaceable

AI capabilities are separate from the core engine. Provider choice must not change challenge semantics. Learners can complete non-AI workflows without an API key.

## 7. Make practice modes visible

- **Pure Craft:** no AI-generated implementation or direct solution. Normal documentation, local tools, and approved references may be allowed by the challenge.
- **AI Mentor:** AI may explain concepts, ask questions, and provide graduated hints, but must respect the challenge's help policy.
- **Engineering Review:** AI may inspect learner-authored or existing work and provide findings and improvement suggestions.

The challenge definition may restrict which modes are available. A mode must be displayed before the learner starts.

## 8. Do not confuse progress with mastery

The learner can continue, revisit, or skip according to path rules. The system must distinguish completion from passing and passing from durable mastery. Do not silently decay scores because time passes; mark evidence as old and invite reassessment when appropriate.

## 9. Keep execution boundaries explicit

Challenge code and learner code are executable inputs. Do not execute shell strings from challenge metadata. Use named, allow-listed runner adapters and argument arrays. Do not claim that a subprocess is a secure sandbox. Strong isolation is a separate capability requiring a threat model and dedicated implementation.

## 10. Prefer a small vertical slice

Implement one complete learner journey before multiplying skills, languages, services, or UI features. Avoid speculative abstractions that do not support the first workflow.
