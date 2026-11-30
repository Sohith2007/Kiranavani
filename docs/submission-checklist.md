# Round 2 submission checklist

Checked against the organiser email titled “Round 2 is live. Time to build, Sohith”, dated 27 November 2026, and the public Scaler/Wispr page: https://hackos.scaler.com/wispr/ . The email states a deadline of 30 November, 11:59 PM. Verify final dates and detailed rules in the participant dashboard.

## Wispr Flow requirement

The organiser explicitly requires building with Wispr Flow: dictating requirements, prompts to the coding assistant, README and deck. This is a development-process requirement. The sources reviewed do not require embedding a Wispr SDK in the app.

The command textarea accepts normal desktop dictation. That compatibility does not establish that the team used Flow during development. The automation in this chat generated code through tools. The team must perform and retain evidence of genuine Flow use; no usage claim has been fabricated.

## Required artifacts

- [x] Working code in the local folder, including frontend and backend.
- [x] Project-authored Dockerfile and Compose configuration with a keyless demo path.
- [x] Visual browser QA of the core flows against an isolated database. See `verification.md`.
- [x] Final investment-style deck covering problem, solution, addressable market, dependencies and go-to-market plan: `KiranaVani-pitch-deck.pdf` (8 slides, 16:9). Rebuild with `scripts/build_deck.py`; review the final wording through real Flow dictation before submitting.
- [x] Local Git repository initialized with the submission files. Publishing still needs a remote destination/account.
- [ ] Compare with the official Docker Compose template. No template was supplied; access to the dashboard was denied by the browser permission gate.
- [ ] Confirm the implementation against the exact Round 2 problem statement, which is not in this folder.
- [ ] Public source repository. The folder can be tracked locally; publishing needs a repository destination/account.
- [ ] Public YouTube walkthrough showing the working prototype and core flow.
- [ ] Actual Flow use during the build, documented by the team.
- [ ] Upload/submit the required links in the participant dashboard.

A deployed public app URL is optional in the email. The prototype's unauthenticated shop data should not be exposed publicly without access controls.

## Local verification versus external dependencies

Automated local tests can establish accounting behavior and selected language scenarios. They cannot establish live Sarvam accuracy, the participant's Flow usage, the public video's availability or official template compliance. See the final work report for which commands actually ran.
