"""Compatibility entry point for the shared research configuration.

Both module names use the fixed-mean, calls-only model in research_model.
Use finmath.research_model consistently for assessment and experiment commands.
"""
from finmath.research_model import build_config, option_quote_snapshots

__all__ = ["build_config", "option_quote_snapshots"]
