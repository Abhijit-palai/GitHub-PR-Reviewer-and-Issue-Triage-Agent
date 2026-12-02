"""schemas.py - The shapes the LLM must answer in (Pydantic)."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class GuardResult(BaseModel):
    verdict: Literal["SAFE", "INJECTION"]
    reason: str = Field(description="One short sentence explaining the verdict")


class Finding(BaseModel):
    file: str
    line: Optional[int] = Field(None, description="Line number in the new file, if known")
    severity: Literal["high", "medium", "low"]
    category: Literal["bug", "security", "missing_check", "goal_mismatch", "style"]
    problem: str = Field(description="What is wrong, in simple words")
    suggestion: str = Field(description="How to fix it, in simple words")
    confidence: Literal["high", "medium", "low"]


class AnalyzeResult(BaseModel):
    pr_goal: str = Field(description="What the PR is trying to do, in one sentence")
    findings: List[Finding]


class IssueClassification(BaseModel):
    label: Literal["bug", "feature", "question", "docs"]
    priority: Literal["high", "medium", "low"]
    reason: str
    needs_human: bool = Field(description="True if the issue is unclear or sensitive")


class DuplicateResult(BaseModel):
    duplicate_of: Optional[int] = Field(None, description="Issue number, or null if none")
    reason: str
