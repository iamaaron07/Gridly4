"""Gridly4 external integration adapters.

Every adapter implements ``test_connection()`` that performs a *real* check
(network call, broker connect, file parse). Status is derived from what
actually happened – a configuration file or environment variable alone never
yields "connected".
"""
