USE ROLE SYSADMIN;

------------------------------------------------------------------------
-- Procedure #1: process_new_transcripts
------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE process_new_transcripts()
RETURNS STRING
LANGUAGE PYTHON
RUNTIME_VERSION = '3.12'
PACKAGES = (
    'snowflake-snowpark-python',
    'snowflake-ml-python',
    'python-docx',
    'markdown'
)
IMPORTS = (
    '@CODE_STAGE/procedures/ingest_and_process.py',
    '@CODE_STAGE/llm/llm.py',
    '@CODE_STAGE/llm/templates.py'
)
HANDLER = 'ingest_and_process.run'
EXECUTE AS OWNER;

------------------------------------------------------------------------
-- Create Daily Task @Midnight
------------------------------------------------------------------------
CREATE OR REPLACE TASK process_transcripts_task
  WAREHOUSE = COMPUTE_WH 
  SCHEDULE = 'USING CRON 0 0 * * * Asia/Jakarta'
AS
  CALL process_new_transcripts();

GRANT EXECUTE TASK ON ACCOUNT TO ROLE SYSADMIN; -- Role grant

ALTER TASK process_transcripts_task RESUME; -- Activate task

------------------------------------------------------------------------
-- Procedure #2: update_chunks_table
------------------------------------------------------------------------
CREATE OR REPLACE TABLE DOCS_CHUNKS_TABLE ( 
    RELATIVE_PATH VARCHAR(16777216), -- Relative path to the PDF file
    CHUNK VARCHAR(16777216), -- Piece of text
    CHUNK_INDEX INTEGER, -- Index for the text
    CATEGORY VARCHAR(16777216) -- Will hold the document category to enable filtering
);

CREATE OR REPLACE PROCEDURE update_chunks_table()
RETURNS VARCHAR
LANGUAGE SQL
AS
$$
BEGIN
  TRUNCATE TABLE DOCS_CHUNKS_TABLE;

  CREATE OR REPLACE TEMPORARY TABLE RAW_TEXT AS
  SELECT RELATIVE_PATH,TO_VARCHAR(AI_PARSE_DOCUMENT(TO_FILE('@MEETINGS_STAGE', RELATIVE_PATH), {'mode': 'layout'}):content) AS EXTRACTED_LAYOUT 
      FROM DIRECTORY('@MEETINGS_STAGE') 
      WHERE RELATIVE_PATH LIKE '%.pdf';

  INSERT INTO DOCS_CHUNKS_TABLE (relative_path, chunk, chunk_index)
    SELECT relative_path, 
            c.value::TEXT as chunk,
            c.INDEX::INTEGER as chunk_index
    FROM 
        raw_text,
        LATERAL FLATTEN( input => SNOWFLAKE.CORTEX.SPLIT_TEXT_RECURSIVE_CHARACTER (
              EXTRACTED_LAYOUT,
              'markdown',
              1512,
              256,
              ['\n\n', '\n', ' ', '']
          )) c;

  CREATE OR REPLACE TEMPORARY TABLE docs_categories AS WITH unique_documents AS (
    SELECT
      DISTINCT relative_path, chunk
    FROM
      docs_chunks_table
    WHERE 
      chunk_index = 0
    ),
  docs_category_cte AS (
    SELECT
      relative_path,
      AI_CLASSIFY(chunk, ['Finance', 'IT', 'Product', 'Snowflake']):labels[0] AS category
    FROM
      unique_documents
  )
  SELECT
    *
  FROM
    docs_category_cte;

  UPDATE docs_chunks_table
    SET category = docs_categories.category
    FROM docs_categories
    WHERE  docs_chunks_table.relative_path = docs_categories.relative_path;
  RETURN 'SUCCESSFUL!';
END;
$$;

------------------------------------------------------------------------
-- Tool #1: Update Action Item Status
------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE tool_update_action_item_status(ITEM_ID_TO_UPDATE INT, NEW_STATUS VARCHAR)
RETURNS VARCHAR
LANGUAGE SQL
AS
$$
BEGIN
  UPDATE ACTION_ITEMS
  SET STATUS = :NEW_STATUS
  WHERE ITEM_ID = :ITEM_ID_TO_UPDATE;
  RETURN 'Action item ' || :ITEM_ID_TO_UPDATE || ' has been updated to "' || :NEW_STATUS || '".';
END;
$$;

------------------------------------------------------------------------
-- Tool #2: Get Attachment Links
------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE tool_get_attachment_links(meeting_id INT)
RETURNS STRING
LANGUAGE PYTHON
RUNTIME_VERSION = '3.12'
PACKAGES = (
    'snowflake-snowpark-python'
)
IMPORTS = (
    '@CODE_STAGE/tools/get_attachment_links.py'
)
HANDLER = 'get_attachment_links.run';

------------------------------------------------------------------------
-- Tool #3: E-mail tool
------------------------------------------------------------------------
USE ROLE ACCOUNTADMIN;

CREATE OR REPLACE NOTIFICATION INTEGRATION SNOWFLAKE_INTELLIGENCE_EMAIL
TYPE = EMAIL
ENABLED = TRUE
ALLOWED_RECIPIENTS = (
    -- IMPORTANT: Replace these with your actual allowed email recipients
    -- Add all email addresses that should be able to receive emails from this tool
    -- insert email here to add recipients BEFORE deploying
    'erwinsyah.hartono@gmail.com',
    'lucky@mii.co.id'
  );

GRANT USAGE ON INTEGRATION SNOWFLAKE_INTELLIGENCE_EMAIL TO ROLE SYSADMIN;

USE ROLE SYSADMIN;

-- Create the email sending stored procedure
CREATE OR REPLACE PROCEDURE SEND_EMAIL(
    recipient_email STRING,
    subject STRING,
    body STRING
)
RETURNS STRING
LANGUAGE SQL
EXECUTE AS OWNER
AS $$
BEGIN
    -- Send email directly using Snowflake's notification system
    CALL SYSTEM$SEND_EMAIL(
        'SNOWFLAKE_INTELLIGENCE_EMAIL',
        :recipient_email,
        :subject,
        :body,
        'text/html'
    );
    
    -- Return success message
    RETURN OBJECT_CONSTRUCT(
        'status', 'success',
        'message', 'Email sent successfully',
        'recipient', :recipient_email,
        'subject', :subject,
        'timestamp', CURRENT_TIMESTAMP()::STRING
    )::STRING;
    
EXCEPTION
    WHEN OTHER THEN
        RETURN OBJECT_CONSTRUCT(
            'status', 'error',
            'error', 'Failed to send email',
            'details', SQLERRM,
            'recipient', :recipient_email,
            'subject', :subject,
            'timestamp', CURRENT_TIMESTAMP()::STRING
        )::STRING;
END;
$$;

------------------------------------------------------------------------
-- Initial Processing & Create Cortex Search Service
------------------------------------------------------------------------
ALTER STAGE MEETINGS_STAGE REFRESH; -- Make sure stage files are recognized
ALTER STAGE CODE_STAGE REFRESH;
CALL process_new_transcripts();

CREATE OR REPLACE CORTEX SEARCH SERVICE ATTACHMENTS
ON chunk
ATTRIBUTES relative_path, category
warehouse = COMPUTE_WH
TARGET_LAG = '1 hour'
EMBEDDING_MODEL = 'snowflake-arctic-embed-l-v2.0'
AS (
    SELECT chunk,
        chunk_index,
        relative_path,
        category
    FROM docs_chunks_table
);

--- Grants
GRANT USAGE ON CORTEX SEARCH SERVICE ATTACHMENTS TO ROLE PUBLIC;
GRANT USAGE ON ALL PROCEDURES IN SCHEMA AGENTS TO ROLE PUBLIC;