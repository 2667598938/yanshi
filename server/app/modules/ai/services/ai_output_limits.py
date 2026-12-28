"""One published model output cap shared by catalog, quotes and dispatch."""

DEFAULT_OUTPUT_TOKENS = 256
MAX_OUTPUT_TOKENS = 4096


def model_output_limit(model):
    pricing = model.user_credit_pricing
    published = pricing.get("published") if isinstance(pricing, dict) else None
    limit = published.get("max_output") if isinstance(published, dict) else None
    if type(limit) is int and 1 <= limit <= MAX_OUTPUT_TOKENS:
        return limit
    return DEFAULT_OUTPUT_TOKENS
