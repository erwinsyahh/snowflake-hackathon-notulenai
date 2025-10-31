# NotulenAI - Meeting Copilot (Technical Specification)

## Project Structure 📁

To ensure maintainability and streamline deployment, the project will follow a standardized directory structure.

```
AI_MEETING_COPILOT/
├── README.md
├── deploy.sh               # Master deployment script
├── assets/                   # Local files to be uploaded to snowflake internal stage
│   ├── code_stage/        
│   │   ├── cortex/
│   │   ├── llm/
│   │   ├── procedures/
│   │   └── tools/
│   └── meetings_stage/     # Example meeting files for testing
│       └── meeting1/
│           ├── transcript.docx
│           └── attachments.pdf
└── sql/                      # SQL scripts executed by deploy.sh
    ├── 01_initial_setup.sql
    ├── 02_setup_access.sql
    └── 03_deploy_procedures_tools.sql
```

## Overview
**Problem Statement**: 
- Key decisions, action items, and context from meetings are often lost or require tedious manual review of transcripts. This leads to missed deadlines and a lack of shared understanding among team members.

**Proposed Solution**: 
- The AI Meeting Copilot will ingest structured meeting transcripts to provide users with conversational access to summaries, action items, and other key details, boosting productivity and ensuring accountability.

**Overview Deck & Demo Video**:
- [Live Doc Here!](https://docs.google.com/presentation/d/1JVH9OdR_1GRp6TEkAwSjyfw9tq9wk3JH/edit?usp=sharing&ouid=111778263197664341898&rtpof=true&sd=true)
- [Watch Video Here!](https://drive.google.com/file/d/1pZasdrQuTmN7Fyz6SZ164qrrx1vtk8jg/view?usp=sharing)

## Deployment Process

The setup is automated via a shell script, requiring snowcli and a configured connections.toml file.

- **Prerequisites & Usage Note**: 
    - The user must have the **Snowflake CLI (snowcli)** installed and configured.
    - The user must have configured **connection** parameters for snow cli (e.g., `connections.toml`, etc.)
    - To add new meeting to process, create a new directory inside `@MEETINGS_STAGE` and upload transcript (.docx, .txt, .json) and/or attachments(.pdf)

- **Execution**: Running `./deploy.sh` will:

    - Upload all files from assets/code_stage to the `@CODE_STAGE` in Snowflake.

    - Upload all files from assets/meetings_stage to the `@MEETINGS_STAGE`.

    - Execute the SQL scripts in order to create the roles, schema, tables, procedures, and tools.

- **Agent Configuration** (Manual): The agent is created and updated via the Snowsight UI, follow the contents of `setup_notes.md` for cortex analyst, cortex search, custom tools setup, and orchestration and response prompt/

## System Overview
The AI Meeting Copilot ingests meeting transcripts and provides users with secure, conversational access to summaries, participants, and action items. The entire system—from data landing to the AI agent—is unified within Snowflake.

- **Frontend**: Snowflake Intelligence serves as the main user interface for interactions.

- **Backend**: Snowflake serves as the unified backend for:
    - **Staging**: An Internal Stage for temporary storage of uploaded files.
    - **Processing**: A Snowflake Internal Stage for temporary storage of uploaded files. Python Stored Procedures for all data extraction and agent logic.
    - **AI**: Snowflake Cortex for all LLM-based tasks (summarisation, extraction, reasoning).
    - **Security**: Row-Access Policies and Chatbot Guardrails Prompt to ensure users can only access data from meetings they attended.

## Data Processing Flow

- **Transcript Landing**: A meeting transcript lands in snowflake internal stage: `@MEETINGS_STAGE`.

- **Ingestion & Extraction**: A Snowflake Stored Procedure `ingest_and_process.py` is scheduled to run daily and check new meeting directories and triggers the main processing Stored Procedure.

    - **Extract Structured Data**: It reads the original raw transcript to reliably extract entities (participants, action items with due dates, etc.) into a structured format.

    - **Generate & Send E-mails**:  AI-generated meeting summaries of processed meetings will be sent to internal teams.

- **Configure Snowflake Intelligence**: Procedures and tools are setup at initialization and leverage `@CODE_STAGE`

    - **Cortex Analyst**: Converts semantic model of all the relevan tables `MEETINGS_AND_ACTIONS.yaml` into semantic view

    - **Cortex Search**: Use configured cortex search service and chunk table.

    - **Custom Tools**: Custom tools and procedures are setup at initialization.

## Agent Tools & Capabilities

### Available tools

- **`NOTULENAI_HISTORIAN`** - A Cortex Analyst tool for meeting and action item analysis

- **`NOTULENAI_SEARCH_ATTACHMENTS`** - Search meeting attachment contents for relevan information

- **`NOTULENAI_ATTACHMENT_URLS`** - Retrieve attachment links from meetings

- **`NOTULENAI_MAILER`** - Send email notifications

- **`NOTULENAI_UPDATER`** - Update action item statuses

### Usage

- **Meeting & Action Item Analysis**

    - Meeting summaries and participant information
    - Action items assigned to team members
    - Meeting attachments and documents
    - User participation tracking across meetings
    - Answers questions like:
        - "What meetings did I attend this month?"
        - "Show me all my pending action items"
        - "What were the key topics discussed in recent meetings?"
        - "Give me key insights and attachment from yesterda's meeting."
        - "Who participated in the project kickoff meeting?"

- **Data Visualization** using built-in chart tools in **Snowflake Intelligence** for data analysis:

    - Bar charts for comparisons and rankings
    - Line charts for trends over time
    - Pie charts for part-to-whole relationships

- **Actions** on meeting-related tasks:

    - Update action item statuses (To Do, In-progress, Done, Skipped) using **`NOTULENAI_UPDATER`**
    - Retrieve meeting attachments and document links using **`NOTULENAI_ATTACHMENT_URLS`**
    - Send email notifications about meetings or action items using **`NOTULENAI_MAILER`**

- **Sample Questions**:

    1. Hi there, what can you do and what capabilities do you have?
    2. What are my to do action items?
    3. I have done encryption key rotation mentioned in the meeting, please mark it as done.
    4. Show me a chart of participants by meeting.
    5. Send an email reminder about tomorrow's meeting about snowflake hackathon to Lucky.
    6. Give me the link to download whitepaper attachment for the snowflake initiative meeting on October 10th
    7. From the monthly finance review meeting, What did the monthly financial report say in relation to what was discussed in the meeting? can you summarize and give key insights?
    8. What are Lucky's action items?