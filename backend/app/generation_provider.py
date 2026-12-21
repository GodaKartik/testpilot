import re
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

Category = Literal["positive", "negative", "boundary", "other"]
Priority = Literal["low", "medium", "high"]


class OutputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


OutputText = Annotated[str, Field(min_length=1, max_length=4000)]


class CriterionOutput(OutputModel):
    key: str
    statement: str = Field(min_length=1, max_length=12000)


class ScenarioOutput(OutputModel):
    key: str
    title: str = Field(min_length=1, max_length=500)
    category: Category
    criterion_keys: list[str] = Field(min_length=1)


class CaseOutput(OutputModel):
    scenario_key: str
    criterion_keys: list[str] = Field(min_length=1)
    title: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=1, max_length=4000)
    steps: list[OutputText] = Field(min_length=1, max_length=100)
    expected: str = Field(min_length=1, max_length=10000)
    category: Category
    priority: Priority


class AnalysisOutput(OutputModel):
    summary: str = Field(min_length=1, max_length=12000)
    questions: list[OutputText] = Field(max_length=100)
    criteria: list[CriterionOutput] = Field(min_length=1, max_length=100)
    scenarios: list[ScenarioOutput] = Field(min_length=1, max_length=100)
    cases: list[CaseOutput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_links(self):
        criteria = {item.key for item in self.criteria}
        scenarios = {item.key: item for item in self.scenarios}
        if len(criteria) != len(self.criteria) or len(scenarios) != len(self.scenarios):
            raise ValueError("Duplicate generated keys")
        for scenario in self.scenarios:
            if not set(scenario.criterion_keys) <= criteria:
                raise ValueError("Scenario references an unknown criterion")
        for case in self.cases:
            if case.scenario_key not in scenarios:
                raise ValueError("Case references an unknown scenario")
            if not set(case.criterion_keys) <= set(scenarios[case.scenario_key].criterion_keys):
                raise ValueError("Case criteria must belong to its scenario")
        return self


class GenerationProvider(Protocol):
    name: str
    version: str

    def generate(self, code: str, statement: str) -> AnalysisOutput: ...


class MockProvider:
    """Deterministic local generation for exercising the review workflow."""

    name = "mock"
    version = "1"

    def generate(self, code: str, statement: str) -> AnalysisOutput:
        statement = statement.strip()
        negative = bool(re.search(r"\b(invalid|reject|rejected|denied|deny|error|fail|failed)\b", statement, re.I))
        category: Category = "negative" if negative else "positive"
        title = f"Verify {code}: {statement[:100]}{'…' if len(statement) > 100 else ''}"
        questions = []
        if re.search(r"\b(fast|quickly|appropriate|easy|user-friendly|reasonable)\b", statement, re.I):
            questions.append("What measurable condition defines the expected behavior?")
        condition = re.search(r"\bwhen\s+(.+?)[.!?]?$", statement, re.I)
        action = re.search(r"\ballow\s+(.+?)\s+to\s+(.+?)[.!?]?$", statement, re.I)
        if condition and condition.start() > 0:
            trigger = condition.group(1).rstrip(".,")
            behavior = statement[:condition.start()].strip(" ,.!?")
            criterion_text = f"When {trigger}, {behavior[:1].lower() + behavior[1:]}."
            steps = [f"Prepare the conditions for: {trigger[:3800]}.", f"Trigger the condition: {trigger[:3800]}.",
                     f"Verify the resulting behavior: {behavior[:3800]}."]
        elif action:
            actor, behavior = action.groups()
            criterion_text = f"For {actor}, the application supports the action: {behavior}."
            steps = [f"Prepare a test context for {actor[:3800]}.", f"Perform the action: {behavior[:3800]}.",
                     "Compare the observed result with the expected behavior."]
        else:
            criterion_text = f"The following behavior is observable: {statement}"
            steps = ["Prepare the application state and test data required by the requirement.",
                     f"Exercise the behavior described in {code}.",
                     "Observe the result and compare it with the expected behavior."]
        return AnalysisOutput(
            summary=f"Review the behavior described in {code}: {statement}",
            questions=questions,
            criteria=[CriterionOutput(key="ac1", statement=criterion_text)],
            scenarios=[ScenarioOutput(key="sc1", title=title, category=category, criterion_keys=["ac1"])],
            cases=[CaseOutput(
                scenario_key="sc1", criterion_keys=["ac1"], title=title,
                reason=f"Verify the behavior specified by {code}.",
                steps=steps,
                expected=statement, category=category, priority="medium",
            )],
        )
