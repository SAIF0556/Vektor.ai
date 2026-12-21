"""Suite-wide: never export test traces to Future AGI, even when the owner's .env holds FI keys.

Environment variables win over .env in pydantic-settings, so empty values here switch tracing off for every test that
builds the app. Tests of the Future AGI layer inject their own in-memory provider instead."""

import os

os.environ["FI_API_KEY"] = ""
os.environ["FI_SECRET_KEY"] = ""
