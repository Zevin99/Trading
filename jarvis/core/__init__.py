"""Jarvis core — farm-wide control plane (pure Python stdlib).

Modules:
  config  — registry loader (jarvis.config.json) + path resolution
  proc    — detached start/stop of components, pidfiles in run/
  status  — poll health URLs, fall back to state files
  control — start / stop / restart / halt / resume
  brain   — deterministic rules router + conversation/request logging
  agent   — optional real-Claude answers (Anthropic Messages API, stdlib urllib)
  phone   — fenced, inert two-way phone agent (Bland.ai)
  server  — HTTP server for the website + API, with a Host-header guard

Safety: the LLM never executes a farm action. Rules act; the brain only answers.
Nothing is ever started in a live-trading mode from here.
"""
__all__ = ["config", "proc", "status", "control", "brain", "agent", "phone", "server"]
