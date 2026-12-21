"""Verify the local mock workflow against a running TestPilot API."""

from datetime import datetime, timezone

import httpx


def main():
    with httpx.Client(base_url="http://127.0.0.1:8000/api", timeout=240) as client:
        def call(method, path, **kwargs):
            response = client.request(method, path, **kwargs)
            response.raise_for_status()
            return response

        settings = call("GET", "/llm/settings").json()
        if settings["provider"] != "mock" or not settings["ready"]:
            raise RuntimeError("Local smoke verification requires the mock provider.")

        name = "Local verification " + datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        project = call("POST", "/projects", json={"name": name}).json()
        base = f"/projects/{project['id']}"
        print(f"Verification project {project['id']}")
        try:
            source = (b"The task board shall allow a user to add a task.\n"
                      b"The task board shall allow a user to complete a task.\n"
                      b"The task board shall show completed tasks when filtered.")
            call("POST", f"{base}/documents", params={"filename": "tasks.txt"}, content=source)
            requirements = call("GET", f"{base}/requirements").json()
            assert len(requirements) == 3
            for req in requirements:
                call("PUT", f"{base}/requirements/{req['id']}",
                     json={"statement": req["statement"], "status": "approved"})
            call("POST", f"{base}/test-design/generate")
            designs = call("GET", f"{base}/test-design").json()
            cases = [design["cases"][0] for design in designs]
            assert len(cases) == 3
            for case, flow in zip(cases, ("add_task", "complete_task", "filter_completed"), strict=True):
                fields = {key: case[key] for key in ("title", "reason", "steps", "expected", "category", "priority")}
                call("PUT", f"{base}/test-design/cases/{case['id']}", json={**fields, "status": "approved"})
                call("PUT", f"{base}/automation/cases/{case['id']}", json={"flow": flow})
            suite = call("POST", f"{base}/automation/suites",
                         json={"name": "Task board", "case_ids": [case["id"] for case in cases]}).json()
            run = call("POST", f"{base}/automation/suites/{suite['id']}/run").json()
            assert run["status"] == "completed", run["message"]
            assert len(run["results"]) == 3 and all(r["status"] == "PASS" for r in run["results"]), run["results"]
            coverage = call("GET", f"{base}/coverage").json()
            assert coverage["case_counts"]["passed"] == 3
            call("GET", f"{base}/traceability")
            doc = call("POST", f"{base}/test-documents", json={"title": "Local verification"}).json()
            for extension in ("pdf", "xlsx", "csv", "md"):
                assert call("GET", f"{base}/test-documents/{doc['id']}/export/{extension}").content
            assert call("GET", f"{base}/llm-usage").json()["calls"] == 0
            print("Passed local mock generation, browser execution, coverage and all exports.")
        finally:
            call("PUT", base, json={"name": project["name"], "description": project["description"], "status": "archived"})
            print("Archived verification project for later inspection.")


if __name__ == "__main__":
    main()
