# Product requirements: trusted AML transaction data

*Practice document for a portfolio project. Users and targets are assumptions, not research.*

## Problem
Financial crime teams cannot rely on a report if payments are missing, repeated or linked to unknown accounts. They need to know what is wrong, how much is affected and who will fix it.

## Users and needs

| User | Needs to |
|---|---|
| Financial crime analyst | Use clean transactions and see which ones need review |
| Risk reporting manager | Know whether this month's data is fit to report |
| Data owner | See their open issues and the next step |
| Auditor | Trace any reported column back to its source |

## Requirements

| Priority | Requirement | Status |
|---|---|---|
| Must | Account for every raw row | Done |
| Must | Check six quality dimensions and record results | Done |
| Must | Hold back unusable rows, with the reason | Done |
| Must | Document meaning, sensitivity and lineage of every column | Done |
| Should | Open an issue with an owner when a check misses its target | Done |
| Should | Check amounts across currencies | Next |
| Should | Reduce false alarms in the unusual-amount check | Next |
| Could | Alert owners automatically | Later |

## Success measures
- Share of raw rows that are report-ready
- Share of planted errors caught
- Number of open high-severity issues

## Roadmap
1. **Now:** local pipeline, checks and dashboard
2. **Next:** move to BigQuery, add exchange rates, keep results from each run to show trends
3. **Later:** feed suspicious transaction monitoring (project 2)
