"""Prompt profile for chungbuk-do."""

from app.prompts.base import PromptBundle, register_prompts

TENANT_ID = "chungbuk-do"
BUNDLE = PromptBundle(domain_name="충청북도청", citation_style="default")

register_prompts(TENANT_ID, BUNDLE)
