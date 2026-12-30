# 6. Access and security

[Back to the overview](README.md)

## Who does what

```mermaid
flowchart TB
    PA["Platform admin<br/>companies and subscriptions"] --> CA["Company admin<br/>people and AI settings"]
    CA --> M["Manager<br/>projects, teams, S3, rules, approvals"]
    M --> B["Bronze<br/>bring in data"]
    M --> S["Silver<br/>clean data"]
    M --> G["Gold<br/>prepare final data"]
```

Everyone uses the same sign-in page. Platform admins cannot see company projects. Company admins can look at their company's projects but not open the data.

## Signing in

```mermaid
flowchart TB
    L["Email and password"] --> C{"Correct?"}
    C -->|"No, limited tries"| L
    C -->|Yes| A{"Sign-in code<br/>already set up?"}
    A -->|Yes| V["Enter the code"] --> T
    A -->|No| T{"Temporary<br/>password?"}
    T -->|Yes| N["Choose a new password"] --> R
    T -->|No| R{"Admin or manager<br/>without a code?"}
    R -->|Yes| Q["Set up sign-in codes"] --> OK["Signed in"]
    R -->|No| OK
```

## Checks on every request

```mermaid
flowchart LR
    R["Request"] --> H{"Comes from<br/>our web app?"}
    H -->|Yes| S{"Signed in<br/>completely?"}
    S -->|Yes| U{"Subscription<br/>active?"}
    U -->|"Yes, or only reading"| O{"Right<br/>role?"}
    O -->|Yes| P{"Own company,<br/>own project?"}
    P -->|Yes| OK["Allowed"]
    H & S & U & O & P -->|No| X["Refused"]
```

This is the path for project requests that change something. Reading skips the first check, and pages such as sign-in have their own rules. Opening a dataset also needs the right team and the right key.

## Notebook isolation

```mermaid
flowchart LR
    E["Employee's code"] --> A["API"]
    A -->|code| K
    subgraph K["Container, one for each open dataset"]
        PY["Python, as an ordinary user<br/>limited memory, processor and time"]
    end
    IN[("Copy of the table<br/>read-only")] --> PY
    PY --> OUT[("Results folder")]
    OUT -->|"checked before use"| A
    PY -.-x|blocked| NET["Internet, database,<br/>Besu, keys"]
```

## What Claude receives

```mermaid
flowchart LR
    D["Open dataset"] --> F{"describe<br/>in ai.py"}
    F -->|"column names, types, counts,<br/>some averages"| C["Claude API"]
    Q["The question, and the code<br/>in the current cell"] --> C
    F -.-x|"never sent"| N["Rows, text values, minimum,<br/>maximum, blocked columns"]
    C -->|suggestions| E["Employee decides"]
```

The assistant is off until a company admin turns it on. See [README_SECURITY.md](../docs/README_SECURITY.md) for the threats covered and those that are not.
