"""Page: how it works, in plain words."""
import streamlit as st

TEXT = """
### The problem
A company directory lists people and their job titles, but not who reports to whom. Titles are messy
("Sr. Eng Mgr | AWS | Ex-Atlassian"), some people are missing, some are listed twice, and some have already left.

### What the engine does
1. **Reads every title** with hand-written rules: how senior (CEO … intern), which department, which team or
   region. It also handles typos, abbreviations and Vietnamese, Indonesian and Japanese titles. For the titles the
   rules can't read (about 9 in 100 here, often half on real data), **Gemini**, an AI language model, fills the gaps.
   It never overrules what the rules read, and only the job title and industry are sent to it.
2. **Cleans the list**: merges two records for the same person, and sets aside board members and people who have left.
3. **Lists the possible managers** for each person (anyone more senior), plus the option "the manager isn't in this
   data".
4. **Scores each option** with a model trained on companies where the answer is known. Same department, same team
   words, same office and a one-level gap all count for a candidate.
5. **Checks how sure it is.** A second model turns the scores into honest probabilities: "80% sure" means right
   about 80% of the time.
6. **Draws only what it is sure about.** A **solid line** to the manager if it is sure enough. If not, a **dashed
   line** to someone it is sure is *somewhere above* the person (for example their director). Otherwise, no line.
   The cut-offs were chosen so that 95% of the lines drawn are right.

### Why not just guess?
A wrong line sends a sales rep to the wrong person. No line is better than a wrong one, so the engine says
"I don't know" when the evidence is thin, and shows its reasons when it does draw a line.

### How it was tested
* 520 synthetic companies with a hidden answer key. The model never sees the test companies while it is built.
* A separate "stress" set with messier data and phrasings the rules were never written for.
* Real organisation charts it was never tuned on: UK government departments and Microsoft's AdventureWorks sample
  company (see *Results*).
"""


def page():
    st.title("How it works")
    st.markdown(TEXT)
