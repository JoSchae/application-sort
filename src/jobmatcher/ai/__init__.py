"""AI integrations for scoring and generation."""

from jobmatcher.ai.generation import ArtifactGenerator
from jobmatcher.ai.ollama_client import OllamaClient
from jobmatcher.ai.scoring import JobScorer

__all__ = ["ArtifactGenerator", "JobScorer", "OllamaClient"]
