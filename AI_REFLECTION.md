# Section 4 - AI Reflection
# Section 4 - AI Reflection

## 1. What did I use AI for across the four sections?

- **Section 1 (design):** I gave it the brief and we talked through the model. It pushed me towards working out the free slots on the fly instead of storing them, and towards a unique index in the database itself, so two people can't take the same slot even if they click at the same moment.
- **Section 2 (API):** It wrote most of the FastAPI and SQLAlchemy code, the booking rules, and the test suite. I ran the tests and read through what it produced instead of trusting it blindly.
- **Section 3 (deploy and CI/CD):** It wrote the Dockerfile and the GitHub Actions workflow, and compared free hosting options for me. I went with Render and Neon. I did the actual setup myself: the GitHub secrets, Neon, Render, and the Cloudflare DNS for clinic.oscar.co.ke.
- **Beyond the brief:** The web UI, patient and doctor accounts, the security hardening, and the animated hospital background on the sign-in page. I described what I wanted and sent things back several times until it looked right.
- **Section 4:** This reflection was drafted by the AI from our chat history. I went through it and corrected it before submitting.

## 2. One example where an AI suggestion improved my work

I asked it: *"ok for login and sign up for customers and doctor so a doctor can see their appointments also ensure that idors and low hanging bugbounty attacks dont work sql attacks etc"*.

It did more than add a login page:

- If you ask for an appointment id that isn't yours, you get the same 404 as an id that doesn't exist, so nobody can probe which ids are real.
- Doctor sign-up needs a clinic invite code. The obvious version, where anyone can tick "doctor", would let a stranger read patient names and phone numbers.
- It wrote tests that throw SQL injection payloads and absurd inputs at the API.

The invite code is the one I'd point to, because it closes a hole I'd have been annoyed to find later.

## 3. One example where AI output was wrong or incomplete, and how I caught it

It told me to run the git commands with `sudo`. My push then failed with `Permission denied (publickey)`: root doesn't have my SSH key, and running `git init` with sudo had also made the `.git` folder root-owned. I caught it straight from the error message, fixed the ownership with `chown`, and pushed over HTTPS with a token instead.

Smaller ones:

- Its first update zip unpacked into a sub-folder and I committed it by mistake. I spotted it in the `git commit` output, which listed files under `frontend-update/`.
- Its first full-page hospital background made the whole page look bad, so I told it to move the animation under the sign-in card and later rebuilt it as a background.
- One of its own security tests found a bug in its code: a 20-digit id caused a 500 error. It was fixed by limiting ids to a sane range.

## 4. Two decisions I made without AI, and why I trusted my own judgment

**Keeping the hosting simple and in the cloud.** The AI laid out other options, including EC2 with free credits and running it on my Raspberry Pi. I decided to stick to what the document asks for: a public URL and auto-deploy on merge. I run servers for a living, and I know a reviewer's link needs to stay up, which a home setup can't promise. Render plus Neon does the job with the least risk.

**Requiring sign-in and ownership checks on appointments.** The brief's endpoints don't mention auth, so this goes beyond it. I do bug bounty work, and an endpoint that cancels any appointment just from its id is the kind of IDOR I'd report on any program. I accepted the trade-off that graders now need a token, and the README explains how to get one in a single request. The AI wrote the code, but the decision to deviate from the brief was mine.
