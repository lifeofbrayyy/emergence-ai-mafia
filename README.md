# Emergence

**A multi-agent simulation framework for studying emergent behavior, strategic reasoning, and social dynamics in autonomous AI agents.**

## Overview

Emergence places eight autonomous AI agents into a game of Mafia.

Each agent independently interprets conversations, forms suspicions, develops strategies, and makes decisions based on its own knowledge of the game. Rather than explicitly programming social behaviors, Emergence investigates how these behaviors arise naturally through interactions between language models.

## Research Objectives

- Investigate emergent cooperation and deception among autonomous agents.
- Evaluate strategic decision-making under imperfect information.
- Explore how individual memory influences collective behavior.
- Analyze the formation of trust, alliances, and suspicions.
- Compare language model performance against reproducible simulation baselines.

## Validation

The framework includes:

- 86 automated tests.
- 1,000 seeded baseline simulations.
- Agent memory isolation and information-access validation.
- Replay-based analysis of discussions and voting behavior.

## Technologies

- Python
- Google Gemini API
- Large language models (LLMs)
- Multi-agent systems
- Automated testing
- Statistical simulation

## Motivation

Can intelligent social behavior emerge from a collection of independent AI agents without explicitly programming that behavior?

Emergence uses Mafia as a controlled experimental environment to explore this question and better understand how autonomous agents reason, communicate, adapt, and interact when their objectives conflict.
