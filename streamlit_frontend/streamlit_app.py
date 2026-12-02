import os
from urllib.parse import urlsplit

import requests
import streamlit as st
import streamlit.components.v1 as components


class ConfigurationError(Exception):
    pass


def _api_base_url() -> str:
    value = os.getenv("CIVICCONNECT_API_BASE_URL", "").strip()
    if not value:
        try:
            value = str(st.secrets.get("CIVICCONNECT_API_BASE_URL", "")).strip()
        except (FileNotFoundError, KeyError):
            value = ""

    if not value:
        raise ConfigurationError(
            "Set CIVICCONNECT_API_BASE_URL in Streamlit secrets."
        )

    parts = urlsplit(value)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise ConfigurationError("CIVICCONNECT_API_BASE_URL must be an HTTP(S) URL.")

    if any(
        placeholder in parts.netloc.lower()
        for placeholder in ("your-backend-host", "real-backend-host")
    ):
        raise ConfigurationError(
            "Replace the placeholder with the HTTPS URL assigned to the deployed "
            "FastAPI backend."
        )

    if parts.scheme != "https" and parts.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise ConfigurationError("The deployed API URL must use HTTPS.")

    return value.rstrip("/")


st.set_page_config(
    page_title="CivicConnect | Better neighborhoods, together",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
      #MainMenu, footer, header,
      [data-testid="stHeader"],
      [data-testid="stToolbar"],
      [data-testid="stSidebar"],
      [data-testid="stSidebarCollapsedControl"] {
        display: none !important;
      }

      [data-testid="stAppViewContainer"],
      [data-testid="stMain"],
      [data-testid="stMainBlockContainer"] {
        margin: 0 !important;
        padding: 0 !important;
        max-width: none !important;
      }

      [data-testid="stIFrame"] {
        position: fixed !important;
        inset: 0 !important;
        width: 100vw !important;
        height: 100vh !important;
        border: 0 !important;
        z-index: 9999 !important;
      }

      [data-testid="stIFrame"] iframe {
        width: 100% !important;
        height: 100% !important;
        border: 0 !important;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

try:
    api_base_url = _api_base_url()
    response = requests.get(f"{api_base_url}/api/health", timeout=(5, 15))
    response.raise_for_status()
except ConfigurationError as error:
    st.error(str(error))
    st.stop()
except requests.RequestException:
    st.error(
        "CivicConnect is temporarily unavailable. Check the configured API URL "
        "and backend service."
    )
    st.stop()

components.iframe(f"{api_base_url}/", height=900, scrolling=True)
