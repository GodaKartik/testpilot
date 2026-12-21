from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

Cause = Literal["environment", "locator", "timing", "assertion", "unknown"]


class FailureAdvice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cause: Cause
    summary: str = Field(min_length=1, max_length=500)
    evidence: str = Field(min_length=1, max_length=500)
    suggested_checks: list[str] = Field(min_length=1, max_length=5)


class FailureProvider(Protocol):
    name: str
    version: str

    def analyze(self, message: str, case: dict) -> FailureAdvice: ...


class MockFailureProvider:
    """Local, deterministic suggestions based on Robot's failure message."""

    name = "mock"
    version = "1"

    def analyze(self, message: str, case: dict) -> FailureAdvice:
        text = message.lower()
        if any(word in text for word in ("session not created", "chromedriver", "browser could not",
                                          "failed to start", "nosuchdriverexception", "unable to obtain driver")):
            return FailureAdvice(cause="environment", summary="The browser session may not have started correctly.",
                evidence="The Robot message refers to browser startup or the Chrome driver.",
                suggested_checks=["Confirm Chrome and its matching driver are available.",
                                  "Review the setup keyword in the Robot log."])
        if any(word in text for word in ("no such element", "locator", "did not match any elements", "not found")):
            return FailureAdvice(cause="locator", summary="A page element may be missing or its locator may have changed.",
                evidence="The Robot message mentions a missing element or locator.",
                suggested_checks=["Compare the failing locator with the current page.",
                                  "Inspect the screenshot and preceding keyword steps."])
        if any(word in text for word in ("timeout", "timed out", "not visible", "not enabled")):
            return FailureAdvice(cause="timing", summary="The expected page state may not have appeared in time.",
                evidence="The Robot message mentions a timeout or an unavailable element.",
                suggested_checks=["Review the wait condition and preceding steps in the log.",
                                  "Check whether the demo page reached the expected state."])
        if any(word in text for word in ("should be", "expected", "assertion", "does not contain")):
            return FailureAdvice(cause="assertion", summary="The observed behavior may differ from the expected result.",
                evidence="The Robot message contains an assertion or expected-value indication.",
                suggested_checks=["Compare the assertion with the case's expected behavior.",
                                  "Inspect the screenshot and actual value in the Robot log."])
        return FailureAdvice(cause="unknown", summary="The available message does not identify a likely cause.",
            evidence="Robot reported a failure without a recognized message pattern.",
            suggested_checks=["Review the failing keyword and its preceding steps in the Robot log.",
                              "Compare the observed result with the approved case."])
