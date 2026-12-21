import json
import re
from typing import Protocol

FLOWS = {
    "add_task": "Add a task",
    "complete_task": "Complete a task",
    "filter_completed": "Filter completed tasks",
}

RESOURCE = """*** Settings ***
Library    SeleniumLibrary    timeout=10s
Library    app.robot_support.BrowserSupport

*** Variables ***
${TASK_NAME}    Review sample task

*** Keywords ***
Open Demo
    ${options}=    Create Demo Chrome Options
    ${service}=    Create Demo Chrome Service
    Open Browser    ${BASE_URL}    chrome    options=${options}    service=${service}
    Wait Until Element Is Visible    css:[data-testid="task-name"]

Close Demo
    Close All Browsers

Add Sample Task
    Input Text    css:[data-testid="task-name"]    ${TASK_NAME}
    Click Button    css:[data-testid="add-task"]
    Wait Until Element Contains    css:[data-testid="task-label"]    ${TASK_NAME}

Complete Sample Task
    Add Sample Task
    Click Button    css:[data-testid="complete-task"]
    Wait Until Element Is Enabled    css:[data-testid="task-name"]
    Element Attribute Value Should Be    css:[data-testid="task-row"]    data-complete    true

Verify Task Added
    Add Sample Task
    Element Text Should Be    css:[data-testid="task-label"]    ${TASK_NAME}
    Capture Page Screenshot

Verify Task Completed
    Complete Sample Task
    Element Text Should Be    css:[data-testid="task-label"]    ${TASK_NAME}
    Capture Page Screenshot

Verify Completed Filter
    Complete Sample Task
    Input Text    css:[data-testid="task-name"]    Other sample task
    Click Button    css:[data-testid="add-task"]
    Click Button    css:[data-testid="filter-completed"]
    Wait Until Element Is Visible    css:[data-testid="task-label"]
    Page Should Not Contain    Other sample task
    Element Text Should Be    css:[data-testid="task-label"]    ${TASK_NAME}
    Capture Page Screenshot
"""

KEYWORDS = {
    "add_task": "Verify Task Added",
    "complete_task": "Verify Task Completed",
    "filter_completed": "Verify Completed Filter",
}


class SuiteAdapter(Protocol):
    def render(self, cases: list[dict]) -> dict[str, str]: ...


class RobotFrameworkAdapter:
    def render(self, cases: list[dict]) -> dict[str, str]:
        lines = ["*** Settings ***", "Documentation    Traceability details are in manifest.json.",
                 "Resource    resources.robot", "Test Setup    Open Demo",
                 "Test Teardown    Close Demo", "", "*** Test Cases ***"]
        for case in cases:
            codes = [case["code"], case["requirement_code"], *case["criterion_codes"]]
            if not all(re.fullmatch(r"(?:TC|REQ|AC)-[A-Z0-9-]+", code) for code in codes):
                raise ValueError("Unexpected traceability identifier")
            tags = [*codes, f"category:{case['category']}", f"priority:{case['priority']}"]
            lines.extend([case["code"], "    [Tags]    " + "    ".join(tags),
                          "    " + KEYWORDS[case["flow"]], ""])
        return {"suite.robot": "\n".join(lines), "resources.robot": RESOURCE,
                "manifest.json": json.dumps(cases, indent=2, ensure_ascii=False)}
