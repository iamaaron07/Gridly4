"""Gridly4 AI engine.

Pure-Python, database-free modules:

* ``forecasting`` – baseline + scikit-learn models with hold-out evaluation
* ``matching``    – deterministic, explainable community matching score
* ``pricing``     – transparent rule-based dynamic price suggestion
* ``battery``     – greedy battery dispatch simulation and schedule suggestion

Nothing in this package is described as "machine learning" unless it is a
fitted scikit-learn estimator. Matching, pricing and battery logic are
rule-based and say so in their outputs.
"""

__version__ = "1.0.0"
