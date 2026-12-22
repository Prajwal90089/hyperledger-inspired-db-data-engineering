# The Claude assistant

Off until a company admin turns it on under **AI assistant**. EnhanceX works fully without it.

| Where | What it does |
|---|---|
| Clean | Suggests filters in order, with reasons |
| Notebook | Writes code, and fixes a cell that failed |
| Choose features | Explains the suggested column sets |
| Ask Claude | Answers questions about the open dataset |
| Approvals | Summarises project progress for the manager |

It only suggests. It cannot change data, approve, or export.

## What is sent

Column names, data types, counts of missing and different values, and averages for number columns with enough rows. Also the question, and the code in the cell being fixed.

**Never sent:** rows, text values, minimum or maximum, most common values, notebook results, full error messages, keys, passwords, and columns the company has blocked. One function, `describe` in `backend/enhancex/ai.py`, decides this, and tests check the exact text sent.

People can still type data into a question or into their code. Tell your teams not to.

## Set up

1. Create an API key in the Claude Console and set `EX_ANTHROPIC_API_KEY` on the server. The browser and notebooks never see it.
2. A company admin turns the assistant on and sets a monthly token limit.

- The model is set with `EX_AI_MODEL`. The default model needs 30-day data retention at Anthropic. Under a zero-retention agreement, choose another model.
- If the model declines a request, Anthropic's service retries it on another Claude model automatically.
- Each request is recorded with the person, feature and token count, but not its content.

Tested with a stand-in for the Claude service. It has not been run against the real service, because no API key was available.
