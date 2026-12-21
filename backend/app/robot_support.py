import os

from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service


class BrowserSupport:
    """Browser objects used by the shared Robot Framework resource."""

    def create_demo_chrome_options(self):
        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1280,900")
        return options

    def create_demo_chrome_service(self):
        path = os.getenv("TESTPILOT_CHROME_DRIVER")
        return Service(executable_path=path) if path else Service()
