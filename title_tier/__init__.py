"""AI tier for job titles. The product uses Gemini (PRODUCTION_TIER in providers.py) for the titles the rules can't
read; Jev was measured and not adopted (reports/jev_vs_gemini.md).

    providers.py   where each provider's saved answers live, and which titles would be sent
    fetch.py       ask Jev (OpenRouter) or Gemini about the titles the rules can't read; saves the answers.
                   read_live() is the in-memory version the Streamlit app uses for uploaded files
    compare.py     score each provider's answers against the synthetic answer key
    boss_test.py   experiment: can Jev pick a person's manager from our shortlist?

Keys are read from the environment only and never written anywhere.
"""
