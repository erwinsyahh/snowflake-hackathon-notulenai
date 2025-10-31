
USE SCHEMA SNOWFLAKE_INTELLIGENCE.AGENTS; 

------------------------------------------------------------------------
-- CREATE THE ROW ACCESS POLICY
------------------------------------------------------------------------

CREATE OR REPLACE ROW ACCESS POLICY meeting_access_policy AS (meeting_id_to_check NUMBER)
RETURNS BOOLEAN ->
  -- SYSADMIN can see all meetings
  CURRENT_ROLE() = 'SYSADMIN'
  -- Everyone else, check if they are a participant
  OR EXISTS (
    SELECT 1
    FROM MEETING_PARTICIPANTS
    WHERE MEETING_ID = meeting_id_to_check
      AND USER_ID = CURRENT_USER()
  );

-- APPLY POLICIES
ALTER TABLE MEETINGS
  ADD ROW ACCESS POLICY meeting_access_policy ON (MEETING_ID);
ALTER TABLE ACTION_ITEMS
  ADD ROW ACCESS POLICY meeting_access_policy ON (MEETING_ID);
ALTER TABLE MEETING_ATTACHMENTS
  ADD ROW ACCESS POLICY meeting_access_policy ON (MEETING_ID);