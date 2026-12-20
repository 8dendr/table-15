# Teaching Scout shared vocabulary

Try these one at a time in the brain dashboard. Teaching creates a memory. Calling it later produces a short, inspectable plan. Every computer in the same memory workspace shares the preferences, so pick a workspace specific to your demo.

| First teach | Then request | Expected plan |
| --- | --- | --- |
| Remember that I use the red pen for marking homework | I'm marking homework | `get red` |
| Remember that I always use the blue pen for signing documents | I need to sign something | `get blue` |
| Call the blue pen ocean | Get ocean | `get blue` |
| My favourite pen is black | Get my favorite pen | `get black` |
| Teach morning routine: arrange, get blue, return | Run morning routine | `arrange` → `get blue` → `return` |

For a quick two-computer test, enter the first teaching sentence on one machine. After both machines sync, ask **What is marking homework?** on the second. This only reads the rule. Next try **I'm marking homework**. The selected pen should be red. Change it on the first machine with **I use blue for marking homework**. After sync the same request should select blue. Finish with **Forget marking homework**.

## Editing and limits

- Reuse the same name and memory type to replace a rule. **Change my favorite pen to red** updates the shared favorite. **Forget my favorite pen** removes that active rule. A deletion is an event, so older entries remain in the event history.
- When the same name belongs to more than one type, give the type explicitly. **Get ocean** chooses the alias, **Run ocean** chooses the routine and **Forget alias ocean** only removes the nickname.
- Choose short names made of English words, digits, spaces or hyphens. Use the same wording to recall an activity. Both spelling variants of “favourite” work. The parser uses a small English grammar without model calls. It does not infer arbitrary synonyms or train new motion policies.
- Routines store 1–12 fixed steps. Only `arrange`, `get COLOR` for a known pen and `return` are allowed. An alias in a routine becomes its pen color at teaching time. Changing the nickname later leaves saved routines unchanged. Nested routines, unknown colors, unsupported motion and operator controls do not become steps.
- New events alone never start a task. The knowledge module only creates structured proposals for the caller. It has no robot or camera connection. Calibration, approvals, held items, locations, coordinates and motor controls are outside this vocabulary.
- For competing edits to one name and type, the newest timestamp wins, with the event ID breaking ties deterministically. Keep machine clocks synchronized. The active vocabulary only includes plans supported by the configured pen colors.

Run the vocabulary tests from the repository root with `python -m unittest tests.test_knowledge -v`. No credentials, camera or robot are needed.
