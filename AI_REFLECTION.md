# Section 4 - AI Reflection

> **Oscar: rewrite every answer below in your own words before submitting.** Only keep what is true for you.
> The "evidence" bullets are things that really happened while building this, so you can pick real examples.

## 1. What did I use AI for across the four sections?
- **Section 1 (design):** talking through the model and trade-offs - computing slots instead of storing them, and a partial unique index so the database itself blocks double booking.
- **Section 2 (API):** drafting the FastAPI/SQLAlchemy structure, the booking rules, and the test suite; I ran and reviewed everything.
- **Section 3 (deploy/CI):** drafting the Dockerfile, GitHub Actions workflow and Render/Neon setup, and comparing free hosting options.
- **Beyond the brief:** the web UI, patient/doctor accounts, and a security pass (IDOR, SQL injection, rate limiting, headers).
- **Section 4:** TODO - say honestly whether you wrote this yourself.

## 2. One AI suggestion that improved my work
TODO - pick one that's true for you and paste the prompt you used. Candidates from this build:
- Enforcing "one active booking per slot" with a **partial unique index** in the database instead of only checking in code (safe under concurrent requests).
- Returning the **same 404** for "not yours" and "doesn't exist" so appointment ids can't be probed (IDOR/enumeration).

## 3. One case where AI output was wrong or incomplete, and how I caught it
TODO - pick one that's true for you and say *how you noticed*. Candidates from this build:
- It told me to run `git push` with `sudo`; that used root's (nonexistent) SSH key and failed with `Permission denied (publickey)`. I caught it from the error and fixed ownership / switched to HTTPS with a token.
- The first update zip extracted into a subfolder and I committed it by mistake; I caught it from the `git commit` output listing `frontend-update/...` files, then cleaned it up.
- AI-written code crashed (HTTP 500) on a 20-digit id; this was caught by a hostile-input test, then fixed by bounding ids.

## 4. Two decisions I made without AI, and why I trusted my judgment
TODO - only list decisions that were genuinely yours, and say why. Candidates from this build:
- **Staying with the brief's requirements and a plain cloud host** (Render + Neon) instead of EC2 or my Pi: the brief asks for a public URL and auto-deploy on merge, and reliability for reviewers mattered more than showing off.
- **Requiring sign-in and checking object ownership**, plus testing injection payloads: this comes from my own bug bounty experience, where open ids on medical-style data are an easy IDOR finding.
