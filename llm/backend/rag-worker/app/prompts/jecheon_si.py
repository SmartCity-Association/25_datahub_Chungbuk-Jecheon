"""Prompt profile for jecheon-si."""

from app.prompts.base import PromptBundle, register_prompts

TENANT_ID = "jecheon-si"
BUNDLE = PromptBundle(domain_name="제천시", citation_style="default")

register_prompts(TENANT_ID, BUNDLE)
