# Pi context pruning

Preserve assistant `thinking` and `redacted_thinking` blocks unchanged and keep
protected recent messages, so provider requests stay valid.

Missing redacted-thinking blocks at provider ingestion/serialization belong to
pi-ai upstream, not this pruning layer. Fix the owning source rather than
patching mutable installed node_modules.

Test fixtures need paired tool calls/results, protected recent messages, and
both thinking block types so malformed provider requests cannot pass as
successful pruning.
