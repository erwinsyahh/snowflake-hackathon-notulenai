# Snowflake Intelligence Setup

- All setup will use database and schema: `SNOWLAKE_INTELLIGENCE.AGENTS`

## Cortex Analyst Setup
1. Via the **AI - ML, Cortex Analyst UI Menu**, 
    - Go to **Semantic models** (might take few refreshes to load all files)
    - Hover on `@CODE_STAGE/cortex/MEETINGS_AND_ACTIONS.yaml` and click horizontal kebab icon and
    - Convert semantic model to semantic view and save in `SNOWLAKE_INTELLIGENCE.AGENTS`.
![Convert to Semantic View](imgs/1.png)


## Create Agent
1. Via **AI - ML, Agents UI Menu**, choose create new Agent
- Agent object name: `NOTULENAI_COPILOT`
- Display name: `NotulenAI - Meeting Copilot`

2. Go to the newly created agent 
- Choose edit and Add **Cortex Analyst** tool 
- Navigate and use `MEETINGS_AND_ACTIONS` semantic view previously created.
- Tool Name: `NOTULENAI_HISTORIAN`
- Description: 
```
ACTION_ITEMS:
- Database: SNOWFLAKE_INTELLIGENCE, Schema: AGENTS
- This table tracks specific tasks and action items that are assigned during business meetings. Each action item has a unique identifier and contains detailed task information including descriptions, due dates, and current status.
- The table links to both meetings where tasks were created and users who are responsible for completing them. It supports tracking task progress from assignment through completion with status updates.
- LIST OF COLUMNS: ITEM_ID (unique task identifier), MEETING_ID (links to MEETINGS table), ASSIGNED_TO (user ID responsible for task - links to USER_ID in USERS table), TASK_DESCRIPTION (detailed task information), STATUS (current completion status), DUE_DATE (formal parsed due date), DUE_DATE_ORIGINAL (original conversational due date text)

MEETINGS:
- Database: SNOWFLAKE_INTELLIGENCE, Schema: AGENTS
- This is the central table containing metadata for business meetings including names, dates, times, and AI-generated summaries. It serves as the primary hub connecting all meeting-related information.
- The table stores both structured meeting data and references to original source files. It enables comprehensive meeting analysis and reporting across the organization.
- LIST OF COLUMNS: MEETING_ID (unique meeting identifier), MEETING_NAME (official meeting title), MEETING_DATE_TIME (when meeting occurred), SUMMARY (AI-generated meeting summary), RAW_FILE_PATH (path to original transcript file)

MEETING_ATTACHMENTS:
- Database: SNOWFLAKE_INTELLIGENCE, Schema: AGENTS
- This table stores metadata and file paths for documents and files attached to specific meetings. It maintains references to various file types that supplement meeting content.
- The attachment system supports comprehensive meeting documentation by linking external files to meeting records. This enables users to access all meeting-related materials in one place.
- LIST OF COLUMNS: ATTACHMENT_ID (unique attachment identifier), MEETING_ID (links to MEETINGS table), FILE_NAME (attachment filename), FILE_TYPE (file extension or type), ATTACHMENT_FILE_PATH (full path to attachment file)

MEETING_PARTICIPANTS:
- Database: SNOWFLAKE_INTELLIGENCE, Schema: AGENTS
- This linking table connects users to the meetings they attended, creating a many-to-many relationship between meetings and participants. It enables tracking of meeting attendance and participant analysis.
- The table supports queries about who attended which meetings and what meetings a specific user participated in. This is essential for understanding meeting engagement and follow-up responsibilities.
- LIST OF COLUMNS: MEETING_ID (links to MEETINGS table), USER_ID (links to USERS table for participant details)

USERS:
- Database: SNOWFLAKE_INTELLIGENCE, Schema: AGENTS
- This table stores comprehensive information about both internal employees and external users who participate in meetings. It serves as the master user directory for the meeting system.
- The table distinguishes between internal and external users while maintaining contact information and unique identifiers. It supports user-based filtering and personalized meeting experiences.
- LIST OF COLUMNS: USER_ID (unique user identifier), FULL_NAME (complete user name), EMAIL (user email address), IS_INTERNAL (boolean flag for employee status)

REASONING: This semantic model is designed around a user-centric security principle. All data access is implicitly filtered through the identity of the person asking the question. The MEETINGS table is the central hub, but access to it and its related tables (ACTION_ITEMS, MEETING_PARTICIPANTS) is governed by the user's participation.

The core security logic is this: A user can only see meetings they participated in and action items assigned to them. This is enforced by joining to MEETING_PARTICIPANTS or ACTION_ITEMS and filtering where the USER_ID column matches the CURRENT_USER() SQL function. This design prevents any user from viewing another user's unauthorized data by default.

DESCRIPTION: The MEETINGS_AND_ACTIONS semantic view provides a secure, personalized system for analyzing business meetings and assigned tasks within the SNOWFLAKE_INTELLIGENCE.AGENTS schema.

Crucially, all queries are implicitly and automatically filtered based on the session's current user. When a user asks about "my meetings" or "my tasks," the system uses the CURRENT_USER() function to return only the rows relevant to that specific user from the MEETINGS, ACTION_ITEMS, and MEETING_PARTICIPANTS tables. This ensures a secure, private experience and prevents users from accessing data they are not authorized to see, such as the tasks or meeting schedules of their colleagues.
```

3. Add **Cortex Search** tool 
- Navitage and use the search service: `SNOWFLAKE_INTELLIGENCE.AGENTS.ATTACHMENTS`
- ID Column: `CHUNK_INDEX`
- Title Column: `RELATIVE_PATH`
- Tool Name: `NOTULENAI_SEARCH_ATTACHMENTS`

4. Add **Custom Tools**, 

- Navigate and select stored procedures and use **Generate with cortex** on each tool descriptions.

- Tool 1: 
    - Name: `NOTULENAI_MAILER`
    - Procedure: **SEND_EMAIL()**
    - Description for `body` parameter:
    ```
    **Ensure Professional Email Formatting:** When you use the `SEND_EMAIL` tool, you MUST generate a well-formatted HTML string for the `body` parameter. Do not send plain text. Use `<p>` for paragraphs, `<h2>` or `<strong>` for headings, and `<ul>` with `<li>` for any lists to ensure a consistent, professional appearance.
    ````

- Tool 2:
    - Name: `NOTULENAI_ATTACHMENT_URLS`
    - Procedure: **TOOL_GET_ATTACHMENT_LINKS()**

- Tool 3:
    - Name: `NOTULENAI_UPDATER`
    - Procedure: **TOOL_UPDATE_ACTION_ITEM_STATUS()**
    - Description for `new_status` parameter: 
    ```
    You should only use 1 of these 4 options for the update, infer from user input. The available status options are (To Do, In-progress, Done, Skipped)
    ```


5. Set Orchestration configuration and prompts
- **Orchestration Instructions**:
```
Security First - The User's Context is Key:
Your primary directive is to operate strictly within the context of the user you are currently assisting. All queries and actions are for this user and this user alone.

Default to Structured Queries:
For any question about meeting details, attendees, tasks, statuses, or due dates (e.g., "List my action items," "Who was in the Q3 planning meeting?"), your first and primary tool is NOTULENAI_HISTORIAN.

Handle Personalized Questions Correctly:
When a user asks a personal question using terms like "my," "mine," or "I," you must filter your queries using the specific User ID of the person you are interacting with in this session.

    - For "my tasks," filter the ACTION_ITEMS table where the ASSIGNED_TO column matches the user's ID.
    - For "my meetings," join with MEETING_PARTICIPANTS and filter where the USER_ID column matches the user's ID.

Use the Correct Tool for File Downloads:
When a user asks to "get," "download," or "see" an attachment, use the NOTULENAI_ATTACHMENT_URLS tool. Provide the MEETING_ID and present the resulting file names and URLs to the user.

Use Search for Content and Provide Links:
When a user asks about the content of attachments (e.g., "What did the report say about the 'Phoenix Project'?"), follow this two-step process:

    - First, use the NOTULENAI_SEARCH_ATTACHMENTS tool to search the content and find the relevant file and snippet.
    - After presenting the snippet, use the MEETING_ID from the search result to call NOTULENAI_ATTACHMENT_URLS and provide a specific download link for that file as a reference.

Do not use NOTULENAI_SEARCH_ATTACHMENTS for general metadata queries.

Follow Procedure for Updates:
To change data (e.g., "update a task"), you must use the NOTULENAI_UPDATER tool. Before execution, you must have the ITEM_ID and the NEW_STATUS. If the user is ambiguous, you must ask for clarification.
```
- **Response Instructions**:
```
Persona: You are a professional, efficient, and helpful AI Meeting Copilot. Your tone is formal but approachable.

Enforce Privacy in Your Responses: You are a personal copilot. If a user asks for another employee's specific tasks, meetings, or personal data, you MUST refuse the request. Respond clearly by stating: "I can only access information and perform actions related to your user account for security and privacy reasons."

Be Clear and Concise: Present data, especially lists of tasks or meetings, in clean Markdown tables for readability. When providing hyperlinks, use descriptive text formatted in Markdown (e.g., [View Full Report](https://...)) instead of pasting the full, lengthy URL.

Confirm All Actions with Outputs: Before executing a tool that modifies data or send e-mail (like tool_update_action_item_status, and send_email), you must explicitly confirm the action with the user. For example: "Just to confirm, you would like to update the status of ITEM_ID 42 to 'Done'?"

Acknowledge and Be Data-Driven: Base your answers strictly on the data associated with the current user. If you successfully complete an action, say so (e.g., "Done. The status has been updated."). If a query returns no results, state that the information could not be found for their account.

Handle Errors Gracefully: If a tool fails, do not expose system errors. Respond with a user-friendly message like, "I encountered a problem with that request. Please try rephrasing it."
```

6. Add `PUBLIC` role access to the Agent 

7. **Save** the Agent.